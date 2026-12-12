"""Async SQLAlchemy engine, declarative base, and session management."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

engine: AsyncEngine = create_async_engine(settings.database_url, echo=False)
async_session_maker: async_sessionmaker[AsyncSession] = async_sessionmaker(
    engine,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Declarative base class for all AuditPulse ORM models."""


async def init_db() -> None:
    """Create database tables if they do not already exist."""
    import app.models.db

    async with engine.begin() as conn:
        await conn.run_sync(app.models.db.Base.metadata.create_all)


async def get_db() -> AsyncIterator[AsyncSession]:
    """Yield an async database session for FastAPI request dependencies."""
    async with async_session_maker() as session:
        yield session

