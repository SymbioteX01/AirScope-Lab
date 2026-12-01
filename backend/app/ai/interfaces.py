"""Provider-independent AI research interfaces (disabled by default)."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.ai.schemas import (
    AIConfigSnapshot,
    AIExplanationResponse,
    ResearchContext,
    SourceReference,
    StructuredAnalysisRepresentation,
)
from app.core.config import Settings
from app.workspace.schemas import ResearchRunRecord


class AIResearchProvider(ABC):
    """Abstract interface for future evidence-grounded AI research assistants."""

    @abstractmethod
    def summarize_run(self, context: ResearchContext) -> AIExplanationResponse:
        """Generate an evidence-grounded summary strictly anchored to ResearchContext."""

    @abstractmethod
    def explain_anomalies(self, context: ResearchContext) -> AIExplanationResponse:
        """Draft cautious contextual hypotheses for statistical anomaly flags."""


class DisabledAIProvider(AIResearchProvider):
    """Default provider ensuring zero unconfigured external AI calls or fabricated insights."""

    def __init__(self, *, reason: str = "AI research integration is disabled by default.") -> None:
        self.reason = reason

    def summarize_run(self, context: ResearchContext) -> AIExplanationResponse:
        """Return explicit disabled state without fabricating AI summaries."""
        if context.analysis_summary.data_sufficiency == "insufficient":
            return AIExplanationResponse(
                status="insufficient_data",
                provider="disabled",
                summary_text=None,
                caveat_notice=(
                    f"{self.reason} Additionally, this run has insufficient data for narrative "
                    "summarization."
                ),
                grounded_source_references=context.source_references,
                research_context=context,
            )
        return AIExplanationResponse(
            status="disabled",
            provider="disabled",
            summary_text=None,
            caveat_notice=(
                f"{self.reason} Statistical audit metrics remain the sole active source of truth."
            ),
            grounded_source_references=context.source_references,
            research_context=context,
        )

    def explain_anomalies(self, context: ResearchContext) -> AIExplanationResponse:
        """Return explicit disabled state for anomaly explanation requests."""
        return self.summarize_run(context)


def build_research_context(run: ResearchRunRecord, settings: Settings) -> ResearchContext:
    """Construct a credential-free ResearchContext from an immutable ResearchRunRecord."""
    q = run.quality_result
    an = run.analytics_result
    anom = run.anomaly_result

    if run.status == "failed" or run.records_evaluated == 0:
        sufficiency = "insufficient"
    elif run.status == "partial_success" or (q and q.counts.missing_value_percentage >= 50.0):
        sufficiency = "partial"
    else:
        sufficiency = "sufficient"

    caveats: list[str] = [
        "Statistical anomaly flags require contextual investigation and do not confirm sensor "
        "failure or medical risk.",
        "Official CPCB AQI values are not computed or approximated.",
    ]
    if q and q.counts.valid_zero_count > 0:
        caveats.append(
            f"{q.counts.valid_zero_count} valid 0.0 reading(s) are preserved and excluded from "
            "missingness."
        )
    if sufficiency != "sufficient":
        caveats.append("Dataset completeness or execution status is partial/insufficient.")

    analysis_rep = StructuredAnalysisRepresentation(
        data_sufficiency=sufficiency,
        records_evaluated=run.records_evaluated,
        quality_score=q.overall_score if q else None,
        quality_grade=q.quality_grade if q else None,
        missing_value_percentage=q.counts.missing_value_percentage if q else None,
        valid_zero_count=q.counts.valid_zero_count if q else None,
        anomaly_flags_count=len(anom.anomalies) if anom else None,
        analytics_mean=an.distribution.mean if an else None,
        analytics_median=an.distribution.median if an else None,
        trend_direction=an.trend.direction if an else None,
        caveats=caveats,
    )

    source_refs = SourceReference(
        source_platform=run.provenance.source_platform if run.provenance else "OpenAQ API v3",
        endpoint=run.provenance.endpoint if run.provenance else None,
        ingestion_run_id=run.ingestion_run_id,
        research_run_id=run.id,
        retrieved_at_utc=run.provenance.retrieved_at_utc if run.provenance else None,
        licenses=list(run.licenses),
    )

    ai_cfg = AIConfigSnapshot(
        ai_enabled=settings.ai_enabled,
        ai_provider=settings.ai_provider,
        ai_model_id=settings.ai_model_id if settings.ai_enabled else None,
        external_transmission_allowed=bool(
            settings.ai_enabled and settings.ai_provider == "external"
        ),
    )

    return ResearchContext(
        run_id=run.id,
        workspace_id=run.workspace_id,
        station_label=f"{run.location_name or 'Location'} (#{run.location_id})",
        sensor_id=run.sensor_id,
        parameter_name=run.parameter_name,
        unit=run.units,
        granularity=run.data_granularity,
        display_timezone=run.display_timezone,
        executed_at_utc=run.executed_at_utc,
        analysis_summary=analysis_rep,
        source_references=source_refs,
        ai_config=ai_cfg,
    )


def get_ai_provider(settings: Settings) -> AIResearchProvider:
    """Return active AI provider (always DisabledAIProvider unless explicitly enabled)."""
    if not settings.ai_enabled or settings.ai_provider == "none":
        return DisabledAIProvider()
    return DisabledAIProvider(
        reason=(
            f"AI provider '{settings.ai_provider}' is configured, but external/local model "
            "execution is intentionally unimplemented in Phase 5."
        )
    )
