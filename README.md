# AuditPulse

**Continuous GRC — turning compliance rules into daily automated checks, collecting tamper-evident proof, and producing auditor-ready reports.**

[![Tests](https://img.shields.io/badge/tests-53%20passing-pass)]()
[![Coverage](https://img.shields.io/badge/coverage-80%25-pass)]()
[![Python](https://img.shields.io/badge/python-3.12-blue)]()
[![License](https://img.shields.io/badge/license-MIT-green)]()

---

## What is AuditPulse?

AuditPulse is a continuous Governance, Risk, and Compliance (GRC) platform built for the ActTrident AI Hackathon 2026, Round 2. It transforms static compliance frameworks (ISO 27001, India's DPDP Act 2023) into living, daily-verified controls by:

1. **Parsing rule packs** — ISO 27001 and DPDP Act controls as YAML, mapped to evidence sources.
2. **Collecting evidence** — live GitHub repository state (file presence, branch protection, CODEOWNERS) via the GitHub API, with a deterministic mock mode for demos.
3. **Evaluating controls** — evidence becomes pass/fail checks, with risk scores (likelihood × impact) for failures.
4. **Locking results** — every check and human approval is appended to a hash-chained, Merkle-rooted ledger. Tampering is mathematically detectable.
5. **Exporting reports** — audit-ready CSV and PDF with embedded Merkle root for independent verification.
6. **Continuous monitoring** — dashboard with trust score, run history, and drift detection between runs.

## The problem we solve

Traditional compliance is point-in-time: an auditor arrives, you scramble to produce evidence, they leave, and compliance drifts until the next audit. AuditPulse makes compliance continuous — every run re-collects evidence, re-evaluates controls, and flags drift. The ledger ensures that today's compliance posture is cryptographically bound to yesterday's, so an auditor can verify the entire history, not just a snapshot.

## Key innovation: one proof, many laws

A single piece of evidence (e.g., `SECURITY.md`) satisfies multiple frameworks (ISO 27001 `A.5.1` AND DPDP Act `§8`). AuditPulse's cross-framework control mapping eliminates redundant evidence collection — one check, many laws satisfied.

## Architecture

```
Rule Packs (YAML) → Evidence Collection (GitHub API) → Evaluator → Risk Scoring
                                                                       ↓
Dashboard ← Trust Score ← Run History ← Drift Detection ← Ledger (hash-chained)
                                                                       ↓
                                                       CSV / PDF Export
```

See [docs/SYSTEM_ARCHITECTURE.md](docs/SYSTEM_ARCHITECTURE.md) for the full technical narrative.

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12, FastAPI 0.115, SQLAlchemy 2.0 (async), Pydantic v2 |
| Database | SQLite (file-based, async via aiosqlite) |
| Ledger | Custom hash-chained Merkle tree / MMR (SHA-256, RFC 6962-inspired) |
| Evidence | PyGithub 2.5 (GitHub REST API v3) |
| Export | ReportLab 4.2 (PDF), csv (stdlib) |
| Frontend | React 18, TypeScript 5.6, Vite 6, Tailwind CSS 3.4 |
| Testing | pytest 8.3 + pytest-cov, vitest 2.1 |
| Container | Docker, docker-compose |

## Quick start

### Prerequisites
- Python 3.12+
- Node.js 20+
- (Optional) Docker 24+ and docker-compose 2.20+

### Option 1: Local development

**Backend:**
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1
# Unix: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Backend runs at `http://localhost:8000`. Swagger docs at `http://localhost:8000/docs`.

**Frontend:**
```bash
cd frontend
npm install
npm run dev
```
Frontend runs at `http://localhost:5173`. Opens automatically in your browser.

### Option 2: Docker

```bash
docker compose up --build
```
- Frontend: `http://localhost:5173`
- Backend: `http://localhost:8000`
- API docs: `http://localhost:8000/docs`

### First run

1. Open `http://localhost:5173` in your browser.
2. You will see a cold-start dashboard (trust score 0, grade F).
3. In the "Run Audit" panel, select a framework (`ISO27001` or `DPDP2023`) and click **Collect & Evaluate**.
4. The dashboard populates: trust score, risk bars, ledger status, run history, and check table.
5. Click a failed check's **Review** button to approve or reject it.
6. Download the audit report (CSV or PDF) from the API:
   - `http://localhost:8000/reports/audit.csv?run_id=YOUR_RUN_ID`
   - `http://localhost:8000/reports/audit.pdf?run_id=YOUR_RUN_ID`

## Testing

```bash
# Backend tests + coverage
cd backend
pytest -v

# Frontend tests
cd frontend
npm test

# Benchmarks
python scripts/run_benchmarks.py
```
See [docs/BENCHMARKS.md](docs/BENCHMARKS.md) for performance results.

## API overview

| Method | Path | Description |
|---|---|---|
| GET | `/dashboard` | Full system state (trust score, runs, ledger, risk) |
| POST | `/evidence/collect` | Collect evidence from a GitHub repo |
| POST | `/checks/evaluate` | Evaluate evidence → pass/fail checks + ledger |
| GET | `/checks` | List checks (filter by `run_id`, `status`, `framework_code`) |
| POST | `/checks/{id}/approve` | Human approval (written to ledger) |
| GET | `/ledger` | List ledger entries |
| GET | `/ledger/verify` | Verify ledger integrity (tamper detection) |
| POST | `/ledger/tamper/{seq}` | DEMO: forge an entry to prove detection |
| GET | `/runs` | Run history |
| GET | `/drift?run_a=...&run_b=...` | Drift detection between two runs |
| GET | `/reports/audit.csv?run_id=...` | CSV export |
| GET | `/reports/audit.pdf?run_id=...` | PDF export |
| GET | `/frameworks` | List frameworks |
| GET | `/frameworks/{code}/controls` | List controls for a framework |
| GET | `/controls/{id}/mappings` | Cross-framework mappings |

Full interactive docs at `http://localhost:8000/docs`.

## Project structure

```
AUDIT PULSE/
├── backend/
│   ├── app/
│   │   ├── core/          # config, database, ledger
│   │   ├── models/        # SQLAlchemy ORM + Pydantic schemas
│   │   ├── services/      # rule_parser, github_adapter, evaluator,
│   │   │                  # risk, approval, report_service, exporter,
│   │   │                  # summary_service, drift_service, control_mapper
│   │   ├── rules/         # YAML rule packs (ISO27001, DPDP2023, mapping)
│   │   └── main.py        # FastAPI app + routes
│   ├── tests/             # 51 tests
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/    # TrustGauge, RiskBars, LedgerCard, RunTable,
│   │   │                  # CheckTable, CollectPanel
│   │   ├── api.ts         # API client
│   │   ├── types.ts       # TypeScript interfaces
│   │   └── App.tsx        # Main dashboard
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
├── scripts/
│   └── run_benchmarks.py
├── docs/
│   ├── SYSTEM_ARCHITECTURE.md
│   ├── AI_TOOLS_DISCLOSURE.md
│   ├── BENCHMARKS.md
│   └── DEMO_SCRIPT.md
├── docker-compose.yml
└── README.md
```

## Compliance frameworks supported

- **ISO/IEC 27001:2022** — 6 sample Annex A controls (`A.5.1`, `A.5.7`, `A.5.15`, `A.5.23`, `A.8.25`, `A.8.28`)
- **India DPDP Act 2023** — 5 sample sections (`§6`, `§8`, `§8(5)`, `§8(6)`, `§10`)
- **Cross-framework mapping** — 4 mappings (e.g., ISO `A.5.1` ↔ DPDP `§8`, similarity 0.85)

Adding a new framework is a single YAML file in `backend/app/rules/`.

## Security model

- **Tamper-evident ledger**: SHA-256 hash chain with Merkle roots (RFC 6962-inspired). Every check and approval is append-only and cryptographically linked to the previous entry.
- **Self-contained verification**: the ledger stores payloads inline, so `verify()` needs no database access — it is independently auditable.
- **Human-in-the-loop**: the evaluator proposes findings (pass/fail + risk score); a human approves or rejects. No auto-certification.
- **Content hashing**: every evidence artifact is SHA-256 hashed. Any change to a source file is detectable on the next run.

## AI disclosure

See [docs/AI_TOOLS_DISCLOSURE.md](docs/AI_TOOLS_DISCLOSURE.md) for the full declaration of AI tools used in this project.

## License

MIT

## Team

**GLIMMER** — ActTrident AI Hackathon 2026, Round 2.
