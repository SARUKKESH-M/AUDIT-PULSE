# AuditPulse — System Architecture (Baseline `9df6e5a`)

**Document Scope:** Clean **M1–M3 prototype baseline** at Git commit `9df6e5a` (`Merge pull request #1 from SARUKKESH-M/deployment/m1-m3-supabase-diagnostic`), prepared for the **Unstop Round 2 — Engineer & Secure** evaluation.

> **Baseline Boundary Notice:** This document describes only components physically implemented in commit `9df6e5a` as verified directly in source code, ORM models, settings validators, and workflow definitions. Unmerged local changes (such as the separate expired-lease recovery fix) and future milestones (**M4** evidence review/promotion workflows and **M5** GitHub webhook listeners/additional rule packs) are explicitly excluded from implemented functionality and treated strictly as planned work.

---

## 1. System Overview

AuditPulse is a Continuous Governance, Risk, and Compliance (GRC) monitoring platform built around a four-stage operational loop:

1. **Declarative Policy & Control Modeling:** Compliance frameworks (`ISO27001`, `DPDP2023`) and cross-framework equivalences (`ONE PROOF, MANY LAWS`) are defined as YAML rule packs under `backend/app/rules/`.
2. **Automated & Manual Evidence Collection:** GitHub repository controls are harvested automatically via PyGithub (or deterministically in mock mode), while document-based evidence (`evidence_kind == "document"`) is ingested through an authenticated upload pipeline (`M2`) into private quarantine storage.
3. **Isolated Antivirus Verification (`M3`):** Uploaded documents are queued in `scan_jobs` and scanned out-of-process by an ephemeral GitHub Actions ClamAV runner over cryptographically signed, replay-protected endpoints and short-lived scoped download URLs before reaching `PENDING_REVIEW`.
4. **Risk Scoring, Human Sign-Off, and Tamper-Evident Ledger:** Automated repository evidence is evaluated into `pass`/`fail`/`error` compliance checks, scored (`likelihood × impact × 100`), reviewed via human check approvals, exported to CSV/PDF, and anchored in an append-only, hash-chained binary Merkle ledger (`ledger_entries` synchronized transactionally via `ledger_outbox`).

### Implemented Baseline Capabilities vs. Excluded Scope at `9df6e5a`

| Milestone | Scope at Commit `9df6e5a` | Key Architectural Boundary |
|---|---|---|
| **M0 Core GRC** | YAML rule packs, GitHub/mock collector, evaluator, risk scoring, check approvals, drift comparison, CSV/PDF export, dashboard | Evaluates collected `Evidence` records (`status="present"`) and records human `Approval` rows |
| **M1 Auth & RBAC** | Google Identity Services login, single-use login nonces, token replay prevention, HMAC Bearer sessions, DB-backed `ADMIN`/`USER` roles, document ownership checks | Server-authoritative `user_roles`; `USER` restricted to own uploads (`uploaded_by_subject`) |
| **M2 Manual Upload** | Streaming multipart upload (`<= 10 MiB`), extension/MIME/magic-byte/DOCX XML validation, SHA-256 duplicate flagging, private quarantine storage, React `ManualUploadModal` | Persists `EvidenceDocument` in quarantine (`evidence_id=None`); no public file download route |
| **M3 Antivirus Scanning** | Persistent `ScanJob` queue, GitHub `workflow_dispatch`, HMAC-signed `/internal/scans/claim` and `/internal/scans/callback`, `ScanRunnerNonce`, `ClamAVScanner` (`zINSTREAM`), scoped presigned GET URLs, `ledger_outbox` + `ledger_entries`, temporary `GET /admin/diagnostics/storage` | `CLEAN` stops at **`PENDING_REVIEW`** (`evidence_id=None`); does **not** promote into `Evidence(status="present")` |
| **M4 & M5 (Excluded)** | ORM table `evidence_reviews` and PostgreSQL/SQLite triggers exist in schema/migrations; review routes, promotion service logic, review UI, and webhook listeners are **excluded** | Manual document uploads do **not** update Trust Scores or `document` control checks in `9df6e5a` |

---

## 2. Architecture Design Principles

AuditPulse enforces seven structural engineering principles across the M1–M3 codebase:

1. **Fail-Closed Security Defaults:** Non-development startup (`AUDITPULSE_ENVIRONMENT` outside `development`/`dev`/`local`/`test`) fails closed if `AUDITPULSE_GOOGLE_CLIENT_ID` or a >=32-byte `AUDITPULSE_SESSION_SECRET` is missing, hides `/docs`, `/redoc`, and `/openapi.json` (`404`), sanitizes `500` responses, redacts credentials from logs, and requires verified `ScanVerdict` frames (`stream: OK\0` or `stream: <sig> FOUND\0`) in `ClamAVScanner` rather than treating ambiguous output as clean.
2. **Quarantine Before Trust:** Manually uploaded files never enter the active `evidence` table directly. Every upload writes to an opaque `quarantine/YYYY/MM/<uuid>` storage key with `evidence_id=None`, remaining isolated from compliance scoring even after a `CLEAN` verdict (`PENDING_REVIEW`).
3. **Least-Privilege Credential Separation:** Permanent Supabase S3 access keys stay exclusively on the backend server (Render) and are never distributed to GitHub Actions runners or browsers. Runners receive only a short-lived, single-object presigned `GET` URL bound to the job lease window.
4. **Server-Authoritative Identity & Ownership:** Client-supplied headers or form metadata are never trusted for identity or privilege. Roles resolve solely from `user_roles` using the verified Google `sub` claim, and document scan operations check `uploaded_by_subject == principal.subject` for non-`ADMIN` callers.
5. **Streaming Bounded Processing:** Both API upload ingestion (`_stream_to_temp_file` in `evidence_upload.py`) and scanner downloads (`_fetch_quarantined_object_from_signed_url` in `scripts/run_clamav_scan.py`) stream in `64 KiB` (`65,536` byte) chunks with a strict `10 MiB` (`10,485,760` byte) ceiling, while internal scanner endpoints enforce a `64 KiB` (`65,536` byte) body cap.
6. **Database-Authoritative Append-Only Auditability:** Domain mutations and `ledger_outbox` events commit atomically in the same SQL transaction, reconciling FIFO under advisory/async locks into `ledger_entries` protected by PostgreSQL triggers, SQLite triggers, and SQLAlchemy ORM event listeners.
7. **Dual-Environment Portability with Explicit Tradeoffs:** One codebase runs locally against SQLite + local disk storage for development/testing and in cloud deployment against Supabase PostgreSQL (Session/Transaction Pooler) + Supabase private S3 storage, with dialect-specific concurrency locks and pool settings isolated inside `database.py` and `storage.py`.

---

## 3. High-Level System Architecture

### Diagram A — High-Level Architecture (`9df6e5a`)

```mermaid
flowchart LR
    Browser["Browser Client (ADMIN or USER)"]
    Vercel["Vercel Hosting (Static React 18 + Vite SPA)"]
    OAuth["Google OAuth (Identity Services + Token Verification)"]
    Render["Render Backend (Single-Worker FastAPI + Auth/RBAC + API)"]

    subgraph SupaPG["Supabase PostgreSQL Database Boundary"]
        CoreDB[("Core Tables (Controls, Evidence, Docs, ScanJobs, Roles, Sessions)")]
        Outbox[("ledger_outbox (FIFO Outbox)")]
        Ledger[("ledger_entries (Authoritative Append-Only Ledger)")]
    end

    Storage[("Supabase Private Storage (S3 Quarantine Bucket)")]
    GHAPI["GitHub REST API (PyGithub Evidence + workflow_dispatch)"]
    GHA["GitHub Actions Runner (ubuntu-latest / run_clamav_scan.py)"]
    ClamAV["ClamAV Daemon (clamd Unix Socket /var/run/clamav/clamd.ctl)"]

    Browser -->|"HTTPS SPA Load"| Vercel
    Browser -->|"Google Sign-In Popup"| OAuth
    Vercel -->|"HTTPS REST + Multipart + Bearer Session"| Render
    Render -->|"Verify Google ID Token"| OAuth
    Render -->|"asyncpg SSL (Session / Transaction Pooler)"| CoreDB
    Render -->|"Atomic Stage Events in Same Tx"| Outbox
    Outbox -->|"FIFO Reconcile with Advisory Lock"| Ledger
    Render -->|"S3v4 Path-Style Put / Delete / Presigned GET"| Storage
    Render -->|"Collect Repo Artifacts / Dispatch job_id"| GHAPI
    GHAPI -.->|"workflow_dispatch Trigger"| GHA
    GHA -->|"HMAC-Signed CLAIM (POST /internal/scans/claim)"| Render
    Render -->|"Presigned GET URL + claim_token"| GHA
    GHA -->|"Stream Bytes + Verify Size & SHA-256"| Storage
    GHA -->|"Stream Bytes via zINSTREAM"| ClamAV
    GHA -->|"HMAC-Signed CALLBACK (POST /internal/scans/callback)"| Render
```

