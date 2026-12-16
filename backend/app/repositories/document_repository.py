import uuid

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Document, DocumentChunk, KnowledgeBase
from app.models.enums import DocumentStatus


class DocumentRepository:
    """Every read takes the organization ID so a missing filter cannot leak another tenant's data."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_kb(self, org_id: uuid.UUID, kb_id: uuid.UUID) -> KnowledgeBase | None:
        result = await self.session.execute(
            select(KnowledgeBase).where(KnowledgeBase.id == kb_id, KnowledgeBase.organization_id == org_id))
        return result.scalar_one_or_none()

    async def list_kbs(self, org_id: uuid.UUID) -> list[KnowledgeBase]:
        result = await self.session.execute(
            select(KnowledgeBase).where(KnowledgeBase.organization_id == org_id).order_by(KnowledgeBase.created_at))
        return list(result.scalars())

    async def get(self, org_id: uuid.UUID, doc_id: uuid.UUID) -> Document | None:
        result = await self.session.execute(
            select(Document).where(Document.id == doc_id, Document.organization_id == org_id))
        return result.scalar_one_or_none()

    async def find_duplicate(self, kb_id: uuid.UUID, sha256: str) -> Document | None:
        result = await self.session.execute(
            select(Document).where(Document.knowledge_base_id == kb_id, Document.sha256 == sha256))
        return result.scalar_one_or_none()

    def list_query(self, org_id: uuid.UUID, kb_id: uuid.UUID | None, status: DocumentStatus | None,
                   search: str | None):
        stmt = select(Document).where(Document.organization_id == org_id)
        if kb_id:
            stmt = stmt.where(Document.knowledge_base_id == kb_id)
        if status:
            stmt = stmt.where(Document.status == status)
        if search:
            stmt = stmt.where(Document.filename.ilike(f"%{search.replace('%', '').replace('_', '')}%"))
        return stmt

    async def claim_for_processing(self, doc_id: uuid.UUID) -> Document | None:
        """Atomically move pending/failed -> processing. A second worker gets None (no double work)."""
        result = await self.session.execute(
            update(Document)
            .where(Document.id == doc_id, Document.status.in_([DocumentStatus.PENDING, DocumentStatus.FAILED]))
            .values(status=DocumentStatus.PROCESSING, error_message=None)
            .returning(Document.id))
        claimed = result.scalar_one_or_none()
        if claimed is None:
            return None
        return await self.session.get(Document, doc_id, populate_existing=True)

    async def replace_chunks(self, doc: Document, chunks: list[DocumentChunk]) -> None:
        await self.session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc.id))
        self.session.add_all(chunks)
