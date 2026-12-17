"""Knowledge bases and documents: upload validation, storage, async processing, deletion."""

import asyncio
import hashlib
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import OrgContext
from app.core.exceptions import ConflictError, NotFoundError, ValidationFailedError
from app.core.logging import get_logger
from app.llm.base import EmbeddingProvider
from app.models import Document, DocumentChunk, KnowledgeBase
from app.models.enums import DocumentStatus
from app.repositories.document_repository import DocumentRepository
from app.services.plan_service import PlanService
from app.utils.text_processing import (
    SUPPORTED_TYPES,
    ExtractionError,
    chunk_text,
    clean_text,
    detect_type,
    extract_text,
)

logger = get_logger(__name__)
READ_CHUNK = 1024 * 1024
EMBED_BATCH = 32


def storage_root() -> Path:
    return Path(settings.storage_dir).resolve()


def enqueue_processing(document_id: uuid.UUID) -> None:
    from app.workers.document_tasks import process_document_task

    process_document_task.delay(str(document_id))


class DocumentService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = DocumentRepository(session)

    # Knowledge bases
    async def create_kb(self, ctx: OrgContext, name: str, description: str | None) -> KnowledgeBase:
        kb = KnowledgeBase(organization_id=ctx.organization_id, name=name, description=description)
        self.session.add(kb)
        await self.session.commit()
        return kb

    async def get_kb(self, ctx: OrgContext, kb_id: uuid.UUID) -> KnowledgeBase:
        kb = await self.repo.get_kb(ctx.organization_id, kb_id)
        if kb is None:
            raise NotFoundError("Knowledge base")
        return kb

    async def update_kb(self, ctx: OrgContext, kb_id: uuid.UUID, data: dict) -> KnowledgeBase:
        kb = await self.get_kb(ctx, kb_id)
        for key, value in data.items():
            setattr(kb, key, value)
        await self.session.commit()
        return kb

    async def delete_kb(self, ctx: OrgContext, kb_id: uuid.UUID) -> None:
        kb = await self.get_kb(ctx, kb_id)
        docs, _ = await self._all_docs(ctx, kb_id)
        await self.session.delete(kb)
        await self.session.commit()
        for doc in docs:
            await self._remove_file(doc.storage_path)

    async def _all_docs(self, ctx: OrgContext, kb_id: uuid.UUID) -> tuple[list[Document], int]:
        result = await self.session.execute(self.repo.list_query(ctx.organization_id, kb_id, None, None))
        docs = list(result.scalars())
        return docs, len(docs)

    # Documents
    async def _read_upload(self, upload: UploadFile) -> bytes:
        buf = bytearray()
        while chunk := await upload.read(READ_CHUNK):
            buf.extend(chunk)
            if len(buf) > settings.max_upload_bytes:
                raise ValidationFailedError(f"File is larger than {settings.max_upload_mb} MB", code="file_too_large")
        if not buf:
            raise ValidationFailedError("File is empty", code="empty_file")
        return bytes(buf)

    async def upload(self, ctx: OrgContext, kb_id: uuid.UUID, upload: UploadFile) -> Document:
        kb = await self.get_kb(ctx, kb_id)
        filename = Path(upload.filename or "upload").name[:255]
        data = await self._read_upload(upload)
        try:
            ext = detect_type(filename, data[:16])
        except ExtractionError as exc:
            raise ValidationFailedError(str(exc), code="unsupported_file") from exc
        sha = hashlib.sha256(data).hexdigest()
        if await self.repo.find_duplicate(kb.id, sha):
            raise ConflictError("This file is already in the knowledge base", code="duplicate_document")
        await PlanService(self.session).check_documents(ctx.organization_id, len(data))

        doc_id = uuid.uuid4()
        relative = f"{ctx.organization_id}/{doc_id}{ext}"
        await asyncio.to_thread(self._write_file, storage_root() / relative, data)
        doc = Document(id=doc_id, organization_id=ctx.organization_id, knowledge_base_id=kb.id, filename=filename,
                       content_type=SUPPORTED_TYPES[ext], size_bytes=len(data), sha256=sha, storage_path=relative,
                       status=DocumentStatus.PENDING, uploaded_by_id=ctx.user.id)
        self.session.add(doc)
        try:
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            await self._remove_file(relative)
            raise
        enqueue_processing(doc.id)
        return doc

    @staticmethod
    def _write_file(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    async def _remove_file(self, relative: str) -> None:
        path = (storage_root() / relative).resolve()
        if storage_root() in path.parents:
            await asyncio.to_thread(path.unlink, True)

    async def get(self, ctx: OrgContext, doc_id: uuid.UUID) -> Document:
        doc = await self.repo.get(ctx.organization_id, doc_id)
        if doc is None:
            raise NotFoundError("Document")
        return doc

    async def delete(self, ctx: OrgContext, doc_id: uuid.UUID) -> None:
        doc = await self.get(ctx, doc_id)
        path = doc.storage_path
        await self.session.delete(doc)
        await self.session.commit()
        await self._remove_file(path)

    async def reprocess(self, ctx: OrgContext, doc_id: uuid.UUID) -> Document:
        doc = await self.get(ctx, doc_id)
        if doc.status == DocumentStatus.PROCESSING:
            raise ConflictError("Document is already being processed", code="already_processing")
        doc.status = DocumentStatus.PENDING
        doc.error_message = None
        await self.session.commit()
        enqueue_processing(doc.id)
        return doc


async def process_document(session: AsyncSession, document_id: uuid.UUID, embedder: EmbeddingProvider) -> bool:
    """Extract, clean, chunk, embed and store one document. Safe to call twice: only the caller
    that claims the document does the work. Returns True if this call processed it."""
    repo = DocumentRepository(session)
    doc = await repo.claim_for_processing(document_id)
    await session.commit()
    if doc is None:
        logger.info("document not claimable", extra={"document_id": str(document_id)})
        return False
    try:
        ext = Path(doc.storage_path).suffix
        text = await asyncio.to_thread(extract_text, storage_root() / doc.storage_path, ext)
        text = clean_text(text)
        if not text:
            raise ExtractionError("No readable text found in the file")
        chunks = chunk_text(text, settings.chunk_size_chars, settings.chunk_overlap_chars)
        vectors: list[list[float]] = []
        for i in range(0, len(chunks), EMBED_BATCH):
            vectors.extend(await embedder.embed_documents([c.content for c in chunks[i:i + EMBED_BATCH]]))
        rows = [DocumentChunk(organization_id=doc.organization_id, knowledge_base_id=doc.knowledge_base_id,
                              document_id=doc.id, chunk_index=c.index, content=c.content, embedding=v,
                              embedding_model=embedder.model) for c, v in zip(chunks, vectors, strict=True)]
        await repo.replace_chunks(doc, rows)
        doc.status = DocumentStatus.COMPLETED
        doc.chunk_count = len(rows)
        doc.processed_at = datetime.now(UTC)
        await session.commit()
        logger.info("document processed", extra={"document_id": str(doc.id), "chunks": len(rows)})
        return True
    except Exception as exc:
        await session.rollback()
        message = str(exc) if isinstance(exc, ExtractionError) else "Processing failed. Try reprocessing the file."
        logger.exception("document processing failed", extra={"document_id": str(document_id)})
        doc = await session.get(Document, document_id, populate_existing=True)
        if doc is not None:
            doc.status = DocumentStatus.FAILED
            doc.error_message = message[:500]
            await session.commit()
        return False
