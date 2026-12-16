# AuditPulse — Technical & Product Judge FAQ (Baseline `9df6e5a`)

**Project:** AuditPulse (`SARUKKESH-M/AUDIT-PULSE`)  
**Team:** Team GLIMMER (`SARUKKESH-M`)  
**Scope:** Clean **M1–M3** prototype baseline at Git commit `9df6e5a` (Unstop Round 2 — Engineer & Secure)

> **Concise Oral Delivery Guide:** Answers follow a **direct answer → exact mechanism → honest boundary** pattern tailored for 20–40 second judge responses. Unmerged local patches (including the separate expired-lease recovery fix) and future **M4/M5** scope remain excluded from `9df6e5a`.

---

## 1. Product and Problem Understanding

### 1. **What problem does AuditPulse solve?**
AuditPulse solves compliance snapshot blindness, duplicated multi-law audit effort, and unsafe manual document ingestion. Instead of annual point-in-time spreadsheets that miss repository drift and trust unvalidated file uploads, AuditPulse automates control checks against GitHub, isolates manual uploads inside private ClamAV-scanned quarantine, and records events in a SHA-256 hash-chained Merkle ledger. Automated controls still require human check approvals rather than self-certifying.

### 2. **Who are the intended users?**
AuditPulse serves three roles across two RBAC tiers (`ADMIN` and `USER` in `user_roles`): **Engineering/DevSecOps `USER`s** who trigger collections and upload document evidence for their own controls; **Security & Compliance `ADMIN`s** who review posture across all uploads and run storage diagnostics; and **Auditors** who verify `GET /ledger/verify` Merkle integrity and export CSV/PDF reports.

### 3. **What makes AuditPulse different from a normal compliance tracker?**
Three technical differentiators verified in `9df6e5a`: first, declarative **ONE PROOF, MANY LAWS** cross-framework mappings (`mapping.yaml`); second, **fail-closed M2/M3 upload quarantine** using out-of-process ClamAV scanning via scoped single-object presigned URLs instead of trusting uploads directly; and third, a **database-authoritative hash-chained Merkle ledger** (`ledger_entries` + transactional `ledger_outbox`) rather than mutable CRUD rows.

### 4. **What does "ONE PROOF, MANY LAWS" mean?**
It means one collected piece of technical evidence can satisfy overlapping controls across distinct regulations via `control_mappings` (`backend/app/rules/mapping.yaml`). For example, `SECURITY.md` maps `ISO27001:A.5.1` to `DPDP2023:§8` at `0.85` similarity, and `main` branch protection maps `ISO27001:A.5.15` to `DPDP2023:§8(5)` at `0.80` similarity — eliminating redundant evidence collection while adding new frameworks requires only YAML.

### 5. **Why did you choose ISO 27001:2022 and India's DPDP Act 2023?**
ISO/IEC 27001:2022 provides a globally recognized security management standard (`6` controls in `iso27001.yaml`), while India's Digital Personal Data Protection Act 2023 (`5` controls in `dpdp_act_2023.yaml`) represents a high-priority national privacy statute. Both share technical safeguards — security policies, access control, breach readiness, and consent/cloud documentation — proving cross-framework evidence reuse cleanly in one prototype.

---

## 2. Architecture and Technology Choices

### 6. **Why FastAPI?**
FastAPI (`0.115.6` on Python `3.12.10`) provides native async I/O (`asyncpg` / `aiosqlite`), strict Pydantic v2 (`2.10.4`) request/response validation, clean ASGI middleware hooks (`SessionAuthMiddleware`, `SecurityHeadersMiddleware`), and bounded streaming (`request.stream()`, `UploadFile`). That keeps I/O-bound database, S3, and GitHub dispatch calls non-blocking on a single free-tier Uvicorn worker.

### 7. **Why React and TypeScript?**
React `18` (`^18.3.1`) with strict TypeScript (`^5.6.3`), Vite (`^6.0.3`), and Tailwind CSS (`^3.4.16`) enforces compile-time API contract checks (`types.ts`), reusable accessible primitives (`useDialogFocusTrap` inside `ManualUploadModal.tsx`), and decoupled static builds (`dist/`). It also includes `13` Vitest component test suites verifying upload guards, auth screens, and dashboard cards.

