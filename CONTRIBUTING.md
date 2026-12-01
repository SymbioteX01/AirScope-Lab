# Contributing to AirScope Lab

Thank you for contributing to **AirScope Lab**. Because this project is built for scientific data integrity and reproducible environmental research, all contributions must uphold strict engineering, statistical, and legal standards.

## Core Principles

1. **Scientific Honesty & Data Integrity**
   - Never fabricate measurements, station coverage, or official regulatory indices (such as CPCB AQI values).
   - Never silently convert missing observations into `0.0` or interpolate gaps without explicit configuration and labeling.
   - Always label statistical anomalies as *flags requiring investigation*, never as automatic sensor failures.

2. **OpenAQ Legal & API Compliance**
   - All OpenAQ API v3 access must go through the official `openaq` Python SDK (`openaq-python`).
   - Do not bypass rate limits (e.g., via multiple API keys/accounts) or scrape OpenAQ web surfaces.
   - Preserve source attribution and `/v3/licenses` metadata in all storage, API responses, CSV exports, and PDF reports.
   - Review [docs/attribution.md](docs/attribution.md) and the [OpenAQ Terms of Use](https://docs.openaq.org/about/terms).

3. **Security First**
   - Never commit `.env` files, API keys, tokens, or real credentials.
   - Keep `OPENAQ_API_KEY` strictly on the backend; never pass credentials into `frontend/` or `VITE_*` variables.
   - Validate all external inputs with Pydantic and enforce request timeouts and log redaction.

4. **Testing Discipline**
   - Tests must use mocked OpenAQ SDK responses and local fixtures—never hit the live OpenAQ API in automated test suites.
   - Every new statistical metric, quality check, or anomaly detector requires deterministic unit tests covering edge cases (empty series, all-missing, valid zeros, duplicate timestamps, mixed units).

## Contribution Workflow

1. Fork the repository and create a feature branch from `main`.
2. Review [docs/architecture.md](docs/architecture.md) and [docs/data-methodology.md](docs/data-methodology.md) before modifying core modules.
3. Add or update unit, integration, or frontend tests covering your changes.
4. Ensure linters, type checks, and test suites pass locally before opening a pull request.
5. Clearly describe methodological changes, assumptions, and validation output in your PR description.

## Licensing

By submitting a contribution to AirScope Lab, you agree that your original code contributions are licensed under the **Apache License, Version 2.0** (see [LICENSE](LICENSE)).
