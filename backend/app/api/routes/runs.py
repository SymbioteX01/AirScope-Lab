"""Research run history, comparison, CSV/PDF exports, and AI-ready context endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Path, Query
from fastapi.responses import Response

from app.ai.interfaces import build_research_context, get_ai_provider
from app.ai.schemas import AIExplanationResponse
from app.api.deps import (
    get_app_settings,
    get_repository,
    get_workspace_repository,
    get_workspace_service,
)
from app.core.config import Settings
from app.core.exceptions import ResourceNotFoundError, ValidationInputError
from app.ingestion.repository import MeasurementRepository
from app.ingestion.schemas import APIEnvelope
from app.reporting.csv_exporter import (
    ExportDatasetType,
    export_analytics_csv,
    export_anomalies_csv,
    export_measurements_csv,
    export_quality_csv,
    export_run_metadata_csv,
    sanitize_filename,
)
from app.reporting.pdf_reporter import generate_run_pdf_report
from app.workspace.repository import WorkspaceRepository
from app.workspace.schemas import (
    ResearchRunRecord,
    RunComparisonResult,
    RunExecuteRequest,
)
from app.workspace.service import ResearchWorkspaceService

router = APIRouter(prefix="/runs", tags=["runs"])


@router.get("", response_model=APIEnvelope[list[ResearchRunRecord]])
def list_research_runs(
    repo: Annotated[WorkspaceRepository, Depends(get_workspace_repository)],
    workspace_id: Annotated[str | None, Query(min_length=8, max_length=64)] = None,
    sensor_id: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> APIEnvelope[list[ResearchRunRecord]]:
    """List persisted research run snapshots ordered newest-first."""
    runs = repo.list_runs(workspace_id=workspace_id, sensor_id=sensor_id, limit=limit)
    return APIEnvelope(data=runs)


@router.post("/execute", response_model=APIEnvelope[ResearchRunRecord])
def execute_ad_hoc_run(
    payload: Annotated[RunExecuteRequest, Body()],
    service: Annotated[ResearchWorkspaceService, Depends(get_workspace_service)],
) -> APIEnvelope[ResearchRunRecord]:
    """Execute and persist an ad-hoc reproducible research run."""
    run = service.execute_run(payload)
    return APIEnvelope(data=run, provenance=run.provenance)


@router.get("/compare", response_model=APIEnvelope[RunComparisonResult])
def compare_research_runs(
    run_a: Annotated[str, Query(min_length=8, max_length=64)],
    run_b: Annotated[str, Query(min_length=8, max_length=64)],
    service: Annotated[ResearchWorkspaceService, Depends(get_workspace_service)],
) -> APIEnvelope[RunComparisonResult]:
    """Compare configuration and summary metrics between two research runs."""
    comparison = service.compare_runs(run_a, run_b)
    return APIEnvelope(data=comparison)


@router.get("/{run_id}", response_model=APIEnvelope[ResearchRunRecord])
def get_research_run(
    run_id: Annotated[str, Path(min_length=8, max_length=64)],
    repo: Annotated[WorkspaceRepository, Depends(get_workspace_repository)],
) -> APIEnvelope[ResearchRunRecord]:
    """Fetch a single research run snapshot by ID."""
    run = repo.get_run(run_id)
    if run is None:
        raise ResourceNotFoundError(f"Research run '{run_id}' not found.")
    return APIEnvelope(data=run, provenance=run.provenance)


@router.get("/{run_id}/export/csv")
def export_run_csv(
    run_id: Annotated[str, Path(min_length=8, max_length=64)],
    repo: Annotated[WorkspaceRepository, Depends(get_workspace_repository)],
    measurement_repo: Annotated[MeasurementRepository, Depends(get_repository)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    dataset: ExportDatasetType = "run_metadata",
) -> Response:
    """Export run measurements, quality, anomalies, analytics, or run metadata as CSV."""
    run = repo.get_run(run_id)
    if run is None:
        raise ResourceNotFoundError(f"Research run '{run_id}' not found.")

    extra_headers: dict[str, str] = {}
    if dataset == "run_metadata":
        csv_text = export_run_metadata_csv(run)
    elif dataset == "quality":
        if run.quality_result is None:
            raise ValidationInputError("Quality result is unavailable for this run.")
        csv_text = export_quality_csv(
            run.quality_result,
            run_id=run.id,
            provenance=run.provenance,
            licenses=run.licenses,
        )
    elif dataset == "anomalies":
        if run.anomaly_result is None:
            raise ValidationInputError("Anomaly detection result is unavailable for this run.")
        csv_text = export_anomalies_csv(
            run.anomaly_result,
            max_rows=settings.max_export_rows,
            run_id=run.id,
            provenance=run.provenance,
            licenses=run.licenses,
        )
    elif dataset == "analytics":
        if run.analytics_result is None:
            raise ValidationInputError("Historical analytics result is unavailable for this run.")
        csv_text = export_analytics_csv(
            run.analytics_result,
            max_rows=settings.max_export_rows,
            run_id=run.id,
            provenance=run.provenance,
            licenses=run.licenses,
        )
    else:
        snapshot = measurement_repo.load_snapshot_measurements(run.id)
        if snapshot.integrity_status == "unavailable":
            raise ResourceNotFoundError(
                "Pinned measurement snapshot records for this research run were deleted or are "
                "unavailable in storage."
            )
        if snapshot.integrity_status == "legacy_unpinned":
            if run.records_evaluated == 0:
                measurements = []
                snapshot_note = "empty_run (0 records evaluated)"
                extra_headers["X-AirScope-Snapshot-Integrity"] = "complete"
            else:
                measurements = measurement_repo.load_measurements(
                    sensor_id=run.sensor_id,
                    data_granularity=run.data_granularity,
                    datetime_from_utc=run.datetime_from_utc,
                    datetime_to_utc=run.datetime_to_utc,
                    date_from=run.date_from,
                    date_to=run.date_to,
                )
                snapshot_note = "legacy_unpinned (pre-0003 run)"
                extra_headers["X-AirScope-Snapshot-Integrity"] = "legacy_unpinned"
        elif snapshot.integrity_status == "partial_missing":
            measurements = snapshot.measurements
            snapshot_note = (
                f"partial_missing (expected={snapshot.expected_count}, "
                f"available={snapshot.available_count}, "
                f"missing_deleted={snapshot.missing_deleted_count})"
            )
            extra_headers["X-AirScope-Snapshot-Integrity"] = "partial_missing"
        else:
            measurements = snapshot.measurements
            snapshot_note = f"complete (pinned_records={snapshot.expected_count})"
            extra_headers["X-AirScope-Snapshot-Integrity"] = "complete"

        csv_text = export_measurements_csv(
            measurements,
            sensor_id=run.sensor_id,
            max_rows=settings.max_export_rows,
            run_id=run.id,
            provenance=run.provenance,
            licenses=run.licenses,
            snapshot_note=snapshot_note,
        )

    filename = sanitize_filename(f"airscope_run_{run.id[:8]}_{dataset}.csv")
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            **extra_headers,
        },
    )


@router.get("/{run_id}/export/pdf")
def export_run_pdf(
    run_id: Annotated[str, Path(min_length=8, max_length=64)],
    repo: Annotated[WorkspaceRepository, Depends(get_workspace_repository)],
) -> Response:
    """Generate and download a reproducible PDF research report for a research run."""
    run = repo.get_run(run_id)
    if run is None:
        raise ResourceNotFoundError(f"Research run '{run_id}' not found.")
    pdf_bytes = generate_run_pdf_report(run)
    filename = sanitize_filename(f"airscope_report_{run.id[:8]}.pdf")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{run_id}/ai-context", response_model=APIEnvelope[AIExplanationResponse])
def get_run_ai_context(
    run_id: Annotated[str, Path(min_length=8, max_length=64)],
    repo: Annotated[WorkspaceRepository, Depends(get_workspace_repository)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> APIEnvelope[AIExplanationResponse]:
    """Return structured AI-ready ResearchContext and provider status (disabled by default)."""
    run = repo.get_run(run_id)
    if run is None:
        raise ResourceNotFoundError(f"Research run '{run_id}' not found.")
    context = build_research_context(run, settings)
    provider = get_ai_provider(settings)
    result = provider.summarize_run(context)
    return APIEnvelope(data=result, provenance=run.provenance)
