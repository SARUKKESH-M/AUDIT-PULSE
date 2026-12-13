"""Tests for MMR incremental Merkle root and cached file-handle ledger optimizations."""

from pathlib import Path
import time

from app.core.ledger import Ledger, _merkle_root


def test_incremental_root_matches_full_recompute(tmp_path: Path) -> None:
    """The MMR incremental root must match brute-force _merkle_root() at every step."""
    ledger = Ledger(tmp_path / "ledger.jsonl")
    leaf_hashes: list[str] = []
    try:
        for i in range(20):
            entry = ledger.append("check", f"c{i}", {"i": i})
            leaf_hashes.append(entry.leaf_hash)
            expected = _merkle_root(leaf_hashes)
            assert entry.merkle_root == expected, f"mismatch at i={i}"
    finally:
        ledger.close()


def test_file_handle_reuse(tmp_path: Path) -> None:
    """The append file handle is opened lazily once and reused across appends."""
    ledger = Ledger(tmp_path / "ledger.jsonl")
    assert ledger._file_handle is None
    ledger.append("check", "c0", {"i": 0})
    assert ledger._file_handle is not None
    handle_id = id(ledger._file_handle)
    ledger.append("check", "c1", {"i": 1})
    assert id(ledger._file_handle) == handle_id
    ledger.close()
    assert ledger._file_handle is None


def test_large_run_performance(tmp_path: Path) -> None:
    """1000 sequential appends must sustain > 1000 entries/sec and verify cleanly."""
    ledger = Ledger(tmp_path / "ledger.jsonl")
    try:
        start = time.perf_counter()
        for i in range(1000):
            ledger.append("check", f"c{i}", {"i": i})
        elapsed = time.perf_counter() - start
        rate = 1000 / elapsed
        assert rate > 1000, f"append rate {rate:.0f}/sec is below 1000/sec target"

        ok, errors = ledger.verify()
        assert ok is True
        assert errors == []
    finally:
        ledger.close()
