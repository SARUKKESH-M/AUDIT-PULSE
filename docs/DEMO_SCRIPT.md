# AuditPulse — 5-Minute Live & Recorded Demo Script (Baseline `9df6e5a`)

**Project:** AuditPulse (`SARUKKESH-M/AUDIT-PULSE`)  
**Submission Target:** Unstop Round 2 — Engineer & Secure  
**Baseline Scope:** Clean **M1–M3** prototype at Git commit `9df6e5a`  
**Maximum Runtime:** `5:00` (`300` seconds; rehearse to `4:45` for a 15-second speaker buffer)

> **Presenter Honesty Rule:** Showcase strictly implemented M1–M3 features verified at commit `9df6e5a`. Do **not** present M4 evidence promotion, M5 webhooks, unmerged lease-recovery patches, or unverified live production antivirus E2E completion as working baseline features.

---

## 1. Demo Objective

Demonstrate within **five minutes** how AuditPulse delivers continuous, tamper-evident Governance, Risk, and Compliance (GRC) monitoring while isolating untrusted manual document uploads through authenticated quarantine storage, streaming file inspection, out-of-process ClamAV scanning via GitHub Actions, HMAC-signed callbacks, cross-framework mapping (`ISO27001` ↔ `DPDP2023`), and a database-authoritative Merkle audit ledger.

---

## 2. Target Audience and Key Message