### 8. **Why PostgreSQL?**
Production compliance state requires ACID transactions, partial unique indexes (`uq_scan_jobs_active_document`), transaction-scoped advisory locks (`pg_advisory_xact_lock`), `ON DELETE RESTRICT` foreign keys, and PL/pgSQL immutability triggers (`BEFORE UPDATE OR DELETE OR TRUNCATE` on `ledger_entries`). SQLite (`sqlite+aiosqlite`) remains supported for local dev and fast isolated pytest runs, while PostgreSQL backs multi-table transactional integrity in production.

### 9. **Why Supabase?**
Supabase Free bundles two production needs under one zero-auto-billing roof: **managed PostgreSQL** (reachable over Session Pooler `5432` or Transaction Pooler `6543` with automatic SSL in `database.py`) and **private S3-compatible Object Storage** (`SupabaseStorageBackend` using SigV4 path-style `boto3`). We intentionally rejected storage providers requiring payment cards with automatic billing risk.

### 10. **Why separate frontend and backend deployments?**
Deploying the React SPA statically on **Vercel** and the FastAPI API on **Render** cleanly separates browser concerns from backend trust boundaries. Vercel ships zero storage credentials or database secrets (only public `VITE_GOOGLE_CLIENT_ID` and `VITE_API_URL`), while Render keeps Supabase S3 keys, `AUDITPULSE_SESSION_SECRET`, and `AUDITPULSE_SCAN_CALLBACK_SECRET` strictly server-side behind CORS allowlists.

### 11. **How do components communicate?**
All paths are strict HTTPS/REST or authenticated worker protocols: Vercel SPA calls Render FastAPI with Bearer session tokens (and multipart `FormData` for uploads); Render verifies Google ID tokens with Google, runs `asyncpg` SSL SQL against Supabase PostgreSQL, and writes objects via S3v4 to Supabase Storage; GitHub Actions (`run_clamav_scan.py`) uses HMAC-signed `POST /internal/scans/{claim,callback}` calls plus a short-lived presigned S3 GET URL directly to `clamd` over Unix socket.

---

## 3. Authentication and Authorization

### 12. **How does Google OAuth work?**
The browser calls `GET /auth/google/nonce` (IP rate-limited `30/60s`) to obtain a server-generated `AuthNonce`, completes Google Identity Services sign-in, and posts `{ id_token, nonce }` to `POST /auth/google` (`15/60s`). The backend verifies the JWT via `google-auth` (`aud`, `iss`, `exp`, `email_verified=True`), atomically consumes the nonce (`rowcount == 1`), records the SHA-256 digest in `redeemed_google_tokens`, provisions/reads `UserRole`, and returns an HMAC-SHA256 `UserSession` Bearer token stored client-side in `sessionStorage`.

### 13. **How are ADMIN and USER permissions enforced?**
Roles (`"ADMIN"` or `"USER"`) are persisted in PostgreSQL/SQLite table `user_roles` keyed by verified Google `sub` (`role_service.py`), never from client headers like `X-User-Role`. Endpoints using `_require_admin_principal()` (such as `GET /admin/diagnostics/storage`) deny `USER` callers with HTTP `403`, while `_authorize_document_access()` enforces owner-or-admin checks on document scan routes. Legacy M0 routes currently require an authenticated session in production without differentiating `ADMIN` vs `USER`.

### 14. **How do you prevent users from accessing another user's evidence?**
On `GET /evidence/documents/{document_id}/scan-status` and `POST /evidence/documents/{document_id}/scan`, `_authorize_document_access()` resolves the caller's DB role from the verified Bearer `principal.subject`, checks `doc.uploaded_by_subject == principal.subject` for `USER` callers, and returns HTTP `403` before returning metadata or triggering retries. Additionally, no public endpoint downloads quarantined bytes, and storage keys are excluded from API responses.

