# AI Tools Disclosure

ActTrident AI Hackathon 2026, Round 2 — Team GLIMMER
Project: AuditPulse

## Declaration

This project was developed with the assistance of AI tools. We disclose every tool used, the nature of its contribution, and the human oversight applied, in accordance with the hackathon's AI transparency requirements.

## Tools used

| Tool | Provider | Role | Human oversight |
|---|---|---|---|
| Z.ai Agent (GLM-5.2) | Zhipu AI | Build orchestration: authored phased BUILD ORDER specification prompts, interface contracts, and acceptance criteria. | All build orders, architecture choices, and acceptance results were reviewed and approved by the human developer. |
| Antigravity (Google) | Google | Implementation assistant: generated code, tests, Dockerfiles, and documentation from the explicit BUILD ORDER specifications, ran test suites and benchmarks, and verified outputs. | Every phase diff, test run, and commit was reviewed and directed by the human developer before advancing to the next phase. |

## What AI did NOT do

- **Architectural decisions**: the system architecture (hash-chained ledger, MMR optimization, trust score formula, risk scoring thresholds, cross-framework mapping design) was specified in the team's design and build orders.
- **Compliance content**: the ISO 27001 control descriptions and DPDP Act section references were specified by the team based on the actual standards.
- **Security review**: the cryptographic design (SHA-256 hashing, Merkle tree construction, tamper detection logic) was reviewed against independent tests (`test_ledger.py`, `test_ledger_optimized.py`).
- **Final approval**: no code was pushed to remote repositories without human review, and every phase followed explicit acceptance verification.

## Verification of AI-generated code

Every AI-generated artifact was verified before inclusion:

| Artifact type | Verification method |
|---|---|
| Backend Python code | 51 pytest tests (unit + integration + edge cases + ledger optimization), 80%+ coverage |
| Cryptographic ledger | 9 dedicated tests (chain integrity, tamper detection x 2, MMR equivalence, handle reuse, throughput) |
| Frontend React code | 2 vitest smoke tests + strict `tsc && vite build` compilation |
| Documentation | Human review for accuracy against actual implemented endpoints, schemas, and tests |
| Benchmarks | Real measurements executed via `scripts/run_benchmarks.py` (`docs/BENCHMARKS.md`) |

## Compliance with hackathon rules

We have:
1. Disclosed the AI tools used (above).
2. Described the nature of each tool's contribution.
3. Documented the human oversight applied to every AI output.
4. Verified all AI-generated code with automated tests and builds.
5. Reported real measured test and benchmark outputs rather than fabricated numbers.

## Contact

Team GLIMMER — available for questions during the judging period.
