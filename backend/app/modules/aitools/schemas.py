import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.ai.schemas import (
    ApplicationBrief,
    InterviewQuestion,
    MatchNarrative,
    ResumeChange,
    TailoringSuggestion,
)


class ExplanationOut(MatchNarrative):
    provider: str
    score: float
    band: str


class DraftIn(BaseModel):
    kind: Literal["application_note", "cover_letter"] = "application_note"


class DraftOut(BaseModel):
    kind: Literal["application_note", "cover_letter"]
    text: str
    provider: str
    warnings: list[str] = Field(default_factory=list)


class TailoringOut(BaseModel):
    suggestions: list[TailoringSuggestion]
    emphasize_skills: list[str]
    gaps_to_address: list[str]
    changes: list[ResumeChange] = []
    provider: str


class BriefOut(ApplicationBrief):
    provider: str


class QuestionsOut(BaseModel):
    questions: list[InterviewQuestion]
    provider: str


class OutreachIn(BaseModel):
    job_id: uuid.UUID


class OutreachOut(BaseModel):
    message: str
    provider: str
