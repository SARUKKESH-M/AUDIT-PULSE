"""Unit tests for the hash-chained Merkle evidence ledger."""

from pathlib import Path

from app.core.ledger import Ledger, TamperedLedgerError


def test_append_creates_genesis_and_chain(tmp_path: Path) -> None:
    """Appending entries assigns sequential indices and chains leaf hashes."""
    ledger = Ledger(tmp_path / "ledger.jsonl")
    e0 = ledger.append("check", "c0", {"status": "pass", "control": "A.5.1"})
    e1 = ledger.append("check", "c1", {"status": "fail", "control": "A.8.1.1"})

    assert e0.seq == 0
    assert e0.prev_leaf_hash == ""
    assert e1.seq == 1
    assert e1.prev_leaf_hash == e0.leaf_hash


def test_verify_clean_ledger(tmp_path: Path) -> None:
    """A newly populated ledger passes verification with zero errors."""
    ledger = Ledger(tmp_path / "ledger.jsonl")
    for i in range(5):
        ledger.append(
            "check",
            f"c{i}",
            {"i": i, "status": "pass" if i % 2 == 0 else "fail"},
        )

    ok, errors = ledger.verify()
    assert ok is True
    assert errors == []


def test_verify_detects_payload_tamper(tmp_path: Path) -> None:
    """In-memory mutation of an entry payload is caught by verify()."""
    ledger = Ledger(tmp_path / "ledger.jsonl")
    payloads = [{"status": "pass"}, {"status": "fail"}, {"status": "pass"}]
    for i, payload in enumerate(payloads):
        ledger.append("check", f"c{i}", payload)

    ledger._entries[1].payload["status"] = "TAMPERED"
    ok, errors = ledger.verify()

    assert ok is False
    assert all(isinstance(e, TamperedLedgerError) for e in errors)
    assert any(e.seq == 1 and "payload hash" in e.reason for e in errors)


def test_verify_detects_leaf_hash_tamper(tmp_path: Path) -> None:
    """Forging a leaf hash on disk is caught after reloading the ledger."""
    path = tmp_path / "ledger.jsonl"
    ledger = Ledger(path)
    for i in range(3):
        ledger.append("check", f"c{i}", {"i": i})

    ledger._tamper_for_demo(1)
    ok, errors = ledger.verify()

    assert ok is False
    assert all(isinstance(e, TamperedLedgerError) for e in errors)
    assert any(e.seq == 1 for e in errors)


def test_merkle_root_progresses(tmp_path: Path) -> None:
    """Each appended entry produces a distinct updated Merkle root."""
    ledger = Ledger(tmp_path / "ledger.jsonl")
    roots = []
    for i in range(3):
        entry = ledger.append("check", f"c{i}", {"i": i})
        roots.append(entry.merkle_root)

    assert len(set(roots)) == 3


def test_empty_ledger_verify(tmp_path: Path) -> None:
    """An empty ledger without a backing file verifies cleanly."""
    ledger = Ledger(tmp_path / "ledger.jsonl")
    ok, errors = ledger.verify()

    assert ok is True
    assert errors == []
    assert len(ledger) == 0
    assert ledger.latest_root() != ""