- **Target Audience:** Hackathon judges, security engineers, and GRC/compliance evaluators inspecting engineering rigor, security boundaries, and architecture honesty.
- **Key Message:**
  - **Continuous & Quantitative:** Turns declarative YAML frameworks into repeatable checks, risk scores (`likelihood × impact × 100`), and human check sign-off.
  - **ONE PROOF, MANY LAWS:** Reuses a single piece of technical evidence across overlapping regulations (`ISO/IEC 27001:2022` and India's `DPDP Act 2023`).
  - **Fail-Closed Upload Security (`M1–M3`):** Never trusts uploaded documents at face value — every file is validated, SHA-256 hashed, stored in private quarantine (`evidence_id=None`), scanned out-of-process via ClamAV, and paused at **`PENDING_REVIEW`** rather than auto-promoting into compliance scores.
  - **Tamper-Evident Auditability:** Events stage atomically in `ledger_outbox` and anchor into hash-chained `ledger_entries` with verifiable binary Merkle roots.

---

## 3. Five-Minute Demo Timeline

Total planned time is **exactly `300` seconds (`5:00`)** matching `0:00` → `5:00`:

| Section | Demo Segment | Time Window | Duration |
|---|---|---|---:|
| 4 | Problem & Product Introduction | `0:00 – 0:30` | `30s` |
| 5 | Dashboard & Platform Overview | `0:30 – 1:10` | `40s` |
| 6 | Authentication & Role-Based Access (`M1`) | `1:10 – 1:50` | `40s` |
| 7 | Manual Evidence Upload & Validation (`M2`) | `1:50 – 2:50` | `60s` |
| 8 | Antivirus Scanning Workflow (`M3`) | `2:50 – 3:50` | `60s` |
| 9–10 | Frameworks, Mapping & Evidence Ledger | `3:50 – 4:40` (`25s` + `25s`) | `50s` |
| 11–12 | Security Differentiators & Closing | `4:40 – 5:00` (`10s` + `10s`) | `20s` |
| **Total** | **Complete Evaluation Walkthrough** | **`0:00 – 5:00`** | **`300s (5:00)`** |

---

## 4. Opening and Problem Statement

- **Timestamp:** `0:00 – 0:30` (`30s`)
- **Screen / Page to Show:** AuditPulse Sign-In screen (`DemoAccessScreen` showing the three security pillars: *Tamper-Evident Evidence Ledger*, *Cross-Framework Mapping*, and *Human-in-the-Loop Sign-Off*) or opening title slide.
- **Presenter Action:** Pause briefly on the three pillars on screen without navigating away.
- **Suggested Spoken Explanation:**
  > "Annual compliance audits break in two ways: repository posture drifts silently between audits, and collecting manual policy documents without strict quarantine exposes GRC platforms to spoofed or malicious uploads. We built AuditPulse around a simple standard: **One Proof, Many Laws** — continuous automated checks, isolated ClamAV scanning on manual uploads, and a hash-chained Merkle audit ledger backed by PostgreSQL."
- **Expected Visible Result:** Judges clearly see the platform's three core pillars and threat model before entering the workspace.
- **Evidence / Preparation Required:** Clean browser window open at the AuditPulse login route (`1920x1080`, notifications disabled).
- **Fallback If Live Workflow Fails:** Use a static PNG screenshot of the sign-in screen alongside spoken narration.

---

## 5. Product Dashboard Walkthrough

- **Timestamp:** `0:30 – 1:10` (`40s`)
- **Screen / Page to Show:** **Overview** (`AppShell` dashboard showing `TrustGauge`, `RiskBars`, `LedgerCard`, `RunTable`, and `CheckTable`).
- **Presenter Action:** Point to the Trust Score gauge, Risk Breakdown bars, and Ledger Card; optionally click **Run Audit** (`CollectPanel`), select `ISO27001`, and run one mock collection + evaluation (pre-run before recording if keeping strictly inside `40s`).
- **Suggested Spoken Explanation:**
  > "Inside the Overview workspace, AuditPulse surfaces the active Trust Score (`0–100`, graded `A–F`), weighted across compliance percentage, ledger integrity, human approval completion, and freshness. Notice the distinction between automated checks and human governance: failed or errored controls generate likelihood-times-impact risk scores with SLA due dates, but no control ever self-certifies without an explicit `approved` or `rejected` record."
- **Expected Visible Result:** Populated `TrustGauge`, risk bars, `LEDGER INTACT` summary card, run history row, and `pass`/`fail` checks list.
- **Evidence / Preparation Required:** One prior `ISO27001` collection + evaluation run seeded in the local demo environment (or mock mode ready).
- **Fallback If Live Workflow Fails:** Present pre-captured Overview screenshot or switch immediately to the static **Audits & Checks** / **Risk Management** view if live collection stalls.

---

## 6. Authentication and Role-Based Access

- **Timestamp:** `1:10 – 1:50` (`40s`)
- **Screen / Page to Show:** Sign-In flow (`GET /auth/google/nonce` → `POST /auth/google`), Workspace **Account / Settings** badge, and terminal/API test output (or HTTP `403` vs `200` comparison).
- **Presenter Action:** Highlight Google Identity Services login (`Continue with Google`), show active `Bearer` session in DevTools/API log or show an authenticated `GET /auth/me` call, and contrast a `USER` request failing `403` on another user's document scan-status or `GET /admin/diagnostics/storage` against an `ADMIN` caller succeeding.
- **Suggested Spoken Explanation:**
  > "Every protected route enforces server-side Google ID token verification — validating audience, issuer, verified email, atomic single-use login nonces, and token replay digests — before issuing an HMAC-signed Bearer session stored in `user_sessions`. Roles live strictly on the server in `user_roles` (`ADMIN` or `USER`). `AUDITPULSE_ADMIN_BOOTSTRAP_EMAIL` provisions only the first verified admin automatically; subsequent accounts default to `USER`. On document scan status and retry endpoints, a `USER` can inspect only uploads matching their verified Google `subject` (`uploaded_by_subject`) and receives HTTP `403` on anyone else's document, while `ADMIN` has system-wide visibility."
- **Expected Visible Result:** Authenticated user identity loaded cleanly from `/auth/me`; unauthorized cross-user document query or non-admin `/admin/diagnostics/storage` call visibly denied (`401`/`403`).
- **Evidence / Preparation Required:** Signed-in Google test account session (or local dev test token setup in Swagger/terminal) plus a secondary test user document ID ready for IDOR `403` demonstration.
- **Fallback If Live Workflow Fails:** If Google popup or network OAuth is unavailable offline, display a previously saved `403` ownership denial trace / `test_antivirus_scanning.py` test output alongside code reference to `_authorize_document_access()`.

---

## 7. Evidence Upload Demonstration

- **Timestamp:** `1:50 – 2:50` (`60s`)
- **Screen / Page to Show:** **Evidence Center** (`EvidenceCenterView`) → **Upload Document** button → `ManualUploadModal`.
- **Presenter Action:**
  1. Navigate to **Evidence Center** and click **Upload Document**.
  2. Briefly open the control dropdown to point out that only controls with `evidence_kind == "document"` appear.
  3. Attempt selecting a blocked extension or empty file (showing immediate client rejection), then select a clean sample `.pdf` policy document (`<= 10 MiB`), enter optional `Audit Run ID` and `Notes`, point out the quarantine notice banner, and click **Upload to Quarantine**.
- **Suggested Spoken Explanation:**
  > "In the Evidence Center, clicking **Upload Document** opens our quarantine uploader. Notice that only `document`-kind controls are selectable, and accepted formats are restricted to nine validated types — PDF, DOCX, TXT, MD, CSV, JSON, PNG, JPG, and JPEG — capped at 10 MiB. Both client and server reject bad extensions or 0-byte files. When we submit a valid PDF, the backend streams it in `64 KiB` chunks, inspects binary magic bytes (`%PDF-`) — or DOCX XML anti-XXE and ZIP-bomb bounds — computes a streaming SHA-256 digest, flags duplicates on the same control without blocking distinct records, writes the object under an opaque `quarantine/YYYY/MM/<uuid>` key in private storage, and stages an `EvidenceDocument`, a `QUEUED` `ScanJob`, and a `ledger_outbox` event."
- **Expected Visible Result:** Modal displays HTTP `201` upload confirmation with `document_id`, full SHA-256 hash, optional duplicate indicator, `lifecycle_status = AWAITING_SCAN`, `review_status = NOT_READY`, and `promoted = false`.
- **Evidence / Preparation Required:** Two safe local test files: one disallowed dummy file (e.g., `.exe` or `.sh` renamed) and one small valid `.pdf` sample (`< 100 KiB`) containing zero real company data.
- **Fallback If Live Workflow Fails:** If live backend/storage upload is unreachable, show pre-recorded upload confirmation screenshot and walk through `ManualUploadModal.tsx` and `evidence_upload.py` validation checks.

---

## 8. Antivirus Scanning Demonstration

- **Timestamp:** `2:50 – 3:50` (`60s`)
- **Screen / Page to Show:** `ManualUploadModal` scan status panel (`Refresh` button / `GET /evidence/documents/{id}/scan-status`), `.github/workflows/clamav-scan.yml` + `scripts/run_clamav_scan.py` diagram or workflow run view, and terminal/state summary of outcomes.
- **Presenter Action:** Click refresh on scan status inside the modal to explain `AWAITING_SCAN` → `SCANNING` → final state, then highlight `.github/workflows/clamav-scan.yml` (and explain clearly what the baseline supports locally vs. production caveat).
- **Suggested Spoken Explanation:**
  > "Notice the security boundary on screen: permanent Supabase S3 keys never leave the backend. When scanning runs, the backend dispatches GitHub Actions `.github/workflows/clamav-scan.yml` with the numeric `job_id`. That ephemeral runner boots `clamav-daemon`, authenticates back to `/internal/scans/claim` using HMAC-SHA256 headers and single-use `ScanRunnerNonce` replay protection, receives a 120-second single-object presigned GET URL and single-use `claim_token`, verifies exact size and SHA-256, and streams the bytes over Unix socket `/var/run/clamav/clamd.ctl` (`zINSTREAM`).
  >
  > Two critical accuracy points on outcomes: first, a green GitHub Actions exit `0` only means the runner finished — even on `INFECTED`, `ERROR`, or `no eligible job`. Second, `ClamAVScanner` parses replies fail-closed into **`CLEAN`**, **`INFECTED`**, or **`ERROR`**: `INFECTED` and `ERROR` stay quarantined, and even **`CLEAN` transitions strictly to `PENDING_REVIEW` (`evidence_id = None`)**. It never automatically becomes `Evidence(status='present')` or boosts Trust Scores in this M1–M3 baseline."
- **Expected Visible Result:** Judges see explicit separation of `job_status`, `lifecycle_status` (`PENDING_REVIEW` on `CLEAN`), `scan_outcome`, and `promoted: false`, plus clear non-auto-promotion messaging.
- **Evidence / Preparation Required:** Pre-verified local scan callback test demonstration or local `document_id` state readout, plus `.github/workflows/clamav-scan.yml` ready in an editor tab.
- **Fallback If Live Workflow Fails:** Because live production automated GHA E2E is **not yet verified** on baseline `9df6e5a`, do **not** trigger or wait 90 seconds on a live GitHub Actions VM during a 60-second demo slot; demonstrate using local API callback / pre-captured state transition trace and explicitly disclose the production E2E status.

---

## 9. Compliance Frameworks and Control Mapping

- **Timestamp:** `3:50 – 4:15` (`25s`)
- **Screen / Page to Show:** **Frameworks** (`FrameworksView`) and **Control Mappings** (`ControlMappingsView`).
- **Presenter Action:** Briefly show `ISO27001` (`6` controls) and `DPDP2023` (`5` controls) in **Frameworks**, then switch to **Control Mappings** (`mapping.yaml`) and select `ISO27001:A.5.1`.
- **Suggested Spoken Explanation:**
  > "Here is **One Proof, Many Laws** in action. Our declarative YAML rule packs model ISO/IEC 27001:2022 and India's DPDP Act 2023 (`4` cross-framework mappings in `mapping.yaml`). Selecting `ISO27001:A.5.1` shows its mapped similarity (`0.85`) to `DPDP2023:§8` via shared repository proof such as `SECURITY.md` — so adding new laws requires only YAML, not rewriting evaluation code."
- **Expected Visible Result:** Loaded framework cards (`ISO27001`, `DPDP2023`) and `MappingDetails` showing mapped target control codes and similarity score.
- **Evidence / Preparation Required:** Rule packs auto-seeded on startup (`frameworks` non-empty in local/staging DB).
- **Fallback If Live Workflow Fails:** Open `backend/app/rules/mapping.yaml` alongside pre-captured screenshots of `ControlMappingsView`.

---

## 10. Evidence Ledger and Integrity Verification

- **Timestamp:** `4:15 – 4:40` (`25s`)
- **Screen / Page to Show:** **Evidence Ledger** (`EvidenceLedgerView`) + brief terminal check (`GET /ledger/verify`, and optionally dev-only `POST /ledger/tamper/{seq}`).
- **Presenter Action:** Click verify in **Evidence Ledger** (`LedgerVerificationPanel`) to display valid Merkle verification (`ok: true`), and explain the PostgreSQL boundary (`ledger_outbox` → `ledger_entries` → local `ledger.jsonl` cache). *(Optionally show pre-prepared dev-only `POST /ledger/tamper/3` → `GET /ledger/verify` failure detection if running in `development` mode.)*
- **Suggested Spoken Explanation:**
  > "Finally, all domain events stage atomically into `ledger_outbox` in the same SQL transaction, flush strictly FIFO under PostgreSQL advisory locking into `ledger_entries`, and preserve SHA-256 payload hashes, chained leaf hashes, and custom binary Merkle roots protected by database update/delete/truncate triggers and ORM listeners. Clicking verify checks the full chain and detects any mutation."
- **Expected Visible Result:** `LEDGER INTACT` verification state with matching entry count and Merkle root (`403` blocked if tamper endpoint is attempted in `production` mode).
- **Evidence / Preparation Required:** Populated `ledger_entries` from prior collect/upload steps; dev mode enabled only if running the `POST /ledger/tamper/{seq}` demo locally.
- **Fallback If Live Workflow Fails:** Show pre-captured `GET /ledger/verify` JSON output (`ok: true` and dev tamper `ok: false` comparison screenshot).

---

## 11. Security and Technical Differentiators

- **Timestamp:** `4:40 – 4:50` (`10s`)
- **Screen / Page to Show:** Split view or concise summary slide / `Overview` screen.
- **Presenter Action:** Recap the architectural security posture visually without opening new terminals.
- **Suggested Spoken Explanation:**
  > "Four engineering pillars set AuditPulse apart: **1)** zero runtime AI hallucinations in compliance decisions — deterministic YAML + human sign-off; **2)** server-only Supabase S3 credentials with single-object presigned URLs; **3)** fail-closed ClamAV `zINSTREAM` parsing pausing cleanly at `PENDING_REVIEW`; and **4)** transactional `ledger_outbox` guarantees."
- **Expected Visible Result:** Clear executive summary tying M1, M2, and M3 security controls together.
- **Evidence / Preparation Required:** None beyond clean screen framing.
- **Fallback If Live Workflow Fails:** Present spoken recap directly over static architecture slide (`docs/SYSTEM_ARCHITECTURE.md` Diagram A).

---

## 12. Closing Statement

- **Timestamp:** `4:50 – 5:00` (`10s`)
- **Screen / Page to Show:** Return to `Overview` dashboard or repository closing card (`SARUKKESH-M/AUDIT-PULSE` — Baseline `9df6e5a`).
- **Presenter Action:** Pause on final screen cleanly before stopping the recording/timer at `<= 5:00`.
- **Suggested Spoken Explanation:**
  > "That is AuditPulse M1–M3 at clean baseline `9df6e5a` — quarantined uploads, isolated antivirus scanning, cross-framework reuse, and verifiable Merkle auditability, with M4 human review promotion scoped cleanly as the next milestone. Thank you."
- **Expected Visible Result:** Recording concludes cleanly within the 5-minute limit with no overstated claims.
- **Evidence / Preparation Required:** Timer check confirming speaker pace finishes near `4:45–5:00`.
- **Fallback If Live Workflow Fails:** Close directly on the static summary card.

---

## 13. Demo Environment and Preparation

Verify every item below **before** starting the live demo or screen recording (never hardcode or display real secrets, `.env` files, database URIs, or signed URLs on screen):

- [ ] **Backend Running:** Single-worker FastAPI server running (`cd backend` with `.venv` active, Python `3.12.10`, `uvicorn app.main:app --host 127.0.0.1 --port 8000`) against an isolated demo DB (never run tests or tamper demos against production Supabase).
- [ ] **Frontend Running:** Vite dev server (`cd frontend && npm run dev` at `http://localhost:5173`) or verified static build (`npm run build`), with `VITE_API_URL` and `VITE_GOOGLE_CLIENT_ID` properly set for the demo origin.
- [ ] **Test Accounts & Roles:** One verified Google account assigned `ADMIN` and one secondary Google account (or test fixture) verified as `USER` to demonstrate `403` ownership enforcement cleanly.
- [ ] **Safe Sample Files Prepared:**
  - Valid small sample PDF (`sample_policy.pdf`, `< 100 KiB`, no PII or real company secrets).
  - Invalid/disallowed dummy file (e.g., `invalid_sample.exe` or 0-byte file) to trigger client/server rejection cleanly.
- [ ] **GitHub Actions & ClamAV Readiness Checked:** `.github/workflows/clamav-scan.yml` and `scripts/run_clamav_scan.py` open in an editor tab; do **not** show GHA Secrets or Render env dashboards on camera.
- [ ] **Ledger Verification Ready:** At least one completed collection/evaluation run present so `Overview` and `Evidence Ledger` (`GET /ledger/verify`) are non-empty; close terminal history containing sensitive paths.
- [ ] **Browser & Screen Hygiene:** Fresh `1920x1080` browser tab, DevTools clean (hide `Authorization: Bearer` headers before zooming), notifications muted.
- [ ] **Fallback Assets Ready:** Pre-captured screenshots/terminal JSON snapshots of: (a) Login screen, (b) Populated Overview, (c) Upload modal `201` confirmation + SHA-256, (d) `PENDING_REVIEW` scan status, (e) `ControlMappingsView`, and (f) `GET /ledger/verify` output.

---

## 14. Backup Plan and Known Limitations

### Presenter Backup Plan
- **Browser / OAuth / Network Stalls:** Immediately switch to pre-captured screenshots in presentation order without burning live demo seconds troubleshooting.
- **Live GHA Cold-Start Too Slow for 5:00 Cap:** GitHub Actions VM provisioning + `apt install clamav` + `freshclam` typically takes `30–90+` seconds alone. Keep the Antivirus segment (`2:50 – 3:50`) focused on triggering/polling state, inspecting `.github/workflows/clamav-scan.yml`, and showing verified callback state transitions rather than waiting live for `ubuntu-latest` APT installs.

### Mandatory Known Limitations to Disclose Transparently (`9df6e5a`)
1. **No Auto-Promotion of `CLEAN` Uploads:** In baseline `9df6e5a`, `CLEAN` scan verdicts transition only to **`PENDING_REVIEW`** (`evidence_id = None`). `CLEAN` does **not** promote documents into `Evidence(status="present")` or modify Trust Scores (M4 is excluded).
2. **Expired `RUNNING` Lease Recovery Limitation (`9df6e5a`):** `reclaim_abandoned_jobs()` in `9df6e5a` uses an unlocked/non-atomic query, is triggered only inside `/internal/scans/claim` (not on `scan-status` or `/scan`), and schedules `RETRY_WAIT` `5–300s` into the future so recovered jobs cannot be claimed immediately in that request. A separate local recovery fix exists outside `9df6e5a` and is **not** merged or presented as part of this baseline.
3. **GitHub Actions Exit `0` ≠ `CLEAN` Scan:** `.github/workflows/clamav-scan.yml` exits `0` even if no job is queued or if an `INFECTED`/`ERROR` callback was sent; authoritative outcome comes solely from `/evidence/documents/{id}/scan-status`.
4. **Live Production Antivirus E2E Unverified:** Full automated production GHA scanning (`AUDITPULSE_SCAN_DISPATCH_ENABLED=true` + Render/GHA secret parity) has **not** yet been verified end-to-end on clean baseline `9df6e5a`.
5. **Pending Verification & Unmeasured Benchmarks:** Fresh `pytest` (`23` backend modules) and `vitest` (`13` frontend suites) runs directly on clean `9df6e5a` remain pending; M1–M3 cloud performance benchmarks (upload throughput, PostgreSQL outbox, Supabase S3, ClamAV latency, concurrent load) remain **`Not measured`**; and `docker-compose.yml` runtime remains unverified.
