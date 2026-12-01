"""Typed schemas for AI-ready research context and provider-independent outputs."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.ingestion.schemas import LicenseMetadata


class AIConfigSnapshot(BaseModel):
    """Non-secret runtime status of optional AI extension configuration."""

    ai_enabled: bool = False
    ai_provider: Literal["none", "local", "external"] = "none"
    ai_model_id: str | None = None
    external_transmission_allowed: bool = False


class SourceReference(BaseModel):
    """Explicit provenance citation attached to any future AI-assisted explanation."""

    source_platform: str = "OpenAQ API v3"
    endpoint: str | None = None
    ingestion_run_id: str | None = None
    research_run_id: str
    retrieved_at_utc: datetime | None = None
    licenses: list[LicenseMetadata] = Field(default_factory=list)


class StructuredAnalysisRepresentation(BaseModel):
    """Deterministic statistical summary packet serving as ground truth for future AI modules."""

    data_sufficiency: Literal["sufficient", "partial", "insufficient"]
    records_evaluated: int
    quality_score: float | None = None
    quality_grade: str | None = None
    missing_value_percentage: float | None = None
    valid_zero_count: int | None = None
    anomaly_flags_count: int | None = None
    analytics_mean: float | None = None
    analytics_median: float | None = None
    trend_direction: str | None = None
    caveats: list[str] = Field(default_factory=list)


class ResearchContext(BaseModel):
    """Structured, credential-free research context prepared from a reproducible run."""

    run_id: str
    workspace_id: str | None = None
    station_label: str
    sensor_id: int
    parameter_name: str | None = None
    unit: str | None = None
    granularity: str
    display_timezone: str
    executed_at_utc: datetime
    analysis_summary: StructuredAnalysisRepresentation
    source_references: SourceReference
    ai_config: AIConfigSnapshot


class AIExplanationResponse(BaseModel):
    """Provider-independent response contract for future evidence-grounded explanations."""

    status: Literal["disabled", "insufficient_data", "completed"]
    provider: str
    summary_text: str | None = None
    caveat_notice: str
    grounded_source_references: SourceReference
    research_context: ResearchContext
