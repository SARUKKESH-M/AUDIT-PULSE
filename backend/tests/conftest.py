"""Pytest fixtures for async database testing."""

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Base, async_session_maker, engine
from app.models.db import (
    Approval,
    Check,
    Control,
    ControlMapping,
    Evidence,
    Framework,
    RiskScore,
)

_MODELS = (
    Framework,
    Control,
    ControlMapping,
    Evidence,
    Check,
    RiskScore,
    Approval,
)


@pytest.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    """Reset schema and yield an async database session for one test."""
    assert len(_MODELS) == 7
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    async with async_session_maker() as session:
        yield session


@pytest.fixture(autouse=True)
def _reset_ledger(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Reset the ledger singleton before each test for isolation."""
    from app.core import ledger as ledger_module

    test_ledger = ledger_module.Ledger(tmp_path / "test_ledger.jsonl")
    monkeypatch.setattr(ledger_module, "_singleton", test_ledger)
    monkeypatch.setattr(ledger_module, "LEDGER_PATH", tmp_path / "test_ledger.jsonl")
    monkeypatch.setattr(ledger_module, "get_ledger", lambda: test_ledger)