### 15. **How is the first ADMIN provisioned safely?**
`resolve_bootstrap_role()` inside `ensure_user_role()` only assigns `ADMIN` (`assigned_by="system:bootstrap"`) on a user's initial `UserRole` creation when three conditions all hold: `email_verified=True`, normalized email matches `AUDITPULSE_ADMIN_BOOTSTRAP_EMAIL` via `hmac.compare_digest`, and `COUNT(user_roles WHERE role='ADMIN') == 0`. Every other login creates `USER`, and an existing `USER` row is never automatically promoted later.

---

## 4. Evidence Upload and Storage

### 16. **How are uploaded files validated?**
`upload_manual_evidence()` enforces multi-stage defense before touching quarantine storage: (1) target control must exist with `evidence_kind == "document"`; (2) filename sanitization rejects path traversal, NULs, and control bytes; (3) extension must be one of `9` formats (`.pdf`, `.docx`, `.txt`, `.md`, `.csv`, `.json`, `.png`, `.jpg`, `.jpeg`) with matching claimed MIME; (4) `64 KiB` chunk streaming enforces non-empty payloads `<= 10 MiB`; and (5) content checks verify `%PDF-`/PNG/JPEG headers, DOCX ZIP/XML limits (`<= 500` entries, `<= 50 MiB` uncompressed, zero `<!DOCTYPE`/`<!ENTITY`), or strict UTF-8/JSON/CSV parsing.

### 17. **How are files stored privately?**
Validated uploads write via `DocumentStorage.put_stream()` using opaque keys (`quarantine/YYYY/MM/<uuid4>`) validated by `validate_storage_key()`. Production uses `SupabaseStorageBackend` targeting a private bucket via server-only S3v4 credentials on Render; browsers never receive S3 credentials or download routes, and GitHub Actions scanners receive only a single-object read-only presigned GET URL valid for at most `scan_job_lease_seconds` (`120s`).

### 18. **What happens on duplicate uploads?**
During ingestion, `evidence_upload.py` hashes the streamed bytes with SHA-256 and queries non-rejected `EvidenceDocument` rows matching `(control_id, sha256_hash)`. If a match exists, `EvidenceUploadOut` flags `duplicate_detected=True` and returns sanitized `duplicate_of` metadata (`document_id`, `original_filename`, `uploaded_at`, `lifecycle_status`) while preserving the new upload's own `EvidenceDocument`, `ScanJob`, and audit history.

---

## 5. Antivirus and Malware Detection

### 19. **How does ClamAV scanning work?**
Upload (or manual retry) creates a `QUEUED` `ScanJob` and, when `AUDITPULSE_SCAN_DISPATCH_ENABLED=true`, triggers `.github/workflows/clamav-scan.yml` via GitHub REST `workflow_dispatch`. The ephemeral `ubuntu-latest` runner installs `clamav` + `clamav-daemon`, updates definitions with `freshclam`, claims one job from `/internal/scans/claim`, streams bytes from the scoped presigned GET URL verifying byte size and SHA-256, feeds `64 KiB` frames to `/var/run/clamav/clamd.ctl` (`zINSTREAM`), and posts the parsed verdict back to `/internal/scans/callback`.

### 20. **How are scan callbacks authenticated?**
Both `/internal/scans/claim` (`CLAIM`) and `/internal/scans/callback` (`CALLBACK`) enforce a `64 KiB` body limit and `verify_runner_request()`: callers must send `X-AuditPulse-Timestamp`, `X-AuditPulse-Nonce`, and `X-AuditPulse-Signature` computed via HMAC-SHA256 (`AUDITPULSE_SCAN_CALLBACK_SECRET`) over `{METHOD_TAG}\n{timestamp}\n{nonce}\n{body_sha256}`. Timestamps outside `±300s` fail, nonces insert atomically into `scan_runner_nonces` (single-use DB replay defense), and callbacks must present the matching active `claim_token` (`claim_token_digest`) and `sha256_hash`.

