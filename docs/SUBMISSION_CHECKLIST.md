# AuditPulse — Unstop Round 2 Submission Readiness Checklist (Baseline `9df6e5a`)

**Project:** AuditPulse (`SARUKKESH-M/AUDIT-PULSE`)  
**Team:** Team GLIMMER (`SARUKKESH-M`)  
**Baseline Commit:** `9df6e5a` (Clean **M1–M3** Prototype; **M4/M5 Excluded**)  
**Submission Target:** Unstop Round 2 — Engineer & Secure

> **Evidence Rule:** A deliverable or check is marked `[x]` (`COMPLETE`) **only** when independently verified in repository artifacts or executed tool output. Unexecuted suites, unapproved local proposals, uncaptured demo media, and unverified cloud E2E flows remain marked `[ ]` (`PENDING`, `NEEDS REVIEW`, or `NOT VERIFIED`).

---

## 1. Submission Overview

| Unstop Round 2 Requirement | Status | Evidence Available Locally / in Git | Remaining Work | Safe to Claim Complete? |
|---|---|---|---|---|
| **Working Prototype (`M1–M3`)** | **NEEDS REVIEW** | M1–M3 backend (`34` routes, `17` ORM tables) & frontend (`10` views, `ManualUploadModal`) exist at `9df6e5a` | Execute fresh `9df6e5a` backend/frontend suites & build; verify live GHA ClamAV E2E & Vercel Google OAuth parity | **No** |
| **GitHub Repository Source Code** | **NEEDS REVIEW** | Clean `9df6e5a` (`164` tracked files) exists on `origin/main`; local workspace currently on `4835af8` with uncommitted doc drafts & pre-existing M4 files | Review, approve, and cleanly land M1–M3 docs onto a clean `9df6e5a`-based branch/PR without M4 leaks | **No** |
| **System Architecture Documentation** | **NEEDS REVIEW** | [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) (`456` lines, 18 sections, 4 Mermaid diagrams verified locally against `9df6e5a`) | Commit and push approved file to GitHub repository | **No** |
| **README with Installation Instructions** | **NEEDS REVIEW** | [README_PROPOSAL.md](../README_PROPOSAL.md) (`526` lines) drafted & verified locally; root [README.md](../README.md) (`424` lines) still contains outdated M0 content | Obtain explicit user approval to replace `README.md`, then commit & push cleanly | **No** |
| **Testing & Benchmarking Evidence** | **NOT VERIFIED** | [BENCHMARKS.md](BENCHMARKS.md) (`171` lines) documents M0 mock benchmarks (`0.0391s`–`0.522s`) & honest `Not measured` M1–M3 gaps; `23` BE + `13` FE test files present | Run fresh `23` BE modules, `13` FE suites, `npm run build` on `9df6e5a`; execute M1–M3 staging benchmarks | **No** |
| **Demo Video (`<= 5:00`)** | **PENDING** | [DEMO_SCRIPT.md](DEMO_SCRIPT.md) (`196` lines, `300s` timeline) drafted locally | Capture fallback screenshots, verify live/staging demo environment, record & review `<= 5:00` video | **No** |
| **AI Tools & Open-Source Disclosure** | **NEEDS REVIEW** | [AI_TOOLS_DISCLOSURE.md](AI_TOOLS_DISCLOSURE.md) (`192` lines, verified against `requirements.txt`, `package.json`, `importlib.metadata`, `LICENSE`) | Obtain Team GLIMMER confirmation of unrecorded M1–M3 AI model versions/external tools; commit & push | **No** |

---

## 2. Prototype Scope and Baseline

Verify scope discipline before submission:
- [x] **Clean Baseline Commit Identified:** `9df6e5a` (`Merge pull request #1 from SARUKKESH-M/deployment/m1-m3-supabase-diagnostic`) verified in Git history (`164` tracked files).
- [x] **M4 & M5 Excluded from Baseline Scope Claims:** `CLEAN` uploads stop at `PENDING_REVIEW` (`evidence_id=None`); no M4 review routes, promotion-to-`Evidence(status="present")` logic, or M5 webhook listeners are claimed as implemented.
- [ ] **Local Workspace Separation Verified Before Push:** Ensure pre-existing local uncommitted M4 files (`evidence_review.py`, `test_evidence_review.py`, `test_m4_r3_ledger_integrity.py`, etc.) and local `4835af8` branch artifacts are excluded from any clean `9df6e5a` submission push.

---

## 3. GitHub Repository Readiness

