"""Pytest fixtures for async database testing."""

from collections.abc import AsyncIterator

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

