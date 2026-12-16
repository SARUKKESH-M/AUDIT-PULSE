# AI Tools, Open-Source, and Infrastructure Disclosure — AuditPulse

**Project:** AuditPulse (`SARUKKESH-M/AUDIT-PULSE`)  
**Team / Maintainer:** Team GLIMMER (`SARUKKESH-M`)  
**Submission Scope:** Clean M1–M3 prototype baseline at Git commit `9df6e5a` (Unstop Round 2 — Engineer & Secure)

> **Evidence & Transparency Note:** Statements in this disclosure distinguish facts directly verifiable in baseline commit `9df6e5a` (declared prior AI disclosure, dependency manifests, Git commit history, installed package metadata, and source code) from team-reported development metadata that Git history does not record independently (such as platforms, underlying model names, non-AI supporting tools, and per-member usage). Any unconfirmed details—including the exact release version of Claude Sonnet and granular per-task or per-member attribution—are explicitly marked as requiring team confirmation.

---

## 1. Purpose of Disclosure

This document provides a transparent, verifiable inventory of:
1. AI platforms and underlying models used during software development and documentation, distinguished clearly from non-AI search/research and presentation tools.
2. Human engineering decisions, security ownership, and code verification boundaries.
3. Open-source runtime dependencies and development/testing libraries.
4. Hosted third-party services and cloud infrastructure used by the application.
5. Runtime behavior confirming that AuditPulse's compliance engine, authentication, quarantine pipeline, and ledger operate **without** embedded runtime AI/LLM decision-making.

---

## 2. AI Tools Used

AuditPulse was built with AI engineering assistance under continuous human direction, review, and local test execution, alongside standard non-AI research and presentation tools. Usage reported below reflects tools used within Team GLIMMER; **not every team member used every tool or model**, and Git commit history does not record per-member or per-prompt transcripts.

### A. AI Platforms and Underlying Models

| AI Platform / Assistant | Provider | Underlying Model(s) | Verification / Reporting Basis | Reported & Declared Usage in Project |
|---|---|---|---|---|
| **Z.ai (`Z.ai Agent`)** | Zhipu AI | `GLM-5.2` *(prior declaration)*; `GLM-5.3`, `GLM-5.3 Flash`, `GLM-5.4` *(team-reported)* | `Z.ai Agent (GLM-5.2)` declared in `84ad8d4` / `9df6e5a`; `GLM-5.3`, `GLM-5.3 Flash`, and `GLM-5.4` added from team-reported usage | High-level specification and phased build-order authoring (interface contracts, acceptance criteria, security checklists). Exact task/milestone breakdown for `GLM-5.3`, `GLM-5.3 Flash`, and `GLM-5.4` beyond the M0 baseline is not recorded in Git history. |
| **Google Antigravity** | Google | `Gemini 4 Hydrogen` | Platform (`Antigravity`) declared in `84ad8d4` / `9df6e5a`; underlying model (`Gemini 4 Hydrogen`) added from team-reported usage | Implementation, refactoring, debugging, security hardening, test authoring, and documentation drafting assistance under maintainer review. Exact per-session usage across M0–M3 commits is not recorded in Git metadata. |
| **Anthropic Claude** | Anthropic | `Claude Sonnet` *(exact version unconfirmed)* | Team-reported usage (not independently verifiable from Git commit history) | Reported as used within the team; specific project tasks and the exact model version (e.g., whether `5.5` or another release) are **not confirmed** and require team confirmation. |
| **OpenAI ChatGPT** | OpenAI | `GPT-6` | Team-reported usage (not independently verifiable from Git commit history) | Reported as used within the team; specific project tasks and milestone/commit attribution are not recorded in Git history and require team confirmation if task-level detail is needed. |

### B. Search / Research Services and Productivity / Presentation Tools (Non-AI)

The following tools are **not AI models** and are listed separately from AI platforms and models above:

