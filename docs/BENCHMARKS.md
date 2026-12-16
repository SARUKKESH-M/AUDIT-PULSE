# AuditPulse — Performance Benchmarks & Verification Evidence (Baseline `9df6e5a`)

**Project:** AuditPulse (`SARUKKESH-M/AUDIT-PULSE`)  
**Baseline Commit:** `9df6e5a` (Clean M1–M3 Prototype)  
**Evaluation Scope:** Unstop Round 2 — Engineer & Secure

> **Evidence Integrity Notice:** Historical numbers in Section 4 reflect **legacy M0** single-threaded SQLite/JSONL mock-mode runs recorded at `2026-12-14T08:28:25+00:00` via `scripts/run_benchmarks.py`. All M1–M3 production-path areas (PostgreSQL, Supabase Storage, upload validation/hashing, GitHub Actions dispatch, ClamAV scanning, and concurrent API latency) have **Not measured** benchmark results at baseline `9df6e5a` and are labeled explicitly as such without estimation or load testing against production.

---

## 1. Benchmarking Overview

AuditPulse includes a standalone benchmark harness ([scripts/run_benchmarks.py](../scripts/run_benchmarks.py)) designed during M0 to verify local cryptographic ledger throughput, deterministic control evaluation, and audit report export latency in complete isolation from development or production databases.

During M1–M3, the system architecture expanded from a single-file local JSONL/SQLite prototype (`7` core tables) to an authenticated, multi-service architecture (`17` ORM tables, Supabase PostgreSQL pooler connections, private S3 quarantine storage, multipart streaming validation, SHA-256 hashing, transactional `ledger_outbox`, and ephemeral GitHub Actions ClamAV scanning). Consequently:
- **M0 local micro-benchmarks** remain documented for historical baseline continuity on core hashing, evaluation, and PDF/CSV generation.
- **M1–M3 end-to-end distributed latency and throughput** are explicitly **Not measured** in this baseline.

---

## 2. Test Environment

### Historical M0 Benchmark Run Environment (Verified from `9df6e5a` `docs/BENCHMARKS.md`)
- **Timestamp:** `2026-12-14T08:28:25+00:00`
- **Python Version:** `3.12.10`
- **Database Engine:** Local file-based SQLite via `sqlite+aiosqlite://` inside disposable `tempfile.mkdtemp()` directories
- **Ledger Target:** Local temporary `Ledger` JSONL files (`bench_ledger.jsonl`, `bench_verify.jsonl`, `bench_pipeline.jsonl`, `bench_pdf.jsonl`) using stdlib `hashlib` SHA-256 and `Ledger._rebuild_peak()` MMR peak accumulator
- **Network / Execution Mode:** Mock mode — **no network I/O**, no GitHub REST API calls, no PostgreSQL/Supabase connections, no S3 uploads, and no `clamd` scanning; single-threaded synchronous/sequential execution (`asyncio.gather` not used)
- **Cleanup & Isolation:** Verified by regression suite [backend/tests/test_benchmark_isolation.py](../backend/tests/test_benchmark_isolation.py) (temporary directories are deleted in `finally` blocks even on simulated exceptions)

### Target M1–M3 Deployment Topology (No Load Tests Executed)
- **Backend Host:** Single-worker FastAPI (`uvicorn app.main:app`) targeting Render Free (`AUDITPULSE_ENVIRONMENT=production`)
- **Database:** Supabase Free PostgreSQL (Session Pooler port `5432` or Transaction Pooler port `6543`, `asyncpg==0.30.0`, `pool_size=5`, `max_overflow=5`)
- **Object Storage:** Supabase Free private S3 bucket (`boto3==1.35.99`, SigV4 path-style)
- **Antivirus Runner:** Ephemeral GitHub Actions (`ubuntu-latest`) installing APT `clamav` + `clamav-daemon` + `freshclam`

---

## 3. Benchmark Methodology

The benchmark script ([scripts/run_benchmarks.py](../scripts/run_benchmarks.py)) executes five isolated measurements using `time.perf_counter()`:

```powershell
# Executed cleanly from repository root without touching dev/prod databases:
.\backend\.venv\Scripts\python.exe scripts/run_benchmarks.py
```