Inspecting the repository target (`SARUKKESH-M/AUDIT-PULSE`):
- [x] **Open-Source License Verified:** Root [LICENSE](../LICENSE) contains MIT License (`Copyright (c) 2026 SARUKKESH-M (Team GLIMMER)`).
- [x] **Secret Exclusion Verified in `9df6e5a`:** `.gitignore` excludes `.env`, database files, JSONL ledgers, and test caches; zero credentials committed at `9df6e5a`.
- [ ] **Documentation Changes Committed Cleanly:** `README_PROPOSAL.md` approval and updated `docs/` files (`SYSTEM_ARCHITECTURE.md`, `AI_TOOLS_DISCLOSURE.md`, `BENCHMARKS.md`, `DEMO_SCRIPT.md`, `JUDGE_FAQ.md`, `SUBMISSION_CHECKLIST.md`) remain uncommitted locally (`PENDING` review & clean commit/push).
- [ ] **Repository Link Check on GitHub Post-Push:** Confirm public visibility, clean `main` branch rendering on GitHub, and working relative links after authorized push.

---

## 4. Working Prototype Verification

### Implemented Architecture Components (`9df6e5a`)
- [x] **M1 Auth & RBAC Code Present:** Google OAuth (`auth_service.py`), `AuthNonce`, `RedeemedGoogleToken`, `UserSession`, `UserRole` (`ADMIN`/`USER`), and `_authorize_document_access()`.
- [x] **M2 Manual Upload Code Present:** Multipart streaming (`<= 10 MiB`), 9 validated formats, magic-byte/DOCX-XXE checks, SHA-256 duplicate flagging, private storage backends (`SupabaseStorageBackend`, `R2StorageBackend`, `LocalStorageBackend`), and React `ManualUploadModal`.
- [x] **M3 Antivirus Queue & Ledger Code Present:** `ScanJob`, `.github/workflows/clamav-scan.yml`, `scripts/run_clamav_scan.py`, `ClamAVScanner` (`zINSTREAM`), HMAC `CLAIM`/`CALLBACK`, `ScanRunnerNonce`, `ledger_outbox`, and `ledger_entries`.

### Mandatory M3 Security & Reliability Boundaries
- `CLEAN` ClamAV scan verdicts transition strictly to **`PENDING_REVIEW`** (`review_status="PENDING_REVIEW"`, **`evidence_id=None`**).
- `CLEAN` does **not** automatically approve evidence, promote into `Evidence(status="present")`, or alter compliance Trust Scores.
- A green GitHub Actions workflow (`exit 0`) does **not** prove a `CLEAN` verdict (runner exits `0` on `"no eligible job"`, `INFECTED`, and `ERROR` callbacks too).
- Baseline `9df6e5a` retains the **expired `RUNNING` lease recovery limitation** (`reclaim_abandoned_jobs()` is unlocked/non-atomic, triggered only inside `/internal/scans/claim`, and schedules `RETRY_WAIT` in the future).
- The **separate local recovery fix is not merged** into baseline `9df6e5a` and must not be claimed as shipped.
- **Live production antivirus E2E remains unverified** (`NOT VERIFIED`).

### Outstanding Prototype Runtime Checks
- [ ] Verify end-to-end live flow (`Google Sign-In` → `Collect` → `Upload Document` → `ClamAV Scan` → `PENDING_REVIEW` → `Ledger Verify` → `PDF Export`) on clean `9df6e5a` deployment.

---

## 5. README and Installation Documentation

- [x] **Proposal Authored & Locally Verified:** [README_PROPOSAL.md](../README_PROPOSAL.md) (`526` lines) covers all 18 sections, all 47 individual env vars, all 34 API routes, and Section 4 Mermaid diagram with `SupaPG` DB boundary (`9df6e5a`-accurate).
- [ ] **Current Root [README.md](../README.md) Status (`NEEDS REVIEW`):** Still contains legacy M0 ActTrident documentation (`424` lines) referencing outdated features/counts; **do not treat `README_PROPOSAL.md` as active until approved**.
- [ ] **User Approval Required:** Explicitly review and approve replacing `README.md` with `README_PROPOSAL.md` (and retiring/removing `README_PROPOSAL.md`), then test installation commands verbatim in a clean clone.

---

## 6. System Architecture Documentation

