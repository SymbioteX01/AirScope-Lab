# AI-Ready Research Architecture — AirScope Lab

**Modules:** `backend/app/ai/schemas.py`, `backend/app/ai/interfaces.py`

---

## 1. Current Operational Status

- **Disabled by Default:** `AI_ENABLED=false` and `AI_PROVIDER=none` in `Settings`.
- **Active Implementation:** `DisabledAIProvider` returns `status="disabled"` (or `"insufficient_data"` when run records are missing/failed) with `summary_text=None` and zero external network calls.
- **No Fabricated Claims:** AirScope Lab does **not** claim active LLM summarization, automated anomaly diagnosis, or forecasting models in Phase 5. Deterministic statistical audits remain the sole source of truth.

---

## 2. Typed Contracts for Future Extensions

1. **`ResearchContext`:** Credential-free snapshot built by `build_research_context(run, settings)` containing station/sensor metadata, `StructuredAnalysisRepresentation`, `SourceReference` (OpenAQ endpoint, `ingestion_run_id`, `research_run_id`, `retrieved_at_utc`, `licenses`), and non-secret `AIConfigSnapshot`.
2. **`StructuredAnalysisRepresentation`:** Summarizes `data_sufficiency` (`sufficient` | `partial` | `insufficient`), quality score/grade, missing %, valid zero count, anomaly flag count, distribution mean/median, trend direction, and mandatory methodological caveats.
3. **`AIResearchProvider` (ABC):** Defines `summarize_run(context)` and `explain_anomalies(context)` returning `AIExplanationResponse` with mandatory `grounded_source_references` and `caveat_notice`.

---

## 3. Security & Privacy Boundaries

- Optional `AI_API_KEY` is wrapped in Pydantic `SecretStr` on the backend only and is **never** exposed in `/health`, `/ai-context`, or frontend bundles.
- No run data is transmitted to any external AI provider unless explicitly configured and implemented in a future evaluated phase.