1. **`bench_ledger_append(n=1000)`:** Instantiates `Ledger` in a temp directory and sequentially calls `ledger.append("check", f"c{i}", ...)` 1,000 times (`prev_leaf_hash` SHA-256 chain + incremental `O(log n)` MMR peak update + cached handle write/flush).
2. **`bench_ledger_verify(n=1000)`:** Appends 1,000 entries to a temp JSONL file, then times `ledger.verify()` recomputing canonical JSON payload hashes, sequential leaf hashes, and full `_merkle_root()` consistency across all 1,000 rows.
3. **`bench_evidence_collection()`:** Initializes a fresh temp SQLite DB, loads `iso27001.yaml` (`6` controls), and times `collect_evidence_for_framework(session, "bench/repo", "ISO27001")` in mock mode (`AUDITPULSE_GITHUB_TOKEN` unset).
4. **`bench_full_pipeline()`:** Creates an isolated temp SQLite DB and temp singleton `Ledger`, then measures end-to-end sequential execution of `collect_evidence_for_framework()` (`6` controls) → `evaluate_evidence()` → `gather_report_data()` → `generate_csv()` → `generate_pdf()`.
5. **`bench_pdf_generation()`:** Prepares one report dataset from `iso27001.yaml` mock evaluation, then times `10` sequential calls to ReportLab `generate_pdf(report)`.

---

## 4. Existing M0 Benchmark Results

> **Scope Warning:** The table below preserves the exact historical **legacy M0 SQLite/JSONL mock-mode** measurements stored in `9df6e5a` (`2026-12-14T08:28:25+00:00`). These numbers do **not** measure M1–M3 production PostgreSQL, Supabase Storage, ClamAV, or multi-user API performance.

| Benchmark | Sample Size (`N`) | Recorded Elapsed Time | Measured Rate | Unit | Runtime Condition |
|---|---:|---:|---:|---|---|
| Ledger Append (`bench_ledger_append`) | `1,000` | `0.0391` seconds | `25,591` | `entries/sec` | Legacy M0 temp JSONL file (mock/local) |
| Ledger Verify (`bench_ledger_verify`) | `1,000` | `0.522` seconds | `1,916` | `entries/sec` | Legacy M0 temp JSONL file (mock/local) |
| Mock Evidence Collection (`bench_evidence_collection`) | `6` | `0.0283` seconds | `212` | `controls/sec` | Legacy M0 temp SQLite, mock GitHub mode |
| Mock Full Pipeline (`collect->evaluate->report->CSV->PDF`) | `1` | `0.0972` seconds | `10.3` | `runs/sec` | Legacy M0 temp SQLite + temp JSONL, mock mode |
| PDF Generation (`bench_pdf_generation`) | `10` | `0.0577` seconds | `173` | `PDFs/sec` | Legacy M0 ReportLab A4 sequential builds |

---

## 5. Ledger Performance

- **What M0 Measurements Demonstrate:**
  - Locally appending `1,000` entries to a cached JSONL file using stdlib SHA-256 and incremental MMR peak folding (`Ledger._rebuild_peak()`) completed in `0.0391s` (`25,591 entries/sec`).
  - Full cryptographic re-verification (`ledger.verify()`) across `1,000` JSONL entries took `0.522s` (`1,916 entries/sec`) because verification recomputes every `payload_hash`, `leaf_hash`, and level-by-level `_merkle_root()` digest.
- **What Is Not Measured in M1–M3:**
  - In baseline `9df6e5a`, `ledger_entries` (PostgreSQL/SQLite) is authoritative, synchronized via `ledger_outbox` (`reconcile_ledger_outbox()`) under PostgreSQL `pg_advisory_xact_lock` (`append_db_ledger_entry()`), and then mirrored to `backend/data/ledger.jsonl`.
  - **PostgreSQL ledger and outbox throughput (`enqueue_outbox_event` → `reconcile_ledger_outbox` → `append_db_ledger_entry` under `pg_advisory_xact_lock`):** **Not measured**.

---

## 6. Evidence Processing Performance

| Measurement Area | Implementation Path in `9df6e5a` | Status |
|---|---|---|
| **Mock GitHub Evidence Collection (`6` ISO27001 controls)** | `github_adapter.collect_evidence_for_framework()` (no network) | `0.0283` seconds (`212 controls/sec`, legacy M0 mock SQLite only) |
| **Live GitHub REST API Collection (`PyGithub`)** | Threaded REST calls (`file` + branch protection) with `AUDITPULSE_GITHUB_TOKEN` | **Not measured** |
| **Manual Upload Validation & SHA-256 Streaming (`1 B` – `10 MiB`)** | `evidence_upload.upload_manual_evidence()` (`64 KiB` chunk stream, magic bytes, DOCX XML anti-XXE/ZIP-bomb checks, UTF-8/JSON/CSV parsing, duplicate query) | **Not measured** |
| **PDF & CSV Export Rendering** | `exporter.generate_pdf()` (`10` sequential builds = `0.0577s`, `173 PDFs/sec`), CSV inside full pipeline (`0.0972s` total) | Legacy M0 sequential mock dataset only |

---

## 7. Antivirus Scanning Performance

No runtime timing benchmarks exist for the M3 antivirus scanning pipeline at baseline `9df6e5a`:

