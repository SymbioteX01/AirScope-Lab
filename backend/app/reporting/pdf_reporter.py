"""Reproducible scientific PDF research report generator using ReportLab."""

from __future__ import annotations

import io
from datetime import UTC, datetime
from xml.sax.saxutils import escape

from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing
from reportlab.graphics.widgets.markers import makeMarker
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.ingestion.schemas import ATTRIBUTION_NOTICE, NON_AFFILIATION_NOTICE
from app.workspace.schemas import ResearchRunRecord

_DARK_HEADER = colors.HexColor("#0F172A")
_TEAL_ACCENT = colors.HexColor("#0E7490")
_BORDER_GRAY = colors.HexColor("#CBD5E1")
_SURFACE_GRAY = colors.HexColor("#F8FAFC")


def _esc(val: object) -> str:
    return escape("" if val is None else str(val))


def _fmt_num(val: float | int | None, digits: int = 2) -> str:
    if val is None:
        return "Unavailable"
    if isinstance(val, int):
        return str(val)
    return f"{val:.{digits}f}"


def _build_trend_drawing(run: ResearchRunRecord) -> Drawing | None:
    analytics = run.analytics_result
    if not analytics:
        return None
    pts = [
        (idx, float(bucket.mean))
        for idx, bucket in enumerate(analytics.series)
        if bucket.mean is not None
    ]
    if len(pts) < 2:
        return None

    drawing = Drawing(460, 155)
    lp = LinePlot()
    lp.x = 40
    lp.y = 25
    lp.height = 110
    lp.width = 405
    lp.data = [pts]
    lp.lines[0].strokeColor = _TEAL_ACCENT
    lp.lines[0].strokeWidth = 1.8
    lp.lines[0].symbol = makeMarker("Circle")
    lp.lines[0].symbol.size = 3
    lp.xValueAxis.valueMin = 0
    lp.xValueAxis.valueMax = max(1, len(pts) - 1)
    lp.yValueAxis.valueMin = min(0.0, min(p[1] for p in pts))
    drawing.add(lp)
    return drawing


