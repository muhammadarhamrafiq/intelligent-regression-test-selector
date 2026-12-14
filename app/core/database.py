from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.core.settings import settings

is_test = settings.ENVIRONMENT == "test"

engine = create_async_engine(
    settings.DATABASE_URL,
    pool_pre_ping=not is_test,
    poolclass=NullPool if is_test else None,
    echo=(settings.ENVIRONMENT == "local"),
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


class Base(DeclarativeBase):
    pass


async def init_db() -> None:
    """Create database tables if they do not yet exist."""
    import app.models  # noqa: F401 — ensures models register on Base.metadata

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db() -> AsyncGenerator[AsyncSession]:
    async with AsyncSessionLocal() as session:
        yield session
