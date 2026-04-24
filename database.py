"""
database.py  —  ClassMind async database connection layer

Uses SQLAlchemy 2.x async engine with asyncpg driver.
Connection string is read from the DATABASE_URL environment variable.

Default (local dev):
    DATABASE_URL=postgresql+asyncpg://classmind:classmind@localhost/classmind
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

log = logging.getLogger("classmind.db")

# ── read connection string ─────────────────────────────────────────
DATABASE_URL: str = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://classmind:classmind@localhost/classmind",
)

# ── engine (created once at module import) ─────────────────────────
engine = create_async_engine(
    DATABASE_URL,
    echo=False,           # set True to log SQL (noisy in prod)
    pool_size=10,         # connections kept alive
    max_overflow=20,      # burst connections
    pool_pre_ping=True,   # detect stale connections automatically
    pool_recycle=1800,    # recycle connections every 30 min
)

# ── session factory ────────────────────────────────────────────────
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,   # objects remain usable after commit
    autoflush=False,
    autocommit=False,
)


# ── declarative base (all models inherit from this) ────────────────
class Base(DeclarativeBase):
    pass


# ── dependency / context manager ──────────────────────────────────
@asynccontextmanager
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Async context manager that yields a SQLAlchemy AsyncSession.

    Usage:
        async with get_db() as db:
            db.add(some_model)
            await db.commit()
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# ── table creation helper (called at startup) ──────────────────────
async def create_tables() -> None:
    """Create all tables defined in models.py (does not drop existing ones)."""
    # Import here to avoid circular imports at module level
    import models  # noqa: F401  — importing registers all model classes with Base

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    log.info("Database tables verified / created.")


async def check_connection() -> bool:
    """Ping the database; returns True on success."""
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        log.info("Database connection OK.")
        return True
    except Exception as exc:
        log.error("Database connection FAILED: %s", exc)
        return False
