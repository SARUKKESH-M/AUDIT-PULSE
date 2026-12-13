# AuditPulse — Benchmark Results

**Generated:** 2026-12-13T05:11:44+00:00
**Environment:** Python 3.12.10, SQLite (file-based), SHA-256 (hashlib stdlib)
**Mode:** Mock (no network I/O)

## Results

| Benchmark | N | Time (s) | Rate | Unit |
|---|---|---|---|---|
| Ledger Append | 1000 | 0.2524 | 3961 | entries/sec |
| Ledger Verify | 1000 | 3.1484 | 318 | entries/sec |
| Evidence Collection (mock) | 6 | 0.1101 | 54 | controls/sec |
| Full Pipeline (collect->evaluate->report->CSV->PDF) | 1 | 0.4346 | 2.3 | runs/sec |
| PDF Generation | 10 | 0.3062 | 33 | PDFs/sec |

## Summary

All benchmarks run on Python 3.12.10, SQLite (file-based), SHA-256 (hashlib stdlib). Mock mode (no network). Results are representative of single-threaded performance.

## Methodology

- Ledger benchmarks use 1000 entries in a temp JSONL file.
- Evidence collection uses mock mode (no GitHub API calls).
- Full pipeline measures: collect evidence -> evaluate checks -> gather report -> generate CSV + PDF.
- PDF generation measures 10 sequential PDFs from the same report data.
- All benchmarks are single-threaded. No concurrency (asyncio.gather) is used.
- The ledger is the performance bottleneck for large-scale deployments. For 1000+ entries/sec, consider batching appends or using a binary format instead of JSONL.
