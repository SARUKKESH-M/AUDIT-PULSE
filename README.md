# AuditPulse

**Continuous Governance, Risk, and Compliance (GRC) monitoring — turning compliance frameworks into automated checks, collecting SHA-256-hashed proof, locking findings in a tamper-evident ledger, and exporting auditor-ready reports.**

*Built by Team **GLIMMER** (`SARUKKESH-M`) for the ActTrident AI Hackathon 2026 — Round 2: Engineer & Secure.*

---

## 1. Problem Statement

Traditional compliance is periodic and fragile:
- Audits rely on point-in-time manual screenshots and spreadsheets gathered weeks before an assessment.
- Between annual audits, repositories drift silently — branch protections get weakened, `CODEOWNERS` or CI workflows break, and security policies become stale.
- Multiple regulations (such as ISO/IEC 27001:2022 and India's DPDP Act 2023) ask for overlapping technical safeguards, forcing engineering teams to collect redundant proof.
- Plain database rows can be silently overwritten without leaving cryptographic proof of tampering.

---

## 2. Proposed Solution

AuditPulse converts compliance into a continuous, verifiable pipeline:
1. **Declarative Rule Packs (YAML):** Expresses regulatory controls and their technical evidence specs (`github_file`, `github_branch_protection`, `document`) as version-controlled YAML files.
2. **Cross-Framework Mapping:** Maps equivalent controls across ISO 27001 and DPDP Act 2023 so a single collected artifact satisfies multiple obligations.
3. **Automated Collection & Deterministic Mock Mode:** Inspects GitHub repositories via `PyGithub` when `AUDITPULSE_GITHUB_TOKEN` is configured, or runs in a deterministic mock mode when no token is provided.
4. **Risk-Scored Evaluation + Human Approval:** Evaluates evidence into `pass`, `fail`, or `error` checks, assigns severity/SLA risk scores (`likelihood x impact x 100`), and requires human approval decisions rather than auto-certifying failures.
5. **Tamper-Evident Append-Only Ledger:** Hashes every payload with SHA-256, chains entries via `prev_leaf_hash`, maintains an incremental Merkle Mountain Range (MMR) root matching RFC 6962 §2.1, and exposes independent integrity verification (`GET /ledger/verify`).
6. **Drift Detection & Auditor Exports:** Compares any two evaluation runs (`GET /drift`) and generates 18-column CSVs (`GET /reports/audit.csv`) and formatted A4 PDFs (`GET /reports/audit.pdf`).

---

## 3. Innovation & Uniqueness

- **One Proof, Many Laws:** Cross-framework mappings connect controls such as `ISO27001:A.5.1` ↔ `DPDP2023:§8` (`0.85` similarity via `SECURITY.md`) and `ISO27001:A.5.15` ↔ `DPDP2023:§8(5)` (`0.80` similarity via `main` branch protection), eliminating duplicate evidence collection.
- **Self-Contained Cryptographic Auditability:** Each JSONL ledger line embeds its `payload`, `payload_hash`, `leaf_hash`, `prev_leaf_hash`, and `merkle_root`. `GET /ledger/verify` validates the entire history in memory using Python stdlib `hashlib` with no database dependency.
- **Human-in-the-Loop GRC:** Automated evaluation proposes risk-scored findings; compliance leads must record explicit `approved` or `rejected` decisions (`POST /checks/{id}/approve`), each locked into the ledger and reflected in the composite Trust Score.

---

## 4. Core Features

- **YAML Rule Engine:** Auto-loads ISO/IEC 27001:2022 (`6` controls), DPDP Act 2023 (`5` controls), and cross-framework mappings (`4` mappings) on startup if the `frameworks` table is empty.
- **GitHub Evidence Adapter:** Checks file existence (`SECURITY.md`, `CODEOWNERS`, `.github/workflows/ci.yml`, etc.), branch protection rules (`main`), and manual `document` requirements, hashing collected artifacts with SHA-256.
- **Policy Evaluation & Risk Scoring:** Computes `critical` (`>= 55`, 3-day SLA), `high` (`>= 40`, 7-day SLA), `medium` (`>= 20`, 14-day SLA), and `low` (`< 20`, 30-day SLA) risk assessments.
- **Hash-Chained Merkle Ledger:** Append-only JSONL (`backend/data/ledger.jsonl`) with cached file handle, incremental O(log n) MMR root updates, and a development-only tamper demo endpoint (`POST /ledger/tamper/{seq}`, disabled in production).
- **Composite Trust Score & Drift Detection:** Combines compliance (`40%`), ledger integrity (`30%`), approval completion (`20%`), and run freshness (`10%`) into a `0–100` score and `A–F` grade, plus run-to-run control diffs.
- **CSV & PDF Exports:** Downloads audit-ready reports embedding ledger verification status, Merkle root, and failed-control narratives.
- **React Dashboard:** Warm editorial single-page UI featuring `TrustGauge`, `RiskBars`, `LedgerCard`, `RunTable`, `CheckTable` (with inline review workflow), and `CollectPanel`.

---

## 5. End-to-End Workflow

1. **Startup:** FastAPI initializes the SQLite schema (`init_db()`) and, when empty, ingests `iso27001.yaml`, `dpdp_act_2023.yaml`, and `mapping.yaml`.
2. **Collect Evidence (`POST /evidence/collect`):** `GitHubAdapter` gathers artifacts for a `repo` and `framework_code`, generating a UUID `run_id` and storing SHA-256 content hashes in `evidence`.
3. **Evaluate & Score (`POST /checks/evaluate`):** `evaluate_evidence()` creates `checks` rows, scores `fail`/`error` items via `compute_risk_score()` in `risk_scores`, and appends each check to the JSONL ledger, storing `ledger_seq`.
4. **Human Review (`POST /checks/{id}/approve`):** A reviewer submits an `approved` or `rejected` decision with comment; double-approvals are rejected (`400`), and the decision is appended to the ledger.
5. **Monitor & Compare (`GET /dashboard`, `GET /runs`, `GET /drift`):** Dashboard aggregates Trust Score, run history, risk counts, and live ledger verification.
6. **Verify & Export (`GET /ledger/verify`, `GET /reports/audit.csv`, `GET /reports/audit.pdf`):** Auditors verify cryptographic integrity and download structured CSV/PDF evidence packages.

---

## 6. Architecture

```text
+-----------------------------------------------------------------------------+
|                        Presentation Layer (React 18 + Vite)                 |
|  TrustGauge  |  RiskBars  |  LedgerCard  |  RunTable  |  CheckTable  | Run  |
+--------------------------------------+--------------------------------------+
                                       | REST JSON / CSV / PDF
                                       v
+-----------------------------------------------------------------------------+
|                    API & Security Layer (FastAPI 0.115.6)                   |
|  SecurityHeadersMiddleware | CORSMiddleware | Env-Aware Error Sanitization  |
+----+-----------------------+------------------------+------------------+----+
     |                       |                        |                  |
     v                       v                        v                  v
+----------+          +--------------+         +------------+     +-----------+
| YAML Rule|          | GitHubAdapter|         | Evaluator  |     | Reports & |
| Parser   |          | Mock / API   |         | RiskScore  |     | Drift API |
| (Strict  |          | (PyGithub +  |         | Approval   |     | (CSV /    |
| RULES_DIR|          | SHA-256)     |         | Workflow   |     | ReportLab |
| Path)    |          +------+-------+         +-----+------+     | PDF)      |
+----+-----+                 |                       |            +-----+-----+
     |                       v                       v                  |
     |                +-------------------------------------+           |
     +--------------->|   SQLAlchemy 2.0 Async + SQLite     |<----------+
                      | (7 tables: frameworks, controls,    |
                      |  mappings, evidence, checks, risks, |
                      |  approvals)                         |
                      +------------------+------------------+
                                         | append / verify (ledger_seq)
                                         v
                      +-------------------------------------+
                      | Append-Only JSONL Hash-Chained      |
                      | Merkle Ledger (RFC 6962 MMR +       |
                      | SHA-256, self-contained verify())   |
                      +-------------------------------------+
```

For deep design details, see [docs/SYSTEM_ARCHITECTURE.md](docs/SYSTEM_ARCHITECTURE.md).

---

## 7. Technology Stack

| Layer | Technologies & Libraries |
|---|---|
| **Backend API** | Python `3.12.10`, FastAPI `0.115.6`, Uvicorn `0.34.0`, Pydantic `2.10.4`, Pydantic Settings `2.7.0` |
| **Persistence** | SQLAlchemy `2.0.36` (async ORM), `aiosqlite 0.20.0`, SQLite (file-based default) |
| **Ledger & Crypto** | Python stdlib `hashlib` (SHA-256), RFC 6962-inspired binary Merkle / MMR construction |
| **Evidence & Rules** | `PyGithub 2.5.0` (GitHub REST API v3), `PyYAML 6.0.2` |
| **Reporting** | `reportlab 4.2.5` (A4 PDF), Python stdlib `csv` |
| **Frontend** | React `18.3.1`, TypeScript `5.6.3` (`^5.6.3`), Vite `6.0.3` (`^6.0.3`), Tailwind CSS `3.4.16`, `lucide-react` |
| **Testing** | `pytest 8.3.4`, `pytest-asyncio 0.25.0`, `pytest-cov 5.0.0`, `httpx 0.28.1`, `vitest 2.1.8`, `@testing-library/react` |
| **Containers (config present)** | Dockerfiles for backend & frontend (`nginx:alpine` + `node:20-slim`), `docker-compose.yml` |

---

## 8. Supported Compliance Frameworks

### ISO/IEC 27001:2022 (`backend/app/rules/iso27001.yaml`) — 6 Sample Controls
| Code | Title | Criticality | Evidence Kind | Target |
|---|---|---:|---|---|
| `A.5.1` | Policies for information security | 5 | `github_file` | `SECURITY.md` |
| `A.5.7` | Threat intelligence | 3 | `github_file` | `docs/threat-model.md` |
| `A.5.15` | Access control | 4 | `github_branch_protection` | `main` |
| `A.5.23` | Cloud services security | 4 | `document` | Cloud provider attestation |
| `A.8.25` | Secure development lifecycle | 4 | `github_file` | `CODEOWNERS` |
| `A.8.28` | Secure coding | 3 | `github_file` | `.github/workflows/ci.yml` |

### India DPDP Act 2023 (`backend/app/rules/dpdp_act_2023.yaml`) — 5 Sample Controls
| Code | Title | Criticality | Evidence Kind | Target |
|---|---|---:|---|---|
| `§8` | Obligations of data fiduciary | 5 | `github_file` | `SECURITY.md` |
| `§6` | Consent and lawful processing | 5 | `document` | Consent management procedure |
| `§8(5)` | Security safeguards | 5 | `github_branch_protection` | `main` |
| `§8(6)` | Breach notification | 4 | `github_file` | `docs/incident-response.md` |
| `§10` | Rights of data principal | 4 | `document` | Data subject rights procedure |

---

## 9. Cross-Framework Control Mapping (`backend/app/rules/mapping.yaml`)

Bidirectional equivalences let teams map one evidence artifact across multiple regulations:

| Source Control | Target Control | Similarity | Rationale |
|---|---|---:|---|
| `ISO27001:A.5.1` | `DPDP2023:§8` | `0.85` | `SECURITY.md` satisfies both ISO policy requirements and DPDP §8 accountability |
| `ISO27001:A.5.15` | `DPDP2023:§8(5)` | `0.80` | Branch protection enforces access control and DPDP §8(5) security safeguards |
| `ISO27001:A.8.25` | `DPDP2023:§8(5)` | `0.70` | `CODEOWNERS` review gates support DPDP §8(5) safeguards |
| `ISO27001:A.5.7` | `DPDP2023:§8(6)` | `0.65` | Threat model documentation supports breach detection and notification |

Query via `GET /controls/{control_id}/mappings`.

---

## 10. Installation & Setup

### Prerequisites
- Python `3.10+` (`3.12` recommended; verified on `3.12.10`)
- Node.js `20+` and `npm`
- Optional: Docker + Docker Compose

### Backend Installation
```bash
cd backend
python -m venv .venv

# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### Frontend Installation
```bash
cd frontend
npm install
```

### Environment Variable Configuration

All backend settings use the `AUDITPULSE_` prefix (defined in [backend/app/core/config.py](backend/app/core/config.py) and templated in [backend/.env.example](backend/.env.example)).

| Variable | Default | Description |
|---|---|---|
| `AUDITPULSE_ENVIRONMENT` | `"development"` | Runtime mode. `"production"` enforces Google OAuth + signed session authentication, disables `/docs`, `/redoc`, `/openapi.json`, blocks `POST /ledger/tamper/{seq}` (`403`), and sanitizes `500` responses |
| `AUDITPULSE_DATABASE_URL` | `sqlite+aiosqlite:///<backend/data>/auditpulse.db` | Async SQLAlchemy database URL |
| `AUDITPULSE_GITHUB_TOKEN` | `""` | Optional GitHub token; empty runs deterministic mock collection |
| `AUDITPULSE_GOOGLE_CLIENT_ID` | `""` | Google OAuth 2.0 Web Client ID for Google ID-token `aud` verification; **required** when `AUDITPULSE_ENVIRONMENT=production` |
| `AUDITPULSE_SESSION_SECRET` | `""` | Server-only secret (`>= 32` random bytes, `>= 8` unique bytes) for HMAC-SHA256 session tokens; **required** (fail-closed) when `AUDITPULSE_ENVIRONMENT=production` |
| `AUDITPULSE_SESSION_TTL_SECONDS` | `28800` | Signed application session lifetime in seconds (8 hours default) |
| `AUDITPULSE_NONCE_TTL_SECONDS` | `300` | Single-use Google login nonce lifetime in seconds (5 minutes default) |
| `AUDITPULSE_TRUSTED_PROXY_CIDRS` | loopback + private/CGNAT CIDRs | Reverse-proxy CIDRs trusted when resolving client IP for auth rate limiting |
| `AUDITPULSE_CORS_ORIGINS` | `["http://localhost:5173", "http://127.0.0.1:5173"]` | Allowed CORS origins (JSON list; wildcard `"*"` rejected) |
| `AUDITPULSE_TRUST_WEIGHT_COMPLIANCE` | `0.40` | Trust score weight for compliance percentage |
| `AUDITPULSE_TRUST_WEIGHT_LEDGER` | `0.30` | Trust score weight for clean ledger verification |
| `AUDITPULSE_TRUST_WEIGHT_APPROVALS` | `0.20` | Trust score weight for approval decision completion |
| `AUDITPULSE_TRUST_WEIGHT_FRESHNESS` | `0.10` | Trust score weight for run recency (<= 7 days full credit, linear decay to 30 days) |
| `VITE_API_URL` *(frontend)* | `http://localhost:8000` (if unset) | Frontend API base URL; set to `""` in Docker/nginx builds to route via `/api` |
| `VITE_GOOGLE_CLIENT_ID` *(frontend)* | `""` | Public Google OAuth 2.0 Web Client ID used by Google Identity Services in React |

Copy `backend/.env.example` to `backend/.env` if customizing values locally; never commit `.env`.

### Database Setup & Initialization

No manual migration command is required:
- Importing `backend/app/core/config.py` creates `backend/data/` if missing.
- FastAPI's `lifespan` calls `init_db()` (`Base.metadata.create_all`) to initialize the 10 tables (`frameworks`, `controls`, `control_mappings`, `evidence`, `checks`, `risk_scores`, `approvals`, `user_sessions`, `auth_nonces`, `redeemed_google_tokens`) in SQLite.
- If `frameworks` is empty on boot, `load_all_rulepacks()` automatically loads `iso27001.yaml`, `dpdp_act_2023.yaml`, and `mapping.yaml`.

### Running the Complete Application

1. Start the backend (from `backend/` with `.venv` active):
   ```bash
   uvicorn app.main:app --reload
   ```
   API runs at `http://localhost:8000` (OpenAPI/Swagger UI at `http://localhost:8000/docs`).

2. In a second terminal, start the frontend (from `frontend/`):
   ```bash
   npm run dev
   ```
   Dashboard opens at `http://localhost:5173`.

---

## 11. API Documentation

Interactive Swagger UI is served at `/docs` when running. All endpoints verified in [backend/app/main.py](backend/app/main.py):

| Method | Endpoint | Summary |
|---|---|---|
| `GET` | `/` | Service name, version, environment, and `/docs` + `/health` links |
| `GET` | `/health` | Service liveness check (`{"status": "ok", "service": "AuditPulse"}`) |
| `GET` | `/auth/google/nonce` | Issue single-use cryptographic nonce (UTC `expires_at`) for Google Sign-In |
| `POST` | `/auth/google` | Verify Google ID token + nonce, record replay digest, issue signed session token |
| `GET` | `/auth/me` | Return verified user identity for the active session token |
| `POST` | `/auth/logout` | Immediately revoke the current application session in SQLite |
| `POST` | `/ledger/append` | Append a custom payload entry to the JSONL ledger |
| `GET` | `/ledger` | List ledger entry metadata (hashes, timestamps, `seq`, `merkle_root`) |
| `GET` | `/ledger/verify` | Verify hash chain and Merkle roots across the ledger |
| `POST` | `/ledger/tamper/{seq}` | Demo-only hash forgery (`403` blocked when `AUDITPULSE_ENVIRONMENT=production`) |
| `POST` | `/rulepacks/load` | Load/upsert a YAML rule pack restricted inside `backend/app/rules/` |
| `POST` | `/rulepacks/load-mapping` | Load cross-framework mappings restricted inside `backend/app/rules/` |
| `GET` | `/frameworks` | List all loaded compliance frameworks with control counts |
| `GET` | `/frameworks/{code}/controls` | List controls for a framework (`ISO27001`, `DPDP2023`) |
| `GET` | `/controls/{control_id}/mappings` | List cross-framework mappings for a control |
| `POST` | `/evidence/collect` | Collect evidence for `repo` + `framework_code` (mock or GitHub API) |
| `GET` | `/evidence` | List collected evidence (optional `run_id` filter) |
| `GET` | `/evidence/{evidence_id}` | Fetch a single evidence record |
| `POST` | `/checks/evaluate` | Evaluate evidence for `run_id`, compute risk scores, append to ledger |
| `GET` | `/checks` | List checks (optional `run_id`, `status`, `framework_code` filters) |
| `GET` | `/checks/{check_id}` | Fetch a single check with risk score and approval decision |
| `POST` | `/checks/{check_id}/approve` | Record human `approved` or `rejected` decision and append to ledger |
| `GET` | `/reports/audit.csv?run_id=...` | Export 18-column audit CSV attachment |
| `GET` | `/reports/audit.pdf?run_id=...` | Export ReportLab A4 audit PDF attachment |
| `GET` | `/dashboard` | Unified dashboard payload (`DashboardOut`) |
| `GET` | `/runs` | Run history ordered most-recent-first |
| `GET` | `/drift?run_a=...&run_b=...` | Control-level drift diff between two runs of the same framework |
| `GET` | `/trust-score` | Composite trust score, grade, and weighted breakdown |

Unhandled exceptions and `HTTPException` responses follow `ErrorResponse` (`{"error", "detail", "status_code"}`).

---

## 12. Testing Instructions & Verified Results

### Backend (`backend/`)
```bash
cd backend
# Activate .venv first
pytest -v
```
**Latest verified run** (`Python 3.12.10`, `pytest 8.3.4`, `pytest-cov 5.0.0`):
- **113 passed, 0 failed, 1 skipped**
- **85% statement coverage** across `backend/app/` (`1812` statements, `276` missed; HTML coverage written to `htmlcov/`)
- *Skip detail:* `test_symlink_escape_rejected` in [backend/tests/test_rulepack_security.py](backend/tests/test_rulepack_security.py) skipped on Windows because creating OS symlinks requires elevated/Developer Mode privileges (`WinError 1314`); canonical path escape containment is still exercised directly by `test_resolved_symlink_escape_rejected_via_resolution`.

### Frontend (`frontend/`)
```bash
cd frontend
npm test
npm run build
```
**Latest verified run:**
- `npm test` (`vitest 2.1.9`): **16 passed, 0 failed** (`TrustGauge.test.tsx`, `CheckTable.test.tsx`, `DemoAccess.test.tsx`, `GoogleAuth.test.tsx`)
- `npm run build` (`tsc && vite build`): compiled cleanly (`dist/index.html`, CSS, and JS bundle)

---

## 13. Benchmarks & Methodology ([docs/BENCHMARKS.md](docs/BENCHMARKS.md))

Run benchmarks from the **repository root** using the backend virtual environment:
```powershell
# Windows (PowerShell) from repo root:
.\backend\.venv\Scripts\python.exe scripts/run_benchmarks.py

# macOS / Linux from repo root:
# backend/.venv/bin/python scripts/run_benchmarks.py
```

`scripts/run_benchmarks.py` creates a dedicated temporary SQLite file (`tempfile.mkdtemp`) and temporary JSONL ledger per run, disposes engine connections, and cleans up temp files in `finally:` blocks so `backend/data/auditpulse.db` is never modified or dropped.

**Latest verified run (`2026-12-14T08:28:25+00:00`, Python `3.12.10`, temporary SQLite DBs, mock mode):**

| Benchmark | N | Time (s) | Rate | Unit |
|---|---:|---:|---:|---|
| Ledger Append | 1000 | 0.0391 | 25591 | entries/sec |
| Ledger Verify | 1000 | 0.522 | 1916 | entries/sec |
| Evidence Collection (mock) | 6 | 0.0283 | 212 | controls/sec |
| Full Pipeline (`collect->evaluate->report->CSV->PDF`) | 1 | 0.0972 | 10.3 | runs/sec |
| PDF Generation | 10 | 0.0577 | 173 | PDFs/sec |

**Methodology & Comparability Note:**
- Single-threaded execution; no network I/O (`mock` evidence collection).
- **Comparability limitation:** Do not treat differences between the earlier `2026-12-13` snapshot in git history and the current run as an isolation-only speedup; the ledger implementation changed across phases (Phase 11 incremental MMR + cached file handle) and runs occurred against clean temporary files under separate host conditions.

---

## 14. Security & Privacy Architecture

Implemented and verified controls:
- **Environment Prefix Enforcement:** `SettingsConfigDict(env_prefix="AUDITPULSE_")` ensures production flags, tokens, CORS origins, database URLs, and trust weights load from `AUDITPULSE_*` variables.
- **Tamper Endpoint Guard & Ledger Shutdown:** `POST /ledger/tamper/{seq}` returns HTTP `403` when `AUDITPULSE_ENVIRONMENT=production`; `GET /ledger/verify` remains active; FastAPI `lifespan` closes the ledger file handle in a `finally` block.
- **Rulepack Path Traversal Prevention:** `_resolve_rule_path()` in `rule_parser.py` canonically resolves YAML paths and enforces strict containment inside `backend/app/rules/`, rejecting traversal (`..`), null bytes, external absolute paths, and symlink escapes with sanitized `400`/`404` errors.
- **Google-Only Authentication & Session Protection (Production Mode):** `SessionAuthMiddleware` requires a valid `Authorization: Bearer <token>` application session token signed with HMAC-SHA256 (`AUDITPULSE_SESSION_SECRET`, verified via `hmac.compare_digest` and backed by `user_sessions` revocation/expiry checks in SQLite) on protected routes in production, keeps `GET /health`, `GET /auth/google/nonce`, `POST /auth/google`, and CORS `OPTIONS` preflight accessible, disables `/docs`, `/redoc`, and `/openapi.json` (`404`), and fails closed on startup if `AUDITPULSE_GOOGLE_CLIENT_ID` or a strong `AUDITPULSE_SESSION_SECRET` (`>= 32` bytes) is missing. Google ID tokens are verified server-side via `google-auth` (`aud`, `iss`, `exp`, `nonce`, `email_verified`) with single-use atomic nonce consumption, SHA-256 replay-digest tracking (`redeemed_google_tokens`), and trusted-proxy rate limiting. In the React frontend, only the AuditPulse application session token is kept in `sessionStorage` (`localStorage` and raw Google ID tokens are never persisted).
- **Production Error Sanitization & Log Scrubbing:** Unhandled `500` errors return `{"error": "InternalServerError", "detail": "An internal server error occurred.", "status_code": 500}` outside explicit development environments (`development`, `dev`, `local`, `test`) and redact configured secrets (`settings.github_token`, `settings.session_secret`, `ghp_`, `github_pat_`, `Bearer`) from server error logs.
- **Baseline Security Response Headers:** `SecurityHeadersMiddleware` (plus `500` error responses) attaches `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin` without conflicting with CORS.
- **Benchmark DB Isolation:** `scripts/run_benchmarks.py` runs strictly against temporary SQLite files and never alters `backend/data/auditpulse.db`.

---

## 15. Docker Deployment (Configuration Included — Runtime Unverified)

Container definitions exist at [docker-compose.yml](docker-compose.yml), [backend/Dockerfile](backend/Dockerfile), [frontend/Dockerfile](frontend/Dockerfile), and [frontend/nginx.conf](frontend/nginx.conf).

```bash
docker compose up --build
```
- Intended frontend URL: `http://localhost:5173` (Nginx proxies `/api/` to `http://backend:8000/`)
- Intended backend URL: `http://localhost:8000` (`AUDITPULSE_ENVIRONMENT=production` set in `docker-compose.yml`)

**Honest Verification Status:** Docker CLI (`29.6.1`) is installed locally, but `docker compose up --build` has **not been executed or verified end-to-end** in this environment. Verify container networking and volume permissions before production use.

---

## 16. Screenshots

No dashboard screenshots are stored in the repository; run the local backend and frontend (`http://localhost:5173`) to inspect the interactive UI live.

---

## 17. AI Tools & Open-Source Disclosure

AuditPulse was built with **Z.ai Agent (GLM-5.2)** and **Antigravity (Google)** under human review and test verification. Full role details and a complete dependency attribution table (`requirements.txt` and `package.json` with verified licenses) are documented in [docs/AI_TOOLS_DISCLOSURE.md](docs/AI_TOOLS_DISCLOSURE.md).

---

## 18. Known Limitations

1. **Role-Based Access Control (RBAC) Not Yet Implemented:** Authentication supports verified Google accounts with isolated per-user sessions, but all authenticated accounts currently share identical permissions (no separate auditor vs. admin roles or per-tenant data partitioning).
2. **Ephemeral Storage on Render Free Tier:** Default persistence uses local SQLite (`auditpulse.db`) and a local append-only JSONL ledger (`ledger.jsonl`) inside `backend/data/`. On Render Free (or other stateless hosts without a persistent disk), SQLite and JSONL ledger data can reset after service restarts, redeploys, or inactivity spin-down.
3. **No GitHub Webhook Listener:** Evidence collection runs on demand (`POST /evidence/collect`) rather than via push/PR webhooks; webhook HMAC signature verification (`X-Hub-Signature-256`) is not implemented.
4. **Manual Document Uploads Not Yet Implemented:** Controls with `evidence_kind: document` report `missing` during automated collection; no document upload endpoint or storage workflow exists yet.
5. **Docker Runtime Unverified:** `docker compose up --build` has not been validated in this test environment.
6. **Windows Symlink Privilege Test:** `test_symlink_escape_rejected` requires elevated/Developer Mode symlink creation privileges on Windows (`test_resolved_symlink_escape_rejected_via_resolution` covers the canonical escape check directly).

---

## 19. Future Roadmap

- Role-based access control (RBAC) and authenticated auditor/reviewer sign-offs
- Signed GitHub webhook ingestion (`X-Hub-Signature-256`) for event-driven continuous checks and Slack/email drift alerts
- Document upload workflow with SHA-256 hashing and ledger anchoring for `document`-type evidence
- Additional YAML rule packs (SOC 2, HIPAA, NIST AI RMF) and PostgreSQL production deployment profile

---

## 20. Documentation Index & Repository Information

All documentation files in [docs/](docs):
- [docs/SYSTEM_ARCHITECTURE.md](docs/SYSTEM_ARCHITECTURE.md) — Three-layer architecture, data model, ledger design, and security model
- [docs/AI_TOOLS_DISCLOSURE.md](docs/AI_TOOLS_DISCLOSURE.md) — AI tool roles, verification evidence, and open-source dependency table
- [docs/BENCHMARKS.md](docs/BENCHMARKS.md) — Reproduced performance benchmarks and methodology
- [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) — 5-minute Hackathon Round 2 walkthrough script
- [docs/JUDGE_FAQ.md](docs/JUDGE_FAQ.md) — Anticipated technical and GRC Q&A
- [docs/SUBMISSION_CHECKLIST.md](docs/SUBMISSION_CHECKLIST.md) — Pre-submission verification checklist

**Repository Layout:**
```text
AUDIT PULSE/
├── backend/
│   ├── app/
│   │   ├── core/          # config.py, database.py, ledger.py
│   │   ├── models/        # db.py (7 ORM models), schemas.py (Pydantic)
│   │   ├── rules/         # iso27001.yaml, dpdp_act_2023.yaml, mapping.yaml
│   │   ├── services/      # approval, control_mapper, drift, evaluator, exporter,
│   │   │                  # github_adapter, report_service, risk, rule_parser, summary
│   │   └── main.py        # FastAPI routes, security headers, sanitized exception handlers
│   ├── tests/             # 16 pytest test modules (80 passed, 1 skipped on Windows)
│   ├── .env.example
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/    # CheckTable, CollectPanel, LedgerCard, RiskBars, RunTable, TrustGauge
│   │   ├── api.ts
│   │   ├── types.ts
│   │   └── App.tsx
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
├── docs/                  # 6 documentation files listed above
├── scripts/
│   └── run_benchmarks.py  # Isolated temporary SQLite/ledger benchmark runner
├── docker-compose.yml
├── LICENSE                # MIT License
└── README.md
```

**License:** [MIT](LICENSE) — Team **GLIMMER** (`https://github.com/SARUKKESH-M/AUDIT-PULSE`)
