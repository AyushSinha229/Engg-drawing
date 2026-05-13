from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class MetricBreakdown(BaseModel):
    structure_similarity_score: float
    line_matching_score: float
    alignment_quality_score: float
    noise_penalty_score: float


class EvaluationMetrics(BaseModel):
    structure_similarity: dict[str, Any]
    line_matching: dict[str, Any]
    alignment_quality: dict[str, Any]
    noise_penalty: dict[str, Any]
    overlay_summary: dict[str, Any]


class SubmissionCreateResponse(BaseModel):
    submission_id: int
    score: float
    feedback: list[str]


class SubmissionResult(BaseModel):
    id: int
    student_id: str
    score: float
    breakdown: MetricBreakdown
    metrics: EvaluationMetrics
    feedback: list[str]
    errors_summary: str
    reference_image_url: str
    student_image_url: str
    diff_image_url: str
    aligned_reference_url: str | None = None
    aligned_student_url: str | None = None
    created_at: datetime


class SubmissionListItem(BaseModel):
    id: int
    student_id: str
    score: float
    errors_summary: str
    created_at: datetime


class SubmissionListResponse(BaseModel):
    items: list[SubmissionListItem] = Field(default_factory=list)
