import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status

from app.core.dependencies import DbSession, OrgContext, require
from app.core.permissions import Permission
from app.llm.factory import EmbedderDep, LLMDep
from app.models.enums import DocumentStatus
from app.schemas.common import Page
from app.schemas.document import (
    DocumentOut,
    KnowledgeBaseCreate,
    KnowledgeBaseOut,
    KnowledgeBaseUpdate,
    SearchHit,
    SearchRequest,
)
from app.services.document_service import DocumentService
from app.services.rag_service import RAGService
from app.utils.pagination import PageParams, apply_date_range, apply_sort, page_params, paginate

router = APIRouter(prefix="/knowledge", tags=["knowledge base"])

CanRead = Annotated[OrgContext, Depends(require(Permission.KNOWLEDGE_READ))]
CanManage = Annotated[OrgContext, Depends(require(Permission.KNOWLEDGE_MANAGE))]


@router.get("/bases", response_model=list[KnowledgeBaseOut])
async def list_bases(ctx: CanRead, db: DbSession) -> list[KnowledgeBaseOut]:
    return [KnowledgeBaseOut.model_validate(kb) for kb in await DocumentService(db).repo.list_kbs(ctx.organization_id)]


@router.post("/bases", response_model=KnowledgeBaseOut, status_code=status.HTTP_201_CREATED)
async def create_base(body: KnowledgeBaseCreate, ctx: CanManage, db: DbSession) -> KnowledgeBaseOut:
    return KnowledgeBaseOut.model_validate(await DocumentService(db).create_kb(ctx, body.name, body.description))


@router.patch("/bases/{kb_id}", response_model=KnowledgeBaseOut)
async def update_base(kb_id: uuid.UUID, body: KnowledgeBaseUpdate, ctx: CanManage, db: DbSession) -> KnowledgeBaseOut:
    kb = await DocumentService(db).update_kb(ctx, kb_id, body.model_dump(exclude_unset=True))
    return KnowledgeBaseOut.model_validate(kb)


@router.delete("/bases/{kb_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_base(kb_id: uuid.UUID, ctx: CanManage, db: DbSession) -> Response:
    await DocumentService(db).delete_kb(ctx, kb_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/documents", response_model=DocumentOut, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(ctx: CanManage, db: DbSession, knowledge_base_id: Annotated[uuid.UUID, Form()],
                          file: Annotated[UploadFile, File()]) -> DocumentOut:
    """Stores the file and queues it for background processing (status starts as `pending`)."""
    return DocumentOut.model_validate(await DocumentService(db).upload(ctx, knowledge_base_id, file))


@router.get("/documents", response_model=Page[DocumentOut])
async def list_documents(ctx: CanRead, db: DbSession, params: Annotated[PageParams, Depends(page_params)],
                         knowledge_base_id: uuid.UUID | None = None, status_filter: Annotated[
                             DocumentStatus | None, Query(alias="status")] = None,
                         search: Annotated[str | None, Query(max_length=100)] = None) -> Page[DocumentOut]:
    from app.models import Document

    service = DocumentService(db)
    stmt = service.repo.list_query(ctx.organization_id, knowledge_base_id, status_filter, search)
    stmt = apply_date_range(stmt, Document.created_at, params)
    stmt = apply_sort(stmt, params.sort, {"created_at": Document.created_at, "filename": Document.filename,
                                          "size": Document.size_bytes, "status": Document.status},
                      Document.created_at.desc())
    items, total = await paginate(db, stmt, params)
    return Page(items=[DocumentOut.model_validate(d) for d in items], total=total, limit=params.limit,
                offset=params.offset)


@router.get("/documents/{document_id}", response_model=DocumentOut)
async def get_document(document_id: uuid.UUID, ctx: CanRead, db: DbSession) -> DocumentOut:
    return DocumentOut.model_validate(await DocumentService(db).get(ctx, document_id))


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: uuid.UUID, ctx: CanManage, db: DbSession) -> Response:
    await DocumentService(db).delete(ctx, document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/documents/{document_id}/reprocess", response_model=DocumentOut, status_code=status.HTTP_202_ACCEPTED)
async def reprocess_document(document_id: uuid.UUID, ctx: CanManage, db: DbSession) -> DocumentOut:
    return DocumentOut.model_validate(await DocumentService(db).reprocess(ctx, document_id))


@router.post("/search", response_model=list[SearchHit])
async def semantic_search(body: SearchRequest, ctx: CanRead, db: DbSession, llm: LLMDep,
                          embedder: EmbedderDep) -> list[SearchHit]:
    """Runs the same retrieval the agent uses, so teams can check what it will find."""
    kb_ids = body.knowledge_base_ids or [kb.id for kb in await DocumentService(db).repo.list_kbs(ctx.organization_id)]
    rag = RAGService(db, llm, embedder)
    chunks = await rag.retrieve(ctx.organization_id, kb_ids, body.query, top_k=body.top_k, min_similarity=0.0)
    return [SearchHit(chunk_id=c.chunk_id, document_id=c.document_id, filename=c.filename, content=c.content,
                      similarity=round(c.similarity, 4)) for c in chunks]
