# AI Tools & Open-Source Disclosure

**Competition:** ActTrident AI Hackathon 2026 — Round 2: Engineer & Secure  
**Team:** GLIMMER  
**Project:** AuditPulse

---

## 1. AI Tools Declaration

AuditPulse was built with AI engineering assistance under direct human direction, code review, and automated verification. Every AI tool used, its role, and the human oversight applied are disclosed below.

| Tool | Provider | Role in Project | Human Oversight & Verification |
|---|---|---|---|
| **Z.ai Agent (GLM-5.2)** | Zhipu AI | Specification and phased build-order authoring (interface contracts, acceptance criteria, and security hardening prompts). | Team GLIMMER reviewed, sequenced, and approved every architecture decision, threshold, and acceptance gate. |
| **Antigravity** | Google | Implementation and security hardening assistant (FastAPI routes, SQLAlchemy models, Merkle ledger, YAML parser, React dashboard, regression tests, Dockerfiles, and documentation). | All code diffs, security audits, test outputs, benchmark runs, and git commits were inspected and verified by the human maintainer (`SARUKKESH-M`). |

### Boundaries of AI Assistance
- **Core architecture & GRC logic**: Framework selections (ISO/IEC 27001:2022 and India's DPDP Act 2023), the cross-framework "one proof, many laws" model, trust-score weighting, and SHA-256 hash-chain / Merkle tree design were specified and validated by the project owner.
- **No autonomous certification**: By design, AuditPulse never allows automated evaluation to self-certify compliance; failed/errored controls require explicit human review (`approved` / `rejected`) recorded via `POST /checks/{id}/approve`.
- **Independent verification**: No AI-reported claim, test count, or benchmark figure is accepted without running the actual tooling (`pytest`, `vitest`, `tsc`, and `scripts/run_benchmarks.py`).

---

## 2. Human Verification Summary

| Verification Area | Tooling & Scope | Latest Verified Result |
|---|---|---|
| **Backend Automated Suite** | `pytest -v` in `backend/.venv` (Python `3.12.10`, `pytest 8.3.4`, `pytest-cov 5.0.0`) | **80 passed, 1 skipped** (`test_symlink_escape_rejected` skipped on Windows without elevated symlink privileges; canonical resolution escape tested separately), **84% overall statement coverage** (`1360` statements, `221` missed) |
| **Security & Hardening Regression Suites** | `test_config.py`, `test_ledger_protection.py`, `test_rulepack_security.py`, `test_api_security.py`, `test_benchmark_isolation.py` | Verified `AUDITPULSE_` env loading, production `403` guard on `/ledger/tamper/{seq}`, lifespan handle closure, rulepack canonical path containment, production 500 sanitization & log redaction, baseline HTTP security headers, and isolated temporary SQLite benchmark DB cleanup |
| **Frontend Suite & Build** | `npm test` (`vitest 2.1.9`) and `npm run build` (`tsc && vite build`) in `frontend/` | **2 passed** (`TrustGauge.test.tsx`, `CheckTable.test.tsx`), TypeScript strict check + Vite production bundle built cleanly |
| **Performance Benchmarks** | `.\backend\.venv\Scripts\python.exe scripts/run_benchmarks.py` | Executed cleanly using temporary JSONL ledgers and temporary isolated SQLite DBs; results recorded in [docs/BENCHMARKS.md](BENCHMARKS.md) |
| **Docker Runtime** | `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf` | Files audited; full `docker compose up --build` runtime **not verified** in this environment |

---

## 3. Open-Source Technology Attribution

All versions and licenses below are verified directly from [backend/requirements.txt](../backend/requirements.txt), [frontend/package.json](../frontend/package.json), and installed package metadata (`importlib.metadata` and `node_modules/*/package.json`).

### Backend Python Dependencies (`backend/requirements.txt`)

| Package | Pinned Version | Metadata License | Purpose in AuditPulse |
|---|---:|---|---|
| `fastapi` | `0.115.6` | MIT | Async REST API framework and OpenAPI schema generation |
| `uvicorn[standard]` | `0.34.0` | BSD-3-Clause | ASGI server running the FastAPI application |
| `pydantic` | `2.10.4` | MIT | Request/response schema validation and serialization |
| `pydantic-settings` | `2.7.0` | MIT | `AUDITPULSE_*` environment variable and `.env` configuration |
| `sqlalchemy` | `2.0.36` | MIT | Async ORM (`Mapped` / `mapped_column`) for the 7 compliance tables |
| `aiosqlite` | `0.20.0` | MIT | Async SQLite driver (`sqlite+aiosqlite`) |
| `python-dotenv` | `1.0.1` | BSD-3-Clause | `.env` file parsing support |
| `httpx` | `0.28.1` | BSD-3-Clause | HTTP client transport required by Starlette/FastAPI `TestClient` |
| `PyGithub` | `2.5.0` | GNU LGPL | GitHub REST API v3 client used by `GitHubAdapter` in real mode |
| `reportlab` | `4.2.5` | BSD | Programmatic A4 audit PDF report generation (`GET /reports/audit.pdf`) |
| `PyYAML` | `6.0.2` | MIT | Parsing ISO 27001, DPDP Act 2023, and cross-framework mapping YAML files |
| `pytest` | `8.3.4` | MIT | Backend unit, integration, and security regression test runner |
| `pytest-asyncio` | `0.25.0` | Apache-2.0 | Async test support (`asyncio_mode = auto`) |
| `pytest-cov` | `5.0.0` | MIT | Coverage instrumentation (`84%` verified) |

### Frontend Node.js Dependencies (`frontend/package.json`)

| Package | `package.json` Range | Installed Version | `package.json` License | Purpose in AuditPulse |
|---|---|---|---|---|
| `react` | `^18.3.1` | `18.3.1` | MIT | Dashboard UI component library |
| `react-dom` | `^18.3.1` | `18.3.1` | MIT | React DOM renderer |
| `lucide-react` | `^0.468.0` | `0.468.0` | ISC | Editorial vector icons across dashboard cards |
| `vite` | `^6.0.3` | `6.4.6` | MIT | Development server and production bundler |
| `typescript` | `^5.6.3` | `5.9.3` | Apache-2.0 | Strict static typing (`strict: true`) |
| `@vitejs/plugin-react` | `^4.3.4` | `4.7.0` | MIT | React JSX transform for Vite |
| `tailwindcss` | `^3.4.16` | `3.4.19` | MIT | Utility-first styling with editorial design tokens |
| `postcss` | `^8.4.49` | `8.5.35` | MIT | CSS transformation pipeline for Tailwind |
| `autoprefixer` | `^10.4.20` | `10.7.1` | MIT | Vendor prefixing during CSS builds |
| `@types/react` | `^18.3.12` | `18.3.32` | MIT | TypeScript definitions for React |
| `@types/react-dom` | `^18.3.1` | `18.3.7` | MIT | TypeScript definitions for ReactDOM |
| `vitest` | `^2.1.8` | `2.1.9` | MIT | Frontend component unit test runner |
| `@testing-library/react` | `^16.1.0` | `16.3.3` | MIT | DOM-based React component testing utilities |
| `@testing-library/jest-dom` | `^6.6.3` | `6.9.1` | MIT | DOM assertion matchers for Vitest |
| `@testing-library/user-event` | `^14.5.2` | `14.6.15` | MIT | User interaction simulation utilities |
| `jsdom` | `^25.0.1` | `25.0.1` | MIT | Browser DOM environment for headless Vitest execution |

*Note on repository licensing:* AuditPulse's own source code is licensed under the [MIT License](../LICENSE). `PyGithub` is used strictly as an unmodified external dependency under GNU LGPL.