def generate_run_pdf_report(run: ResearchRunRecord) -> bytes:
    """Render a multi-page scientific PDF research report for a ResearchRunRecord."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"AirScope Lab Research Report - {run.id}",
        author="AirScope Lab (SymbioteX01)",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "AirScopeTitle",
        parent=styles["Heading1"],
        fontSize=16,
        leading=20,
        textColor=_DARK_HEADER,
        spaceAfter=4,
    )
    h2_style = ParagraphStyle(
        "AirScopeH2",
        parent=styles["Heading2"],
        fontSize=11.5,
        leading=15,
        textColor=_TEAL_ACCENT,
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "AirScopeBody",
        parent=styles["BodyText"],
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#1E293B"),
    )
    cell_style = ParagraphStyle(
        "AirScopeCell",
        parent=body_style,
        fontSize=8,
        leading=10.5,
    )

    def _styled_table(rows: list[list[object]], col_widths: list[float]) -> Table:
        wrapped = [
            [
                Paragraph(_esc(cell), cell_style) if not isinstance(cell, Paragraph) else cell
                for cell in row
            ]
            for row in rows
        ]
        tbl = Table(wrapped, colWidths=col_widths, repeatRows=1)
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), _DARK_HEADER),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _SURFACE_GRAY]),
                    ("GRID", (0, 0), (-1, -1), 0.4, _BORDER_GRAY),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        return tbl

    generated_utc = datetime.now(UTC).isoformat()
    story: list[object] = []

    # 1 & 2. Identity & Report Generation Timestamp
    story.append(
        Paragraph("AirScope Lab — Reproducible Environmental Research Report", title_style)
    )
    story.append(
        Paragraph(
            f"<b>Run ID:</b> {_esc(run.id)} &nbsp;|&nbsp; "
            f"<b>Generated (UTC):</b> {_esc(generated_utc)} &nbsp;|&nbsp; "
            f"<b>Status:</b> {_esc(run.status.upper())}",
            body_style,
        )
    )
    story.append(Spacer(1, 6))

    # 3, 4 & 5. Station, Sensor, Measurement Period, Data Source & Provenance
    story.append(Paragraph("1. Station, Sensor, Measurement Window & Provenance", h2_style))
    window_desc = (
        f"{run.datetime_from_utc.isoformat() if run.datetime_from_utc else 'open'} to "
        f"{run.datetime_to_utc.isoformat() if run.datetime_to_utc else 'open'}"
        if run.data_granularity in ("measurements", "hours")
        else f"{run.date_from.isoformat() if run.date_from else 'open'} to "
        f"{run.date_to.isoformat() if run.date_to else 'open'}"
    )
    meta_rows: list[list[object]] = [
        [Paragraph("<b>Field</b>", cell_style), Paragraph("<b>Value</b>", cell_style)],
        ["Workspace", run.workspace_name_snapshot or "Ad-hoc Research Run"],
        ["Station", f"{run.location_name or 'Unknown'} (ID #{run.location_id})"],
        [
            "Sensor & Parameter",
            f"Sensor #{run.sensor_id} · {run.parameter_name or 'Unknown'} "
            f"({run.units or 'unknown'})",
        ],
        ["Granularity & Window", f"{run.data_granularity} · {window_desc}"],
        ["Display Timezone", run.display_timezone],
        [
            "Data Source & Ingestion",
            f"mode={run.source_mode}, used={run.data_source_used or 'none'}, "
            f"ingestion_run={run.ingestion_run_id or 'none'}",
        ],
        [
            "Executed At (UTC)",
            run.executed_at_utc.astimezone(UTC).isoformat(),
        ],
        ["Records Evaluated", str(run.records_evaluated)],
    ]
    if run.error_message:
        meta_rows.append(["Execution Notice", run.error_message])
    story.append(_styled_table(meta_rows, [130, 330]))
    story.append(Spacer(1, 6))

    # 6 & 7. Measurement Summary & Data Quality Score and Findings
    story.append(Paragraph("2. Data Quality Audit & Measurement Summary", h2_style))
    q = run.quality_result
    if q is None:
        story.append(
            Paragraph(
                "Data quality results are unavailable for this run "
                "(insufficient data or execution failure).",
                body_style,
            )
        )
    else:
        story.append(
            Paragraph(
                f"<b>Overall Quality Score:</b> {_fmt_num(q.overall_score, 1)} / 100 "
                f"(<b>Grade:</b> {_esc(q.quality_grade.upper())}) &nbsp;|&nbsp; "
                f"<b>Valid Records:</b> {q.counts.valid_records_count} "
                f"(including <b>{q.counts.valid_zero_count} valid 0.0</b> readings) "
                f"&nbsp;|&nbsp; "
                f"<b>Missing Coverage:</b> {_fmt_num(q.counts.missing_value_percentage, 2)}%",
                body_style,
            )
        )
        story.append(Spacer(1, 4))
        q_rows: list[list[object]] = [
            [
                Paragraph("<b>Dimension</b>", cell_style),
                Paragraph("<b>Score</b>", cell_style),
                Paragraph("<b>Weight</b>", cell_style),
                Paragraph("<b>Explanation</b>", cell_style),
            ]
        ]
        for ms in q.metric_scores:
            q_rows.append([ms.name, _fmt_num(ms.score, 1), _fmt_num(ms.weight, 2), ms.explanation])
        story.append(_styled_table(q_rows, [95, 50, 45, 270]))
        if q.issues:
            story.append(Spacer(1, 4))
            story.append(
                Paragraph(
                    "<b>Key Quality Findings:</b> "
                    + "; ".join(f"[{_esc(i.severity)}] {_esc(i.message)}" for i in q.issues[:6]),
                    body_style,
                )
            )
    story.append(Spacer(1, 6))

    # 8. Anomaly Detection Methodology & Results
    story.append(Paragraph("3. Statistical Anomaly Screening", h2_style))
    anom = run.anomaly_result
    if anom is None:
        story.append(
            Paragraph("Anomaly screening results are unavailable for this run.", body_style)
        )
    else:
        story.append(
            Paragraph(
                f"<b>Notice:</b> {_esc(anom.disclaimer)} "
                f"Evaluated {anom.valid_samples_evaluated} valid samples "
                f"(skipped {anom.skipped_missing_or_invalid_count} missing/invalid); "
                f"emitted <b>{len(anom.anomalies)}</b> statistical flag(s).",
                body_style,
            )
        )
        story.append(Spacer(1, 4))
        m_rows: list[list[object]] = [
            [
                Paragraph("<b>Method</b>", cell_style),
                Paragraph("<b>Status</b>", cell_style),
                Paragraph("<b>Flagged</b>", cell_style),
                Paragraph("<b>Note</b>", cell_style),
            ]
        ]
        for ms in anom.method_summaries:
            m_rows.append([ms.method, ms.status, str(ms.flagged_count), ms.note])
        story.append(_styled_table(m_rows, [85, 115, 50, 210]))

        if anom.anomalies:
            story.append(Spacer(1, 4))
            f_rows: list[list[object]] = [
                [
                    Paragraph("<b>Timestamp</b>", cell_style),
                    Paragraph("<b>Method</b>", cell_style),
                    Paragraph("<b>Original Value</b>", cell_style),
                    Paragraph("<b>Score / Limit</b>", cell_style),
                    Paragraph("<b>Explanation</b>", cell_style),
                ]
            ]
            for flag in anom.anomalies[:25]:
                f_rows.append(
                    [
                        flag.timestamp_display,
                        flag.method,
                        f"{flag.original_value} {flag.raw_unit}",
                        f"{flag.score} / {flag.threshold}",
                        flag.explanation,
                    ]
                )
            story.append(_styled_table(f_rows, [110, 65, 70, 65, 150]))
    story.append(Spacer(1, 6))

    # 9. Historical Analytics & Trend Chart
    story.append(Paragraph("4. Historical Analytics & Trends", h2_style))
    an = run.analytics_result
    if an is None or an.distribution.count == 0:
        story.append(
            Paragraph(
                "Insufficient valid observations to compute historical distribution "
                "or trend statistics.",
                body_style,
            )
        )
    else:
        d = an.distribution
        story.append(
            Paragraph(
                f"<b>Granularity:</b> {_esc(an.granularity)} "
                f"({_esc(an.display_timezone)}) &nbsp;|&nbsp; "
                f"<b>Mean:</b> {_fmt_num(d.mean)} {_esc(an.unit)} &nbsp;|&nbsp; "
                f"<b>Median:</b> {_fmt_num(d.median)} &nbsp;|&nbsp; "
                f"<b>Min/Max:</b> {_fmt_num(d.min)} / {_fmt_num(d.max)} &nbsp;|&nbsp; "
                f"<b>P90/P95:</b> {_fmt_num(d.p90)} / {_fmt_num(d.p95)}",
                body_style,
            )
        )
        story.append(
            Paragraph(
                f"<b>OLS Trend:</b> {_esc(an.trend.direction)} "
                f"(slope={_fmt_num(an.trend.slope_per_day, 4)}/day, "
                f"R²={_fmt_num(an.trend.r_squared, 3)}) &nbsp;|&nbsp; "
                f"<b>Period Comparison:</b> delta={_fmt_num(an.period_comparison.absolute_delta)} "
                f"({_esc(an.period_comparison.note)})",
                body_style,
            )
        )
        chart = _build_trend_drawing(run)
        if chart is not None:
            story.append(Spacer(1, 4))
            story.append(chart)
        else:
            story.append(
                Paragraph(
                    "Fewer than 2 non-empty aggregated buckets available; vector chart omitted.",
                    body_style,
                )
            )
    story.append(Spacer(1, 6))

    # 10 & 11. Limitations, Interpretation Notes, OpenAQ Attribution & Licensing
    story.append(Paragraph("5. Methodological Limitations, Attribution & Licensing", h2_style))
    story.append(
        Paragraph(
            "• <b>Missing vs. Valid Zero:</b> Explicit 0.0 observations are retained as valid "
            "readings; missing periods are never interpolated or converted to zero.<br/>"
            "• <b>No Regulatory/Medical Inference:</b> AirScope Lab does not compute official "
            "CPCB AQI indices and does not infer medical risk or sensor hardware failure from "
            "statistical flags.<br/>"
            f"• <b>Independence:</b> {_esc(NON_AFFILIATION_NOTICE)}<br/>"
            f"• <b>OpenAQ Attribution:</b> {_esc(ATTRIBUTION_NOTICE)}",
            body_style,
        )
    )
    if run.licenses:
        lic_rows: list[list[object]] = [
            [
                Paragraph("<b>License</b>", cell_style),
                Paragraph("<b>Attribution Req.</b>", cell_style),
                Paragraph("<b>Commercial Use</b>", cell_style),
                Paragraph("<b>Redistribution</b>", cell_style),
            ]
        ]
        for lic in run.licenses:
            lic_rows.append(
                [
                    lic.name,
                    str(lic.attribution_required),
                    str(lic.commercial_use_allowed),
                    str(lic.redistribution_allowed),
                ]
            )
        story.append(Spacer(1, 4))
        story.append(_styled_table(lic_rows, [170, 95, 95, 100]))

    def _add_page_number(canvas, _doc) -> None:  # type: ignore[no-untyped-def]
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawRightString(
            A4[0] - 18 * mm, 11 * mm, f"AirScope Lab · Page {canvas.getPageNumber()}"
        )
        canvas.restoreState()

    doc.build(story, onFirstPage=_add_page_number, onLaterPages=_add_page_number)
    return buf.getvalue()