*Control & data flow summary:*
- **Browser ↔ Vercel ↔ Render:** Browser loads the static React SPA from Vercel, obtains a Google ID token via Google Identity Services (`VITE_GOOGLE_CLIENT_ID`), exchanges `{ id_token, nonce }` at `POST /auth/google` for an HMAC-signed Bearer session token (`sessionStorage`), and communicates directly with the FastAPI backend on Render over HTTPS with strict CORS allowlisting.
- **Render ↔ Supabase PostgreSQL:** All 17 ORM tables, including auth nonces/sessions, `user_roles`, `evidence_documents`, `scan_jobs`, `scan_runner_nonces`, `ledger_outbox`, and `ledger_entries`, reside inside PostgreSQL via SQLAlchemy async (`asyncpg`) with automatic `ssl="require"`.
- **Render ↔ Supabase Storage ↔ GitHub Actions ↔ ClamAV:** Upload bytes flow from Render into Supabase private S3 storage using server-only credentials. When scan dispatch triggers `.github/workflows/clamav-scan.yml`, the runner authenticates to Render with `AUDITPULSE_SCAN_CALLBACK_SECRET` HMAC headers (`CLAIM`), receives a time-limited presigned `GET` URL (`expires_in = scan_job_lease_seconds`), downloads and hashes the object directly from Supabase Storage, streams it to local `clamd`, and reports the verdict back to Render via HMAC-signed `CALLBACK`.

---

## 4. Technology Stack

| Layer / Domain | Technology / Package | Exact Verified Version / Constraint (`9df6e5a`) | Architectural Role |
|---|---|---|---|
| **Frontend Runtime** | React, React DOM | `^18.3.1` | Single-page compliance workspace UI (`App.tsx`, `AppShell`) |
| **Frontend Language & Build** | TypeScript, Vite | `typescript ^5.6.3`, `vite ^6.0.3`, `@vitejs/plugin-react ^4.3.4` | Strict typing, TSX compilation (`tsc`), production static bundle (`dist/`) |
| **UI Styling & Icons** | Tailwind CSS, PostCSS, Autoprefixer, `lucide-react` | `tailwindcss ^3.4.16`, `lucide-react ^0.468.0` | Design tokens (`tokens.ts`), dark executive UI primitives, icons |
| **Frontend Test Stack** | Vitest, Testing Library, jsdom | `vitest 2.1.8`, `@testing-library/react ^16.1.0`, `jsdom ^25.0.1` | 13 component/integration test suites (`frontend/src/components/tests/`) |
| **Backend Runtime** | Python | `3.12` target (verified `3.12.10` in `.venv`; `3.12` in GHA) | Async API execution and isolated runner runtime |
| **Web Framework & ASGI** | FastAPI, Uvicorn | `fastapi==0.115.6`, `uvicorn[standard]==0.34.0` | Async REST/multipart routes, ASGI auth & security header middleware |
| **Data Validation & Config** | Pydantic, Pydantic Settings, `python-dotenv` | `pydantic==2.10.4`, `pydantic-settings==2.7.0`, `python-dotenv==1.0.1` | Strict schema validation, `AUDITPULSE_*` env config & prod guards |
| **ORM & Database Drivers** | SQLAlchemy (async), `asyncpg`, `aiosqlite` | `sqlalchemy==2.0.36`, `asyncpg==0.30.0`, `aiosqlite==0.20.0` | Declarative 17-table schema, PostgreSQL pooler + SQLite dev engine |
| **Authentication** | `google-auth[requests]`, stdlib `hmac`/`hashlib`/`secrets` | `google-auth[requests]==2.63.5` | Server-side Google ID token verification (`aud`, `iss`, `nonce`) & sessions |
| **Storage Client** | `boto3`, stdlib `pathlib` | `boto3==1.35.99` | `SupabaseStorageBackend` (SigV4 path-style), `R2StorageBackend`, `LocalStorageBackend` |
| **HTTP, GitHub, YAML, PDF** | `httpx`, `PyGithub`, `PyYAML`, `reportlab`, `python-multipart` | `httpx==0.28.1`, `PyGithub==2.5.0`, `PyYAML==6.0.2`, `reportlab==4.2.5`, `python-multipart==0.0.20` | GHA dispatch/runner HTTP calls, repo evidence collection, rule parsing, PDF export, upload streaming |
| **Backend Test Stack** | `pytest`, `pytest-asyncio`, `pytest-cov` | `pytest==8.3.4`, `pytest-asyncio==0.25.0`, `pytest-cov==5.0.0` | 24 test modules (`backend/tests/test_*.py`) |
| **Antivirus Engine** | ClamAV (`clamav`, `clamav-daemon`) | Ubuntu APT packages + `freshclam` DB update in GHA | Out-of-process malware scanning via Unix socket `/var/run/clamav/clamd.ctl` (`zINSTREAM`) |

---

## 5. Frontend Architecture

The frontend (`frontend/src/`) is a client-side React 18 TypeScript SPA compiled by Vite into static assets (`dist/`).

### Structural Modules
- **API Client ([frontend/src/api.ts](../frontend/src/api.ts)):** Resolves the backend base URL from `VITE_API_URL` (defaulting to `http://localhost:8000` when undefined, or `/api` when explicitly empty string `""` for Nginx proxy builds). Attaches `Authorization: Bearer <token>` from `window.sessionStorage` (`auditpulse_session_token`). Critically, `apiFetch()` inspects `options?.body instanceof FormData` and omits `Content-Type: application/json` (ignoring caller Content-Type overrides) so the browser injects the multipart boundary automatically. Invalid `401` responses trigger `UnauthorizedError`, clearing `sessionStorage` and resetting application state cleanly.
- **Root State Container ([frontend/src/App.tsx](../frontend/src/App.tsx)):** Coordinates authentication state (`authenticated`, `currentUser`, `DemoAccessScreen`), active navigation key, `Dashboard` state loading (`getDashboard()`, `getChecks()`), collection triggers, and toast notifications.
- **Navigation Shell (`frontend/src/components/layout/`):** `AppShell`, `Sidebar`, `Topbar`, and `navigation.ts` expose 10 workspace/account views (`overview`, `audits`, `frameworks`, `mappings`, `evidence`, `ledger`, `risk`, `approvals`, `reports`, `settings`).
- **M2 Upload Components:**
  - `EvidenceCenterView.tsx` lists automated `Evidence` inventory rows and renders the **Upload Document** button (`FolderLock` view).
  - `ManualUploadModal.tsx` implements an accessible modal (`useDialogFocusTrap`) that loads frameworks and controls, filters strictly to controls where `evidence_kind === "document"`, enforces client-side validation matching the backend (`ALLOWED_MANUAL_UPLOAD_EXTENSIONS` and `MAX_MANUAL_UPLOAD_BYTES = 10 MiB`), submits multipart `FormData` via `uploadManualEvidence()`, displays the returned `document_id`, SHA-256 digest, duplicate warnings, and initial scan status, and supports manual polling via `getDocumentScanStatus()` without adding polling timers outside user action or upload feedback.
- **Local vs. Deployment Proxy Behavior:** `frontend/vite.config.ts` / Vercel serves the SPA directly against `VITE_API_URL`, whereas the Docker `frontend/nginx.conf` proxies `/api/` → `http://backend:8000/` for container-network setups.

