"""Pydantic API schemas for AuditPulse."""

from typing import Any

from pydantic import BaseModel, Field


class LedgerError(BaseModel):
    """Single integrity verification error reported for a ledger entry."""

    seq: int
    reason: str


class LedgerEntryOut(BaseModel):
    """Public metadata view of a single ledger entry without payload body."""

    seq: int
    timestamp: str
    payload_type: str
    payload_id: str
    payload_hash: str
    leaf_hash: str
    prev_leaf_hash: str
    merkle_root: str


class LedgerVerifyResult(BaseModel):
    """Verification summary across the entire ledger chain and Merkle tree."""

    ok: bool
    entry_count: int
    latest_root: str
    errors: list[LedgerError] = Field(default_factory=list)


class AppendRequest(BaseModel):
    """Request payload for appending a new record to the evidence ledger."""

    payload_type: str
    payload_id: str
    payload: dict[str, Any]


class TamperDemoResult(BaseModel):
    """Response from the demo-only tamper endpoint showing verification failure."""

    seq: int
    message: str
    verify_after: LedgerVerifyResult
