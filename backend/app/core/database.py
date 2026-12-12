"""Long's session wiring; models, migrations and repository belong to N-03.

Construction performs no I/O. The application owns one engine and disposes it on
shutdown. The repository receives sessions and opens one transaction per save.
"""

from dataclasses import dataclass, field

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


class DatabaseConfigurationError(ValueError):
    """Safe configuration error without the DSN or credentials."""


@dataclass(frozen=True)
class DatabaseRuntime:
    engine: AsyncEngine = field(repr=False)
    session_factory: async_sessionmaker[AsyncSession] = field(repr=False)

    async def close(self) -> None:
        await self.engine.dispose()


def create_database_runtime(database_url: str) -> DatabaseRuntime:
    """Accept only explicit PostgreSQL/asyncpg; never silently fall back to SQLite."""
    try:
        url = make_url(database_url)
        if url.drivername != "postgresql+asyncpg" or not url.host or not url.database:
            raise ValueError
    except (ArgumentError, TypeError, ValueError):
        raise DatabaseConfigurationError("Expected a PostgreSQL asyncpg DATABASE_URL") from None
    engine = create_async_engine(
        url,
        echo=False,
        hide_parameters=True,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=0,
        pool_timeout=5,
        connect_args={"timeout": 5, "command_timeout": 5},
    )
    return DatabaseRuntime(
        engine=engine,
        session_factory=async_sessionmaker(engine, expire_on_commit=False, autoflush=False),
    )