- [x] **Drafted & Verified Against `9df6e5a`:** [docs/SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) (`456` lines) contains all 18 required sections, 8 GFM tables, all 17 ORM tables, and all 4 Mermaid diagrams (High-Level, Evidence Upload, M3 Antivirus Sequence, and Supabase PostgreSQL Boundary containing `ledger_entries` & `ledger_outbox`).
- [x] **Honest Scope & Boundaries:** Explicitly labels M4/M5 excluded, baseline `9df6e5a` lease-recovery limitation unfixed, `PENDING_REVIEW` non-promotion, and unverified Docker/live GHA status.
- [ ] **Pending Git Publication:** Commit and push updated `docs/SYSTEM_ARCHITECTURE.md` cleanly to target repository branch.

---

## 7. Testing Evidence

Status classification of verification suites at baseline `9df6e5a`:

| Test Suite / Verification Target | Status | Recorded Details | Required Action |
|---|---|---|---|
| **Backend Suites Present (`23` `test_*.py` modules)** | **PENDING** | Verified present in `git ls-tree 9df6e5a`; earlier M0 docs cited legacy `80 passed, 1 skipped` (7 tables only) — invalid for M1–M3 | [ ] Run full `pytest -v` on clean `9df6e5a` using isolated SQLite override (`AUDITPULSE_DATABASE_URL`) |
| **Frontend Component Suites (`13` `*.test.tsx` files)** | **PENDING** | Verified present in `git ls-tree 9df6e5a`; earlier M0 docs cited legacy `2 passed` — invalid for M1–M3 | [ ] Run `npx vitest run --fileParallelism=false` cleanly on `9df6e5a` |
| **Frontend TypeScript & Production Build** | **PENDING** | `npm run build` (`tsc && vite build`) defined in `frontend/package.json` | [ ] Execute `npm run build` cleanly on `9df6e5a` and record exit status |
| **Live Production GHA + ClamAV E2E** | **NOT VERIFIED** | `.github/workflows/clamav-scan.yml` + `scripts/run_clamav_scan.py` exist in `9df6e5a` | [ ] Verify automated dispatch, runner claim, presigned S3 fetch, `clamd` scan, and `PENDING_REVIEW` callback live |
| **Docker Compose Runtime** | **NOT VERIFIED** | `docker-compose.yml`, Dockerfiles, `frontend/nginx.conf` present in `9df6e5a` | [ ] Run `docker compose up --build` if claiming container readiness, or explicitly mark unverified |

---

## 8. Benchmarking Evidence

- [x] **Documentation Updated Honestly:** [docs/BENCHMARKS.md](BENCHMARKS.md) (`171` lines, 12 sections) preserves historical M0 mock results (`0.0391s` append, `0.522s` verify, `0.0283s` mock collect, `0.0972s` mock pipeline, `0.0577s` PDF) strictly labeled as legacy SQLite/JSONL mock baselines (`2026-12-14T08:28:25+00:00`).
- [ ] **M1–M3 Performance Benchmarks (`NOT VERIFIED` / `Not measured`):** Upload streaming throughput (`1–10 MiB`), Supabase S3 latency, PostgreSQL `ledger_entries` + `ledger_outbox` advisory-locked throughput, GitHub Actions dispatch + `freshclam` + `clamd` end-to-end latency, and concurrent API latency are all **`Not measured`**.
- [ ] **Optional Pre-Submission Action:** Execute M1–M3 benchmarks in an isolated staging environment (never load-test production Free tiers) or leave explicitly disclosed as `Not measured`.

---

## 9. Security and Privacy Review

- [x] **Secrets Hygiene Audited:** All 7 local docs verified free of passwords, API tokens, database URIs, signed URLs, and personal email leaks.
- [x] **Code-Level Security Controls Documented Accurately (`9df6e5a`):** Production secret-strength validator (`>= 32` bytes), `SessionAuthMiddleware`, `SecurityHeadersMiddleware`, upload rate limiters, MIME/magic-byte/DOCX-XXE filtering, `_authorize_document_access` IDOR guard, HMAC `CLAIM`/`CALLBACK` + `ScanRunnerNonce`, `sanitize_ledger_payload()`, and `_redact_secrets()`.
- [ ] **Retire Temporary Diagnostic After Attestation:** Plan retirement of `GET /admin/diagnostics/storage` once Supabase S3 readiness is permanently attested.
- [ ] **Track Known Baseline Hardening Backlog:** Do not claim expired `RUNNING` lease recovery fix is active until separate recovery PR is reviewed, merged, and deployed.

---

## 10. AI Tools and Open-Source Disclosure