---

## 6. Backend Architecture

The backend (`backend/app/`) uses a layered FastAPI monolith executing in a **single Uvicorn worker** inside `backend/app/main.py`:

- **Configuration Layer ([backend/app/core/config.py](../backend/app/core/config.py)):** `Settings(BaseSettings)` loads `AUDITPULSE_*` environment variables with `hide_input_in_errors=True` and `@model_validator` production guards checking secret length (`>= 32` bytes, `>= 8` unique bytes), HTTPS S3 endpoints without embedded credentials, non-`"auto"` Supabase region, and dispatch credential completeness when `scan_dispatch_enabled=True`.
- **Middleware Stack (registered in [backend/app/main.py](../backend/app/main.py)):**
  1. `SecurityHeadersMiddleware`: Injects `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin` on every HTTP response.
  2. `CORSMiddleware`: Enforces explicit `settings.cors_origins` allowlist (wildcard `"*"` rejected by `Settings`), `allow_methods=["GET", "POST", "OPTIONS"]`, `allow_headers=["Authorization", "Content-Type"]`, and `expose_headers=["Content-Disposition"]`.
  3. `SessionAuthMiddleware`: In non-development mode, returns `404` on `/docs`, `/docs/oauth2-redirect`, `/redoc`, and `/openapi.json`, bypasses Bearer auth only for `OPTIONS`, `GET /health`, `GET /auth/google/nonce`, `POST /auth/google`, and `POST /internal/scans/{claim,callback}`, and validates `Authorization: Bearer <token>` against DB-backed sessions for all other endpoints.
- **Exception Sanitization & Secret Redaction:** `unhandled_exception_handler` strips stack traces outside development (`500 Internal Server Error`) and `_redact_secrets()` scrubs GitHub PAT patterns (`gh[pousr]_*`, `github_pat_*`), `Bearer <token>` values, configured secrets, and signed URL query strings (`redact_signed_url()`) from exception logs and diagnostics.
- **FastAPI Lifespan Startup (`lifespan()`):**
  1. Fails closed outside development unless `google_client_id` and a strong `session_secret` exist.
  2. Executes `init_db()` (creating any missing tables and idempotently installing SQLite/PostgreSQL integrity triggers and constraints).
  3. Seeds sample YAML rule packs (`load_all_rulepacks()`) only if `frameworks` is empty.
  4. Runs `import_legacy_jsonl_if_db_empty()` (only if `ledger_entries` is empty and a valid local `ledger.jsonl` exists — requiring operators to avoid stray synthetic `ledger.jsonl` files on initial prod boot).
  5. Synchronizes derived cache (`reconstruct_ledger_from_db()`) and flushes any pending `ledger_outbox` rows (`reconcile_ledger_outbox()`).
  6. Closes cached ledger file handle cleanly on shutdown.
- **Service Layer (`backend/app/services/`):** Encapsulates pure/async domain logic (`auth_service.py`, `role_service.py`, `evidence_upload.py`, `storage.py`, `scan_jobs.py`, `antivirus_scanner.py`, `ledger_service.py`, `ledger_outbox.py`, `github_adapter.py`, `evaluator.py`, `risk.py`, `approval.py`, `exporter.py`, `drift_service.py`, `summary_service.py`, `report_service.py`, `rule_parser.py`, `control_mapper.py`).

---

## 7. Authentication and Authorization

### Authentication Flow (`auth_service.py`)
1. **Nonce Issuance (`GET /auth/google/nonce`):** Rate-limited per client IP (`nonce_rate_limiter`: `30 req / 60s`), resolves client IP safely only from `settings.trusted_proxy_cidrs` (`X-Forwarded-For`), creates a cryptographic `AuthNonce` row with UTC `expires_at` (`nonce_ttl_seconds`, default `300s`).
2. **Google ID Token Verification (`POST /auth/google`):** Rate-limited per client IP (`auth_rate_limiter`: `15 req / 60s`). Verifies the JWT via `google.oauth2.id_token.verify_oauth2_token` (`aud == AUDITPULSE_GOOGLE_CLIENT_ID`, issuer in `{"accounts.google.com", "https://accounts.google.com"}`, `email_verified=True`).
3. **Replay Protection:**
   - Login nonce is consumed atomically via conditional `UPDATE auth_nonces SET consumed = True ... WHERE nonce = :n AND consumed = False` checking `rowcount == 1`.
   - Token SHA-256 digest (`RedeemedGoogleToken.token_digest`) is inserted under a unique constraint, preventing token replay even within Google's token validity window.
4. **Session Issuance & Validation:** Issues an opaque Bearer token formatted with an HMAC-SHA256 signature (`session_id`, `subject`, `exp`) backed by a `UserSession` row (`session_ttl_seconds`, default `28,800s` / 8 hours). Every `authenticate_bearer_token()` call verifies the HMAC via `hmac.compare_digest`, checks UTC expiration, and queries `UserSession` to ensure `revoked == False`. `POST /auth/logout` revokes the active `UserSession`.

### Role-Based Access Control & Document Ownership (`role_service.py`, `main.py`)
- **Server-Authoritative Roles (`user_roles`):** Keyed by verified Google `subject` (`sub`), supporting strictly `("ADMIN", "USER")` (`ck_user_roles_valid_role`). Client headers (`X-User-Role`, `X-User-Subject`) are ignored.
- **First-Admin Bootstrap (`resolve_bootstrap_role()` & `ensure_user_role()`):** On first login for a `subject` lacking a `UserRole` record:
  - Only if `email_verified` is `True`, the normalized verified email matches `AUDITPULSE_ADMIN_BOOTSTRAP_EMAIL` (`hmac.compare_digest`), **and** `COUNT(user_roles WHERE role='ADMIN') == 0`, the new record receives `ADMIN` (`assigned_by="system:bootstrap"`).
  - Concurrent bootstrap races catch `IntegrityError` cleanly and return the persisted record; all other users receive `USER` (`assigned_by="system:default"`). If a user already logged in as `USER` prior to bootstrap configuration, `ensure_user_role()` returns their existing `USER` row rather than auto-promoting them.
- **Authorization Enforcement Matrix in Baseline `9df6e5a`:**

