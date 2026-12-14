# AuditPulse — 5-Minute Demo Script

**Duration:** 5:00 (hard cap — practice to hit 4:45, leave 15s buffer)
**Format:** Screen recording, 1920x1080, voiceover narration
**Setup before recording:**
- Backend running (default `AUDITPULSE_ENVIRONMENT=development` so the tamper demo is active): `cd backend && uvicorn app.main:app --reload`
- Frontend running: `cd frontend && npm run dev`
- Browser open at `http://localhost:5173`, fresh tab (cold start state)
- Terminal open at repo root (for the tamper demo)
- Close all other apps. No notifications. No Slack. No email.
- Have the curl commands ready in a text file (copy-paste, don't type live).

---

## ACT 1 — THE PROBLEM (0:00 – 0:45)

**[Screen: Title slide — "AuditPulse" on cream background, navy text, amber accent. 5 seconds.]**

**Narration (0:05–0:25):**
"Compliance is broken. Today, an auditor shows up once a year, you scramble to produce evidence, they leave, and your compliance posture drifts until the next audit. ISO 27001, India's DPDP Act — they're checklists that nobody checks between audits. We built AuditPulse to fix this: continuous, tamper-evident compliance that runs every day, not once a year."

**[Screen: Cut to the cold-start dashboard. Trust gauge at 0, grade F. 5 seconds.]**

**Narration (0:30–0:45):**
"This is AuditPulse. Right now it's empty — no evidence collected. The trust score is zero. Let me show you what happens when we run our first audit. One click."

---

## ACT 2 — THE FLOW (0:45 – 2:30)

**[Screen: Cursor moves to the 'Run Audit' panel. Click 'Collect & Evaluate' with ISO27001 selected. 10 seconds.]**

**Narration (0:45–1:15):**
"I select ISO 27001 and click 'Collect & Evaluate'. Behind the scenes, AuditPulse pulls live evidence from a GitHub repository — does SECURITY.md exist? Is branch protection on? Is there a CODEOWNERS file? — hashes every artifact with SHA-256, and evaluates each control. In mock mode this takes under a second; with a real GitHub token it hits the live API."

**[Screen: Dashboard populates. Trust gauge updates to 66.7, grade C. Risk bars show 1 high and 1 medium. Ledger card shows 'LEDGER INTACT', 6 entries. 10 seconds — let it breathe.]**

**Narration (1:15–1:45):**
"The dashboard loads. Trust score: 66.7 out of 100, grade C. That number is a weighted blend of four things: compliance percentage, ledger integrity, approval completion, and freshness. The risk bars show one high and one medium risk — two controls failed. The ledger card shows six entries, all hash-chained, verification passing."

**[Screen: Scroll to the check table. Point at the 4 PASS (green) and 2 FAIL (red). 10 seconds.]**

**Narration (1:45–2:15):**
"The check table shows six controls. Four pass — SECURITY.md present, branch protection on, CODEOWNERS in place, CI workflow exists. Two fail — no threat model document, no cloud security attestation. Each failed check gets a risk score: likelihood times impact, with an owner and a due date. This is the evaluator's proposal — it never auto-certifies. A human reviews."

**[Screen: Click 'Review' on the A.5.7 failed check. Inline form expands. Type 'alice' as approver, 'Threat model scheduled for Q1' as comment, click 'Approve'. 15 seconds.]**

**Narration (2:15–2:30):**
"I click Review, enter my name, add a remediation note, and approve. Watch the trust score — it ticks up to 76.7 because the approval ratio improved. The approval is written to the ledger. Every judgment, human or automated, is tamper-evident."

---

## ACT 3 — THE TAMPER DEMO (2:30 – 3:30) [THE WOW MOMENT]

**[Screen: Switch to terminal. Cursor in the curl command. 5 seconds.]**

**Narration (2:30–2:45):**
"Now the part that wins security. Every check and approval is in a hash-chained Merkle ledger. Let me prove it's tamper-evident. First, I verify the ledger is clean."

**[Screen: Run `curl http://127.0.0.1:8000/ledger/verify`. Show the response: `{"ok":true,"entry_count":7,...}`. 10 seconds.]**

**Narration (2:45–2:55):**
"Seven entries — six checks, one approval. Verification passes. Now I forge one."

**[Screen: Run `curl -X POST http://127.0.0.1:8000/ledger/tamper/3`. Show the response with `ok:false` and the two errors. 10 seconds.]**

**Narration (2:55–3:20):**
"I just overwrote entry three's leaf hash with zeros. Now I verify again — and the system catches it instantly. Two errors: the chain is broken at seq three, and the Merkle root no longer matches. The ledger detected tampering at both the link level and the tree level. This is the property that makes AuditPulse's evidence admissible — you can't silently edit history."

**[Screen: Run `curl http://127.0.0.1:8000/ledger/verify` again. Show `ok:false`. 5 seconds.]**

**Narration (3:20–3:30):**
"And this works without the database. The ledger is a self-contained JSONL file. An external auditor can verify it independently."

---

## ACT 4 — ONE PROOF, MANY LAWS (3:30 – 4:15) [THE INNOVATION MOMENT]

**[Screen: Back to browser. Switch framework to DPDP2023, click 'Collect & Evaluate'. Dashboard updates. 10 seconds.]**

**Narration (3:30–4:00):**
"Now the innovation. I switch to India's DPDP Act 2023 and run the same audit. Notice: SECURITY.md satisfies DPDP section 8 — the data fiduciary accountability requirement — AND ISO 27001 control A.5.1. One file, two laws. Branch protection satisfies DPDP section 8(5), security safeguards, AND ISO A.5.15, access control. AuditPulse's cross-framework mapping means you collect evidence once, and it satisfies every law that asks for it. No redundant audits."

**[Screen: Show the mapping endpoint in a browser tab or terminal: `http://127.0.0.1:8000/controls/1/mappings`. 15 seconds.]**

**Narration (4:00–4:15):**
"The mapping endpoint shows it explicitly: ISO A.5.1 maps to DPDP section 8 with 0.85 similarity. One proof, many laws. That's the efficiency win."

---

## ACT 5 — THE EXPORT (4:15 – 4:45)

**[Screen: Terminal. Run the PDF export curl (`curl -o audit.pdf "http://127.0.0.1:8000/reports/audit.pdf?run_id=<run_id>"`). Open the PDF. 15 seconds.]**

**Narration (4:15–4:35):**
"Finally, the export. One endpoint produces an audit-ready PDF. Executive summary, ledger verification with the Merkle root embedded, color-coded findings, and a failed-controls detail section. The footer points to the verify endpoint — an auditor can independently confirm the ledger matches this report."

**[Screen: Scroll through the PDF — show the Merkle root, the PASS badge, the colored status cells, and Failed Controls Detail. 10 seconds.]**

**Narration (4:35–4:45):**
"This is the artifact an auditor signs. Not a spreadsheet. A cryptographically-bound report."

---

## ACT 6 — THE CLOSE (4:45 – 5:00)

**[Screen: Back to the dashboard, full view. Trust score, ledger, checks all visible. 5 seconds.]**

**Narration (4:45–5:00):**
"AuditPulse. Continuous GRC — rules to evidence to judgment to ledger to report. One proof satisfies many laws. Every result is tamper-evident. This is what compliance looks like when it's engineered, not audited. Thank you."

**[Screen: Title card — 'AuditPulse · Team GLIMMER · ActTrident 2026'. 3 seconds. Fade out.]**

---

## RECORDING TIPS

1. **Practice the timing three times before recording.** The 5-minute cap is hard. If you're at 5:10, cut narration, not content.
2. **Speak slower than feels natural.** Nervousness speeds you up.
3. **Pause for 1 second after each "wow moment"** (the tamper detection, the trust score update). Let it land.
4. **Don't apologize for mock mode.** Say "in mock mode" once, then move on. It's a feature (deterministic demos), not a limitation.
5. **If a click doesn't work live, keep narrating and retry.** Don't break flow to explain the glitch.
6. **Record at 1920x1080, 30fps minimum.** Upload at 1080p.
7. **Audio: use a real microphone, not the laptop built-in.** Bad audio kills good demos.
8. **Do it in one take if possible.** Editing 5 minutes is harder than re-recording.

## BACKUP PLAN (if something breaks live)

If the backend won't start:
- Say: "Let me show you the architecture while this comes up." Cut to `docs/SYSTEM_ARCHITECTURE.md`.
- The tamper demo can be shown from the test suite: `pytest tests/test_ledger.py -v` proves tamper detection passing.

If the frontend won't load:
- Use the Swagger UI at `http://localhost:8000/docs` to run the exact same flow via the API.

If you go over 5 minutes:
- Cut Act 5 (the export) to 15 seconds — just show the PDF opening, skip scrolling.
- The tamper demo (Act 3) is non-negotiable. That is the security pillar.
