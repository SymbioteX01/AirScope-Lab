"""Unit tests for Workspace validation, CSV/PDF reporting, formula injection, and AI interfaces."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from app.ai.interfaces import DisabledAIProvider, build_research_context, get_ai_provider
from app.analytics.engine import analyze_history
from app.anomalies.detector import detect_anomalies
from app.core.config import Settings
from app.core.database import create_db_engine, create_session_factory
from app.core.exceptions import ValidationInputError
from app.core.migrations import get_applied_migrations, run_migrations
from app.ingestion.schemas import LicenseMetadata, NormalizedMeasurement, ProvenanceMetadata
from app.quality.auditor import audit_measurements
from app.reporting.csv_exporter import (
    export_analytics_csv,
    export_anomalies_csv,
    export_measurements_csv,
    export_quality_csv,
    export_run_metadata_csv,
    sanitize_csv_text,
    sanitize_filename,
)
from app.reporting.pdf_reporter import generate_run_pdf_report
from app.workspace.repository import WorkspaceRepository
from app.workspace.schemas import ResearchRunRecord, WorkspaceCreate, WorkspaceUpdate
from pydantic import ValidationError


def _sample_measurements() -> list[NormalizedMeasurement]:
    base = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    items: list[NormalizedMeasurement] = []
    for i in range(12):
        dt = base + timedelta(hours=i)
        if i == 2:
            val = 0.0
            is_missing = False
            is_zero = True
        elif i == 5:
            val = None
            is_missing = True
            is_zero = False
        elif i == 9:
            val = 310.0
            is_missing = False
            is_zero = False
        else:
            val = 28.0 + i
            is_missing = False
            is_zero = False
        items.append(
            NormalizedMeasurement(
                period_label="1hour",
                interval="01:00:00",
                datetime_from_utc=dt,
                datetime_to_utc=dt + timedelta(hours=1),
                datetime_from_local=dt.isoformat(),
                parameter_id=2,
                parameter_name="pm25",
                raw_value=val,
                raw_unit="µg/m³",
                normalized_value=val,
                normalized_unit="µg/m³",
                is_missing=is_missing,
                is_zero=is_zero,
                quality_flags=["missing_value"] if is_missing else [],
            )
        )
    return items


def _sample_run(status: str = "success") -> ResearchRunRecord:
    meas = _sample_measurements() if status != "failed" else []
    q = audit_measurements(meas, sensor_id=501) if meas else None
    anom = detect_anomalies(meas, sensor_id=501) if meas else None
    an = analyze_history(meas, sensor_id=501) if meas else None
    return ResearchRunRecord(
        id="11111111-1111-1111-1111-111111111111",
        workspace_id="22222222-2222-2222-2222-222222222222",
        workspace_name_snapshot="=CMD|'/C calc'!A0 Pune Study",
        location_id=8118,
        location_name="Karve Road & <Test>",
        sensor_id=501,
        parameter_name="pm25",
        units="µg/m³",
        data_granularity="hours",
        display_timezone="Asia/Kolkata",
        source_mode="stored",
        data_source_used="stored" if meas else None,
        records_evaluated=len(meas),
        status=status,  # type: ignore[arg-type]
        error_message="Sensor 501 unavailable" if status == "failed" else None,
        quality_config=q.counts
        and __import__("app.quality.schemas", fromlist=["QualityConfig"]).QualityConfig()
        if q
        else __import__("app.quality.schemas", fromlist=["QualityConfig"]).QualityConfig(),
        quality_result=q,
        anomaly_config=__import__(
            "app.anomalies.schemas", fromlist=["AnomalyConfig"]
        ).AnomalyConfig(),
        anomaly_result=anom,
        analytics_config=__import__(
            "app.analytics.schemas", fromlist=["AnalyticsConfig"]
        ).AnalyticsConfig(),
        analytics_result=an,
        provenance=ProvenanceMetadata(
            sdk_version="1.2.0",
            retrieved_at_utc=datetime(2026, 11, 5, 0, 0, tzinfo=UTC),
            endpoint="/v3/sensors/501/hours",
            licenses=[LicenseMetadata(id=33, name="CC BY 4.0", attribution_required=True)],
        ),
        licenses=[LicenseMetadata(id=33, name="CC BY 4.0", attribution_required=True)],
        executed_at_utc=datetime(2026, 11, 5, 1, 0, tzinfo=UTC),
    )


def test_workspace_validation_and_crud_roundtrip(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="datetime_from_utc"):
        WorkspaceCreate(
            name="Bad Window",
            location_id=8118,
            sensor_id=501,
            data_granularity="hours",
            date_from="2026-11-01",  # type: ignore[arg-type]
        )

    db_url = f"sqlite:///{tmp_path / 'ws.db'}"
    engine = create_db_engine(db_url)
    try:
        applied_new = run_migrations(engine)
        assert applied_new == ["0001", "0002", "0003"]
        assert len(get_applied_migrations(engine)) == 3

        repo = WorkspaceRepository(create_session_factory(engine))
        created = repo.create_workspace(
            WorkspaceCreate(
                name="Pune PM2.5 Baseline",
                description="Initial audit",
                location_id=8118,
                location_name="Karve Road, Pune",
                sensor_id=501,
                parameter_name="pm25",
                units="µg/m³",
            )
        )
        assert created.name == "Pune PM2.5 Baseline"

        updated = repo.update_workspace(
            created.id,
            WorkspaceUpdate(name="Pune PM2.5 Updated", display_timezone="UTC"),
        )
        assert updated is not None
        assert updated.name == "Pune PM2.5 Updated"
        assert updated.display_timezone == "UTC"

        assert repo.delete_workspace(created.id) is True
        assert repo.get_workspace(created.id) is None
    finally:
        engine.dispose()


def test_csv_formula_injection_protection_and_export_integrity() -> None:
    assert sanitize_csv_text("=1+1") == "'=1+1"
    assert sanitize_csv_text(" +CMD|calc") == "' +CMD|calc"
    assert sanitize_csv_text("-2+3") == "'-2+3"
    assert sanitize_csv_text("@SUM(A1)") == "'@SUM(A1)"
    assert sanitize_csv_text("normal text\nnext") == "normal text next"
    assert sanitize_filename("../../etc/passwd") == "passwd"

    meas = _sample_measurements()
    csv_meas = export_measurements_csv(meas, sensor_id=501, run_id="run-1")
    assert "0.0,µg/m³,0.0,µg/m³,false,true" in csv_meas  # valid zero preserved
    assert ",,µg/m³,true,false" in csv_meas or ",,,µg/m³,true,false" in csv_meas
    assert "AirScope Lab CSV Export (measurements)" in csv_meas

    with pytest.raises(ValidationInputError, match="max_export_rows"):
        export_measurements_csv(meas, sensor_id=501, max_rows=2)

    run = _sample_run("success")
    csv_meta = export_run_metadata_csv(run)
    assert "'=CMD|'/C calc'!A0 Pune Study" in csv_meta
    assert run.quality_result is not None
    assert "overall_score" in export_quality_csv(run.quality_result)
    assert run.anomaly_result is not None
    assert "statistical_flag_requires_investigation" in export_anomalies_csv(run.anomaly_result)
    assert run.analytics_result is not None
    assert "bucket_start_utc" in export_analytics_csv(run.analytics_result)


def test_pdf_generation_handles_complete_and_failed_runs() -> None:
    ok_pdf = generate_run_pdf_report(_sample_run("success"))
    assert ok_pdf.startswith(b"%PDF-")
    assert len(ok_pdf) > 2000

    failed_pdf = generate_run_pdf_report(_sample_run("failed"))
    assert failed_pdf.startswith(b"%PDF-")
    assert len(failed_pdf) > 1000


def test_ai_provider_is_disabled_by_default_and_never_leaks_keys() -> None:
    settings = Settings(
        openaq_api_key=None,
        ai_enabled=False,
        ai_api_key="sk-secret-do-not-expose",
        _env_file=None,
    )
    provider = get_ai_provider(settings)
    assert isinstance(provider, DisabledAIProvider)

    ctx_ok = build_research_context(_sample_run("success"), settings)
    resp_ok = provider.summarize_run(ctx_ok)
    assert resp_ok.status == "disabled"
    assert resp_ok.summary_text is None
    assert "sk-secret-do-not-expose" not in resp_ok.model_dump_json()

    ctx_failed = build_research_context(_sample_run("failed"), settings)
    resp_failed = provider.summarize_run(ctx_failed)
    assert resp_failed.status == "insufficient_data"
