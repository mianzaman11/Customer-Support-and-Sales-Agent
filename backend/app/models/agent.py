import uuid

from sqlalchemy import Boolean, Column, ForeignKey, String, Table, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

agent_knowledge_bases = Table(
    "agent_knowledge_bases",
    Base.metadata,
    Column("agent_id", UUID(as_uuid=True), ForeignKey("agents.id", ondelete="CASCADE"), primary_key=True),
    Column("knowledge_base_id", UUID(as_uuid=True), ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
           primary_key=True),
)


class KnowledgeBase(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "knowledge_bases"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)


class Agent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "agents"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    business_name: Mapped[str] = mapped_column(String(200))
    welcome_message: Mapped[str] = mapped_column(Text)
    tone: Mapped[str] = mapped_column(String(40), default="friendly")
    languages: Mapped[list[str]] = mapped_column(ARRAY(String(16)), default=lambda: ["en"])
    instructions: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Public, non-secret identifier used by the embeddable widget.
    public_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    allowed_origins: Mapped[list[str]] = mapped_column(ARRAY(String(255)), default=list)
    lead_settings: Mapped[dict] = mapped_column(JSONB, default=dict)
    handoff_settings: Mapped[dict] = mapped_column(JSONB, default=dict)

    knowledge_bases: Mapped[list[KnowledgeBase]] = relationship(secondary=agent_knowledge_bases,
                                                                lazy="selectin")