### 21. **What happens if a scan fails?**
`ClamAVScanner.parse_clamd_response()` fails closed to `ScanVerdict.ERROR` on socket timeouts, EOF truncation, missing `\x00` terminators, non-UTF-8 bytes, or unrecognized output, and `run_clamav_scan.py` reports `ERROR` if transfer/SHA-256 validation fails. `process_runner_scan_callback()` transitions the document to `SCAN_ERROR` (`review_status="NOT_READY"`, `evidence_id=None`), logs an `evidence_scan_error` outbox event, and sets `ScanJob` to `RETRY_WAIT` (exponential backoff `5–300s`) until `attempt_count >= max_attempts` (`3`), after which it marks `FAILED`.

### 22. **Does `CLEAN` mean evidence is approved?**
**No.** In baseline `9df6e5a`, a `CLEAN` ClamAV verdict transitions `EvidenceDocument` from `SCANNING` → `CLEAN` → **`PENDING_REVIEW`** (`review_status="PENDING_REVIEW"`, **`evidence_id=None`**) and marks `ScanJob` `SUCCEEDED`. `CLEAN` means only that malware scanning passed; it does **not** promote the file to `Evidence(status="present")` or change Trust Scores, because M4 human review/promotion is excluded from `9df6e5a`.

### 23. **Does a successful GitHub Actions workflow prove a file is `CLEAN`?**
**No.** `scripts/run_clamav_scan.py` intentionally exits `0` both when no eligible `ScanJob` was claimable (`404`) and after delivering an `INFECTED` or `ERROR` callback (`200`). Therefore, a green GitHub Actions run (`completed / success`) confirms only that the workflow runner executed; the authoritative scan outcome must always come from `GET /evidence/documents/{document_id}/scan-status`.

---

## 6. Compliance Frameworks and Control Mapping

### 24. **How do ISO 27001:2022 and DPDP Act 2023 rule packs work in the UI?**
On startup, `lifespan()` seeds `iso27001.yaml` (`6` controls) and `dpdp_act_2023.yaml` (`5` controls) plus `mapping.yaml` (`4` mappings) into SQLAlchemy tables if `frameworks` is empty. In the frontend, **Frameworks** (`FrameworksView`) lists framework summaries and control specifications (`github_file`, `github_branch_protection`, `document`), **Control Mappings** (`ControlMappingsView`) displays cross-framework similarities (`MappingDetails`), and `ManualUploadModal` filters strictly to controls with `evidence_kind == "document"` (`ISO27001:A.5.23`, `DPDP2023:§6`, `DPDP2023:§10`).

### 25. **How does rule pack loading stay safe from path traversal?**
`load_rulepack()` and `load_mapping()` (`rule_parser.py`) pass user-supplied relative YAML paths through `_resolve_rule_path()`, which canonically resolves paths (`Path.resolve(strict=False)`) and asserts containment strictly within `backend/app/rules/`, rejecting `..`, absolute paths, or symlink escapes outside the rules directory.

---

## 7. Audit Ledger and Data Integrity

### 26. **How does SHA-256 help protect evidence integrity?**
AuditPulse hashes data at three boundaries: first, repository evidence (`content_hash`) and manual uploads (`sha256_hash`) are computed on ingestion; second, the ClamAV runner re-hashes the presigned object bytes and `process_runner_scan_callback()` requires the callback `sha256_hash` to match the DB document before recording a verdict; third, every ledger entry binds `payload_hash`, `leaf_hash`, and `merkle_root` using stdlib `hashlib.sha256`.

### 27. **How does the Merkle ledger work?**
`append_db_ledger_entry()` canonicalizes JSON (`sort_keys=True`), computes `payload_hash = SHA256(canonical_json)`, links `leaf_hash = SHA256(prev_leaf_hash || timestamp || payload_hash)` (`""` for genesis `seq=0`), and recomputes the binary `merkle_root` via `_merkle_root()` (pairwise raw 32-byte `SHA256(left || right)`, duplicating odd trailing nodes — a custom binary tree, not strict RFC 6962 `0x00`/`0x01` domain-prefixed). On PostgreSQL, `pg_advisory_xact_lock` serializes sequence assignment, and `Ledger._rebuild_peak()` maintains an `O(log n)` MMR peak accumulator in the local JSONL cache.