| Service / Tool | Category | Provider | Actual Use in Project |
|---|---|---|---|
| **Google Search** | Search / Research Service *(not an AI model)* | Google | Technical research, documentation lookup, and troubleshooting. |
| **Google Slides** | Productivity / Presentation Tool *(not an AI model)* | Google | Presentation enhancement, slide refinement, and visual communication. |

### C. Remaining Team Confirmations

- **Claude Sonnet Version:** Only the `Claude Sonnet` model family is recorded above; an exact release number (such as `5.5`) is **not** confirmed by the team and remains pending explicit confirmation.
- **Per-Member & Task-Level Granularity:** Not all team members used all listed tools. Individual team-member attribution, exact task scope for `Anthropic Claude` (`Claude Sonnet`) and `OpenAI ChatGPT` (`GPT-6`), and post-M0 scope across `Z.ai` models (`GLM-5.3`, `GLM-5.3 Flash`, `GLM-5.4`) remain pending team confirmation where not evidenced in Git history.

---

## 3. AI-Assisted Development Activities

Based on repository artifacts and the prior baseline declaration, AI assistance supported specific software engineering tasks — **only AI-suggested changes inspected, accepted, and committed by the human maintainer appear in `9df6e5a`**, while rejected or unmerged drafts (such as separate experimental work outside `9df6e5a`) remain excluded.

| Activity Category | How AI Assistance Was Used | What AI Did **Not** Do |
|---|---|---|
| **Architecture & Planning** | Assisted with structuring phased specs (`Z.ai Agent`), drafting interface contracts, and organizing milestone checklists. | Did not independently authorize architectural boundaries, cloud budgets, or M4 exclusion decisions. |
| **Code Implementation** | Assisted with boilerplate and module drafting across FastAPI routes, SQLAlchemy models, Pydantic schemas, upload validation, ClamAV workflow scripting, S3 storage adapters, React components, and TypeScript types. | Did not autonomously commit, push, merge PRs, or approve production deployments. |
| **Debugging & Hardening** | Assisted with diagnosing SSL/pooler connection edge cases, CORS/header hardening, upload stream caps, HMAC callback checks, and document ownership IDOR fixes. | Security guarantees hold only where verified by unit/regression tests and human inspection. |
| **Test Authoring** | Assisted in drafting `pytest` and `Vitest` regression test suites covering configuration, ledger immutability, auth, uploads, ownership, and storage helpers. | AI-reported test counts or claims are never accepted as evidence without running actual test tools. |
| **Documentation** | Assisted in drafting and auditing structured Markdown engineering documentation (`README_PROPOSAL.md`, `SYSTEM_ARCHITECTURE.md`, and this disclosure); slide refinement and visual communication were handled separately in Google Slides (a non-AI presentation tool). | Humans approve final repository edits and validate factual alignment against `9df6e5a`. |

---

## 4. Human Contributions and Engineering Decisions

Team GLIMMER (`SARUKKESH-M`) retained full architectural, security, and operational ownership across the project lifecycle:

- **Domain & Compliance Design:** Selected **ISO/IEC 27001:2022** and **India's DPDP Act 2023** control sets, designed the **"ONE PROOF, MANY LAWS"** cross-framework mapping model, established Trust Score weightings, and mandated human-in-the-loop check sign-off (`POST /checks/{check_id}/approve`) rather than autonomous pass/fail certification.
- **Zero-Auto-Billing Infrastructure Decisions:** Selected Supabase Free (PostgreSQL + S3 Storage), Render Free, Vercel Free, and GitHub Actions after rejecting options with automatic billing risks, prioritizing zero unintended charges.
- **Milestone Scoping & Security Gates:** Isolated **M4** (evidence promotion) and unmerged local recovery patches outside clean baseline `9df6e5a`, reviewed PR #1 changes prior to merge, enforced `CLEAN -> PENDING_REVIEW` non-promotion (`evidence_id=None`), and archived synthetic legacy ledgers before production database initialization.
- **Credential & Environment Custody:** Provisioned and managed Google OAuth clients, Supabase database/S3 keys, Render secrets, Vercel variables, and GitHub Actions HMAC secrets directly outside Git.

