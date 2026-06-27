"""Database session management.

Provides async SQLAlchemy engine and session factory with connection pooling.
"""

from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from aegisops.config import get_settings

settings = get_settings()

# Create async engine with connection pooling
async_engine = create_async_engine(
    str(settings.database_url),
    pool_size=settings.database_pool_size,
    max_overflow=settings.database_max_overflow,
    pool_pre_ping=True,
    echo=settings.debug,
    future=True,
)

# Session factory
AsyncSessionLocal = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db_session() -> AsyncSession:
    """Get a new database session.

    Usage:
        session = await get_db_session()
        try:
            # use session
            await session.commit()
        finally:
            await session.close()
    """
    return AsyncSessionLocal()


@asynccontextmanager
async def db_session():
    """Async context manager for database sessions.

    Usage:
        async with db_session() as session:
            result = await session.execute(...)
    """
    session = AsyncSessionLocal()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def close_db_connections() -> None:
    """Close all database connections. Call on application shutdown."""
    await async_engine.dispose()