### 28. **What are `ledger_entries` and `ledger_outbox`?**
Both reside inside the PostgreSQL (or local SQLite) database: **`ledger_entries`** is the **authoritative append-only cryptographic ledger table** (`seq` PK, unique `leaf_hash`, unique `outbox_key`), protected by database `BEFORE UPDATE/DELETE/TRUNCATE` triggers and SQLAlchemy ORM listeners; **`ledger_outbox`** is a **transactional FIFO staging table** (`PENDING -> PUBLISHED`, unique `idempotency_key`) committed inside the same transaction as uploads and scan callbacks, then published strictly in `id` order by `reconcile_ledger_outbox()` while `backend/data/ledger.jsonl` acts solely as a derived local cache.

### 29. **What happens if ledger verification fails?**
`GET /ledger/verify` calls `sync_and_verify_ledger()`, which checks every `LedgerEntryRecord` row in `ledger_entries` (`payload_hash`, `leaf_hash` chain link, and `merkle_root`). If tampering or chain corruption is detected in authoritative DB rows, `ok` returns `False` with typed `LedgerError` items identifying the exact `seq` and error; if only the derived local `ledger.jsonl` cache drifted or reset (e.g., Render restart), `reconstruct_ledger_from_db()` rebuilds it cleanly from PostgreSQL.

### 30. **Does the system guarantee absolute tamper-proof security?**
**No — it provides cryptographic tamper-evidence, not absolute tamper-proof immunity.** Application ORM listeners and PostgreSQL row/statement triggers (`auditpulse_prevent_ledger_mutation()`) block accidental or application-level `UPDATE`/`DELETE`/`TRUNCATE` calls, and any post-hoc edit breaks `GET /ledger/verify`. However, a privileged infrastructure owner/DBA with root database superuser credentials could drop triggers or rewrite the entire chain off-platform unless roots are periodically anchored externally.

---

## 8. Security and Privacy

### 31. **How are secrets, presigned URLs, and PII kept out of logs and ledger records?**
`Settings` enables `hide_input_in_errors=True` and strips credentials from S3 endpoint validators; `sanitize_ledger_payload()` strips `storage_key`, `uploaded_by_email`, and `raw_bytes` before writing `ledger_outbox` or `ledger_entries`; and `_redact_secrets()` plus `redact_signed_url()` strip `Bearer` tokens, GitHub PATs (`gh*`), and presigned S3 query signatures (`?X-Amz-...`) from logs, runner HTTP loggers, diagnostics, and sanitized production `500` responses.

### 32. **How are upload and authentication endpoints protected against abuse?**
`SlidingWindowRateLimiter` guards `GET /auth/google/nonce` (`30/60s` per IP), `POST /auth/google` (`15/60s` per IP), and `POST /evidence/upload` (`20/60s` per `principal.subject` and `30/60s` per IP), resolving `X-Forwarded-For` strictly through `settings.trusted_proxy_cidrs`. Upload streams hard-cap at `10 MiB`, internal `/internal/scans/*` payloads hard-cap at `64 KiB`, `POST /ledger/tamper/{seq}` returns `403` in production, and `SecurityHeadersMiddleware` sets `nosniff`, `DENY`, and `strict-origin-when-cross-origin`.

---

## 9. Performance and Scalability

### 33. **What are the measured performance results?**
Only legacy M0 single-threaded mock-mode measurements generated via `scripts/run_benchmarks.py` (`2026-12-14T08:28:25+00:00`, Python `3.12.10`, temp SQLite/JSONL, no network) exist: `1,000` JSONL ledger appends in `0.0391s` (`25,591 entries/sec`), `1,000` verifies in `0.522s` (`1,916 entries/sec`), `6` mock ISO27001 collections in `0.0283s` (`212 controls/sec`), `1` mock full pipeline run in `0.0972s`, and `10` ReportLab PDFs in `0.0577s` (`173 PDFs/sec`).