| Endpoint Group | Unauthenticated (Prod) | Unauthenticated (Dev) | `USER` (Own Doc) | `USER` (Other's Doc) | `ADMIN` |
|---|---|---|---|---|---|
| `GET /health`, `GET /auth/google/nonce`, `POST /auth/google` | Allow (Public) | Allow (Public) | Allow | Allow | Allow |
| `POST /internal/scans/{claim,callback}` | HMAC-SHA256 + `ScanRunnerNonce` required | HMAC-SHA256 + `ScanRunnerNonce` required | HMAC only (runner) | HMAC only (runner) | HMAC only (runner) |
| `GET /auth/me`, `POST /auth/logout`, `POST /evidence/upload` | `401` | **`401`** (explicit dependency) | Allow | N/A | Allow |
| `GET /evidence/documents/{id}/scan-status`, `POST /evidence/documents/{id}/scan` | `401` | **`401`** | Allow (`uploaded_by_subject == principal.subject`) | **`403`** | Allow (all docs) |
| `GET /admin/diagnostics/storage` | `401` | **`401`** | **`403`** | **`403`** | Allow |
| General GRC APIs (`/frameworks`, `/evidence/collect`, `/checks/*`, `/reports/*`, `/dashboard`, `/runs`, `/drift`, `/trust-score`, `/ledger/*`) | `401` (`SessionAuthMiddleware`) | Open (`SessionAuthMiddleware` skips in dev) | Allow | Allow | Allow |

> *Security boundary note:* In baseline `9df6e5a`, `POST /evidence/upload`, `GET /evidence/documents/{id}/scan-status`, `POST /evidence/documents/{id}/scan`, and `GET /admin/diagnostics/storage` enforce full auth/RBAC/ownership in all environments, whereas general M0 routes rely on `SessionAuthMiddleware` in production and do not differentiate `ADMIN` vs `USER` privileges (e.g., for `POST /checks/{id}/approve` or `GET /dashboard`).

---

## 8. Evidence Upload and Storage Architecture

### Diagram B — Evidence Upload Workflow (`9df6e5a`)

```mermaid
flowchart TD
    Req["POST /evidence/upload (Multipart + Bearer Token)"] --> Auth["1. Authenticate Principal & Rate Limit (20/min user, 30/min IP)"]
    Auth -->|"Invalid token / >limit"| Err401["Reject 401 / 429"]
    Auth --> Ctrl["2. Verify Control exists & evidence_kind == 'document'"]
    Ctrl -->|"Wrong kind / missing"| Err400["Reject 400"]
    Ctrl --> Meta["3. Sanitize Filename (no traversal/NUL) & Check Allowed Extension + Claimed MIME"]
    Meta -->|"Unsupported ext/MIME"| Err415a["Reject 415"]
    Meta --> Stream["4. Stream 64 KiB Chunks to Temp File + Incremental SHA-256 (Cap: 10 MiB, Non-Empty)"]
    Stream -->|"0 bytes / >10 MiB"| Err413["Reject 400 / 413"]
    Stream --> Magic["5. Content Inspection (Magic Bytes, DOCX ZIP/XML Anti-XXE/Bomb, Strict UTF-8/JSON/CSV)"]
    Magic -->|"Spoofed or malformed"| Err415b["Reject 415"]
    Magic --> Dup["6. Duplicate Query by (control_id, sha256_hash) -> Set duplicate_detected Flag"]
    Dup --> Store["7. Put Stream to Private Quarantine Storage (quarantine/YYYY/MM/<uuid>)"]
    Store --> DBTx["8. Insert EvidenceDocument (VALIDATING -> AWAITING_SCAN, review_status=NOT_READY, evidence_id=None) + QUEUED ScanJob + LedgerOutbox"]
    DBTx -->|"Failure after storage put"| Comp["Compensate: Delete Quarantine Object & Append compensation ledger on DB error"]
    DBTx --> Reconcile["9. Commit Tx -> Reconcile LedgerOutbox -> Optional GHA workflow_dispatch"]
    Reconcile --> Resp["10. Return HTTP 201 EvidenceUploadOut (doc_id, sha256, lifecycle_status, scan_job_id) -> Poll GET /scan-status"]
```

### Validation & Format Controls (`evidence_upload.py`)
- **Supported Extensions (`9` formats):** `.pdf`, `.docx`, `.txt`, `.md`, `.csv`, `.json`, `.png`, `.jpg`, `.jpeg` (mapped against strict allowed browser-claimed MIME sets `_ACCEPTED_CLAIMED_MIMES`).
- **Size & Streaming Caps:** `MAX_UPLOAD_BYTES = 10 * 1024 * 1024` (`10 MiB`), read incrementally in `UPLOAD_CHUNK_SIZE = 64 * 1024` (`64 KiB`) chunks into a temporary file, computing `hashlib.sha256` in a single streaming pass so full-file buffers are not held in memory.
- **Content Verification:**
  - `.pdf`: requires `%PDF-` magic header.
  - `.png`: requires `\x89PNG\r\n\x1a\n`.
  - `.jpg` / `.jpeg`: requires `\xff\xd8\xff`.
  - `.docx`: requires `PK\x03\x04`, valid ZIP archive with `<= 500` entries (`MAX_DOCX_ENTRIES`), `<= 50 MiB` total uncompressed bytes (`MAX_DOCX_UNCOMPRESSED_BYTES`), compression ratio `<= 50` for entries `> 1 MB`, `[Content_Types].xml` and `word/document.xml` each `<= 10 MiB` (`MAX_DOCX_XML_MEMBER_BYTES`), explicit rejection of `<!DOCTYPE` or `<!ENTITY` (XXE defense), and well-formed `ElementTree.fromstring` XML parsing.
  - `.txt`, `.md`, `.json`, `.csv`: strict incremental UTF-8 decode rejecting NUL and disallowed binary control bytes (`0x00–0x08`, `0x0B`, `0x0C`, `0x0E–0x1F`, `0x7F`), non-empty text, `json.loads` validation for `.json`, and `csv.reader` non-empty structural validation for `.csv`.
- **Duplicate Handling:** Queries existing non-rejected `EvidenceDocument` rows matching `(control_id, sha256_hash)`, surfacing `duplicate_detected=True` and `duplicate_of` metadata while preserving a distinct `EvidenceDocument` record and storage key so independent runs retain auditable provenance.

### Storage Backends (`storage.py`)
All storage backends implement the `DocumentStorage` protocol (`put_stream`, `open_stream`, `delete_object`, `object_exists`) using opaque keys generated by `generate_quarantine_storage_key()` (`quarantine/YYYY/MM/<uuid4>` validated by `validate_storage_key()` against traversal/control chars):
- **`SupabaseStorageBackend` (production):** Inherits `_S3CompatibleStorageBackend` (`boto3` S3v4 signing), enforces `addressing_style="path"`, requires an explicit Supabase project region (`"auto"` rejected), and provides `generate_signed_download_url(storage_key, expires_in)` for runner claims.
- **`R2StorageBackend` (optional S3 fallback):** Shared S3v4 backend supporting Cloudflare R2 (`region_name="auto"` default) and presigned GET URLs.
- **`LocalStorageBackend` (dev/test):** Canonical containment under `backend/data/quarantine/` checking symlink ancestor containment (`_ensure_no_symlink_components()`).

---

## 9. Antivirus Scanning Architecture (M3)

### Diagram C — M3 Antivirus Workflow (`9df6e5a`)

```mermaid
sequenceDiagram
    autonumber
    actor User as Authenticated User / Retry
    participant API as FastAPI Backend (Render)
    participant DB as Supabase PostgreSQL
    participant GHA as GitHub Actions (clamav-scan.yml)
    participant S3 as Supabase Private Storage
    participant Clam as ClamAV Daemon (clamd)

    User->>API: POST /evidence/upload (or POST /evidence/documents/{id}/scan)
    API->>DB: Create ScanJob (status=QUEUED, attempt=0) & EvidenceDocument (AWAITING_SCAN)
    API->>GHA: POST /actions/workflows/clamav-scan.yml/dispatches (inputs: job_id)
    Note over API,GHA: Only when AUDITPULSE_SCAN_DISPATCH_ENABLED=true; failure leaves dispatch_status="dispatch_failed"

    GHA->>GHA: apt install clamav clamav-daemon + freshclam + start clamd.ctl
    GHA->>API: POST /internal/scans/claim (X-AuditPulse-{Timestamp,Nonce,Signature}: CLAIM)
    API->>DB: Verify HMAC, clock skew (300s), consume ScanRunnerNonce
    API->>DB: Conditional UPDATE ScanJob -> RUNNING (claim_token_digest, 120s lease) & Doc -> SCANNING
    API->>S3: Generate scoped presigned GET URL (ExpiresIn = lease_seconds)
    API-->>GHA: 200 OK { job_id, document_id, sha256_hash, file_size_bytes, claim_token, download_url }

    GHA->>S3: Stream GET download_url (follow_redirects=False, <=10 MiB, verify exact size & SHA-256)
    S3-->>GHA: Raw document bytes
    GHA->>Clam: Connect Unix socket /var/run/clamav/clamd.ctl -> zINSTREAM (64 KiB frames)
    Clam-->>GHA: Null-terminated reply ("stream: OK\0" / "stream: <sig> FOUND\0" / error)

    GHA->>API: POST /internal/scans/callback (HMAC: CALLBACK + claim_token + verdict)
    API->>DB: Verify HMAC, nonce, claim_token_digest, active lease, matching sha256_hash
    alt verdict == CLEAN
        API->>DB: Doc: SCANNING -> CLEAN -> PENDING_REVIEW (evidence_id=None); Job -> SUCCEEDED; Stage CLEAN + REVIEW outbox
    else verdict == INFECTED
        API->>DB: Doc: INFECTED (quarantined, evidence_id=None); Job -> FAILED; Stage INFECTED outbox
    else verdict == ERROR
        API->>DB: Doc: SCAN_ERROR (evidence_id=None); Job -> RETRY_WAIT (backoff 5-300s) or FAILED; Stage ERROR outbox
    end
    API->>DB: Commit Tx & Reconcile LedgerOutbox FIFO -> ledger_entries
    API-->>GHA: 200 OK { accepted: true, promoted: false }
```

### Key Implementation Mechanics & Behavioral Guarantees
- **ClamAV Wire Protocol (`antivirus_scanner.py`):** Streams chunks prefixed by 4-byte big-endian uint32 lengths (`struct.pack("!I", len(chunk))`), terminated by `struct.pack("!I", 0)`. `parse_clamd_response()` reads up to `4,096` bytes, requires a null byte terminator (`\x00`), requires strict UTF-8, and accepts **only** exact `"stream: OK"` as `CLEAN` or `"stream: <sig> FOUND"` (non-empty sanitized signature) as `INFECTED`. Any EOF truncation, socket timeout (`30s` scan, `5s` connect), unrecognized reply, or 0-byte payload maps fail-closed to `ScanVerdict.ERROR`.
- **Single Active Job Guarantee:** A partial unique index (`uq_scan_jobs_active_document`) on `scan_jobs(document_id)` where `status IN ('QUEUED', 'RUNNING', 'RETRY_WAIT')` ensures at most one active scan job per document in both SQLite and PostgreSQL.
- **M3 Quarantine Boundary (`PENDING_REVIEW`):** On `ScanVerdict.CLEAN`, `process_runner_scan_callback()` transitions `EvidenceDocument` through `SCANNING -> CLEAN -> PENDING_REVIEW`, sets `review_status = "PENDING_REVIEW"`, clears `claim_token_digest`, marks `ScanJob.status = "SUCCEEDED"`, and leaves `evidence_id = None`. **No M3 path inserts into `evidence` or recalculates checks/Trust Scores.**
- **Workflow vs. Scan Outcome Distinction:** In `scripts/run_clamav_scan.py`, `main()` returns exit code `0` both when no queued job is returned (`HTTP 404`, `"No eligible quarantined scan job..."`) and after delivering an `INFECTED` or `ERROR` callback (`HTTP 200` from `/internal/scans/callback`). Therefore, a green GitHub Actions run (`completed / success`) proves only runner execution finished, **not** that a file passed virus scanning.

---

## 10. Database Architecture

### Engine & Pool Configuration (`database.py`)
`build_async_engine_config()` inspects `AUDITPULSE_DATABASE_URL`:
- **PostgreSQL / Supabase:** Normalizes `postgres://` and `postgresql://` schemes to `postgresql+asyncpg://`. Applies `ssl="require"` automatically whenever `sslmode`/`ssl` query flags request verification **or** when the hostname ends with `.supabase.co` or `.supabase.com` (covering both direct DB hosts and `*.pooler.supabase.com` Session Pooler port `5432`). When `port == 6543` or `pgbouncer=true` (Transaction Pooler), sets `connect_args["statement_cache_size"] = 0` to prevent prepared statement collisions. Configures `pool_pre_ping=True`, `pool_size=5`, `max_overflow=5`.
- **SQLite (local/test):** Uses `sqlite+aiosqlite://` with `timeout=30` and attaches a synchronous connect listener running `PRAGMA foreign_keys=ON` so `ON DELETE RESTRICT` / `CASCADE` semantics are enforced locally.

### Schema Catalog — All 17 ORM Tables (`backend/app/models/db.py` at `9df6e5a`)

| Table Name | ORM Class | Responsibility | Key Constraints & Indexes |
|---|---|---|---|
| `frameworks` | `Framework` | Compliance frameworks (`ISO27001`, `DPDP2023`) | `code` unique |
| `controls` | `Control` | Control specs (`evidence_kind`, `evidence_spec` JSON, criticality) | `uq_control_framework_code(framework_id, code)` |
| `control_mappings` | `ControlMapping` | Cross-framework similarity links | FKs to `controls.id` |
| `evidence` | `Evidence` | Collected automated proof artifacts (`status`: present/missing/error) | `ix_evidence_control`, `ix_evidence_run` |
| `checks` | `Check` | Evaluated control pass/fail/error linked to `evidence_id` and `ledger_seq` | `uq_checks_run_control(run_id, control_id)` |
| `risk_scores` | `RiskScore` | Likelihood × impact score, severity level, SLA due date | FK `checks.id ON DELETE CASCADE` |
| `approvals` | `Approval` | Human `approved`/`rejected` check decisions (`ledger_seq`) | FK `checks.id ON DELETE CASCADE` |
| `user_sessions` | `UserSession` | Active/revoked HMAC application sessions | `session_id` unique indexed |
| `auth_nonces` | `AuthNonce` | Single-use Google Sign-In nonces (`expires_at`, `consumed`) | `nonce` unique indexed |
| `redeemed_google_tokens` | `RedeemedGoogleToken` | SHA-256 digests of already-redeemed Google ID tokens | `token_digest` unique indexed |
| `user_roles` | `UserRole` | Server-authoritative `ADMIN` / `USER` assignments | `subject` unique; `ck_user_roles_valid_role` |
| `evidence_documents` | `EvidenceDocument` | Manual uploaded document quarantine metadata, hashes, scan & review states | `storage_key` unique; indexes on `sha256_hash`, `control_id`, `run_id`, `lifecycle_status`, `uploaded_by_subject`; `ck_evidence_documents_backend` (`local`, `r2`, `supabase`); lifecycle/outcome/review checks |
| `scan_jobs` | `ScanJob` | Persistent antivirus job queue, attempts, worker lease, token digest | Partial unique `uq_scan_jobs_active_document`; `ix_scan_jobs_status_available`, `ix_scan_jobs_lease`; status/attempt checks |
| `scan_runner_nonces` | `ScanRunnerNonce` | Replay-defense store for runner `CLAIM`/`CALLBACK` requests | `nonce` unique indexed |
| `evidence_reviews` | `EvidenceReview` | *Pre-provisioned M4 schema table* (no M4 routes/services active in `9df6e5a`) | `ON DELETE RESTRICT` FKs + DB/ORM immutability triggers (`ensure_m4_integrity_constraints`) |
| `ledger_outbox` | `LedgerOutbox` | Transactional FIFO staging table guaranteeing DB-to-ledger ordering | `idempotency_key` unique; `ix_ledger_outbox_status_id` (`status`, `id`); `ck_ledger_outbox_status` |
| `ledger_entries` | `LedgerEntryRecord` | Authoritative append-only cryptographic audit ledger rows | `seq >= 0` PK; `leaf_hash` unique; `outbox_key` unique; DB triggers block `UPDATE`/`DELETE`/`TRUNCATE` |

### Startup Idempotent Hardening (`init_db()` & `ensure_m4_integrity_constraints()`)
Running under advisory lock `_PG_MIGRATION_LOCK_KEY = 724910384719203` on PostgreSQL (wrapped in per-step savepoints `_run_pg_ddl_safe` so privilege errors degrade to ORM protections safely), `init_db()` calls `Base.metadata.create_all` and `ensure_m4_integrity_constraints()`:
- Installs PL/pgSQL functions & triggers (`trg_ledger_entries_immutable` on `UPDATE OR DELETE`, `trg_ledger_entries_no_truncate` on `TRUNCATE`, plus `evidence_reviews` and `evidence_documents` delete/update protections) and corresponding SQLite triggers.
- Runs `ensure_postgres_storage_backend_constraint()`, upgrading `ck_evidence_documents_backend` idempotently so `'supabase'` is permitted alongside `'local'` and `'r2'`.

---

## 11. Evidence Integrity and Audit Ledger

### Diagram D — Database Boundary & Authoritative Ledger Synchronization (`9df6e5a`)

```mermaid
flowchart LR
    Service["Backend Services (upload, scan_jobs, evaluator, approval)"]

    subgraph PG["Supabase PostgreSQL Boundary (or SQLite Dev DB)"]
        Domain[("Domain Tables (evidence_documents, scan_jobs, checks, approvals)")]
        Outbox[("ledger_outbox (status: PENDING -> PUBLISHED, idempotency_key)")]
        LedgerTbl[("ledger_entries (Authoritative Append-Only DB Ledger, seq PK)")]
        Triggers["Immutability Guards (PG Triggers: BEFORE UPDATE/DELETE/TRUNCATE + ORM Listeners)"]
    end

    Cache[("backend/data/ledger.jsonl (Derived Local JSONL Cache + MMR Peak Accumulator)")]

    Service -->|"1. Atomic Single Tx: Domain Mutation + Outbox Stage"| Domain
    Service -->|"1. Same Tx (sanitize_ledger_payload)"| Outbox
    Service -->|"2. Post-Commit FIFO Reconcile (pg_advisory_xact_lock / AsyncLock)"| Outbox
    Outbox -->|"3. Ordered Hash Chain + Merkle Root (append_db_ledger_entry)"| LedgerTbl
    LedgerTbl -.->|"Enforced Read/Append Only"| Triggers
    LedgerTbl -->|"4. Best-Effort Post-Commit Mirror & Boot Reconstruct"| Cache
```

### Relationship Between `ledger_outbox`, `ledger_entries`, and `ledger.jsonl`
1. **Atomic Staging (`ledger_outbox`):** Services (`upload_manual_evidence`, `claim_scan_job_for_runner`, `process_runner_scan_callback`, `reclaim_abandoned_jobs`) stage sanitized event payloads into `ledger_outbox` via `enqueue_outbox_event()` inside the same SQL transaction as the domain mutation (`EvidenceDocument` / `ScanJob` updates). Sensitive fields (`storage_key`, `uploaded_by_email`, `raw_bytes`) are stripped by `sanitize_ledger_payload()`, and a deterministic `idempotency_key` (e.g., `evidence_upload:doc:<id>` or `evidence_scan_clean:job:<id>:attempt:<n>`) prevents duplicate staging.
2. **Serialized FIFO Publication (`ledger_entries`):** After the domain commit succeeds, `reconcile_ledger_outbox()` acquires `pg_advisory_xact_lock(_PG_OUTBOX_ADVISORY_LOCK_KEY)` (or `_SQLITE_OUTBOX_LOCK`), reads `PENDING` rows ordered strictly by `LedgerOutbox.id ASC`, verifies/reuses any prior entry sharing `outbox_key`, or calls `append_db_ledger_entry()` inside a nested savepoint. If any event fails, reconciliation halts immediately (`halted_on_failure = True`) to preserve strict FIFO sequence ordering; leftover pending rows retry automatically on subsequent reconciliations or FastAPI boot.
3. **Direct Database Appends (Evaluations, Approvals, Custom Append):** `evaluate_evidence()`, `approve_check()`, and `POST /ledger/append` call `append_db_ledger_entry()` directly under `pg_advisory_xact_lock(_PG_LEDGER_ADVISORY_LOCK_KEY)` (or `_SQLITE_LEDGER_APPEND_LOCK`), computing monotonic `seq`, hash links, and `_merkle_root()` atomically inside `ledger_entries`.
4. **Derived Local Cache (`backend/data/ledger.jsonl`):** Mirrored post-commit (`ledger.mirror_entry()`). On Render's ephemeral disk (or cache loss/mismatch), `reconstruct_ledger_from_db()` rebuilds `ledger.jsonl` deterministically from `ledger_entries`. On boot, if `ledger_entries` is completely empty, `import_legacy_jsonl_if_db_empty()` imports an intact `backend/data/ledger.jsonl` if present.

### Cryptographic Construction (`core/ledger.py`)
- **Canonical Payload Hashing:** `payload_hash = SHA256(json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str))`.
- **Sequential Hash Chain:** `leaf_hash = SHA256(f"{prev_leaf_hash}{timestamp}{payload_hash}")`, with `prev_leaf_hash = ""` for `seq == 0`.
- **Binary Merkle Root (`_merkle_root()`):** Bottom-up pairwise SHA-256 tree over leaf hex digests decoded to raw 32-byte digests: pairs compute `SHA256(left_bytes || right_bytes)` and duplicate the final digest when a level has odd length (`SHA256(b"")` when empty). *(Implementation note: because `_merkle_root()` hashes raw concatenated hashes without `0x00`/`0x01` domain-separation bytes and duplicates odd nodes, it is a custom binary SHA-256 Merkle tree rather than strict RFC 6962 §2.1.)* Inside `Ledger._rebuild_peak()`, an `O(log n)` height-aligned Merkle Mountain Range (MMR) peak accumulator computes identical roots on local appends.
- **Verification (`GET /ledger/verify`):** Calls `sync_and_verify_ledger(session)`, verifying DB hash chain and Merkle roots as authoritative via `verify_ledger_entries()`, checking JSONL cache alignment, and reconstructing the local cache automatically if stale (while reporting any corruption). In development mode only, `POST /ledger/tamper/{seq}` corrupts a JSONL line on disk so tamper detection can be demonstrated; production returns `403`.

---

## 12. API Communication and Data Flow

Every HTTP route exposed by `backend/app/main.py` at baseline `9df6e5a` (`34` routes total):

| Category | Method & Path | Payload / Response Shape | Auth & Access Rule |
|---|---|---|---|
| **System & Diagnostics** | `GET /` | Service metadata JSON | Prod: Bearer session; Dev: Open |
| | `GET /health` | `{"status":"ok","service":"AuditPulse"}` | Public (always exempt) |
| | `GET /admin/diagnostics/storage` | `StorageDiagnosticOut` (bool flags + safe `HEAD` check; temporary endpoint) | Bearer session + **`ADMIN` role (`403` for `USER`)** |
| **Authentication** | `GET /auth/google/nonce` | `GoogleNonceOut` (`nonce`, `expires_at`) | Public (`nonce_rate_limiter`) |
| | `POST /auth/google` | `{ id_token, nonce }` → `AuthSessionOut` | Public (`auth_rate_limiter`) |
| | `GET /auth/me` | `AuthUserOut` | Bearer session (all envs) |
| | `POST /auth/logout` | `LogoutOut` (revokes session) | Bearer session (all envs) |
| **Rule Packs & Controls** | `POST /rulepacks/load`, `POST /rulepacks/load-mapping` | `RulePackLoadRequest` → counts/warnings | Prod: Bearer session; Dev: Open |
| | `GET /frameworks`, `GET /frameworks/{code}/controls`, `GET /controls/{control_id}/mappings` | Framework, control (`evidence_kind`), mapping lists | Prod: Bearer session; Dev: Open |
| **Automated Evidence & Checks** | `POST /evidence/collect` | `CollectRequest` → `CollectResult` | Prod: Bearer session; Dev: Open |
| | `GET /evidence`, `GET /evidence/{evidence_id}` | `EvidenceOut` records | Prod: Bearer session; Dev: Open |
| | `POST /checks/evaluate`, `GET /checks`, `GET /checks/{check_id}` | Evaluation summary / `CheckOut` + `RiskScoreOut` + `ApprovalOut` | Prod: Bearer session; Dev: Open |
| | `POST /checks/{check_id}/approve` | `ApproveRequest` → `ApprovalOut` | Prod: Bearer session; Dev: Open |
| **Manual Upload & Scanning (M2/M3)** | `POST /evidence/upload` | Multipart (`file`, `control_id`, `run_id`, `notes`) → `201 EvidenceUploadOut` | Bearer session (all envs, `ADMIN`/`USER`) |
| | `GET /evidence/documents/{document_id}/scan-status` | `DocumentScanStatusOut` (`promoted=False` in `9df6e5a`) | Bearer session + **`ADMIN` or uploader (`403`)** |
| | `POST /evidence/documents/{document_id}/scan` | `202 DocumentScanStatusOut` (queues retry if eligible) | Bearer session + **`ADMIN` or uploader (`403`)** |
| **Internal Runner APIs (M3)** | `POST /internal/scans/claim` | `ScanClaimRequest` → `ScanClaimOut` (`claim_token`, presigned `download_url`) | **HMAC-SHA256 (`CLAIM`)** + skew + `ScanRunnerNonce` + `64 KiB` cap |
| | `POST /internal/scans/callback` | `ScanCallbackRequest` → `ScanCallbackOut` | **HMAC-SHA256 (`CALLBACK`)** + skew + `ScanRunnerNonce` + `claim_token` + `64 KiB` cap |
| **Posture, Drift & Reports** | `GET /dashboard`, `GET /runs`, `GET /drift`, `GET /trust-score` | `DashboardOut`, `RunHistoryItem[]`, `DriftReport`, `TrustScoreOut` | Prod: Bearer session; Dev: Open |
| | `GET /reports/audit.csv`, `GET /reports/audit.pdf` | Streaming 18-col CSV / ReportLab A4 PDF | Prod: Bearer session; Dev: Open |
| **Audit Ledger** | `POST /ledger/append`, `GET /ledger`, `GET /ledger/verify` | Append entry, sanitized hash metadata, `LedgerVerifyResult` | Prod: Bearer session; Dev: Open |
| | `POST /ledger/tamper/{seq}` | `TamperDemoResult` (local cache tamper demo) | **Dev only (`403` in production)** |

---

## 13. Security Architecture

| Security Domain | Controls Implemented in Code (`9df6e5a`) | Verification / Boundary Status |
|---|---|---|
| **Credential & Session Security** | Google ID token `aud`/`iss`/`nonce`/`email_verified` verification; atomic `AuthNonce`; `RedeemedGoogleToken` SHA-256 uniqueness; HMAC-SHA256 `UserSession` with DB revocation; `>= 32`-byte prod secrets; `sessionStorage` client-side only | Unit-tested in backend/frontend suites; live Vercel Preview `VITE_GOOGLE_CLIENT_ID` mismatch noted previously |
| **Authorization & IDOR Prevention** | DB-backed `UserRole` (`ADMIN`/`USER`); constant-time `AUDITPULSE_ADMIN_BOOTSTRAP_EMAIL` matching; `_authorize_document_access` stops non-owner `USER` cross-document `scan-status`/`scan` (`403`) and hides doc existence from non-owners only after auth | Enforced in `main.py` (`9df6e5a`); check approvals & GRC dashboard routes do not restrict by `ADMIN` role yet |
| **Upload & Content Defense** | Per-user (`20/min`) and per-IP (`30/min`) upload limiters; path traversal & NUL rejection; `10 MiB` streaming cap; MIME + magic byte check; DOCX XML anti-XXE (`<!DOCTYPE`/`<!ENTITY`) and entry/uncompressed/ratio bounds; strict UTF-8 & control-byte filter | Unit-tested in `test_evidence_upload.py` |
| **Private Storage Isolation** | Opaque `quarantine/YYYY/MM/<uuid>` keys; `validate_storage_key()` canonical checks; server-only Supabase S3 credentials; presigned GET URLs scoped to `1` object and `<= scan_job_lease_seconds` (`120s`); `follow_redirects=False` on runner download | Unit-tested + Supabase bucket access probe implemented (`GET /admin/diagnostics/storage`) |
| **Scanner Callback & Integrity** | `64 KiB` body cap; `HMAC-SHA256` with method-tag (`CLAIM`/`CALLBACK`) + SHA-256 body digest; `300s` clock skew; single-use DB `ScanRunnerNonce`; single-use `claim_token_digest`; exact byte-count & SHA-256 check prior to scan & callback acceptance | Unit-tested in `test_antivirus_scanning.py`; live prod GHA auto-dispatch E2E unverified at `9df6e5a` |
| **Ledger Tamper Evidence & Redaction** | Hash chain + binary Merkle root; PG `BEFORE UPDATE/DELETE/TRUNCATE` triggers; SQLite triggers; ORM `before_update`/`before_delete` guards; `sanitize_ledger_payload()` removes keys/PII; `_redact_secrets` & `redact_signed_url` scrub logs | Tested against SQLite and PG trigger tests |

---

## 14. Deployment Architecture

AuditPulse targets a decoupled free-tier cloud topology (with optional container files retained in the repo):

| Component | Target Platform | Runtime & Build Configuration (`9df6e5a`) | Secrets / Env Placement |
|---|---|---|---|
| **Frontend SPA** | **Vercel** | Root directory: `frontend/`, Framework: `Vite`, Build: `npm run build` (`tsc && vite build`), Output: `dist/` | `VITE_API_URL`, `VITE_GOOGLE_CLIENT_ID` |
| **Backend API** | **Render Free** | Root: `backend/`, Python `3.12.10`, single Uvicorn worker (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`) | All `AUDITPULSE_*` secrets including `SESSION_SECRET`, `SUPABASE_STORAGE_*`, `GITHUB_ACTIONS_TOKEN`, `SCAN_CALLBACK_SECRET` |
| **Primary Database** | **Supabase Free PostgreSQL** | Session Pooler port `5432` (automatic `ssl="require"` for `.supabase.com`/`.supabase.co`) or Transaction Pooler port `6543` (`statement_cache_size=0`) | `AUDITPULSE_DATABASE_URL` stored on Render only |
| **Object Quarantine** | **Supabase Free Storage (Private Bucket)** | S3-compatible endpoint accessed via SigV4 path-style (`addressing_style="path"`, explicit region) | `AUDITPULSE_SUPABASE_STORAGE_*` stored on Render only |
| **Antivirus Worker** | **GitHub Actions** | `.github/workflows/clamav-scan.yml` on `ubuntu-latest` (`timeout-minutes: 10`), APT `clamav` + `clamav-daemon`, `freshclam`, Python `3.12`, `scripts/run_clamav_scan.py` | Only `AUDITPULSE_API_URL` and `AUDITPULSE_SCAN_CALLBACK_SECRET` in GHA Secrets |
| **Optional Containers (Unverified)** | Docker Compose (`docker-compose.yml`) | `backend/Dockerfile` (`prod` env, `/app/data` volume) + `frontend/Dockerfile` (`nginx.conf` proxying `/api/` -> `backend:8000`) | **Not runtime-verified**; intended for container demos after external DB/env wiring |

**Production Verification Status:** Cloud deployment plumbing exists in code and configuration templates, but full end-to-end automated production ClamAV scanning on baseline `9df6e5a` (with `AUDITPULSE_SCAN_DISPATCH_ENABLED=true`, matching Render/GHA secrets, and live Vercel Google Auth parity) has **not** been claimed as completely verified.

---

## 15. Failure Handling and Recovery

1. **Upload Storage-Before-DB Compensation (`evidence_upload.py`):** If database insertion fails after `storage_backend.put_stream()` succeeds, the handler deletes the orphaned quarantine object best-effort (`storage_backend.delete_object`), rolls back the SQL session, and if a ledger write had already occurred without commit, records a compensating `evidence_upload_failed` entry (`503` if authoritative DB ledger is unreachable).
2. **GitHub Actions Dispatch Failures (`dispatch_scan_workflow`):** Network errors, timeouts (`10s`), missing tokens, or non-`2xx` GitHub API responses do **not** discard the uploaded document or `ScanJob`; they mark `job.dispatch_status = "dispatch_failed"`, record sanitized diagnostics in `job.last_error`, and allow safe retry via `POST /evidence/documents/{id}/scan`.
3. **Runner Network Retries (`scripts/run_clamav_scan.py`):** Signed `CLAIM` and `CALLBACK` HTTP requests retry up to `3` attempts on `5xx`, `429`, timeouts, or transport errors using `2s` / `5s` backoff, generating fresh timestamp/nonce/signature headers per attempt.
4. **ClamAV / Download Failures (`ScanVerdict.ERROR`):** When `process_runner_scan_callback()` receives `ERROR`, the document transitions to `SCAN_ERROR`. If `job.attempt_count < job.max_attempts` (default `3`), `ScanJob` enters `RETRY_WAIT` with bounded exponential backoff (`min(300, 5 * 2^(attempt-1))` seconds = `5s`, `10s`, `20s`...); upon exhausting attempts, `ScanJob` transitions to `FAILED`.
5. **Expired `RUNNING` Lease Recovery in Baseline `9df6e5a` (Known Limitation):** If a runner crashes or drops its callback after `claim`, `reclaim_abandoned_jobs()` resets `worker_id`, `claim_token_digest`, `lease_expires_at` and transitions expired `RUNNING` jobs to `RETRY_WAIT` (or `FAILED`). However, in `9df6e5a`, `reclaim_abandoned_jobs()` has structural limitations documented in Section 17.
6. **Outbox Crash Recovery & Cache Rebuild:** If a worker crashes after committing domain + `ledger_outbox` changes but before reconciling into `ledger_entries`, startup `lifespan()` and subsequent `reconcile_ledger_outbox()` calls publish pending outbox items strictly FIFO without duplicating entries (`outbox_key`). If `backend/data/ledger.jsonl` is lost on Render ephemeral disk restart, `reconstruct_ledger_from_db()` rebuilds it cleanly from PostgreSQL `ledger_entries`.

---

## 16. Scalability Considerations

| Bottleneck / Component | Current Baseline Capacity (`9df6e5a`) | Scaling Behavior & Constraints |
|---|---|---|
| **Backend Concurrency** | Single Uvicorn process (`workers=1`), async I/O (`SQLAlchemy` `pool_size=5`, `max_overflow=5`), blocking `PyGithub`/`boto3`/`reportlab` calls offloaded where async-wrapped (`asyncio.to_thread`) | Suitable for prototype/team workloads; **in-memory `SlidingWindowRateLimiter` buckets** (`auth`, `nonce`, `upload_user`, `upload_ip`) and `_SQLITE_LEDGER_APPEND_LOCK` / `_SQLITE_OUTBOX_LOCK` are process-local (`workers > 1` requires external Redis rate limits; PostgreSQL multi-worker ledger writes already serialize via `pg_advisory_xact_lock`) |
| **Upload & Scan Payload Sizes** | Hard `10 MiB` cap (`64 KiB` streaming chunks), temporary file staging per active upload | Protects Render Free RAM (`512 MiB` typical free-tier envelope) against OOM during concurrent uploads |
| **Antivirus Execution** | Outsourced completely to ephemeral GitHub Actions (`ubuntu-latest`, `clamav-daemon`) | Prevents ClamAV (~1+ GiB RAM signature footprint) from crashing Render Free instances; constrained by GitHub Actions cold-start + `freshclam` update latency (~30–90s+ per workflow trigger) |
| **Database & Outbox Throughput** | `pg_advisory_xact_lock` serializes `ledger_entries` writes globally to guarantee strict contiguous `seq` and Merkle root ordering | Correctness prioritized over parallel write throughput; `ledger_outbox` batches up to `limit=500` rows per reconciliation pass |
| **Ledger Verification & Cache** | `Ledger._rebuild_peak()` MMR cache gives `O(log n)` append complexity locally; `verify()` validates `n` entries linearly (`O(n)`) | Measured only in legacy M0 SQLite/JSONL mock benchmarks (`0.0391s` append / `0.522s` verify for `n=1000`); M1–M3 PostgreSQL/S3/ClamAV latency is not yet benchmarked |

---

## 17. Current Limitations and Design Boundaries

1. **Non-Promotion of `CLEAN` Uploads (M4 Excluded):** In commit `9df6e5a`, `CLEAN` scan verdicts stop at `EvidenceDocument.lifecycle_status = "PENDING_REVIEW"`, `review_status = "PENDING_REVIEW"`, and `evidence_id = None`. No M4 endpoints (`evidence_reviews` submission, acceptance/rejection workflow UI, or controlled promotion into `Evidence(status="present")`) exist in the application routes or services, so manually uploaded documents never affect Trust Scores or compliance checks in this baseline.
2. **Baseline `9df6e5a` Expired `RUNNING` Lease Recovery Limitation:**
   - `reclaim_abandoned_jobs()` uses a plain `SELECT` without `FOR UPDATE SKIP LOCKED` or conditional atomic `UPDATE` guards, making multi-worker lease recovery non-atomic.
   - `reclaim_abandoned_jobs()` is invoked **only** at the start of `claim_scan_job_for_runner()` (`POST /internal/scans/claim`), **not** during `GET /evidence/documents/{id}/scan-status`, `POST /evidence/documents/{id}/scan`, or any background timer.
   - When `reclaim_abandoned_jobs()` recovers an expired `RUNNING` job inside `/internal/scans/claim`, it sets `status = "RETRY_WAIT"` with `available_at = current + timedelta(seconds=delay)` (`5–300s` in the future), so the immediately following claim query (`ScanJob.available_at <= now`) skips the just-recovered job and can return `404 No eligible scan job is available`.
   - *(Note: A separate local recovery fix addressing atomic conditional recovery and immediate eligibility exists outside baseline `9df6e5a`, and has **not** been merged into `9df6e5a` or deployed.)*
3. **GitHub Actions Success Semantics:** An exit code `0` on `.github/workflows/clamav-scan.yml` only indicates `scripts/run_clamav_scan.py` exited cleanly (including when no job was claimable or when an `INFECTED`/`ERROR` verdict was delivered). Actual scan state must always be read from `GET /evidence/documents/{document_id}/scan-status`.
4. **Automated Scan Dispatch Off by Default & Unverified Prod E2E:** `AUDITPULSE_SCAN_DISPATCH_ENABLED` defaults to `false`; automatic workflow triggers require explicit production activation, matching `AUDITPULSE_SCAN_CALLBACK_SECRET` on Render and GitHub Secrets, and end-to-end live verification on `9df6e5a`.
5. **Coarse Authorization on Legacy M0 Endpoints:** While auth, M1 roles, document ownership, and `GET /admin/diagnostics/storage` (`ADMIN`-only) are strictly gated, legacy M0 endpoints (`/checks/{id}/approve`, `/rulepacks/load`, `/ledger/append`, `/evidence/collect`) permit any authenticated user in production (and are open in development).
6. **Custom Binary Merkle Construction (`_merkle_root`):** Odd leaf duplication without `0x00`/`0x01` domain separation matches internal verification and `Ledger._rebuild_peak()`, but differs from strict RFC 6962 §2.1 CT formatting.
7. **Legacy JSONL Boot Importer Hazard:** `import_legacy_jsonl_if_db_empty()` imports `backend/data/ledger.jsonl` on boot whenever `ledger_entries` has `0` rows; a stale test/synthetic `ledger.jsonl` must not reside in `backend/data/` when starting against a fresh database.
8. **No GitHub Webhook Listener & Untested Docker Runtime:** Continuous monitoring is trigger-driven via `POST /evidence/collect` (no `X-Hub-Signature-256` webhook ingestion), and `docker-compose.yml` / Nginx runtime execution remains unverified.

---

## 18. Future Architecture Improvements

The following enhancements represent planned **M3 hardening**, **M4**, and **M5** work and are **not** present in baseline `9df6e5a`:

1. **Merge & Deploy Atomic Expired-Lease Recovery:** Transfer and merge the separate local expired-lease recovery fix (atomic conditional `UPDATE` / `FOR UPDATE SKIP LOCKED`, reclaiming expired leases directly during `scan-status` and `/scan` triggers, immediate claim eligibility without future `RETRY_WAIT` blocking on lease expiry, and full concurrency/late-callback regression tests).
2. **Retire Temporary Storage Diagnostic:** Remove `GET /admin/diagnostics/storage` once Supabase S3 readiness is permanently attested in production.
3. **M4 Controlled Evidence Review & Promotion Pipeline:** Implement authenticated `ADMIN` review queue APIs and UI utilizing the pre-provisioned `evidence_reviews` schema (`ON DELETE RESTRICT` + immutability triggers) so `ACCEPTED` `PENDING_REVIEW` documents promote atomically into `Evidence(status="present")`, trigger control re-evaluation (`document` checks), and update Trust Scores with immutable audit ledger entries.
4. **Fine-Grained RBAC on M0 Administrative Routes:** Restrict `/rulepacks/load*`, `/checks/{id}/approve`, and administrative collection actions to `ADMIN` role callers in production.
5. **Distributed Rate Limiting & Background Job Sweeper:** Move `SlidingWindowRateLimiter` to Redis if scaling backend API workers beyond `workers=1`, and introduce a periodic lease-reaper / scan dispatch retry loop.
6. **M5 Continuous Webhook Ingestion & Expanded Rule Packs:** Add HMAC-verified (`X-Hub-Signature-256`) GitHub push/branch-protection webhook handlers, real-time drift notifications, and additional YAML rule packs (SOC 2, HIPAA, NIST AI RMF).
