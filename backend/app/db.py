"""Async SQLAlchemy engine and session. Source: learnstick e820849e backend/app/db.py (simplified: one pool,
no vector search path, no worker pool)."""
import os

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


def get_database_url() -> str:
    url = os.environ["DATABASE_URL"]
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return url


# A statement may not run longer than this, and a request may not sit idle inside a transaction longer than this
# (milliseconds; 0 = off). Migrations use their own engine and are not limited.
_STATEMENT_MS = int(os.environ.get("DB_STATEMENT_TIMEOUT_MS", "60000"))
_IDLE_MS = int(os.environ.get("DB_IDLE_IN_TRANSACTION_TIMEOUT_MS", "600000"))

engine = create_async_engine(
    get_database_url(),
    pool_pre_ping=True,
    pool_size=int(os.environ.get("DB_POOL_SIZE", "5")),
    max_overflow=int(os.environ.get("DB_MAX_OVERFLOW", "10")),
    connect_args={"server_settings": {"statement_timeout": str(_STATEMENT_MS),
                                      "idle_in_transaction_session_timeout": str(_IDLE_MS)}},
)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        yield session