### 34. **Are the existing benchmark results production measurements?**
**No.** Those M0 benchmarks measured isolated local SQLite and local JSONL file throughput in mock mode without PostgreSQL TLS poolers, Supabase S3 uploads, Google OAuth verification, GitHub API calls, or ClamAV scanning. **All M1–M3 production performance metrics are explicitly `Not measured` in baseline `9df6e5a`.**

### 35. **What is the current upload size limit?**
Both frontend (`ManualUploadModal.tsx`) and backend (`evidence_upload.py` and `antivirus_scanner.py`) enforce a strict `10 MiB` (`10 * 1024 * 1024` bytes) maximum file size, streamed in `64 KiB` chunks so concurrent uploads cannot exhaust Render Free memory.

### 36. **Has concurrent PostgreSQL performance been benchmarked?**
**Not measured.** While `append_db_ledger_entry()` and `reconcile_ledger_outbox()` use `pg_advisory_xact_lock` for safe serialization across concurrent sessions and `database.py` configures `pool_size=5` + `max_overflow=5`, multi-user PostgreSQL throughput under concurrent load has not yet been benchmarked.

### 37. **How does the architecture scale?**
Stateless static assets scale via Vercel CDN, heavy memory-bound ClamAV scanning (`~1+ GiB` signature footprint) is offloaded off Render to ephemeral GitHub Actions runners, and `10 MiB` streaming prevents backend heap spikes. Current scaling bottlenecks are the single Uvicorn worker (`workers=1`) with process-local rate limiters, sequential `pg_advisory_xact_lock` writes on `ledger_entries`, and GitHub Actions cold-start/APT/freshclam latency.

---

## 10. Testing and Reliability

### 38. **How many tests have passed?**
In baseline `9df6e5a`, `23` backend `test_*.py` modules and `13` frontend `*.test.tsx` suites exist (`git ls-tree 9df6e5a`). Historical M0 documentation (`84ad8d4`) recorded `80 passed, 1 skipped` (backend) and `2 passed` (frontend) on the older 7-table schema, **not** the full M1–M3 suite. We do not claim fresh M1–M3 totals on `9df6e5a` where unexecuted.

### 39. **Have the complete M1–M3 regression suites been freshly executed on `9df6e5a`?**
**Pending fresh execution.** All `23` backend modules (which require an explicit `AUDITPULSE_DATABASE_URL` SQLite override because `conftest.py` runs `drop_all`/`create_all`) and all `13` frontend suites + `npm run build` are present in `9df6e5a` and scheduled for clean baseline execution prior to final packaging, rather than extrapolating earlier branch runs.

### 40. **What happens when a GitHub Actions runner disappears?**
`claim_scan_job_for_runner()` assigns a `120`-second lease (`lease_expires_at`). If the runner crashes or times out before calling `/internal/scans/callback`, `reclaim_abandoned_jobs()` is designed to clear stale worker/claim digests and move the job to `RETRY_WAIT` (or `FAILED` after `max_attempts`). However, baseline `9df6e5a` has a documented limitation in how `reclaim_abandoned_jobs()` executes (detailed in Q50).

### 41. **Does the system handle storage failures during upload cleanly?**
Yes, via compensating cleanup in `evidence_upload.py`: if `put_stream()` fails, nothing is written to PostgreSQL; if SQL insertion fails after `storage_backend.put_stream()` succeeded, the `except` block deletes the orphaned object (`delete_object`) best-effort and rolls back the SQL transaction so no untracked file or partial `EvidenceDocument` remains.

---

## 11. AI Tools and Open-Source Disclosure

### 42. **Which AI tools assisted development?**
As declared in `docs/AI_TOOLS_DISCLOSURE.md` (`84ad8d4` / `9df6e5a`), **Z.ai Agent (`GLM-5.2`)** assisted with phased specification authoring, and **Antigravity (Google)** assisted with code implementation, hardening, test drafting, and documentation under Team GLIMMER review. Exact model identifiers per M1–M3 session and any external tools outside Git history cannot be confirmed from commit logs alone (**requires team confirmation if requested**).