---

## 5. Open-Source Technologies and Frameworks

All versions and licenses below were verified directly against `backend/requirements.txt`, `frontend/package.json`, installed Python distribution metadata (`importlib.metadata`), and local `node_modules/*/package.json` metadata. Dependencies are separated strictly into **runtime/production** packages and **development/testing** tooling.

### A. Backend Python Dependencies (`backend/requirements.txt`, Python `3.12.10`)

#### Runtime / Production Backend Libraries
| Package | Pinned Version | Verified Metadata License | Role in Application |
|---|---:|---|---|
| `fastapi` | `0.115.6` | MIT License | Async HTTP API framework and middleware stack |
| `uvicorn[standard]` | `0.34.0` | BSD-3-Clause | Single-worker ASGI server hosting FastAPI |
| `python-multipart` | `0.0.20` | Apache-2.0 | Multipart `FormData` upload streaming (`POST /evidence/upload`) |
| `pydantic` | `2.10.4` | MIT | Request/response schema validation and serialization |
| `pydantic-settings` | `2.7.0` | MIT | `AUDITPULSE_*` typed configuration & prod validators |
| `sqlalchemy` | `2.0.36` | MIT | Async ORM defining all 17 compliance, auth, and ledger tables |
| `asyncpg` | `0.30.0` | Apache License 2.0 | Async PostgreSQL driver for Supabase Session/Transaction Poolers |
| `aiosqlite` | `0.20.0` | MIT License | Async SQLite driver for local dev and isolated tests |
| `boto3` | `1.35.99` | Apache License 2.0 | S3v4 client for `SupabaseStorageBackend` (and optional R2) + presigned URLs |
| `python-dotenv` | `1.0.1` | BSD-3-Clause | `.env` file loading support |
| `httpx` | `0.28.1` | BSD-3-Clause | Async GHA dispatch HTTP calls (`scan_jobs.py`) and runner HTTP transport |
| `PyGithub` | `2.5.0` | GNU LGPL | GitHub REST API v3 client (`github_adapter.py`, used unmodified) |
| `reportlab` | `4.2.5` | BSD License | Programmatic A4 PDF audit report generation (`exporter.py`) |
| `PyYAML` | `6.0.2` | MIT | Parsing rule packs and cross-framework mappings (`rule_parser.py`) |
| `google-auth[requests]` | `2.63.5` | Apache-2.0 | Server-side Google ID token cryptographic signature verification |

#### Development & Testing Backend Tools
| Package | Pinned Version | Verified Metadata License | Role in Development |
|---|---:|---|---|
| `pytest` | `8.3.4` | MIT | Backend unit, integration, and security test runner |
| `pytest-asyncio` | `0.25.0` | Apache-2.0 | Async test harness (`asyncio_mode = auto`) |
| `pytest-cov` | `5.0.0` | MIT | Code coverage instrumentation |

### B. Frontend Node.js Dependencies (`frontend/package.json`)

#### Runtime / Bundled Frontend Libraries
| Package | Spec Range | Installed Metadata Version | License | Role in Application |
|---|---:|---:|---|---|
| `react` | `^18.3.1` | `18.3.1` | MIT | UI component runtime |
| `react-dom` | `^18.3.1` | `18.3.1` | MIT | DOM rendering library |
| `lucide-react` | `^0.468.0` | `0.468.0` | ISC | UI vector icon library |

