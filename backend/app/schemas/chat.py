import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.enums import ConversationChannel, ConversationStatus, MessageRole
from app.schemas.common import ORMModel

MAX_MESSAGE_CHARS = 4000


class Source(BaseModel):
    index: int
    document_id: str
    filename: str
    excerpt: str
    similarity: float


class MessageOut(ORMModel):
    id: uuid.UUID
    role: MessageRole
    content: str
    sources: list[Source] | None = None
    confidence: float | None = None
    created_at: datetime


class PublicMessageOut(BaseModel):
    """Messages as a website visitor sees them: no internal scores, no file names."""

    id: uuid.UUID
    role: MessageRole
    content: str
    created_at: datetime


class _MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)

    @field_validator("content")
    @classmethod
    def strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Message cannot be empty")
        return v


class DashboardChatRequest(_MessageIn):
    agent_id: uuid.UUID
    conversation_id: uuid.UUID | None = None


class PublicChatRequest(_MessageIn):
    conversation_id: uuid.UUID | None = None


class ChatResponse(BaseModel):
    conversation_id: uuid.UUID
    status: ConversationStatus
    ai_enabled: bool
    customer_message: MessageOut
    reply: MessageOut | None
    handoff: bool = False


class PublicChatResponse(BaseModel):
    conversation_id: uuid.UUID
    status: ConversationStatus
    customer_message: PublicMessageOut
    reply: PublicMessageOut | None
    handoff: bool = False


class VisitorSessionRequest(BaseModel):
    visitor_id: str | None = Field(default=None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class VisitorSessionResponse(BaseModel):
    visitor_token: str
    visitor_id: str
    expires_at: datetime


class ConversationOut(ORMModel):
    id: uuid.UUID
    agent_id: uuid.UUID
    channel: ConversationChannel
    status: ConversationStatus
    ai_enabled: bool
    assigned_user_id: uuid.UUID | None
    handoff_reason: str | None
    visitor_id: str | None
    message_count: int
    last_message_at: datetime | None
    created_at: datetime
    resolved_at: datetime | None
    lead_temperature: str | None = None
    last_message_preview: str | None = None


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class HandoffRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=255)


class AssignRequest(BaseModel):
    user_id: uuid.UUID | None = None


class HumanReplyRequest(_MessageIn):
    pass


class NoteCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class NoteOut(ORMModel):
    id: uuid.UUID
    body: str
    author_id: uuid.UUID | None
    created_at: datetime
