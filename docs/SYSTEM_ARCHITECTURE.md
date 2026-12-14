# AuditPulse — System Architecture

## Overview

AuditPulse is a continuous GRC platform with a clear separation between three layers: **rules** (declarative compliance definitions), **engine** (evidence collection, evaluation, ledger), and **presentation** (dashboard, exports). This document describes each layer, the data flow, and the key design decisions.

## 1. The rules layer

Compliance frameworks are defined as YAML "rule packs" in `backend/app/rules/`. Each pack declares a framework (`code`, `name`, `version`) and a list of controls. Each control specifies:
- A code (e.g., `A.5.1`, `§8`) and title
- A criticality (1–5, feeding the risk score's impact dimension)
- An evidence specification: what to look for and where (a GitHub file path, a branch, or a document)

A separate `mapping.yaml` declares cross-framework equivalences: e.g., ISO 27001 `A.5.1` maps to DPDP Act `§8` with similarity 0.85. This enables the **one proof, many laws** property — a single piece of evidence (such as `SECURITY.md`) satisfies multiple controls across frameworks.

On first boot, if the database is empty, `load_all_rulepacks()` ingests the sample packs. Subsequent boots skip this (idempotent upsert). Adding a new framework is a single YAML file — no code changes. `_resolve_rule_path()` canonically resolves requested rule and mapping paths and restricts loading strictly inside `backend/app/rules/`.

## 2. The engine layer

### 2.1 Evidence collection (Phase 05 — HARVEST)

`GitHubAdapter` collects evidence per control in two modes:
- **Mock mode** (default, no token): deterministic results from hardcoded mock data. `SECURITY.md`, `CODEOWNERS`, `.github/workflows/ci.yml` → present; branch protection on `main` → enabled. Other paths and manual documents → missing. This makes demos reproducible without a GitHub token.
- **Real mode** (token set via `AUDITPULSE_GITHUB_TOKEN`): uses PyGithub in a thread pool (`asyncio.to_thread`) to call the GitHub REST API. File contents are SHA-256 hashed; branch protection status is queried.

Each collect call produces a `run_id` (UUID-based) and one `Evidence` record per control, persisted to the database with a `content_hash` and `raw` metadata.

### 2.2 Evaluation and risk scoring (Phase 06 — TRIBUNAL)

`evaluate_evidence(run_id)` iterates over the evidence records and produces `Check` records:
- `evidence.status == "present"` → `check.status = "pass"`
- `evidence.status == "missing"` → `check.status = "fail"`
- `evidence.status == "error"` → `check.status = "error"`

For every fail/error check, `compute_risk_score()` calculates:
- **impact** = `control.criticality / 5.0` (0.2–1.0)
- **likelihood** = `0.6` (fail) or `0.3` (error)
- **score** = `round(likelihood * impact * 100, 1)`
- **level**: `critical` (>=55), `high` (>=40), `medium` (>=20), `low` (<20)
- **due_date** = today + SLA days (`critical=3`, `high=7`, `medium=14`, `low=30`)

Every check is appended to the ledger before the SQL commit, and `check.ledger_seq` stores the ledger entry's sequence number. This binds the SQL record to the cryptographic record.

### 2.3 Human approval

`approve_check(check_id, approver, decision, comment)` creates an `Approval` record and appends it to the ledger. The ledger payload is self-contained — it includes the original check's status, reason, and `ledger_seq`, so the approval can be audited without querying the SQL database.

Double-approval is prevented: if an `Approval` already exists for a check, a second call raises `ValueError`. This enforces one decision per finding.

### 2.4 The ledger (Phase 03 — CHRONICLE)

The ledger is the cryptographic heart of AuditPulse. It is an append-only JSONL file (`backend/data/ledger.jsonl`) where each line is a `LedgerEntry`:

```json
{
  "seq": 0,
  "timestamp": "2026-12-12T03:38:28+00:00",
  "payload_type": "check",
  "payload_id": "1",
  "payload": { "...": "self-contained" },
  "payload_hash": "6e5f5b6a...",
  "leaf_hash": "c232ce87...",
  "prev_leaf_hash": "",
  "merkle_root": "c232ce87..."
}
```

**Hash chain**: each entry's `leaf_hash = SHA-256(prev_leaf_hash || timestamp || payload_hash)`. The genesis entry uses an empty string as `prev_leaf_hash`. Modifying any entry breaks the link for all subsequent entries.

**Merkle root**: the root of a binary Merkle tree over all leaf hashes (RFC 6962 §2.1 construction — duplicate last leaf on odd count). The root is stored on every entry, allowing verification at any point in history.

**Tamper detection**: `verify()` recomputes every payload hash, leaf hash, and Merkle root from the stored payloads. If any payload was edited after signing, the payload hash mismatches. If any timestamp or hash was forged, the leaf hash (chain link) mismatches. If the tree structure was altered, the Merkle root mismatches.

**Self-contained verification**: the ledger stores payloads inline. `verify()` reads only the in-memory entries loaded from the JSONL file — no database access.

**Demo route**: `POST /ledger/tamper/{seq}` forges an entry's leaf hash (the only place `"w"` file mode is used) and is blocked with HTTP `403` when `AUDITPULSE_ENVIRONMENT=production`. In development mode, the subsequent `GET /ledger/verify` returns `{"ok": false, "errors": [...]}` to demonstrate tamper detection live. The FastAPI `lifespan` manager also closes the cached ledger file handle in a `finally` block on shutdown.

### 2.5 Optimization (Phase 11)

The initial append path recomputed the Merkle root from scratch on every append (O(n) per append → O(n²) total). Phase 11 introduces a Merkle Mountain Range (MMR) peak accumulator with height-aligned folding (matching RFC 6962 §2.1 odd-leaf duplication identically in O(log n) per append) and a lazily opened, cached append file handle with `flush()` durability.

## 3. The presentation layer

### 3.1 Dashboard API (Phase 08 — CONTINUITY)

`GET /dashboard` returns the full system state in one call:
- **Trust score** (0–100, grade A–F): weighted combination of compliance %, ledger integrity, approval completion, and freshness.
- **Risk breakdown**: count of critical/high/medium/low risks for the most recent run.
- **Ledger status**: entry count, Merkle root, verification result.
- **Run history**: every collect+evaluate cycle with its outcome.
- **Most recent run**: summary metadata for the active posture.

The trust score formula:
```
score = (0.4 * compliance + 0.3 * ledger_ok + 0.2 * approval_ratio + 0.1 * freshness) * 100
```
(weights configurable via `AUDITPULSE_TRUST_WEIGHT_*` env vars, defensively normalized to sum to 1.0)

Freshness decays: full credit if the most recent run is <= 7 days old, linear decay to 0 at 30 days.

### 3.2 Drift detection

`GET /drift?run_a=...&run_b=...` compares two runs by control code:
- Same status → `unchanged`
- Different status → `status_changed` (direction: `improvement` or `regression`)
- In one run only → `added` or `removed`

### 3.3 Export (Phase 07 — PARCHMENT)

- **CSV**: 18-column flat table, one row per check, with risk and approval fields flattened.
- **PDF**: ReportLab A4 report with executive summary, ledger verification (Merkle root + PASS/FAIL), color-coded findings table, and a "Failed Controls — Detail" narrative section kept together with `KeepTogether`. The footer points to `GET /ledger/verify`.

### 3.4 Frontend (Phase 09 — FACADE)

A React + TypeScript + Tailwind single-page dashboard loading from `GET /dashboard`:
- **TrustGauge**: custom SVG circular gauge, grade-colored.
- **RiskBars**: bar chart of risk level counts.
- **LedgerCard**: entry count, verification status, Merkle root.
- **RunTable**: selectable run history.
- **CheckTable**: filterable check list with inline approve/reject form.
- **CollectPanel**: one-click collect + evaluate.

## 4. Data model

Ten tables (SQLAlchemy 2.0 async, SQLite):
- `frameworks` — compliance frameworks (`ISO27001`, `DPDP2023`)
- `controls` — controls per framework, with `evidence_spec` JSON
- `control_mappings` — cross-framework equivalences
- `evidence` — collected evidence per control per run
- `checks` — pass/fail evaluations, linked to evidence and `ledger_seq`
- `risk_scores` — risk assessments for failed/errored checks
- `approvals` — human decisions, linked to `ledger_seq`
- `user_sessions` — persisted HMAC session metadata, UTC expiry, and revocation status
- `auth_nonces` — single-use server-issued nonces for Google Identity Services login
- `redeemed_google_tokens` — SHA-256 digests of redeemed Google ID tokens for replay defense

All datetime fields use Python-side UTC (`datetime.now(timezone.utc)`). JSON columns (`evidence_spec`, `raw`) use SQLAlchemy `JSON` for SQLite/Postgres portability.

## 5. Security and trust model

- **Append-only ledger**: checks and approvals cannot be edited or deleted in normal operation.
- **Tamper-evident**: any modification to a ledger entry is detectable by `verify()`. `POST /ledger/tamper/{seq}` is disabled (`403`) when `AUDITPULSE_ENVIRONMENT=production`.
- **Human-in-the-loop**: the evaluator proposes findings; a human approves or rejects. No auto-certification.
- **Content hashing**: evidence artifacts are SHA-256 hashed.
- **Self-contained audit**: the ledger JSONL file is independently verifiable without the SQL database.
- **API & configuration hardening**: `Settings` enforces the `AUDITPULSE_` prefix and rejects wildcard (`"*"`) CORS origins; `_read_yaml()` enforces canonical containment within `backend/app/rules/`; `unhandled_exception_handler` sanitizes `500` responses outside development and redacts tokens (`github_token`, `session_secret`, `ghp_`, `github_pat_`, `Bearer`) in server logs; `SecurityHeadersMiddleware` sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`.
- **Google-only session authentication**: Outside development, `SessionAuthMiddleware` fails closed when `AUDITPULSE_GOOGLE_CLIENT_ID` or a strong `AUDITPULSE_SESSION_SECRET` (`>= 32` random bytes) is unset, hides `/docs`, `/redoc`, and `/openapi.json` (`404`), keeps `GET /health`, `GET /auth/google/nonce`, `POST /auth/google`, and CORS `OPTIONS` preflight accessible, verifies Google ID tokens server-side (`google-auth`) with atomic single-use nonces and SHA-256 replay tracking, and validates HMAC-SHA256 `UserSession` Bearer tokens via `hmac.compare_digest` + DB revocation checks. The frontend uses Google Identity Services (`VITE_GOOGLE_CLIENT_ID`) and keeps only the AuditPulse session token in `sessionStorage`.
- **Known security & persistence boundaries**: All signed-in Google accounts currently share the same workspace permissions (fine-grained RBAC / multi-tenant isolation is future work). Signed GitHub webhooks are not implemented. Additionally, Render Free uses ephemeral disk storage, so SQLite (`auditpulse.db`) and JSONL ledger (`ledger.jsonl`) data can reset after service restarts or spin-down.

## 6. Standards referenced

- **RFC 6962** (Certificate Transparency) — Merkle tree construction
- **NIST FIPS 180-4** — SHA-256
- **ISO/IEC 27001:2022** — Annex A controls, §9 performance evaluation
- **ISO/IEC 27005:2022** — risk assessment methodology
- **NIST SP 800-30 Rev. 1** — likelihood × impact risk scoring
- **NIST SP 800-53 CA-7** — continuous monitoring
- **India DPDP Act 2023** — §§6, 8, 8(5), 8(6), 10
- **NIST CSF 2.0** — Measure function