#### Development, Build & Testing Frontend Tools
| Package | Spec Range | Installed Metadata Version | License | Role in Development |
|---|---:|---:|---|---|
| `vite` | `^6.0.3` | `6.4.6` | MIT | Dev server and static ES module bundler (`dist/`) |
| `@vitejs/plugin-react` | `^4.3.4` | `4.7.0` | MIT | React JSX/Fast Refresh Vite plugin |
| `typescript` | `^5.6.3` | `5.9.3` | Apache-2.0 | Strict static type checking (`tsc`) |
| `tailwindcss` | `^3.4.16` | `3.4.19` | MIT | Utility-first UI styling |
| `postcss` | `^8.4.49` | `8.5.35` | MIT | CSS build pipeline |
| `autoprefixer` | `^10.4.20` | `10.7.1` | MIT | Vendor CSS prefixing |
| `@types/react` | `^18.3.12` | `18.3.32` | MIT | TypeScript definitions for React |
| `@types/react-dom` | `^18.3.1` | `18.3.7` | MIT | TypeScript definitions for ReactDOM |
| `vitest` | `^2.1.8` | `2.1.9` | MIT | Frontend unit/component test runner |
| `@testing-library/react` | `^16.1.0` | `16.3.3` | MIT | Component DOM testing helpers |
| `@testing-library/jest-dom` | `^6.6.3` | `6.9.1` | MIT | Custom DOM assertions |
| `@testing-library/user-event` | `^14.5.2` | `14.6.15` | MIT | User input event simulation |
| `jsdom` | `^25.0.1` | `25.0.1` | MIT | Headless browser DOM simulation for tests |

### C. External Open-Source Infrastructure Software
- **PostgreSQL:** Relational SQL database engine (GPL/PostgreSQL License) accessed in production via Supabase managed hosting and in local/dev verification.
- **SQLite:** Embedded SQL engine (Public Domain) used for local development and isolated test runs.
- **ClamAV (`clamav`, `clamav-daemon`, `freshclam`):** Open-source antivirus engine (GPL-2.0+) installed ephemerally on GitHub Actions `ubuntu-latest` runners via APT during `.github/workflows/clamav-scan.yml`.
- **Nginx:** Web server/reverse proxy (`frontend/nginx.conf`, 2-clause BSD) included in the optional Docker configuration (runtime Docker Compose execution not verified).

---

## 6. Third-Party Services and Infrastructure

The following hosted services and proprietary platforms are **external infrastructure dependencies** (not open-source AuditPulse code) and are classified accurately below:

| Service / Platform | Type | Hosting Role in AuditPulse | Integration Boundary |
|---|---|---|---|
| **Supabase (PostgreSQL + S3 Storage)** | Managed Cloud BaaS (Free Plan; commercial platform hosting open-source PostgreSQL & storage APIs) | Hosts production PostgreSQL database (Session/Transaction Pooler) and private S3 quarantine bucket | Backend connects via `AUDITPULSE_DATABASE_URL` (`asyncpg` SSL) and `SupabaseStorageBackend` (Render-only S3 keys). |
| **Google OAuth / Google Identity Services** | Proprietary Identity Provider (Google) | Authenticates browser users via Google Sign-In and signs RS256 Google ID tokens verified server-side | Frontend uses `VITE_GOOGLE_CLIENT_ID`; backend verifies `aud`/`iss`/`nonce`/`email_verified` via `google-auth`. |
| **GitHub REST API & GitHub Actions** | Managed Code Hosting & CI/CD Platform (GitHub) | (1) Optional repo evidence inspection (`PyGithub`), (2) `workflow_dispatch` execution of `.github/workflows/clamav-scan.yml` | Dispatched with `AUDITPULSE_GITHUB_ACTIONS_TOKEN`; runner holds only `AUDITPULSE_API_URL` and `AUDITPULSE_SCAN_CALLBACK_SECRET`. |
| **Render** | Managed PaaS Cloud Host (Free Plan) | Intended/configured host for single-worker FastAPI backend API (`uvicorn app.main:app`) | Holds backend `AUDITPULSE_*` secrets and connects outward to Supabase, Google, and GitHub APIs. |
| **Vercel** | Managed Static/Edge Web Host | Hosts built React + Vite frontend SPA (`frontend/dist`) | Receives `VITE_API_URL` and `VITE_GOOGLE_CLIENT_ID` at build time; contains zero backend secrets. |