### 43. **Does the deployed application use an AI model?**
**No — zero runtime AI or LLM models run inside AuditPulse (`9df6e5a`).** All `164` files at commit `9df6e5a` were verified free of LLM SDKs or model API clients (`openai`, `anthropic`, `google-generativeai`, etc.). Control checks evaluate deterministic YAML rules, uploads undergo deterministic format/ClamAV checks, and integrity proofs rely on SHA-256 cryptography.

### 44. **Which open-source technologies are used?**
Backend Python (`3.12.10`) libraries include FastAPI, Uvicorn, Pydantic v2, SQLAlchemy `2.0.36`, `asyncpg` (Apache-2.0), `aiosqlite` (MIT), `boto3` (Apache-2.0), `google-auth` (Apache-2.0), `python-multipart` (Apache-2.0), `PyGithub` (unmodified GNU LGPL), `reportlab` (BSD), `PyYAML` (MIT), `httpx` (BSD-3-Clause), and `pytest*`. Frontend uses React `18` (MIT), `lucide-react` (ISC), TypeScript (Apache-2.0), Vite, Tailwind, and Vitest (MIT), alongside open-source PostgreSQL, SQLite, and ClamAV (GPL-2.0+) running out-of-process. AuditPulse source is **MIT Licensed**.

### 45. **What work was completed by the team?**
Team GLIMMER (`SARUKKESH-M`) directed the domain model (`ISO27001` + `DPDP2023`, `ONE PROOF, MANY LAWS`, Trust Score formula), selected zero-auto-billing cloud providers (Supabase Free + Render + Vercel + GHA), reviewed and accepted/rejected code diffs, isolated M4/unmerged changes out of `9df6e5a`, managed OAuth/storage secrets, and performed manual verification gates.

---

## 12. Deployment and Operational Readiness

### 46. **How are Render, Vercel, Supabase, and GitHub Actions wired together?**
Vercel builds `frontend/` (`dist/`) with `VITE_API_URL` pointing to Render; Render serves FastAPI (`workers=1`) with all private `AUDITPULSE_*` variables, connecting over TLS/asyncpg to Supabase PostgreSQL and S3v4 to Supabase private storage; GitHub Actions holds only `AUDITPULSE_API_URL` and `AUDITPULSE_SCAN_CALLBACK_SECRET` to run `.github/workflows/clamav-scan.yml` via `workflow_dispatch`.

### 47. **Has the live production ClamAV workflow been verified?**
**Not yet verified.** While the workflow YAML, runner script (`scripts/run_clamav_scan.py`), signed endpoints, and Supabase Storage client are implemented and unit-tested, an end-to-end automated scan triggered from production upload (`AUDITPULSE_SCAN_DISPATCH_ENABLED=true`) through live GitHub Actions execution back to `PENDING_REVIEW` on `9df6e5a` remains unverified.

