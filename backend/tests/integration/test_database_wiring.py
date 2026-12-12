"""Session wiring tests without a server. NOT PostgreSQL persistence tests."""

import asyncio
from pathlib import Path
from unittest.mock import patch

import pytest
from alembic.config import Config
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import DatabaseConfigurationError, create_database_runtime


def test_alembic_root_config_points_at_owner_migrations_without_credentials() -> None:
    backend = Path(__file__).resolve().parents[2]
    config = Config(str(backend / "alembic.ini"))
    assert Path(config.get_main_option("script_location") or "").resolve() == backend / "migrations"
    assert config.get_main_option("sqlalchemy.url") is None


@pytest.mark.parametrize(
    "dsn",
    [
        "not-a-dsn-private-value",
        "sqlite+aiosqlite:///:memory:",
        "postgresql://user:private-password@localhost/demo",
        "postgresql+psycopg://user:private-password@localhost/demo",
        "postgresql+asyncpg://user:private-password@localhost/",
    ],
)
def test_db_configuration_error_does_not_echo_dsn(dsn: str) -> None:
    with pytest.raises(DatabaseConfigurationError) as error:
        create_database_runtime(dsn)
    assert "private" not in str(error.value)
    assert dsn not in str(error.value)


def test_session_factory_is_lazy_and_creates_distinct_async_sessions() -> None:
    async def scenario() -> None:
        with patch("asyncpg.connect", side_effect=AssertionError("Unexpected network")):
            runtime = create_database_runtime(
                "postgresql+asyncpg://fixture:synthetic-password@127.0.0.1:5432/test_only"
            )
            assert runtime.engine.dialect.driver == "asyncpg"
            assert runtime.engine.sync_engine.hide_parameters
            assert "synthetic-password" not in repr(runtime)
            async with runtime.session_factory() as first, runtime.session_factory() as second:
                assert isinstance(first, AsyncSession)
                assert first is not second
                assert first.sync_session.expire_on_commit is False
                assert not first.autoflush
                assert not first.in_transaction()
            await runtime.close()

    asyncio.run(scenario())