---

## 7. AI Usage in the Runtime Application

**Zero runtime AI or LLM functionality exists in the AuditPulse M1–M3 application at commit `9df6e5a`.**

Inspection of all 164 files in commit `9df6e5a` (`backend/requirements.txt`, `frontend/package.json`, `backend/app/`, `frontend/src/`, and `scripts/`) confirms:
- **No AI/LLM SDKs or API Clients:** There are no imports or dependencies on OpenAI, Anthropic, Google Gemini/Generative AI SDKs, Hugging Face, LangChain, or vector databases.
- **100% Deterministic Processing:**
  - Compliance rules (`iso27001.yaml`, `dpdp_act_2023.yaml`, `mapping.yaml`) are static YAML definitions evaluated deterministically (`evaluator.py`, `risk.py`).
  - Document scanning runs signature-based `ClamAV` (`clamd` `zINSTREAM`), magic-byte checks, and XML/UTF-8 parsing — not ML inference.
  - Integrity proofs use deterministic SHA-256 hash chains and binary Merkle trees (`core/ledger.py`).
  - Authentication and authorization use Google OAuth token signatures, HMAC-SHA256 sessions, and DB-backed `ADMIN`/`USER` rules.

---

## 8. Security, Privacy, and Data Handling

- **No Secrets Committed in Repository:** Sensitive credentials (`AUDITPULSE_SESSION_SECRET`, `AUDITPULSE_SCAN_CALLBACK_SECRET`, `AUDITPULSE_DATABASE_URL`, `AUDITPULSE_SUPABASE_STORAGE_*`, `AUDITPULSE_GITHUB_ACTIONS_TOKEN`, `.env` files, database files, and backups) are excluded from Git commits in baseline `9df6e5a`.
- **Development-Time Data Handling:** During local and deployment workflows, human operators kept credentials inside `.env` and hosting provider secret stores (Render/Vercel/GitHub Secrets); `scripts/run_benchmarks.py` and test fixtures use synthetic isolated data and disposable temporary directories.
- **Runtime PII & Key Sanitization:** In code (`ledger_service.py`, `ledger_outbox.py`, `scan_jobs.py`), `sanitize_ledger_payload()` strips `storage_key`, `uploaded_by_email`, and `raw_bytes` before writing to `ledger_entries` or `ledger_outbox`; `main.py` and `storage.py` scrub Bearer tokens, GitHub PATs, and presigned URL query strings (`redact_signed_url`) from logs and diagnostic responses.
- **Prompt & Source Provenance Hygiene:** No private tokens, customer files, or production user uploads are embedded in codebase prompts, fixtures, or documentation.

---

## 9. Testing and Human Verification

Every implemented module in `9df6e5a` sits alongside automated verification suites, while fresh execution status must be distinguished cleanly from historical M0 documentation:

- **Existing Verification Assets in `9df6e5a`:**
  - **Backend (`backend/tests/`):** `24` pytest modules covering foundation/RBAC (`test_m1_foundation.py`), config guards (`test_config.py`), database pooler/constraints (`test_database.py`), upload validation & quarantine (`test_evidence_upload.py`), ClamAV scanner & signed callbacks (`test_antivirus_scanning.py`), Supabase storage (`test_supabase_storage.py`), ledger immutability & outbox integrity, rulepack path security, and export/API checks.
  - **Frontend (`frontend/src/components/tests/`):** `13` Vitest component/integration suites covering dashboard views, Google auth screens, `ManualUploadModal` upload validation and scan polling (`ManualEvidenceUpload.test.tsx`), accessibility, and reports.
