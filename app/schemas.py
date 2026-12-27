from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class CriterionScore(BaseModel):
    """One rubric criterion scored by the judge (0-5)."""

    criterion_id: str
    score: int = Field(ge=0, le=5)
    rationale: str = ""
    evidence: list[str] = Field(default_factory=list)


class JudgeOutput(BaseModel):
    criteria: list[CriterionScore]
    overall: int | None = None


class EvaluationRequest(BaseModel):
    essay: str = Field(min_length=20, max_length=6000)
    rubric_id: str = "writing_k12_v1"
    prompt_label: Literal["prod", "dev"] = "prod"
    prompt_version: str | None = None


class EvaluationResponse(BaseModel):
    request_id: str
    rubric_id: str
    prompt_name: str
    prompt_version: str
    prompt_sha256: str
    prompt_label: str
    change_class: str
    model: str
    criteria: list[CriterionScore]
    overall: float | None = Field(description="Null for ungraded responses after repair")
    flags: list[str] = Field(default_factory=list)
    needs_human_review: bool = False
    trace_id: str | None = None


class HumanReview(BaseModel):
    reviewer: str = "human"
    criteria: dict[str, int]
    note: str = ""
