# Attribution & Licensing Compliance — AirScope Lab

## 1. Original Software License

All original source code, documentation, and UI components authored for **AirScope Lab** by **SymbioteX01** are licensed under the **Apache License, Version 2.0** (see [LICENSE](../LICENSE) and [NOTICE](../NOTICE)).

AirScope Lab does **not** copy source code from OpenAQ Explorer or unrelated repositories.

---

## 2. Non-Affiliation Statement

AirScope Lab is an independent, complementary open-source research workbench. It is **not** affiliated with, endorsed by, sponsored by, or officially connected to **OpenAQ** or any government environmental agency (including India's CPCB or Maharashtra's MPCB).

---

## 3. OpenAQ API v3 & Python SDK Attribution

- **Data Platform:** [OpenAQ API v3](https://docs.openaq.org/)
- **SDK Used:** Official OpenAQ Python SDK ([`openaq/openaq-python`](https://github.com/openaq/openaq-python)), licensed under the **Apache License, Version 2.0**.
- **Terms Compliance:** AirScope Lab operates in strict accordance with the [OpenAQ Terms of Use](https://docs.openaq.org/about/terms).

---

## 4. Source-Specific Data Licensing Preservation

OpenAQ aggregates measurements from government agencies, research institutions, and community sensor networks worldwide. Each upstream dataset carries its own license terms exposed via OpenAQ's `/v3/licenses` endpoint, including:

- `name` & `url` (license identifier and reference)
- `attributionRequired` (boolean)
- `commercialUseAllowed` (boolean)
- `modificationAllowed` (boolean)
- `redistributionAllowed` (boolean)

**AirScope Lab Enforcement Rules:**
1. Every ingested location/dataset stores its resolved license flags and provider attribution string.
2. The UI displays a persistent **Data Provenance & License** panel alongside analytical views.
3. Every CSV export includes a companion metadata header/manifest listing original data providers, license names, permission flags, OpenAQ attribution, and UTC retrieval timestamp.
4. Every PDF research report includes a dedicated **Sources, Attribution & Licensing** section.

---

## 5. Third-Party Software Dependencies

Third-party libraries used by the backend and frontend (e.g., `fastapi`, `openaq`, `pydantic`, `pandas`, `numpy`, `scipy`, `scikit-learn`, `react`, `recharts`, `framer-motion`, `tailwindcss`) retain their respective open-source licenses (MIT, BSD-3-Clause, Apache-2.0, etc.). A full dependency license inventory will be maintained as packages are added in Phases 2 and 4.
