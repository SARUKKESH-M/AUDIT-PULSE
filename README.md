# AuditPulse

**Continuous Governance, Risk, and Compliance (GRC) monitoring — turning compliance frameworks into automated and manually attested checks, quarantining and virus-scanning uploaded evidence, anchoring events in a database-authoritative tamper-evident Merkle ledger, and exporting auditor-ready reports.**

*Team **GLIMMER** (`SARUKKESH-M`) — Submission Target: **Unstop Round 2 — Engineer & Secure** (Prototype Scope: M1, M2, and M3 at clean baseline `9df6e5a`).*

---

## 1. Project Introduction

### Problem Statement
Traditional compliance workflows rely on periodic point-in-time reviews and manual evidence gathering:
- **Snapshot blindness:** Between annual audits, repository controls (`SECURITY.md`, branch protection, `CODEOWNERS`, CI workflows) can drift silently without immediate visibility.
- **Redundant evidence work:** Overlapping frameworks (such as ISO/IEC 27001:2022 and India's DPDP Act 2023) require similar technical safeguards, forcing teams to collect duplicate proof artifacts.
- **Mutable records & unsafe uploads:** Plain SQL tables can be edited silently without cryptographic detection, while accepting policy or attestation files directly without size, format, and malware isolation exposes hosting infrastructure to untrusted payloads.

### Solution Overview
AuditPulse models regulatory controls in declarative YAML packs, collects GitHub repository evidence automatically (or deterministically in mock mode), quarantines manually uploaded compliance documents in private storage for isolated ClamAV antivirus scanning, evaluates risk-scored checks (`likelihood x impact x 100`), records explicit human approval decisions on automated findings, and persists audit events inside a SHA-256 hash-chained Merkle ledger backed by PostgreSQL/SQLite.

### Target Users
- **Engineering & DevSecOps Users (`USER`):** Trigger compliance collections, upload manual document evidence, and inspect antivirus scan progress for their own uploaded documents.
- **Compliance & Security Administrators (`ADMIN`):** Inspect system-wide document scan statuses and storage diagnostics, review posture and drift across frameworks, record human check approvals, and export CSV/PDF audit packages.
- **Auditors:** Independently inspect ledger hashes, Merkle roots, verification status (`GET /ledger/verify`), and structured CSV/PDF reports.

### Key Differentiator — ONE PROOF, MANY LAWS
Declarative cross-framework mappings ([backend/app/rules/mapping.yaml](backend/app/rules/mapping.yaml)) link equivalent controls across **ISO/IEC 27001:2022** and **India DPDP Act 2023** (for example, `ISO27001:A.5.1` ↔ `DPDP2023:§8` via `SECURITY.md` at `0.85` similarity, and `ISO27001:A.5.15` ↔ `DPDP2023:§8(5)` via `main` branch protection at `0.80` similarity), enabling a single collected artifact to satisfy mapped obligations across laws.

---

## 2. Key Features (Clean M1–M3 Baseline `9df6e5a`)

- **Google OAuth Authentication (M1):** Server-side Google ID token verification via `google-auth` (`aud`, `iss`, `exp`, `nonce`, and `email_verified` validation), atomic single-use login nonces (`auth_nonces`), token replay digest tracking (`redeemed_google_tokens`), and HMAC-SHA256 persisted sessions (`user_sessions`).
- **Role-Based Access Control (`ADMIN` / `USER`, M1):** Database-backed `UserRole` assignment (`role_service.py`) supporting constant-time verified-email bootstrap for the first `ADMIN` via `AUDITPULSE_ADMIN_BOOTSTRAP_EMAIL`, defaulting all subsequent accounts to `USER`.
- **Document Ownership Authorization (M1):** `_authorize_document_access()` restricts `GET /evidence/documents/{document_id}/scan-status` and `POST /evidence/documents/{document_id}/scan` so `USER` accounts can access only their own uploaded documents (`uploaded_by_subject == principal.subject`), while `ADMIN` accounts can inspect/retry any document.
- **Manual Evidence Upload (M2):** Authenticated multipart upload endpoint (`POST /evidence/upload`) and React `ManualUploadModal` for controls where `evidence_kind == "document"`, protected by sliding-window rate limits (`20/min` per user, `30/min` per IP).
- **Streaming File Validation & Size Caps (M2):** Streams uploads in `64 KiB` chunks up to a hard `10 MiB` (`10 * 1024 * 1024` bytes) limit across 9 allowed formats (`.pdf`, `.docx`, `.txt`, `.md`, `.csv`, `.json`, `.png`, `.jpg`, `.jpeg`), enforcing filename sanitization, declared MIME checks, magic-byte signatures, DOCX ZIP-bomb/XXE protections (`<!DOCTYPE`/`<!ENTITY` rejection, max 500 entries, max `50 MiB` uncompressed), strict UTF-8 decoding, JSON parsing, and CSV structural checks.
- **SHA-256 Duplicate Detection (M2):** Computes streaming SHA-256 digests on upload and flags prior matching uploads for the same control without blocking distinct upload records or leaking storage keys.
- **Private Quarantine Storage (M2):** Pluggable `DocumentStorage` interface supporting `SupabaseStorageBackend` (`boto3` S3v4 path-style client), `R2StorageBackend`, and `LocalStorageBackend` under opaque keys (`quarantine/YYYY/MM/<uuid>`) with canonical key validation and no public download endpoint.
- **GitHub Actions + ClamAV Scanning (M3):** Database-backed `ScanJob` queue and [.github/workflows/clamav-scan.yml](.github/workflows/clamav-scan.yml) workflow ([scripts/run_clamav_scan.py](scripts/run_clamav_scan.py)) running `clamav` + `clamav-daemon` over Unix socket `/var/run/clamav/clamd.ctl` (`zINSTREAM`), without passing permanent storage credentials to runners.
- **Signed Runner Callbacks & Replay Protection (M3):** `/internal/scans/claim` and `/internal/scans/callback` enforce `AUDITPULSE_SCAN_CALLBACK_SECRET` HMAC-SHA256 signatures, clock-skew bounds (`300s`), `ScanRunnerNonce` single-use DB replay defense, single-use hashed `claim_token`, and scoped short-lived presigned GET URLs (`expires_in = lease_seconds`).
- **Evidence Integrity & Merkle Audit Ledger:** Authoritative `ledger_entries` table synchronized atomically via FIFO `ledger_outbox`, serialized by PostgreSQL `pg_advisory_xact_lock` / SQLite async locks, guarded by PL/pgSQL immutability triggers, and mirrored to derived `backend/data/ledger.jsonl`.
- **ISO 27001:2022 & DPDP Act 2023 Rule Packs:** Auto-seeded YAML rule packs (6 ISO 27001 controls, 5 DPDP Act 2023 controls, 4 cross-framework mappings).
- **Dashboard & Reporting:** 10-section React workspace (`AppShell`), composite `0–100` Trust Score (`A–F` grade), run-to-run drift comparison (`GET /drift`), 18-column CSV export (`GET /reports/audit.csv`), and formatted A4 PDF report (`GET /reports/audit.pdf`).

---

## 3. Technology Stack

| Category | Verified Technologies & Versions |
|---|---|
| **Frontend** | React `^18.3.1`, TypeScript `^5.6.3`, Vite `^6.0.3`, Tailwind CSS `^3.4.16`, `lucide-react ^0.468.0`, Vitest `2.1.8`, `@testing-library/react ^16.1.0`, `@testing-library/jest-dom ^6.6.3`, `@testing-library/user-event ^14.5.2`, `jsdom ^25.0.1` |
| **Backend** | Python `3.12` (verified `3.12.10`), FastAPI `0.115.6`, Uvicorn (`uvicorn[standard]==0.34.0`), Pydantic `2.10.4`, Pydantic Settings `2.7.0`, `python-multipart 0.0.20`, `httpx 0.28.1`, `PyGithub 2.5.0`, `PyYAML 6.0.2`, `reportlab 4.2.5`, `python-dotenv 1.0.1`, `pytest 8.3.4`, `pytest-asyncio 0.25.0`, `pytest-cov 5.0.0` |
| **Database** | SQLAlchemy `2.0.36` (async ORM, 17 tables), `asyncpg 0.30.0` (PostgreSQL Session/Transaction Pooler), `aiosqlite 0.20.0` (local/test SQLite) |
| **Storage** | `boto3 1.35.99` (`SupabaseStorageBackend` S3v4 path-style and optional `R2StorageBackend`) + `LocalStorageBackend` (`DocumentStorage` protocol) |
| **Authentication** | Google Identity Services (browser) + `google-auth[requests]==2.63.5` (ID token verification) + HMAC-SHA256 `UserSession` Bearer tokens (`user_roles`, `user_sessions`, `auth_nonces`, `redeemed_google_tokens`) |
| **Security & Ledger** | Python stdlib `hashlib` (SHA-256), `hmac`, `secrets`; `SessionAuthMiddleware`, `SecurityHeadersMiddleware`, PostgreSQL PL/pgSQL immutability triggers, transactional `LedgerOutbox` |
| **Antivirus Scanning** | Ephemeral GitHub Actions (`ubuntu-latest`) running APT `clamav` + `clamav-daemon` (`zINSTREAM` socket `/var/run/clamav/clamd.ctl`) driven by `scripts/run_clamav_scan.py` |
| **Deployment & Infrastructure** | Vercel (React static SPA), Render Free (single-worker FastAPI), Supabase Free (PostgreSQL + private S3 storage), GitHub Actions (`workflow_dispatch`); Docker Compose files also included (`docker-compose.yml`, `Dockerfile`s, `nginx.conf`) |

---

## 4. System Architecture

```mermaid
flowchart LR
    Browser["Browser / React Frontend (ADMIN or USER)"]
    Vercel["Vercel Hosting (Static React 18 + Vite SPA)"]
    OAuth["Google OAuth (Identity Services + Token Verification)"]
    Render["FastAPI Backend on Render (Session Auth + RBAC + API)"]

    subgraph SupaPG["Supabase PostgreSQL Database Boundary"]
        SupaDB[("PostgreSQL Core Tables (Domain, Roles, ScanJobs)")]
        Outbox[("ledger_outbox (FIFO Outbox)")]
        Ledger[("ledger_entries (Authoritative DB Ledger)")]
    end

    Storage[("Private Supabase Storage (S3 Quarantine Bucket)")]
    GHAPI["GitHub REST API (PyGithub Evidence + workflow_dispatch)"]
    GHA["GitHub Actions Runner (scripts/run_clamav_scan.py)"]
    ClamAV["ClamAV Scanner (clamd Unix Socket zINSTREAM)"]

    Browser -->|"HTTPS App Load"| Vercel
    Browser -->|"Google Sign-In UI"| OAuth
    Vercel -->|"REST JSON / Multipart + Bearer Token"| Render
    Render -->|"Verify ID Token (google-auth)"| OAuth
    Render -->|"asyncpg SSL (Session or Transaction Pooler)"| SupaDB
    Render -->|"Atomic Stage Events"| Outbox
    Outbox -->|"FIFO Reconcile with Advisory Lock"| Ledger
    Render -->|"S3v4 Put / Delete / Presigned GET"| Storage
    Render -->|"Collect Repo Evidence / Dispatch job_id"| GHAPI
    GHAPI -.->|"workflow_dispatch event"| GHA
    GHA -->|"HMAC-Signed CLAIM (POST /internal/scans/claim)"| Render
    Render -->|"Scoped Presigned GET URL + claim_token"| GHA
    GHA -->|"Stream Bytes + Verify Size and SHA-256"| Storage
    GHA -->|"Stream Bytes via zINSTREAM"| ClamAV
    GHA -->|"HMAC-Signed CALLBACK (POST /internal/scans/callback)"| Render
```

*Ledger boundary note:* `ledger_entries` and `ledger_outbox` reside inside the **Supabase PostgreSQL** (or local SQLite) database boundary. `ledger_entries` is the **authoritative database ledger**, populated directly (`append_db_ledger_entry()`) or through transactional FIFO reconciliation from `ledger_outbox` (`reconcile_ledger_outbox()`). When `backend/data/ledger.jsonl` is present locally, it serves strictly as a **derived local cache** synchronized from `ledger_entries` via `reconstruct_ledger_from_db()` and `sync_and_verify_ledger()`, never as the authoritative production store.

---

## 5. Core Workflows

### A. Authentication and Role Authorization (M1)
1. Client requests a cryptographic nonce (`GET /auth/google/nonce`) and completes Google Identity Services sign-in, posting `{ id_token, nonce }` to `POST /auth/google`.
2. Backend verifies the ID token with `google-auth`, consumes the nonce atomically, checks the SHA-256 token digest in `redeemed_google_tokens`, assigns or reads `UserRole` (`ensure_user_role()`), and returns a signed `UserSession` Bearer token.
3. On first login when zero `ADMIN` rows exist, if `email_verified` is true and the verified email matches `AUDITPULSE_ADMIN_BOOTSTRAP_EMAIL` (`hmac.compare_digest`), the account receives `ADMIN`; all other accounts receive `USER`.
4. Protected routes enforce Bearer session auth in production (`SessionAuthMiddleware`), while upload, document scan-status, retry, and admin storage diagnostic routes enforce Bearer auth in all environments. Document scan-status and retry endpoints enforce `_authorize_document_access()` (`ADMIN` or `uploaded_by_subject == principal.subject`).

### B. Evidence Upload and Private Quarantine (M2)
1. Authenticated users upload documents (`<= 10 MiB`) for controls where `evidence_kind == "document"` via **Evidence Center → Upload Document** (`ManualUploadModal` → `POST /evidence/upload`).
2. `upload_manual_evidence()` sanitizes filenames, validates extension/MIME/magic-bytes and DOCX ZIP/XML bounds, computes streaming SHA-256, checks duplicate hashes on the control, and writes raw bytes to private quarantine storage (`quarantine/YYYY/MM/<uuid>`).
3. Backend persists `EvidenceDocument` (`lifecycle_status="AWAITING_SCAN"`, `scan_outcome="PENDING"`, `review_status="NOT_READY"`, `evidence_id=None`) and a `QUEUED` `ScanJob` alongside an `evidence_upload` outbox event.

### C. Antivirus Scanning & Outcomes (M3)
1. When `AUDITPULSE_SCAN_DISPATCH_ENABLED=true`, `dispatch_scan_workflow()` calls GitHub Actions `workflow_dispatch` on `.github/workflows/clamav-scan.yml` passing `inputs: {"job_id": str(job_id)}`.
2. `scripts/run_clamav_scan.py` calls `POST /internal/scans/claim` with `CLAIM` HMAC-SHA256 headers. `claim_scan_job_for_runner()` atomically claims an eligible `QUEUED` or due `RETRY_WAIT` job, records a single-use `claim_token_digest`, sets a 120-second lease (`lease_expires_at`), sets `EvidenceDocument.lifecycle_status = "SCANNING"`, and returns a scoped presigned GET URL (`expires_in = lease_seconds`).
3. The runner downloads bytes directly from the presigned URL (`follow_redirects=False`), validates exact byte length and SHA-256 digest, scans via `ClamAVScanner` (`zINSTREAM`), and posts `POST /internal/scans/callback` with `CALLBACK` HMAC-SHA256 headers and `claim_token`.
4. **Outcomes:**
   - **`CLEAN`:** Document transitions `SCANNING` → `CLEAN` → **`PENDING_REVIEW`** (`scan_outcome="CLEAN"`, `review_status="PENDING_REVIEW"`, **`evidence_id=None`**); `ScanJob` becomes `SUCCEEDED`.
   - **`INFECTED`:** Document remains quarantined as `INFECTED` (`review_status="NOT_READY"`, threat signature stored, `evidence_id=None`); `ScanJob` becomes `FAILED`.
   - **`ERROR` (or malformed/truncated `clamd` frame):** Document transitions to `SCAN_ERROR` (`review_status="NOT_READY"`, `evidence_id=None`); `ScanJob` transitions to `RETRY_WAIT` (if `attempt_count < max_attempts`) or `FAILED`.

### D. Evidence Review Boundary (M1–M3 Scope)
**CLEAN evidence stops at `PENDING_REVIEW` and is NEVER automatically promoted into `Evidence(status="present")`.** Manual uploads and antivirus scanning do not modify compliance checks or Trust Scores in baseline `9df6e5a`, because M4 evidence review and promotion workflows are excluded from this clean prototype baseline.

### E. Audit Ledger Integrity (`ledger.py`, `ledger_service.py`, `ledger_outbox.py`, `database.py`)
1. **Hash chain:** Every entry computes `payload_hash = SHA256(canonical_json(payload))` (with sensitive keys `storage_key`, `uploaded_by_email`, and `raw_bytes` stripped by `sanitize_ledger_payload()`) and `leaf_hash = SHA256(prev_leaf_hash || timestamp || payload_hash)` (`""` for genesis `seq=0`).
2. **Pairwise binary Merkle root (`_merkle_root()`):** Computes a bottom-up pairwise SHA-256 tree (`SHA256(left_bytes || right_bytes)`), duplicating the trailing hash at odd levels and returning `SHA256("")` for an empty ledger. *(Note: Because it concatenates raw hashes without `0x00`/`0x01` domain-separation prefixes and duplicates odd nodes instead of promoting an unbalanced node, it is a custom binary SHA-256 Merkle tree rather than strict RFC 6962 §2.1.)*
3. **MMR peak accumulator (`Ledger._rebuild_peak()`):** Within the `Ledger` JSONL cache class, incremental `O(log n)` height-aligned peak folding maintains an equivalent binary root across appends.
4. **Database ledger & transactional outbox:** `append_db_ledger_entry()` allocates `seq` and computes `_merkle_root(leaf_hashes)` under `pg_advisory_xact_lock` (PostgreSQL) or `_SQLITE_LEDGER_APPEND_LOCK` (SQLite) inside `ledger_entries`. M2/M3 upload and scan events stage in `ledger_outbox` inside the caller's transaction and publish FIFO to `ledger_entries` via `reconcile_ledger_outbox()`. PostgreSQL triggers and SQLAlchemy ORM listeners block `UPDATE`/`DELETE` mutations on `ledger_entries` (plus `TRUNCATE` on PostgreSQL).
5. **Derived JSONL cache:** `backend/data/ledger.jsonl` is mirrored post-commit and verified or rebuilt from `ledger_entries` by `sync_and_verify_ledger()` (`GET /ledger/verify`) and `reconstruct_ledger_from_db()`.

---

## 6. Repository Structure

Verified tracked layout at baseline commit `9df6e5a`:

```text
AUDIT-PULSE/
├── .dockerignore
├── .github/
│   └── workflows/
│       └── clamav-scan.yml             # workflow_dispatch ClamAV isolated scanner
├── .gitignore
├── LICENSE                             # MIT License
├── README.md
├── docker-compose.yml
├── backend/
│   ├── .env.example
│   ├── Dockerfile
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                     # FastAPI app, middleware, public & internal routes
│   │   ├── core/
│   │   │   ├── config.py               # Pydantic AUDITPULSE_* settings & validators
│   │   │   ├── database.py             # Async engines, SSL/pooler logic, init_db & triggers
│   │   │   └── ledger.py               # Hash-chain, pairwise Merkle root, MMR cache
│   │   ├── models/
│   │   │   ├── db.py                   # 17 SQLAlchemy 2.0 ORM tables
│   │   │   └── schemas.py              # Pydantic request/response models
│   │   ├── rules/
│   │   │   ├── iso27001.yaml           # ISO/IEC 27001:2022 rule pack (6 controls)
│   │   │   ├── dpdp_act_2023.yaml      # India DPDP Act 2023 rule pack (5 controls)
│   │   │   └── mapping.yaml            # Cross-framework mappings (4 equivalences)
│   │   └── services/
│   │       ├── antivirus_scanner.py    # ClamAV zINSTREAM client & fail-closed parser
│   │       ├── approval.py             # Human check approval persistence
│   │       ├── auth_service.py         # Google ID token verification, nonces, sessions
│   │       ├── control_mapper.py       # Framework & cross-mapping queries
│   │       ├── drift_service.py        # Run-to-run check diffing
│   │       ├── evaluator.py            # Evidence-to-check evaluation & risk scoring
│   │       ├── evidence_upload.py      # M2 upload validation, hashing, quarantine
│   │       ├── exporter.py             # 18-col CSV and ReportLab A4 PDF export
│   │       ├── github_adapter.py       # GitHub REST / mock evidence collector
│   │       ├── ledger_outbox.py        # Transactional FIFO outbox reconciler
│   │       ├── ledger_service.py       # Authoritative DB ledger & JSONL sync
│   │       ├── report_service.py       # Report data aggregation
│   │       ├── risk.py                 # Likelihood x impact risk & SLA calculation
│   │       ├── role_service.py         # UserRole lookup & bootstrap resolution
│   │       ├── rule_parser.py          # YAML loader with canonical path containment
│   │       ├── scan_jobs.py            # ScanJob queue, GHA dispatch, claim/callback HMAC
│   │       ├── storage.py              # Local, R2, and Supabase S3 storage backends
│   │       └── summary_service.py      # Dashboard, Trust Score & run history
│   └── tests/                          # 23 pytest modules (test_*.py)
├── docs/
│   ├── AI_TOOLS_DISCLOSURE.md
│   ├── BENCHMARKS.md
│   ├── DEMO_SCRIPT.md
│   ├── JUDGE_FAQ.md
│   ├── SUBMISSION_CHECKLIST.md
│   └── SYSTEM_ARCHITECTURE.md
├── frontend/
│   ├── Dockerfile
│   ├── index.html
│   ├── nginx.conf
│   ├── package.json
│   ├── package-lock.json
│   ├── postcss.config.js
│   ├── tailwind.config.js
│   ├── tsconfig.json
│   ├── tsconfig.node.json
│   ├── vite.config.ts
│   ├── vitest.config.ts
│   └── src/
│       ├── App.tsx
│       ├── api.ts
│       ├── index.css
│       ├── main.tsx
│       ├── reportDownload.ts
│       ├── types.ts
│       ├── styles/tokens.ts
│       ├── test/setup.ts
│       ├── types/gsi.d.ts
│       └── components/
│           ├── ManualUploadModal.tsx   # M2 manual document upload UI
│           ├── EvidenceCenterView.tsx  # Evidence inventory + upload trigger
│           ├── ...                     # Remaining dashboard views, drawers & widgets
│           ├── layout/                 # AppShell, Sidebar, Topbar, navigation.ts
│           ├── ui/                     # Reusable accessible UI primitives & hooks
│           └── tests/                  # 13 Vitest suites (*.test.tsx)
└── scripts/
    ├── run_benchmarks.py               # Isolated temporary SQLite/JSONL benchmarks
    └── run_clamav_scan.py           # Isolated GHA ClamAV runner script
```

---

## 7. Installation and Local Setup

### Prerequisites
- Python `3.12` (verified on `3.12.10`)
- Node.js `20+` and `npm`
- Git

### 1. Backend Installation
```bash
cd backend
python -m venv .venv

# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Frontend Installation
```bash
cd frontend
npm install
```

### 3. Local Environment & Database Configuration
Copy [backend/.env.example](backend/.env.example) to `backend/.env` and customize placeholders:
```ini
AUDITPULSE_ENVIRONMENT=development
AUDITPULSE_DATABASE_URL=sqlite+aiosqlite:///./data/auditpulse.db
AUDITPULSE_STORAGE_BACKEND=local
AUDITPULSE_CORS_ORIGINS=["http://localhost:5173","http://127.0.0.1:5173"]
```
- **SQLite (default local mode):** `init_db()` creates all 17 tables and seeds rule packs automatically on startup.
- **PostgreSQL / Supabase (optional local connection):** Set `AUDITPULSE_DATABASE_URL=postgresql+asyncpg://<USER>:<PASSWORD>@<POOLER_HOST>:5432/postgres` (SSL `require` is automatically applied for `.supabase.co` and `.supabase.com` hosts). Do not commit `backend/.env`.

### 4. Start the Application
Terminal 1 (Backend, from `backend/` with `.venv` active):
```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
Terminal 2 (Frontend, from `frontend/`):
```bash
npm run dev
```
- Frontend: `http://localhost:5173`
- Backend API: `http://127.0.0.1:8000` (Swagger UI at `/docs` when `AUDITPULSE_ENVIRONMENT` is development)

---

## 8. Environment Configuration

All backend settings use the `AUDITPULSE_` prefix via `SettingsConfigDict` ([backend/app/core/config.py](backend/app/core/config.py), templated in [backend/.env.example](backend/.env.example)).

### Backend Variables (`AUDITPULSE_*`)
| Name | Purpose | Requirement Status | Default | Scope |
|---|---|---|---|---|
| `AUDITPULSE_APP_NAME` | FastAPI service title returned by `/` and `/health` | Optional | `"AuditPulse"` | Backend Metadata |
| `AUDITPULSE_APP_VERSION` | API version metadata exposed in `/` and OpenAPI | Optional | `"0.1.0"` | Backend Metadata |
| `AUDITPULSE_ENVIRONMENT` | Runtime mode (`development`/`dev`/`local`/`test` vs `production`); controls auth enforcement, docs exposure, error sanitization, and config validation | Optional | `"development"` | Backend Core |
| `AUDITPULSE_DATABASE_URL` | Async SQLAlchemy database URL (`sqlite+aiosqlite://`, `postgresql+asyncpg://`, `postgresql://`, `postgres://`) | Optional locally / Required for external DB | `sqlite+aiosqlite:///.../data/auditpulse.db` (`.env.example`: `./data/auditpulse.db`) | Backend Database |
| `AUDITPULSE_GITHUB_TOKEN` | GitHub PAT for live repository inspection via `PyGithub`; empty enables mock mode | Optional | `""` | Backend GitHub |
| `AUDITPULSE_GOOGLE_CLIENT_ID` | Google OAuth 2.0 Web Client ID verified as ID token `aud` | **Required in production** | `""` | Backend Auth |
| `AUDITPULSE_SESSION_SECRET` | HMAC-SHA256 signing key (`>= 32` bytes, `>= 8` unique bytes in prod) for application Bearer sessions | **Required in production** | `""` | Backend Auth |
| `AUDITPULSE_SESSION_TTL_SECONDS` | Signed application session lifetime in seconds (`> 0`) | Optional | `28800` | Backend Auth |
| `AUDITPULSE_NONCE_TTL_SECONDS` | Single-use Google login nonce lifetime in seconds (`> 0`) | Optional | `300` | Backend Auth |
| `AUDITPULSE_CORS_ORIGINS` | Allowed CORS origins JSON list (wildcard `"*"` rejected) | Optional (set frontend URL in prod) | `["http://localhost:5173", "http://127.0.0.1:5173"]` | Backend API |
| `AUDITPULSE_TRUSTED_PROXY_CIDRS` | CIDR list of proxies trusted for `X-Forwarded-For` client IP resolution | Optional | `["127.0.0.1/32", "::1/128", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10"]` | Backend Security |
| `AUDITPULSE_ADMIN_BOOTSTRAP_EMAIL` | Normalized lowercase email eligible for automatic first-`ADMIN` assignment when zero `ADMIN` roles exist | Optional | `""` | Backend RBAC |
| `AUDITPULSE_STORAGE_BACKEND` | Private document storage backend (`"local"`, `"supabase"`, or `"r2"`) | Optional (set `"supabase"` in cloud prod) | `"local"` | Backend Storage |
| `AUDITPULSE_SUPABASE_STORAGE_ENDPOINT` | Supabase S3 endpoint URL (`https://...` in prod, no embedded credentials) | **Required when `storage_backend="supabase"` in prod** | `""` | Backend Storage |
| `AUDITPULSE_SUPABASE_STORAGE_BUCKET_NAME` | Target private Supabase Storage bucket name | **Required when `storage_backend="supabase"` in prod** | `""` | Backend Storage |
| `AUDITPULSE_SUPABASE_STORAGE_REGION` | Explicit Supabase project region (`"auto"` rejected) | **Required when `storage_backend="supabase"` in prod** | `""` | Backend Storage |
| `AUDITPULSE_SUPABASE_STORAGE_ACCESS_KEY_ID` | Server-only Supabase S3 access key ID (Render only) | **Required when `storage_backend="supabase"` in prod** | `""` | Backend Storage |
| `AUDITPULSE_SUPABASE_STORAGE_SECRET_ACCESS_KEY` | Server-only Supabase S3 secret access key (Render only) | **Required when `storage_backend="supabase"` in prod** | `""` | Backend Storage |
| `AUDITPULSE_R2_ENDPOINT` | Cloudflare R2 S3 endpoint URL (`https://...` in prod) | **Required when `storage_backend="r2"` in prod** | `""` | Backend Storage |
| `AUDITPULSE_R2_BUCKET_NAME` | Private Cloudflare R2 bucket name | **Required when `storage_backend="r2"` in prod** | `""` | Backend Storage |
| `AUDITPULSE_R2_ACCESS_KEY_ID` | Cloudflare R2 access key ID | **Required when `storage_backend="r2"` in prod** | `""` | Backend Storage |
| `AUDITPULSE_R2_SECRET_ACCESS_KEY` | Cloudflare R2 secret access key | **Required when `storage_backend="r2"` in prod** | `""` | Backend Storage |
| `AUDITPULSE_R2_REGION` | Cloudflare R2 S3 signing region | Optional | `"auto"` | Backend Storage |
| `AUDITPULSE_CLAMAV_HOST` | TCP host used by `ClamAVScanner` when `socket` is empty | Optional | `"127.0.0.1"` | Backend/Scanner |
| `AUDITPULSE_CLAMAV_PORT` | TCP port (`1–65535`) used by `ClamAVScanner` | Optional | `3310` | Backend/Scanner |
| `AUDITPULSE_CLAMAV_SOCKET` | Optional Unix domain socket path for `clamd` | Optional | `""` | Backend/Scanner |
| `AUDITPULSE_CLAMAV_CONNECT_TIMEOUT_SECONDS` | Socket connection timeout in seconds (`> 0`) for `ClamAVScanner` | Optional | `5.0` | Backend/Scanner |
| `AUDITPULSE_CLAMAV_SCAN_TIMEOUT_SECONDS` | `zINSTREAM` scan timeout in seconds (`> 0`) for `ClamAVScanner` | Optional | `30.0` | Backend/Scanner |
| `AUDITPULSE_SCAN_CALLBACK_SECRET` | HMAC-SHA256 secret (`>= 32` bytes, `>= 8` unique bytes in prod) authenticating `/internal/scans/*` | **Required when `scan_dispatch_enabled=true` in prod** | `""` | Backend Antivirus |
| `AUDITPULSE_SCAN_CALLBACK_MAX_SKEW_SECONDS` | Maximum clock-skew window in seconds (`> 0`) for runner HMAC timestamps | Optional | `300` | Backend Antivirus |
| `AUDITPULSE_SCAN_DISPATCH_ENABLED` | Enables backend GitHub Actions `workflow_dispatch` triggers on upload and retry | Optional (`true` required for auto scan) | `False` (`false`) | Backend Antivirus |
| `AUDITPULSE_GITHUB_ACTIONS_REPO` | Target GitHub repository in `owner/repo` format for scan workflow dispatch | **Required when `scan_dispatch_enabled=true` in prod** | `""` | Backend Antivirus |
| `AUDITPULSE_GITHUB_ACTIONS_WORKFLOW_ID` | Workflow filename or ID under `.github/workflows/` | Optional | `"clamav-scan.yml"` | Backend Antivirus |
| `AUDITPULSE_GITHUB_ACTIONS_REF` | Git branch/ref targeted by `workflow_dispatch` | Optional | `"main"` | Backend Antivirus |
| `AUDITPULSE_GITHUB_ACTIONS_TOKEN` | GitHub PAT sent via `Authorization: Bearer` for workflow dispatch API calls | **Required when `scan_dispatch_enabled=true` in prod** | `""` | Backend Antivirus |
| `AUDITPULSE_SCAN_JOB_LEASE_SECONDS` | Claim lease duration and presigned GET URL TTL in seconds (`> 0`) | Optional | `120` | Backend Antivirus |
| `AUDITPULSE_SCAN_JOB_MAX_ATTEMPTS` | Maximum claim attempts per `ScanJob` (`> 0`) | Optional | `3` | Backend Antivirus |
| `AUDITPULSE_TRUST_WEIGHT_COMPLIANCE` | Compliance percentage weight in Trust Score | Optional | `0.40` | Backend Scoring |
| `AUDITPULSE_TRUST_WEIGHT_LEDGER` | Ledger verification weight in Trust Score | Optional | `0.30` | Backend Scoring |
| `AUDITPULSE_TRUST_WEIGHT_APPROVALS` | Approval completion ratio weight in Trust Score | Optional | `0.20` | Backend Scoring |
| `AUDITPULSE_TRUST_WEIGHT_FRESHNESS` | Run freshness weight in Trust Score | Optional | `0.10` | Backend Scoring |

### Frontend (`frontend/.env` / Vercel) & GitHub Actions Runner Variables
| Name | Purpose | Requirement Status | Default | Scope |
|---|---|---|---|---|
| `VITE_API_URL` | Backend API base URL used by `frontend/src/api.ts` (uses `/api` proxy when set to `""`) | Recommended in deployment | `"http://localhost:8000"` when `undefined` | Frontend Build |
| `VITE_GOOGLE_CLIENT_ID` | Public Google OAuth 2.0 Web Client ID for Google Identity Services UI | **Required for Google Sign-In UI** | `""` | Frontend Build |
| `AUDITPULSE_API_URL` | Public HTTPS base URL of the FastAPI backend called by `scripts/run_clamav_scan.py` | **Required for GHA runner** | `${{ secrets.AUDITPULSE_API_URL }}` | GitHub Actions |
| `AUDITPULSE_SCAN_CALLBACK_SECRET` | Shared HMAC-SHA256 secret signing `CLAIM`/`CALLBACK` requests (must match Render) | **Required for GHA runner** | `${{ secrets.AUDITPULSE_SCAN_CALLBACK_SECRET }}` | GitHub Actions |
| `AUDITPULSE_CLAMAV_SOCKET` | Path to local `clamd` Unix socket inside the GHA container | Set by workflow YAML | `"/var/run/clamav/clamd.ctl"` | GitHub Actions |
| `AUDITPULSE_SCAN_JOB_ID` | Optional numeric `ScanJob` ID forwarded from `workflow_dispatch` input | Optional | `${{ github.event.inputs.job_id }}` | GitHub Actions |

---

## 9. API Reference ([backend/app/main.py](backend/app/main.py) at `9df6e5a`)

**Authentication summary:**
- When `AUDITPULSE_ENVIRONMENT` is non-development (`production`), `SessionAuthMiddleware` requires a persisted `Authorization: Bearer <token>` on every route **except** `GET /health`, `GET /auth/google/nonce`, `POST /auth/google`, `OPTIONS` preflight, and HMAC-authenticated `/internal/scans/*` endpoints; `/docs`, `/redoc`, and `/openapi.json` return `404`.
- Endpoints declaring `Depends(_require_authenticated_principal)` or `Depends(_require_admin_principal)` enforce Bearer authentication **in all environments** (including development).

### User-Facing & Administrative Endpoints
| Method | Route | Purpose | Auth & Authorization Requirement |
|---|---|---|---|
| `GET` | `/` | Service name, version, environment, and `/docs` + `/health` links | Prod: Bearer session (`SessionAuthMiddleware`); Dev: open |
| `GET` | `/health` | Service liveness check (`{"status":"ok","service":"AuditPulse"}`) | Public (always exempt) |
| `GET` | `/auth/google/nonce` | Issue single-use cryptographic nonce (`nonce_rate_limiter`) | Public (always exempt) |
| `POST` | `/auth/google` | Verify Google ID token + nonce, provision `UserRole`, issue Bearer token (`auth_rate_limiter`) | Public (always exempt) |
| `GET` | `/auth/me` | Return authenticated user profile (`subject`, `email`, `name`, `picture`) | Bearer session required (all envs) |
| `POST` | `/auth/logout` | Revoke active `UserSession` in DB | Bearer session required (all envs) |
| `POST` | `/rulepacks/load` | Load/upsert YAML rule pack strictly within `backend/app/rules/` | Prod: Bearer session; Dev: open |
| `POST` | `/rulepacks/load-mapping` | Load cross-framework YAML mappings strictly within `backend/app/rules/` | Prod: Bearer session; Dev: open |
| `GET` | `/frameworks` | List loaded compliance frameworks with control counts | Prod: Bearer session; Dev: open |
| `GET` | `/frameworks/{code}/controls` | List controls for framework (`ISO27001`, `DPDP2023`) | Prod: Bearer session; Dev: open |
| `GET` | `/controls/{control_id}/mappings` | List cross-framework mappings for a control | Prod: Bearer session; Dev: open |
| `POST` | `/evidence/collect` | Collect repository (GitHub REST API or mock) evidence for a framework | Prod: Bearer session; Dev: open |
| `GET` | `/evidence` | List collected `Evidence` rows (optional `run_id`, `framework_code`) | Prod: Bearer session; Dev: open |
| `GET` | `/evidence/{evidence_id}` | Retrieve single `Evidence` record by ID | Prod: Bearer session; Dev: open |
| `POST` | `/evidence/upload` | Validate, hash, quarantine multipart document, and enqueue `ScanJob` (`upload_user_rate_limiter` + `upload_ip_rate_limiter`) | Bearer session required (all envs; `ADMIN` or `USER`) |
| `GET` | `/evidence/documents/{document_id}/scan-status` | Return sanitized upload, scan-job, and review status metadata | Bearer session required (all envs) + **`ADMIN` or document uploader** (`_authorize_document_access`) |
| `POST` | `/evidence/documents/{document_id}/scan` | Queue or retry an eligible scan job (`QUEUED` + optional dispatch; HTTP `202`) | Bearer session required (all envs) + **`ADMIN` or document uploader** (`_authorize_document_access`) |
| `POST` | `/checks/evaluate` | Evaluate evidence for `run_id`, compute `RiskScore`s, append checks to DB ledger | Prod: Bearer session; Dev: open |
| `GET` | `/checks` | List evaluated checks (optional `run_id`, `status`, `framework_code`) | Prod: Bearer session; Dev: open |
| `GET` | `/checks/{check_id}` | Fetch single check with optional `RiskScore` and `Approval` | Prod: Bearer session; Dev: open |
| `POST` | `/checks/{check_id}/approve` | Record human `approved` or `rejected` decision for a check and append to ledger | Prod: Bearer session; Dev: open |
| `GET` | `/reports/audit.csv` | Download 18-column CSV report for `run_id` | Prod: Bearer session; Dev: open |
| `GET` | `/reports/audit.pdf` | Download ReportLab A4 PDF report for `run_id` | Prod: Bearer session; Dev: open |
| `GET` | `/dashboard` | Unified dashboard payload (`DashboardOut`) | Prod: Bearer session; Dev: open |
| `GET` | `/runs` | List collection/evaluation runs newest first | Prod: Bearer session; Dev: open |
| `GET` | `/drift` | Compare two runs (`run_a`, `run_b`) for control drift | Prod: Bearer session; Dev: open |
| `GET` | `/trust-score` | Return composite Trust Score (`0–100`), grade, and breakdown | Prod: Bearer session; Dev: open |
| `POST` | `/ledger/append` | Append custom payload entry to authoritative `ledger_entries` | Prod: Bearer session; Dev: open |
| `GET` | `/ledger` | List ledger entry metadata (hashes, `seq`, `merkle_root`; payload bodies omitted) | Prod: Bearer session; Dev: open |
| `GET` | `/ledger/verify` | Verify hash chaining and binary Merkle roots across authoritative ledger | Prod: Bearer session; Dev: open |
| `POST` | `/ledger/tamper/{seq}` | **Development-only demo** forging disk `leaf_hash` to prove `verify()` catches tampering | Dev-only (`403` when `AUDITPULSE_ENVIRONMENT=production`) |
| `GET` | `/admin/diagnostics/storage` | **Temporary diagnostic endpoint** reporting safe Supabase S3 config presence and `HEAD` probe result (no secrets) | Bearer session + **`ADMIN` role required (`403` for `USER`)** |

### Internal Runner Endpoints (GitHub Actions Only)
| Method | Route | Purpose | Auth & Authorization Requirement |
|---|---|---|---|
| `POST` | `/internal/scans/claim` | Atomically claims one eligible `QUEUED` or due `RETRY_WAIT` `ScanJob` (`claim_stmt`), issuing `claim_token` and scoped presigned GET URL. *(Normal claim is atomic; see Section 14 for baseline `9df6e5a`'s non-atomic expired-lease recovery limitation and unmerged separate local fix.)* | Exempt from `SessionAuthMiddleware`; requires HMAC-SHA256 (`method_tag="CLAIM"`), timestamp skew check, `ScanRunnerNonce` replay defense, and `64 KiB` body cap |
| `POST` | `/internal/scans/callback` | Deliver `CLEAN`/`INFECTED`/`ERROR` scan verdict from runner; transitions document to `PENDING_REVIEW`, `INFECTED`, or `SCAN_ERROR` and enqueues ledger outbox | Exempt from `SessionAuthMiddleware`; requires HMAC-SHA256 (`method_tag="CALLBACK"`), timestamp skew check, `ScanRunnerNonce`, single-use `claim_token`, active lease check, and SHA-256 verification |

---

## 10. Testing

### Isolated Test Database Requirement
`backend/tests/conftest.py` executes `Base.metadata.drop_all` and `Base.metadata.create_all` against `settings.database_url`. If `backend/.env` sets a PostgreSQL/Supabase URL, **always override `AUDITPULSE_DATABASE_URL` to a disposable local SQLite database and set `AUDITPULSE_ENVIRONMENT=development`** before running `pytest` so tests never touch production data.

### Backend Tests (`backend/`)
23 test modules (`test_*.py`) exist under `backend/tests/`. Latest full isolated SQLite regression executed on clean baseline `9df6e5a`: **169 passed, 2 skipped, 0 failed, 0 errors** in **84.77 seconds** with **76% statement coverage** (`4,118` statements, `998` missed):
```powershell
# Windows (PowerShell):
cd backend
$env:AUDITPULSE_ENVIRONMENT = "development"
$env:AUDITPULSE_DATABASE_URL = "sqlite+aiosqlite:///./data/test_isolated.db"
.\.venv\Scripts\python.exe -m pytest -v --tb=short
```
```bash
# macOS / Linux:
cd backend
AUDITPULSE_ENVIRONMENT=development AUDITPULSE_DATABASE_URL="sqlite+aiosqlite:///./data/test_isolated.db" pytest -v --tb=short
```
*(Notes: `test_live_clamd_integration_if_available` skips automatically unless a live ClamAV daemon answers `PING` on `127.0.0.1:3310`; `test_symlink_escape_rejected` skips on Windows without Developer Mode/elevated symlink privileges.)*

### Frontend Tests & Build (`frontend/`)
Latest full Vitest and production build verification executed on clean baseline `9df6e5a`:
- **Frontend Tests (`npm test` / `vitest run`):** **13 test files**, **39 passed**, **0 failed**, **0 skipped** in **19.53 seconds**.
- **Production Build (`npm run build` / `tsc && vite build`):** TypeScript compilation **passed**, Vite build **passed**, **1,635 modules transformed**, build duration **3.10 seconds**.

```bash
cd frontend
npm test
npm run build
```

---

## 11. Benchmarking

Methodology and measured results are stored in [docs/BENCHMARKS.md](docs/BENCHMARKS.md), generated by [scripts/run_benchmarks.py](scripts/run_benchmarks.py) against isolated temporary SQLite databases and temporary JSONL ledger files:
```powershell
# From repository root:
.\backend\.venv\Scripts\python.exe scripts/run_benchmarks.py
```

### Currently Measured Benchmarks (`2026-12-14T08:28:25+00:00`, Python `3.12.10`, SQLite + `Ledger` JSONL MMR cache, Mock Mode)
*(These are legacy M0 SQLite/JSONL mock benchmarks and do not represent M1–M3 production PostgreSQL, S3 storage, or ClamAV latency.)*
- **Ledger Append (`n=1000`):** `0.0391s` (`25,591 entries/sec`)
- **Ledger Verify (`n=1000`):** `0.522s` (`1,916 entries/sec`)
- **Evidence Collection (`mock`, `n=6`):** `0.0283s` (`212 controls/sec`)
- **Full Pipeline (`collect->evaluate->report->CSV->PDF`, `n=1`):** `0.0972s` (`10.3 runs/sec`)
- **PDF Generation (`n=10`):** `0.0577s` (`173 PDFs/sec`)

### Outstanding Benchmarks (Not Yet Measured)
- M2 streaming upload validation and SHA-256 hashing across `1–10 MiB` files.
- `SupabaseStorageBackend` S3 `put_stream`, `generate_signed_download_url`, and runner fetch latency.
- PostgreSQL `LedgerEntryRecord` + `LedgerOutbox` append/reconcile/verify throughput vs local JSONL cache.
- End-to-end GitHub Actions ClamAV scan workflow latency (`workflow_dispatch` startup + `freshclam` + `clamd` `zINSTREAM` + signed callback).

---

## 12. Security

Controls implemented in baseline `9df6e5a` (designed fail-closed; subject to ongoing review and production verification):
- **Authentication & Fail-Closed Production Guards:** Non-development startup requires `AUDITPULSE_GOOGLE_CLIENT_ID` and a >=32-byte `AUDITPULSE_SESSION_SECRET`; `/docs`, `/redoc`, and `/openapi.json` return `404`; unhandled `500` responses sanitize tracebacks and scrub tokens/keys from server logs.
- **RBAC & Object Ownership:** DB-backed `UserRole` (`ADMIN`/`USER`) prevents client-header spoofing; `USER` callers are restricted to viewing or retrying only documents where `uploaded_by_subject == principal.subject`.
- **Upload Validation:** Streaming reads cap payloads at `10 MiB`; path traversal and control bytes are rejected; MIME claims are checked against binary magic bytes (`%PDF-`, PNG, JPEG, ZIP `PK`) and DOCX XML bounds (`<!DOCTYPE`/`<!ENTITY` disallowed, entry/uncompressed/compression-ratio limits); per-user (`20/min`) and per-IP (`30/min`) rate limiters throttle uploads.
- **Private Quarantine Storage:** Uploads use opaque keys (`quarantine/YYYY/MM/<uuid>`), canonical key validation prevents path escape, permanent storage keys remain on Render, and no file download endpoint is exposed to users.
- **Signed Callbacks & Replay Protection:** Runner `/internal/scans/*` endpoints enforce `64 KiB` body caps, HMAC-SHA256 signatures using `AUDITPULSE_SCAN_CALLBACK_SECRET`, `300s` clock-skew bounds, DB-persisted single-use `ScanRunnerNonce` consumption, and single-use `claim_token_digest` values. Scoped presigned GET URLs expire within `scan_job_lease_seconds` and have query parameters scrubbed by `redact_signed_url()` in logs and diagnostics.
- **SHA-256 Integrity & Merkle Ledger:** Uploaded bytes are SHA-256 hashed on ingest and verified by the scanner prior to `clamd` inspection and callback acceptance; PostgreSQL triggers (`ensure_m4_integrity_constraints`) and SQLAlchemy ORM listeners protect `ledger_entries` against mutation while transactional `ledger_outbox` maintains atomic DB-to-ledger ordering.
- **Fail-Closed Lifecycle:** `CLEAN` documents pause at `PENDING_REVIEW` (`evidence_id=None`), while `INFECTED` and `ERROR` documents remain quarantined (`INFECTED`/`SCAN_ERROR`). Neither upload nor scanning can create `Evidence(status="present")` or modify Trust Scores.

---

## 13. Deployment

### Intended Cloud Topology (Placeholders Only)
1. **Supabase Free (PostgreSQL + Private Storage):**
   - **Database:** Set `AUDITPULSE_DATABASE_URL=postgresql+asyncpg://<USER>:<PASSWORD>@<POOLER_HOST>:5432/postgres` (Session Pooler; `.supabase.co` and `.supabase.com` automatically apply `ssl="require"`). Schema initialization runs via `init_db()`.
   - **Private Storage:** Create a private bucket and S3 access keys; set `AUDITPULSE_STORAGE_BACKEND=supabase`, `AUDITPULSE_SUPABASE_STORAGE_ENDPOINT`, `AUDITPULSE_SUPABASE_STORAGE_BUCKET_NAME`, `AUDITPULSE_SUPABASE_STORAGE_REGION`, `AUDITPULSE_SUPABASE_STORAGE_ACCESS_KEY_ID`, and `AUDITPULSE_SUPABASE_STORAGE_SECRET_ACCESS_KEY` on Render only.
2. **Render Free (Single-Worker FastAPI Backend):**
   - Root/start: `backend/`, `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
   - Set `AUDITPULSE_ENVIRONMENT=production`, database URL, `AUDITPULSE_GOOGLE_CLIENT_ID`, `AUDITPULSE_SESSION_SECRET`, `AUDITPULSE_CORS_ORIGINS=["https://<YOUR_VERCEL_DOMAIN>"]`, optional `AUDITPULSE_ADMIN_BOOTSTRAP_EMAIL`, Supabase Storage variables, `AUDITPULSE_SCAN_DISPATCH_ENABLED=true`, `AUDITPULSE_GITHUB_ACTIONS_REPO=<OWNER>/<REPO>`, `AUDITPULSE_GITHUB_ACTIONS_TOKEN=<PAT>`, and `AUDITPULSE_SCAN_CALLBACK_SECRET=<32+_BYTE_SECRET>`.
3. **Vercel (React Frontend):**
   - Root Directory: `frontend`, Framework Preset: `Vite`, Build Command: `npm run build`, Output Directory: `dist`.
   - Set `VITE_API_URL=https://<YOUR_RENDER_DOMAIN>` and `VITE_GOOGLE_CLIENT_ID=<YOUR_GOOGLE_OAUTH_CLIENT_ID>`.
4. **GitHub Actions ([.github/workflows/clamav-scan.yml](.github/workflows/clamav-scan.yml)):**
   - Set repository secrets `AUDITPULSE_API_URL=https://<YOUR_RENDER_DOMAIN>` and `AUDITPULSE_SCAN_CALLBACK_SECRET=<MATCHING_SECRET>`.

*Verification notice:* This section describes intended architecture from baseline `9df6e5a`; live automated production scanning (`AUDITPULSE_SCAN_DISPATCH_ENABLED=true` with matching Render/GitHub secrets, end-to-end runner completion, and Vercel Google auth parity) has not been verified complete on baseline `9df6e5a`. *(Docker Compose files in [docker-compose.yml](docker-compose.yml) are also unverified at runtime.)*

---

## 14. Known Limitations

1. **M4 Evidence Review & Promotion Excluded:** M4 (`evidence_reviews` routes, review queue, and promoting `CLEAN` documents into `Evidence(status="present")`) is excluded from `9df6e5a`. `CLEAN` uploads stop at `PENDING_REVIEW` (`evidence_id=None`) and do not update `document`-kind compliance checks or Trust Scores.
2. **Expired `RUNNING` Lease Recovery Limitation in Baseline `9df6e5a`:** In baseline `9df6e5a`, normal `POST /internal/scans/claim` requests atomically claim only `QUEUED` or due `RETRY_WAIT` jobs (`claim_stmt`). Expired `RUNNING` lease recovery (`reclaim_abandoned_jobs()`) is **non-atomic** (unlocked `SELECT` without `FOR UPDATE SKIP LOCKED`), is **not** automatically triggered from `GET /evidence/documents/{id}/scan-status`, `POST /evidence/documents/{id}/scan`, or a background sweeper, and reschedules `RETRY_WAIT` `available_at` `5–300s` into the future during `claim`, leaving a recovered job ineligible within that same request. A separate local recovery fix exists outside `9df6e5a`, but has **not** been transferred, merged, or deployed.
3. **Automated Scan Dispatch Disabled by Default:** `AUDITPULSE_SCAN_DISPATCH_ENABLED` defaults to `false`; automatic GitHub Actions workflow dispatch requires explicit activation alongside matching Render and GitHub secrets.
4. **Temporary Admin Diagnostic Endpoint:** `GET /admin/diagnostics/storage` is a temporary ADMIN-only endpoint for verifying Supabase S3 readiness and should be retired after production verification.
5. **Legacy JSONL Boot Importer Caution:** If `ledger_entries` is empty at boot, `import_legacy_jsonl_if_db_empty()` imports a valid `backend/data/ledger.jsonl` if present; ensure no synthetic/test `ledger.jsonl` exists in `backend/data/` before booting against an empty production database.
6. **No GitHub Webhook Listener:** Repository evidence collection runs on demand (`POST /evidence/collect`); GitHub webhook ingestion (`X-Hub-Signature-256`) is not implemented.
7. **Unverified Docker Runtime & Windows Symlink Privilege Test:** `docker compose up --build` is untested at runtime; Windows symlink security tests require Developer Mode / elevated privileges.

---

## 15. Roadmap

- **Implemented in Clean Baseline `9df6e5a` (M1–M3):**
  - **M1:** Google OAuth + HMAC sessions + DB-backed `ADMIN`/`USER` RBAC + document ownership authorization.
  - **M2:** Streaming manual document upload validation, SHA-256 duplicate detection, private quarantine storage (`local`, `r2`, `supabase`), and React `ManualUploadModal`.
  - **M3:** `ScanJob` queue, isolated GitHub Actions ClamAV scanning, HMAC-signed claim/callback + nonce replay defense, scoped presigned GET URLs, `PENDING_REVIEW` non-promotion gate, and DB-backed ledger + transactional `ledger_outbox`.
- **Planned / Future Work (Excluded from Prototype `9df6e5a`):**
  - **M3 Recovery Hardening:** Review, transfer, merge, and deploy the separate local expired-lease recovery fix (atomic conditional `UPDATE`, `FOR UPDATE SKIP LOCKED`, immediate claimability on reclaim, `POST /scan` and `GET /scan-status` triggers) and retire temporary `GET /admin/diagnostics/storage`.
  - **M4:** Admin Evidence Review & Controlled Promotion (review queue UI/API, immutable audit decisions, promoting verified documents into `Evidence(status="present")` and updating compliance scores).
  - **M5:** Signed GitHub webhooks (`X-Hub-Signature-256`), drift alerting, and additional YAML rule packs (SOC 2, HIPAA, NIST AI RMF).

---

## 16. Screenshots and Demo

No screenshots are committed to the repository yet. Recommended screenshots to capture from a verified running instance before final submission:
1. **Google Sign-In & Overview Dashboard** (`TrustGauge`, `RiskBars`, `LedgerCard`, `RunTable`).
2. **Evidence Center & Manual Upload Modal** (uploading a PDF for a `document` control, SHA-256 fingerprint, scan-status indicator).
3. **Evidence Ledger & Integrity Verification** (`LEDGER INTACT`, hash chain and Merkle root).
4. **Cross-Framework Mappings & Exported PDF Report** (`ISO27001` ↔ `DPDP2023`, ReportLab audit PDF).

See [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) — the 5-minute M1–M3 walkthrough script is prepared; screenshots and final video recording remain pending.

---

## 17. AI and Open-Source Disclosure

AuditPulse was developed with AI engineering assistance under human review and test verification. Tool roles and third-party dependency attributions are maintained in [docs/AI_TOOLS_DISCLOSURE.md](docs/AI_TOOLS_DISCLOSURE.md) and governed by [LICENSE](LICENSE). The M1–M3 disclosure document is prepared, with final team confirmation of unrecorded session/model details still pending.

---

## 18. License

Licensed under the [MIT License](LICENSE) — `Copyright (c) 2026 SARUKKESH-M (Team GLIMMER)`.