- [x] **Disclosure Drafted & Package Metadata Verified:** [docs/AI_TOOLS_DISCLOSURE.md](AI_TOOLS_DISCLOSURE.md) (`192` lines, 11 sections) separates runtime/dev dependencies (`importlib.metadata`, `node_modules/*/package.json`), open-source software vs. managed cloud services, and confirms **zero runtime AI/LLM SDKs** across all `164` files in `9df6e5a`.
- [ ] **Team Confirmation Required (`NEEDS REVIEW`):** Confirm whether any additional AI tools/assistants beyond **Z.ai Agent (`GLM-5.2`)** and **Antigravity (Google)**—or specific underlying Antigravity model versions during M1–M3—must be named explicitly by Team GLIMMER (`SARUKKESH-M`).

---

## 11. Demo Video Preparation

- [x] **5-Minute Script Prepared:** [docs/DEMO_SCRIPT.md](DEMO_SCRIPT.md) (`196` lines, 14 sections, exact `300s / 5:00` timeline covering Auth, Dashboard, Upload, Antivirus boundaries, Mapping, Ledger, Closing, Prep & Backup).
- [ ] **Capture Fallback Screenshots & JSON Traces:** Capture Overview, Upload Modal (`201` + SHA-256), `PENDING_REVIEW` status, Control Mappings, and `GET /ledger/verify` outputs (never exposing Bearer tokens, `.env`, or secrets).
- [ ] **Record & Verify Final Demo Video (`PENDING`):** Record at `1920x1080`, verify total length `<= 5:00` (`4:45` target), clear microphone audio, and accurate spoken disclosure of M3 boundaries.

---

## 12. Supporting Documentation

- [x] **Judge Q&A Prepared:** [docs/JUDGE_FAQ.md](JUDGE_FAQ.md) (`234` lines, 14 sections, `57` concise questions covering architecture, security boundaries, honest limitations, and difficult judge questions).
- [x] **Submission Checklist Updated:** This document ([docs/SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md)) reflects actual evidence at `9df6e5a` and workspace state.
- [ ] **Publish Documentation Bundle:** Commit and push all approved `docs/` files cleanly to GitHub after user sign-off.

---

## 13. Deployment and Environment Readiness

- [ ] **Vercel Production & Preview Parity (`NEEDS REVIEW`):** Confirm `VITE_GOOGLE_CLIENT_ID` and `VITE_API_URL` point accurately to the target Google Client ID and Render API URL across active deployment URLs without broken Preview auth.
- [ ] **Render Single-Worker Production Config (`NEEDS REVIEW`):** Confirm `AUDITPULSE_ENVIRONMENT=production`, `AUDITPULSE_STORAGE_BACKEND=supabase`, PostgreSQL Session Pooler URL, Google Client ID, `AUDITPULSE_ADMIN_BOOTSTRAP_EMAIL`, `AUDITPULSE_SCAN_DISPATCH_ENABLED`, `AUDITPULSE_GITHUB_ACTIONS_TOKEN`, and matching `AUDITPULSE_SCAN_CALLBACK_SECRET` are verified outside Git.
- [ ] **GitHub Actions Secrets Parity:** Confirm `AUDITPULSE_API_URL` and `AUDITPULSE_SCAN_CALLBACK_SECRET` match Render backend configuration.
- [ ] **Clean Initial Ledger State:** Confirm no synthetic test `backend/data/ledger.jsonl` exists before any fresh DB boot (`import_legacy_jsonl_if_db_empty()`).

---

## 14. Final Pre-Submission Checklist

All **9 critical unresolved items** tracked prior to Unstop Round 2 lock-in:

1. [ ] **Fresh Backend Regression on Clean `9df6e5a`:** Execute all `23` `test_*.py` modules with isolated SQLite override and record exact pass/skip/fail output.
2. [ ] **Fresh Frontend Vitest Run on Clean `9df6e5a`:** Execute all `13` `*.test.tsx` suites and record exact pass/fail output.
3. [ ] **Fresh Frontend Production Build on Clean `9df6e5a`:** Execute `npm run build` (`tsc && vite build`) cleanly with zero errors.
4. [ ] **Live Production GitHub Actions + ClamAV E2E Verification:** Complete and verify one real production scan cycle (`upload` → `dispatch` → `claim` → presigned S3 → `clamd` → `callback` → `PENDING_REVIEW`).
5. [ ] **M1–M3 Staging Performance Benchmarks:** Measure upload hashing, Supabase S3, PostgreSQL ledger/outbox, GHA/ClamAV latency, and concurrent API behavior in staging (or explicitly retain `Not measured` status).
6. [ ] **Docker Compose Runtime Verification:** Run `docker compose up --build` end-to-end (or keep explicitly marked unverified).
7. [ ] **Demo Screenshots & Fallback Recording Assets + Final `<= 5:00` Video:** Produce and review all visual media without exposed secrets.
8. [ ] **Team Confirmation on AI Tool / Model Disclosure:** Team GLIMMER (`SARUKKESH-M`) confirms exact M1–M3 AI model identifiers/external assistants in `docs/AI_TOOLS_DISCLOSURE.md`.
9. [ ] **User Approval & Clean Git Push for `README_PROPOSAL.md` + `docs/`:** User approves replacing `README.md` with `README_PROPOSAL.md` and pushes documentation cleanly without leaking M4/unmerged files.

