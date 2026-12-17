"""Importing this package registers every model on Base.metadata."""

from app.db.base import Base
from app.models.agent import Agent, KnowledgeBase, agent_knowledge_bases
from app.models.conversation import Conversation, ConversationNote, Message
from app.models.document import Document, DocumentChunk
from app.models.lead import Lead, LeadNote
from app.models.organization import Invitation, Membership, Organization
from app.models.subscription import DailyMetric, Subscription, UsageCounter, WebhookEvent
from app.models.system import BackgroundJob, IdempotencyRecord, LLMUsage
from app.models.user import AuthActionToken, RefreshToken, User

__all__ = [
    "Agent", "AuthActionToken", "BackgroundJob", "Base", "Conversation", "ConversationNote", "DailyMetric",
    "Document", "DocumentChunk", "IdempotencyRecord", "Invitation", "KnowledgeBase", "LLMUsage", "Lead",
    "LeadNote", "Membership", "Message", "Organization", "RefreshToken", "Subscription", "UsageCounter",
    "User", "WebhookEvent", "agent_knowledge_bases",
]