- **Verification Currency & Honest Scope Notice:**
  - Earlier M0 disclosure (`84ad8d4`) recorded `80 passed, 1 skipped` (backend) and `2 passed` (frontend) on the legacy 7-table schema; those M0 counts are **not** representative of the expanded M1–M3 `9df6e5a` baseline.
  - Fresh execution of the full M1–M3 `pytest` and `vitest` / `npm run build` suites directly on clean `9df6e5a` (plus live production end-to-end automated GHA ClamAV completion and Docker Compose runtime) remains **pending explicit verification / team sign-off** before final submission packaging.
  - Windows symlink security tests (`test_symlink_escape_rejected`) skip automatically when Developer Mode / elevated symlink privileges are unavailable; live `clamd` integration tests skip unless a local ClamAV daemon responds on `127.0.0.1:3310`.

---

## 10. Limitations and Transparency Statement

To maintain strict factual integrity for Hackathon judges and security reviewers:

1. **Git Provenance Limits & Remaining Confirmations:** Standard Git commits up to `9df6e5a` do not store chat logs, prompt transcripts, or per-member tool usage records. While the team has reported platforms/models (`Z.ai`: `GLM-5.3`, `GLM-5.3 Flash`, `GLM-5.4` in addition to prior `GLM-5.2`; `Google Antigravity`: `Gemini 4 Hydrogen`; `Anthropic Claude`: `Claude Sonnet`; `OpenAI ChatGPT`: `GPT-6`) and non-AI supporting services (`Google Search`, `Google Slides`), **remaining team confirmation** is still required for: (a) the exact `Claude Sonnet` version number (whether `5.5` or another version), (b) which specific team members used each tool, and (c) exact task/milestone scope for `Anthropic Claude`, `OpenAI ChatGPT`, and post-M0 `Z.ai` models (`GLM-5.3`, `GLM-5.3 Flash`, `GLM-5.4`).
2. **Stale Pre-Existing Docs Corrected Incrementally:** Outdated M0 counts (`7 tables`, `80 passed`, `2 passed`, and outdated "all Google accounts share equal permissions" notes) existed in older commits prior to this Round 2 M1–M3 disclosure revision.
3. **Unmerged & Excluded Work Not Claimed:** Separate local expired-lease recovery fixes and M4/M5 features (automated `evidence_reviews` promotion to `Evidence(status="present")`, webhook listeners) are **not** part of `9df6e5a` and are excluded from attribution as shipped capabilities.
4. **External Runtime Verification Boundaries:** While storage, PostgreSQL pooler connections, auth, and code paths are implemented and unit-tested, live automated GHA workflow completion against production `9df6e5a` and Docker Compose container runtime remain explicitly marked unverified here.

---

## 11. Licenses and Attribution

- **AuditPulse Original Source Code:** Licensed under the **[MIT License](../LICENSE)** — `Copyright (c) 2026 SARUKKESH-M (Team GLIMMER)`.
- **LGPL Dependency Notice:** `PyGithub==2.5.0` is licensed under **GNU LGPL** and consumed strictly as an unmodified external Python library (`pip install PyGithub==2.5.0`) without modification to `PyGithub` source files.
- **Apache-2.0 / MIT / BSD / ISC Libraries:** All other Python and Node.js packages enumerated in Section 5 remain copyrighted by their respective authors under their verified open-source licenses (`MIT`, `Apache-2.0`, `BSD-3-Clause`, `BSD`, `ISC`).
- **Managed & System Components:** PostgreSQL (PostgreSQL License via Supabase), ClamAV (GPL-2.0+ executed out-of-process inside ephemeral GitHub Actions runners via CLI/socket), and SQLite (Public Domain) retain their respective upstream terms; proprietary hosted infrastructure services (Render, Vercel, GitHub, Google Identity Services, Supabase hosted platform) operate under their respective provider terms of service.
