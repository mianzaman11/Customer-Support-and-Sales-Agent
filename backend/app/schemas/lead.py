import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.models.enums import JobStatus, LeadStatus, LeadTemperature
from app.schemas.common import ORMModel


class ScoreItem(BaseModel):
    signal: str
    points: int
    detail: str


class LeadOut(ORMModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    agent_id: uuid.UUID | None
    name: str | None
    email: str | None
    phone: str | None
    company: str | None
    product_interest: str | None
    score: int
    temperature: LeadTemperature
    status: LeadStatus
    score_breakdown: list[ScoreItem]
    signals: dict
    created_at: datetime
    updated_at: datetime


class LeadNoteOut(ORMModel):
    id: uuid.UUID
    body: str
    author_id: uuid.UUID | None
    created_at: datetime


class LeadDetail(LeadOut):
    notes: list[LeadNoteOut]


class LeadUpdate(BaseModel):
    status: LeadStatus | None = None
    name: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50, pattern=r"^[0-9+()\\s.-]{7,50}$")
    company: str | None = Field(default=None, max_length=200)


class LeadNoteCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class LeadExportRequest(BaseModel):
    temperature: LeadTemperature | None = None
    status: LeadStatus | None = None
    agent_id: uuid.UUID | None = None
    min_score: int | None = Field(default=None, ge=0, le=100)
    search: str | None = Field(default=None, max_length=100)


class JobOut(ORMModel):
    id: uuid.UUID
    kind: str
    status: JobStatus
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None
    download_url: str | None = None
