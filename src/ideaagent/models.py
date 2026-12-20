"""Validated data transferred between IdeaAgent modules and API adapters."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, StrictInt


class ResearchTask(BaseModel):
    idea_id: str | None = None
    id: int = Field(default=0, ge=0)
    question: str
    reason: str
    routes: list[str] = Field(min_length=1)
    evidence_ids: list[int] = Field(min_length=1)
    source_type: Literal["user", "web", "academic"]
    query: str
    depends_on: list[int] = Field(default_factory=list)


class ResearchPlan(BaseModel):
    idea_mode: bool = False
    ideas: list[dict] = Field(default_factory=list)
    stage: str
    tasks: list[ResearchTask]
    assumptions: list[str] = Field(default_factory=list)
    meeting_note: str = ""
    memory_items: list[dict] = Field(default_factory=list)
    history_ids: list[str] = Field(default_factory=list)


class Suggestion(BaseModel):
    task_id: int
    finding: str = Field(min_length=1)
    source_ids: list[str] = Field(min_length=1)
    impact: str
    gap: str
    next_step: str


class ResearchReview(BaseModel):
    title: str = Field(default="", max_length=80)
    idea_summary: str = Field(min_length=1)
    academic_context: str = Field(min_length=1)
    academic_task_ids: list[int] = Field(default_factory=list)
    feasibility: str = Field(min_length=1)
    feasibility_task_ids: list[int] = Field(default_factory=list)
    decisive_gaps: list[str] = Field(min_length=1)
    recommended_path: list[str] = Field(min_length=1)


class SpeakerAction(BaseModel):
    action: Literal["refresh", "register", "revoke", "rename"]
    label: str = Field(default="", max_length=80)
    contact_id: UUID | None = None
    name: str = Field(default="", max_length=100)


class ClarificationAnswer(BaseModel):
    id: int = Field(ge=1)
    answer: str = Field(max_length=2000)


class ClarificationAction(BaseModel):
    action: Literal["open", "submit", "later"]
    clarification_batch_id: UUID | None = None
    answers: list[ClarificationAnswer] = Field(default_factory=list)


class MobileImuSample(BaseModel):
    timestamp: int = Field(ge=0)
    ax: float
    ay: float
    az: float
    gx: float | None = None
    gy: float | None = None
    gz: float | None = None
    gyro_timestamp: int | None = Field(default=None, ge=0)


class MobileImuBatch(BaseModel):
    seq: int = Field(ge=0)
    samples: list[MobileImuSample] = Field(min_length=1, max_length=64)



class IdeaDraft(BaseModel):
    idea_id: str = ""
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    motivation: str = Field(min_length=1)
    stage: str = Field(min_length=1)
    evidence_ids: list[StrictInt] = Field(min_length=1)


class ConfirmedMeetingFact(BaseModel):
    text: str = Field(min_length=1)
    evidence_ids: list[StrictInt] = Field(min_length=1)


class IdeaExtraction(BaseModel):
    meeting_id: str
    ideas: list[IdeaDraft]
    confirmed_facts: list[ConfirmedMeetingFact] = Field(default_factory=list)