### 48. **Is Docker Compose runtime verified?**
**No — unverified.** `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, and `frontend/nginx.conf` (`/api/` reverse proxy) are included in `9df6e5a` for containerized setups, but full `docker compose up --build` runtime execution has not been tested.

---

## 13. Limitations and Future Improvements

### 49. **Why are `CLEAN` uploads stopped at `PENDING_REVIEW`?**
Because malware-free does **not** equal compliance-valid. A clean PDF could be an outdated policy, wrong document, or empty boilerplate; therefore, `9df6e5a` stops at `PENDING_REVIEW` (`evidence_id=None`) until **M4** introduces explicit `ADMIN` compliance review and controlled promotion (`evidence_reviews`) into `Evidence(status="present")`.

### 50. **What is the expired `RUNNING` lease recovery limitation in baseline `9df6e5a`?**
In `9df6e5a`, `reclaim_abandoned_jobs()` queries expired `RUNNING` rows without `FOR UPDATE SKIP LOCKED` or atomic conditional updates, runs **only** inside `/internal/scans/claim` (not on `/scan` or `/scan-status` or a periodic timer), and pushes `available_at` `5–300s` into the future (`RETRY_WAIT`), making the recovered job unclaimable inside that same `/internal/scans/claim` call. A separate local recovery fix exists outside `9df6e5a` and is not yet merged.

---

## 14. Difficult Judge Questions

### 51. **Why should we trust a compliance platform that has not completed live production E2E verification?**
You should trust what is provably verified and respect the stated boundaries on what is not. Core cryptographic ledger integrity, Google OAuth token/nonce/session validation, upload size/format/DOCX-XXE defenses, `ADMIN`/`USER` ownership checks, and fail-closed `ClamAVScanner` frame parsing are verified in code and backed by `23` backend + `13` frontend test files — while we explicitly flag live GHA E2E and M1–M3 load benchmarks as unverified rather than staging fake demos.

### 52. **What prevents a malicious administrator from manipulating records?**
At the **application layer**, `LedgerEntryRecord` ORM listeners block updates/deletes, PostgreSQL triggers (`trg_ledger_entries_immutable`, `trg_ledger_entries_no_truncate`) reject `UPDATE`/`DELETE`/`TRUNCATE`, `ensure_user_role()` blocks self-escalation after initial login, and `GET /ledger/verify` exposes chain/Merkle mismatches. **Honestly**, a superuser with direct Supabase database console credentials could disable SQL triggers or rewrite history — which is why future roadmaps anchor Merkle roots externally (immutable external witness / WORM log) and keep `EvidenceReview` human approvals segregated.

### 53. **Can an administrator alter the evidence history?**
Through the AuditPulse HTTP API and normal database connections, **no**: there are no `UPDATE` or `DELETE` endpoints for `ledger_entries` or `evidence`, database triggers abort SQL mutations on `ledger_entries`, and `POST /ledger/tamper/{seq}` returns `403` in production (only modifying the local JSONL cache in `development` mode). Any raw out-of-band SQL alteration breaks `payload_hash`, `leaf_hash`, or `merkle_root` verification unless the entire database chain is forged coherently.

### 54. **Why are M1–M3 benchmarks still missing?**
Development effort focused first on security correctness — closing IDOR gaps (`aefbcc3`), replacing R2 after billing-risk review with zero-cost Supabase Storage (`51a98d1`), ensuring database-authoritative outbox consistency, and validating upload streams (`10 MiB` cap). Running artificial load tests against Render Free / Supabase Free before closing the expired-lease recovery bug would risk hitting free-tier quotas before staging telemetry is ready.

### 55. **What happens when GitHub Actions is unavailable?**
Uploads do **not** fail or bypass quarantine: `upload_manual_evidence()` persists the file securely in private quarantine storage (`AWAITING_SCAN`) and creates a `QUEUED` `ScanJob`. When `dispatch_scan_workflow()` encounters a GitHub API failure or timeout (`10s`), it sets `dispatch_status = "dispatch_failed"`, records a sanitized error message without leaking tokens, keeps `evidence_id = None`, and allows an authorized owner or `ADMIN` to retry safely later via `POST /evidence/documents/{document_id}/scan`.

### 56. **What is the biggest technical limitation in the current prototype?**
Two tightly coupled gaps in `9df6e5a`: functionally, **M4 evidence review/promotion is excluded**, so uploaded `CLEAN` documents pause at `PENDING_REVIEW` without affecting compliance Trust Scores; operationally, **`reclaim_abandoned_jobs()` is non-atomic and delays immediate re-claiming**, alongside unverified live production GitHub Actions E2E execution. Both are isolated cleanly and ready for targeted follow-on PRs without architectural rewrites.

### 57. **What would you improve next if given another month?**
Four concrete priorities: **(1)** merge, test, and deploy the separate expired-lease recovery fix plus run full live GHA + ClamAV production E2E verification and retire temporary `GET /admin/diagnostics/storage`; **(2)** implement **M4** `ADMIN` review queue & controlled promotion (`evidence_reviews` → `Evidence(status="present")`); **(3)** restrict M0 approval/rulepack endpoints strictly to `ADMIN` + move rate limiters to Redis for multi-worker scaling + add M1–M3 staging benchmarks; and **(4)** add **M5** HMAC-verified GitHub webhooks and external Merkle root witnessing.
