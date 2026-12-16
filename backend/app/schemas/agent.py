import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel

Tone = Literal["friendly", "professional", "formal", "casual", "enthusiastic"]
_LANG = re.compile(r"^[a-z]{2}(-[A-Z]{2})?$")
_ORIGIN = re.compile(r"^https?://[a-zA-Z0-9.-]+(:\d{1,5})?$")


class LeadSignalWeights(BaseModel):
    """Points added to a lead's score for each signal found in the conversation."""

    purchase_intent: int = Field(default=30, ge=0, le=100)
    product_interest: int = Field(default=10, ge=0, le=100)
    budget: int = Field(default=15, ge=0, le=100)
    quantity: int = Field(default=10, ge=0, le=100)
    email: int = Field(default=15, ge=0, le=100)
    phone: int = Field(default=10, ge=0, le=100)
    urgency: int = Field(default=15, ge=0, le=100)
    requirements: int = Field(default=5, ge=0, le=100)


class LeadSettings(BaseModel):
    enabled: bool = True
    warm_threshold: int = Field(default=35, ge=0, le=100)
    hot_threshold: int = Field(default=65, ge=1, le=100)
    weights: LeadSignalWeights = Field(default_factory=LeadSignalWeights)
    ask_for_contact: bool = True


class HandoffSettings(BaseModel):
    enabled: bool = True
    on_customer_request: bool = True
    min_confidence: float = Field(default=0.3, ge=0, le=1)
    max_unanswered_turns: int = Field(default=2, ge=1, le=10)
    keywords: list[str] = Field(default_factory=lambda: ["refund", "complaint", "legal", "cancel my order"],
                                max_length=50)


class AgentBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    business_name: str = Field(min_length=1, max_length=200)
    welcome_message: str = Field(default="Hi! How can I help you today?", min_length=1, max_length=1000)
    tone: Tone = "friendly"
    languages: list[str] = Field(default_factory=lambda: ["en"], min_length=1, max_length=10)
    instructions: str | None = Field(default=None, max_length=4000)
    knowledge_base_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)
    lead_settings: LeadSettings = Field(default_factory=LeadSettings)
    handoff_settings: HandoffSettings = Field(default_factory=HandoffSettings)
    allowed_origins: list[str] = Field(default_factory=list, max_length=20)
    is_active: bool = True

    @field_validator("languages")
    @classmethod
    def check_languages(cls, v: list[str]) -> list[str]:
        for code in v:
            if not _LANG.match(code):
                raise ValueError(f"Invalid language code '{code}'")
        return v

    @field_validator("allowed_origins")
    @classmethod
    def check_origins(cls, v: list[str]) -> list[str]:
        cleaned = [o.rstrip("/") for o in v]
        for origin in cleaned:
            if not _ORIGIN.match(origin):
                raise ValueError(f"Invalid origin '{origin}', expected e.g. https://shop.example.com")
        return cleaned


class AgentCreate(AgentBase):
    pass


class AgentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    business_name: str | None = Field(default=None, min_length=1, max_length=200)
    welcome_message: str | None = Field(default=None, min_length=1, max_length=1000)
    tone: Tone | None = None
    languages: list[str] | None = Field(default=None, min_length=1, max_length=10)
    instructions: str | None = Field(default=None, max_length=4000)
    knowledge_base_ids: list[uuid.UUID] | None = Field(default=None, max_length=20)
    lead_settings: LeadSettings | None = None
    handoff_settings: HandoffSettings | None = None
    allowed_origins: list[str] | None = Field(default=None, max_length=20)
    is_active: bool | None = None

    @field_validator("languages")
    @classmethod
    def check_languages(cls, v: list[str] | None) -> list[str] | None:
        return AgentBase.check_languages(v) if v is not None else v

    @field_validator("allowed_origins")
    @classmethod
    def check_origins(cls, v: list[str] | None) -> list[str] | None:
        return AgentBase.check_origins(v) if v is not None else v


class AgentOut(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None
    business_name: str
    welcome_message: str
    tone: str
    languages: list[str]
    instructions: str | None
    knowledge_base_ids: list[uuid.UUID]
    lead_settings: LeadSettings
    handoff_settings: HandoffSettings
    allowed_origins: list[str]
    is_active: bool
    public_key: str
    embed_snippet: str
    created_at: datetime
    updated_at: datetime


class PublicAgentConfig(BaseModel):
    """What the website widget may see: no organization data, no instructions, no settings."""

    public_key: str
    name: str
    business_name: str
    welcome_message: str