| Antivirus Stage | Implementation Path (`9df6e5a`) | Recorded Latency / Throughput |
|---|---|---|
| **GitHub Actions `workflow_dispatch` Latency** | `dispatch_scan_workflow()` → GitHub REST API → runner queue + VM spin-up + `apt install clamav clamav-daemon` + `freshclam` signature DB sync | **Not measured** |
| **Runner Signed Claim & Scoped Download** | `POST /internal/scans/claim` + S3 presigned `GET` streaming (`<= 10 MiB`) + SHA-256 validation | **Not measured** |
| **ClamAV End-to-End Scanning Latency** | `ClamAVScanner.scan_stream()` (`zINSTREAM` over `/var/run/clamav/clamd.ctl`) + `POST /internal/scans/callback` + DB/outbox commit | **Not measured** |

*(Code note: `.github/workflows/clamav-scan.yml` defines a job `timeout-minutes: 10`, and `ScanJob` leases default to `AUDITPULSE_SCAN_JOB_LEASE_SECONDS = 120`s with `ClamAVScanner` socket timeouts of `5.0`s connect and `30.0`s scan. Those are timeout ceilings, not measured latencies.)*

---

## 8. Database and Storage Performance

| Storage / Database Metric | Architecture Detail (`9df6e5a`) | Recorded Benchmark |
|---|---|---|
| **SQLite Local Temp Operations** | File-based `sqlite+aiosqlite` in `scripts/run_benchmarks.py` | Exercised inside legacy M0 collection/pipeline (`0.0283s` / `0.0972s` total) |
| **Supabase PostgreSQL Pooler Latency** | Session Pooler (`5432`) / Transaction Pooler (`6543`, `statement_cache_size=0`), SSL `require`, `pool_size=5`, `max_overflow=5` | **Not measured** |
| **Supabase PostgreSQL Ledger & Outbox Throughput** | `ledger_outbox` FIFO reconciliation + `pg_advisory_xact_lock` serialized `ledger_entries` writes | **Not measured** |
| **Supabase Private Storage (`SupabaseStorageBackend`) Latency** | `put_stream()`, `generate_signed_download_url()`, `object_exists()`, `delete_object()` via S3v4 path-style `boto3` | **Not measured** |

---

## 9. API Performance

| Endpoint / Workload | Configuration / Rate Bounds (`9df6e5a`) | Recorded Performance |
|---|---|---|
| **API Response Latency Under Concurrent Requests** | Single Uvicorn worker (`workers=1`), async SQLAlchemy + middleware (`SecurityHeadersMiddleware`, `CORSMiddleware`, `SessionAuthMiddleware`) | **Not measured** |
| **Google OAuth Token Verification Latency (`POST /auth/google`)** | `google.oauth2.id_token.verify_oauth2_token` HTTP cert fetch + atomic `AuthNonce` + `UserSession` write | **Not measured** |
| **Configured Rate-Limit Ceilings (Not Throughput Measurements)** | `nonce_rate_limiter` (`30/60s` per IP), `auth_rate_limiter` (`15/60s` per IP), upload limiters (`20/60s` per user, `30/60s` per IP) | Guardrail limits only (**Not measured**) |

---

## 10. Test and Reliability Evidence

To avoid conflating repository test presence with freshly measured execution on `9df6e5a`, verification evidence is classified strictly into four categories:

### A. Tests Present in Clean Baseline `9df6e5a` (Verified via `git ls-tree 9df6e5a`)
- **Backend (`backend/tests/`):** `23` `test_*.py` modules:
  - *M1–M3 & Hardening:* `test_m1_foundation.py`, `test_evidence_upload.py`, `test_antivirus_scanning.py`, `test_supabase_storage.py`, `test_google_auth.py`, `test_google_auth_security.py`, `test_demo_access.py`, `test_api_security.py`, `test_config.py`, `test_database.py`, `test_ledger_protection.py`, `test_rulepack_security.py`, `test_benchmark_isolation.py`
  - *Core GRC & Ledger:* `test_health.py`, `test_rule_parser.py`, `test_github_adapter.py`, `test_evaluator.py`, `test_exporter.py`, `test_summary.py`, `test_ledger.py`, `test_ledger_optimized.py`, `test_edge_cases.py`, `test_integration.py`
- **Frontend (`frontend/src/components/tests/`):** `13` `*.test.tsx` test suites (`AppShell`, `AuditsChecks`, `CheckTable`, `Dashboard`, `DemoAccess`, `EvidenceAndLedger`, `FrameworksAndMappings`, `GoogleAuth`, `ManualEvidenceUpload`, `QaDefectFixes`, `Reports`, `RiskAndApprovals`, `TrustGauge`).
- *(Note: `test_ledger_optimized.py::test_large_run_performance` contains a unit-test rate assertion requiring 1,000 local JSONL appends to exceed `1,000 entries/sec`.)*

