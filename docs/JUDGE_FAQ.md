# AuditPulse — Anticipated Judge Questions

Crisp answers to the questions judges are most likely to ask.

## Q1: "Why a custom ledger instead of a blockchain?"

**A:** A blockchain is overkill for single-organization compliance. We need tamper-evidence, not distributed consensus. Our ledger is a hash-chained Merkle tree (RFC 6962-inspired) using SHA-256 — the same cryptographic primitives without distributed network overhead. It is append-only, self-contained, and verifiable in milliseconds.

## Q2: "How is this different from existing GRC tools like Vanta or Drata?"

**A:** Three differences. First, **cross-framework mapping** — we map controls so one piece of evidence satisfies multiple laws ("one proof, many laws"). Second, **tamper-evident evidence** — every check and approval is hash-chained in an append-only ledger so history cannot be silently edited. Third, **open and declarative** — adding a framework is a single YAML rule pack.

## Q3: "Why mock mode? Doesn't that make the demo fake?"

**A:** Mock mode makes the demo deterministic and reproducible regardless of GitHub rate limits or token availability. Real mode is one environment variable away (`AUDITPULSE_GITHUB_TOKEN`), uses the same `GitHubAdapter` dispatch path, and hits the live GitHub REST API via PyGithub inside `asyncio.to_thread`.

## Q4: "Is the ledger actually secure? Can you prove it?"

**A:** Yes. Every entry's leaf hash binds `prev_leaf_hash || timestamp || payload_hash`, and the Merkle root covers all entries. Editing a payload breaks the payload hash; forging a hash or timestamp breaks the chain link; altering tree structure breaks the Merkle root. In development mode, `POST /ledger/tamper/{seq}` and `GET /ledger/verify` demonstrate detection live using stdlib `hashlib` with zero external crypto dependencies (the tamper demo route returns HTTP `403` when `AUDITPULSE_ENVIRONMENT=production`).

## Q5: "How does the trust score work? Isn't it arbitrary?"

**A:** The formula is transparent and configurable: `0.4 * compliance + 0.3 * ledger_integrity + 0.2 * approval_completion + 0.1 * freshness`, with weights configurable via environment variables in `Settings` and defensively normalized to sum to 1.0. Every component's weight, raw value, and point contribution is returned by `/dashboard` and `/trust-score` and displayed in the gauge.

## Q6: "What about scale? Can this handle 10,000 controls?"

**A:** The ledger append path is O(log n) using a Merkle Mountain Range peak accumulator plus a cached append file handle — measured at 25,591 appends/sec in the latest isolated run (`docs/BENCHMARKS.md`). SQLAlchemy abstracts the database so switching from SQLite to Postgres is a connection-string change. At 10,000 controls, the bottleneck is the GitHub API rate limit, and parallelizing per-control collection via `asyncio.gather` is straightforward.

## Q7: "Did AI write all of this? How much is yours?"

**A:** Full details are in `docs/AI_TOOLS_DISCLOSURE.md`. The team designed the architecture, standards mappings, trust formula, and phased specifications, while AI tools (Z.ai Agent GLM-5.2 for build orders and Antigravity for implementation) generated artifacts against explicit contracts. The codebase is verified by 80 passing backend tests (1 Windows-privilege symlink skip, 84% coverage), 2 frontend Vitest smoke tests + strict TypeScript build, and isolated benchmarks in `docs/BENCHMARKS.md`.

## Q8: "Why ISO 27001 and DPDP Act specifically?"

**A:** ISO/IEC 27001:2022 is the global information security benchmark, and India's DPDP Act 2023 is a major recent data protection statute. Both require overlapping controls (security policies, access control, breach readiness), making cross-framework evidence reuse ("one proof, many laws") concrete and demonstrable.

## Q9: "What's the business model? Who pays for this?"

**A:** The prototype demonstrates the technical core for continuous compliance SaaS: organizations connect repositories, select applicable rule packs, and generate auditor-ready reports with cryptographic provenance. Cross-framework mapping lowers marginal audit effort when adding new regulations.

## Q10: "What would you build next?"

**A:** Four natural next steps: (1) Authentication and role-based access control (RBAC) for auditor approvals and API endpoints. (2) Signed GitHub webhook ingestion (`X-Hub-Signature-256`) and automated drift alerts (Slack/email) when controls regress. (3) Document-upload workflow for manual `document` evidence kinds so uploaded PDFs are SHA-256 hashed and ledgered alongside GitHub checks. (4) Additional YAML rule packs for SOC 2, HIPAA, and NIST AI RMF.

## Tips for the Q&A

1. **Don't bluff.** State exact scope and offer to inspect the relevant service or test.
2. **Steer back to the wow moments.** Highlight the live tamper demo and cross-framework mapping.
3. **Keep answers under 30 seconds.**
4. **Have `docs/BENCHMARKS.md` open** for performance questions.
5. **Have `docs/AI_TOOLS_DISCLOSURE.md` open** for AI usage questions.
