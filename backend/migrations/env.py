"""Alembic asyncpg environment. No connection is made for --sql rendering."""

import asyncio
import os

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import URL, Connection, make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.database.models import Base


def database_url() -> URL:
    try:
        value = os.environ.get("DATABASE_URL") or context.config.get_main_option("sqlalchemy.url")
        if not value:
            raise ValueError
        url = make_url(value)
        if url.drivername != "postgresql+asyncpg" or not url.host or not url.database:
            raise ValueError
        return url
    except Exception:
        raise RuntimeError("DATABASE_URL PostgreSQL asyncpg hợp lệ là bắt buộc.") from None


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_online(url: URL) -> None:
    engine = create_async_engine(url, poolclass=pool.NullPool, echo=False, hide_parameters=True)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(run_migrations)
    except Exception:
        raise RuntimeError(
            "Không thể chạy migration PostgreSQL; kiểm tra cấu hình và dịch vụ DB."
        ) from None
    finally:
        await engine.dispose()


url = database_url()
if context.is_offline_mode():
    context.configure(
        url=url,
        target_metadata=Base.metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(run_online(url))