### B. Historical Test Results (Legacy M0 Snapshot Only)
- Prior M0 documentation (`docs/AI_TOOLS_DISCLOSURE.md` at `84ad8d4` and `docs/SUBMISSION_CHECKLIST.md`) recorded `80 passed, 1 skipped` (`84%` coverage across `1,360` statements) for the M0 backend and `2 passed` for the M0 frontend. Those counts represent the M0 7-table codebase and **must not** be cited as full M1–M3 verification.

### C. Freshly Executed Tests During This Task
- **None executed on `9df6e5a` in this documentation task:** Zero unit, integration, or load tests were run as part of authoring this file; test existence in Section 10A does not constitute a passing run claim on `9df6e5a`.

### D. Tests & Checks Not Yet Executed / Unverified on Baseline `9df6e5a`
- Full `pytest -v` run across all `23` backend modules against an isolated SQLite DB on clean `9df6e5a`.
- Full `vitest run` across all `13` frontend suites and `npm run build` on clean `9df6e5a`.
- Live production GitHub Actions ClamAV workflow end-to-end test (`AUDITPULSE_SCAN_DISPATCH_ENABLED=true`, claim, presigned S3 download, `clamd` scan, callback → `PENDING_REVIEW`).
- Live PostgreSQL outbox/ledger concurrency test and Docker Compose runtime (`docker compose up --build`).

---

## 11. Performance Limitations

1. **M0 Results Do Not Reflect Cloud I/O:** The `0.0391s`–`0.522s` M0 timings exclude network RTT to Supabase PostgreSQL (pooler TLS), Supabase S3 uploads, Google OAuth JWKS verification, GitHub API calls, and Render single-worker scheduling overhead.
2. **Global Advisory Lock on Authoritative Ledger (`ledger_entries`):** `append_db_ledger_entry()` acquires `pg_advisory_xact_lock` on PostgreSQL to preserve strict sequential `seq`, `prev_leaf_hash`, and Merkle tree continuity. High concurrent write rates serialize on this lock rather than scaling horizontally across parallel transactions.
3. **Ephemeral GitHub Actions Cold Start & `freshclam` Overhead:** Every workflow dispatch installs APT packages (`clamav`, `clamav-daemon`) and runs `freshclam` before executing `scripts/run_clamav_scan.py`, introducing non-trivial cold-start latency outside backend control. (Moreover, `120s` lease expiry risk rises if GHA queue + `freshclam` runs long after claim — compounded in `9df6e5a` by non-atomic expired-lease recovery.)
4. **Render Free Single-Worker & Process-Local Rate Limiting:** Running `workers=1` keeps SQLite locks and in-memory `SlidingWindowRateLimiter` coherent, but caps raw CPU/worker concurrency (e.g., concurrent ReportLab PDF exports or DOCX XML checks).
5. **Linear Full Verification (`O(n)`):** `verify_ledger_entries()` and `ledger.verify()` recompute all payload hashes, leaf chains, and Merkle roots across stored rows; runtime grows linearly with total audit history size.

---

## 12. Recommended Future Benchmarks

Execute these benchmarks strictly against **disposable staging/local environments** (never production Supabase or live Render Free limits):

1. **M2 Streaming Upload & Hashing Benchmark:** Measure `POST /evidence/upload` wall-clock time and peak RSS memory across `100 KiB`, `1 MiB`, `5 MiB`, and `10 MiB` payloads (`.pdf`, `.docx`, `.csv`, `.json`) against local/staging S3 storage.
2. **PostgreSQL Ledger & Outbox Throughput Benchmark:** Measure `enqueue_outbox_event()` + `reconcile_ledger_outbox()` + `append_db_ledger_entry()` latency over `N = 100` and `N = 1,000` events against an isolated PostgreSQL 17 instance (`5432` Session Pooler vs `6543` Transaction Pooler).
3. **Supabase S3 Object Latency Benchmark:** Time `SupabaseStorageBackend.put_stream()`, `generate_signed_download_url()`, presigned HTTP `GET` transfer, and `delete_object()` across `1 MiB` and `10 MiB` test objects in a dedicated staging bucket.
4. **GitHub Actions + ClamAV End-to-End Stage Breakdown:** Instrument and log wall-clock phase timings (`dispatch_to_job_start`, `apt_and_freshclam`, `claim_to_s3_fetch`, `clamd_zinstream_scan`, `callback_roundtrip`) on a test repository.
5. **Authenticated Concurrent API Benchmark:** Measure `p50`/`p95`/`p99` response times on `GET /dashboard`, `GET /evidence/documents/{id}/scan-status`, and `GET /reports/audit.pdf` under `5`, `10`, and `25` concurrent users in a staging environment.
6. **Fresh Baseline `9df6e5a` Suite Verification:** Run all `23` backend pytest modules (isolated SQLite) and `13` frontend Vitest suites + `npm run build` directly on clean commit `9df6e5a` and record the exact verified output.
