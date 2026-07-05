import os
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import settings


def _resolve_db_url(url: str) -> str:
    """
    Railway даёт postgres:// или postgresql:// — конвертируем в asyncpg-совместимый URL.
    Для локального SQLite оставляем как есть.
    """
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return url


_db_url = _resolve_db_url(settings.DATABASE_URL)
_is_sqlite = _db_url.startswith("sqlite")

# Для локальной разработки с SQLite создаём папку
if _is_sqlite:
    os.makedirs("data", exist_ok=True)

_connect_args = {"check_same_thread": False} if _is_sqlite else {}

engine = create_async_engine(
    _db_url,
    echo=False,
    connect_args=_connect_args,
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def init_db() -> None:
    """Создать все таблицы при старте и применить необходимые миграции."""
    from app import models  # noqa: F401 — импорт нужен чтобы Base увидел модели
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Миграция: добавить album_id если колонка ещё не существует
        if not _is_sqlite:
            await conn.execute(
                __import__("sqlalchemy").text(
                    "ALTER TABLE now_playing ADD COLUMN IF NOT EXISTS album_id VARCHAR(64)"
                )
            )


async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        yield session