---

## 15. Outstanding Issues and Risks

| Risk / Issue | Severity | Impact on Unstop Evaluation | Mitigation / Resolution Path |
|---|---|---|---|
| **Outdated `README.md` & Uncommitted Docs** | **High** | Judges visiting GitHub `main` see legacy M0 `README.md` and outdated M0 `docs/` until approved drafts are committed and pushed | Obtain user approval on `README_PROPOSAL.md`, commit clean doc bundle against `9df6e5a`, push |
| **No Recorded Demo Video / Screenshots Yet** | **High** | Demo video (`<= 5:00`) is a mandatory Round 2 submission deliverable | Capture fallback screenshots and record/verify video per `DEMO_SCRIPT.md` |
| **Unverified Fresh `9df6e5a` Test Counts** | **Medium** | Citing M0 (`80` passed / `2` frontend) misrepresents M1–M3; must run `23` BE + `13` FE suites cleanly | Run full isolated regression + `npm run build` on `9df6e5a` and update test records |
| **Live Production GHA ClamAV E2E & Lease Recovery Limitation** | **Medium** | Live GHA `AUDITPULSE_SCAN_DISPATCH_ENABLED=true` E2E is unverified on `9df6e5a`, and expired `RUNNING` lease recovery is non-atomic | Disclose honestly in demo/FAQ; verify E2E and follow up with separate lease-recovery PR |
| **Local Workspace Contains Unmerged M4 Files** | **Medium** | Accidental `git add .` would mix incomplete M4 code into the clean M1–M3 baseline | Stage explicitly by file path only on a clean `9df6e5a` branch/worktree |

---

## 16. Final Submission Readiness Assessment

**Overall Classification: `NOT READY`**

### Reasoning
AuditPulse's **codebase at `9df6e5a`** (M1 auth/RBAC/ownership, M2 quarantine upload, M3 ClamAV workflow + HMAC + Merkle DB/outbox) and **locally drafted documentation suite** (`README_PROPOSAL.md`, `SYSTEM_ARCHITECTURE.md`, `AI_TOOLS_DISCLOSURE.md`, `BENCHMARKS.md`, `DEMO_SCRIPT.md`, `JUDGE_FAQ.md`, `SUBMISSION_CHECKLIST.md`) are technically solid and mutually consistent. However, documentation existing locally does **not** make a submission ready:
- Root [README.md](../README.md) on GitHub still contains stale M0 documentation (`README_PROPOSAL.md` awaits explicit replacement approval), and none of the revised M1–M3 docs are committed/pushed to the public repository yet.
- Zero demo video recording or fallback screenshots have been created.
- Fresh `9df6e5a` backend (`23` modules), frontend (`13` suites), `npm run build`, live production GHA ClamAV E2E, and team AI-model confirmations remain incomplete.

### Minimum Conditions to Satisfy Before Submitting on Unstop
1. **Run and pass** `pytest -v` (`23` modules, isolated SQLite), `npx vitest run` (`13` suites), and `npm run build` on clean baseline `9df6e5a`.
2. **Confirm Team AI Disclosure** details in `docs/AI_TOOLS_DISCLOSURE.md`.
3. **Approve and apply** `README_PROPOSAL.md` → `README.md`, then **commit and push** only the verified M1–M3 documentation bundle cleanly to GitHub (keeping M4/unmerged files excluded).
4. **Verify live deployment auth parity** (Vercel `VITE_GOOGLE_CLIENT_ID` + Render API) and either verify live GHA ClamAV E2E or present pre-verified local/staging evidence transparently alongside documented M3 boundaries.
5. **Capture fallback screenshots and record/verify** the `<= 5:00` demo video following `docs/DEMO_SCRIPT.md`.
