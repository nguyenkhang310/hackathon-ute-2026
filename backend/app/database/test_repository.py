"""PostgreSQL mappings, fake-session transactions and offline Alembic SQL only."""

import asyncio
import inspect
import os
import unittest
from contextlib import asynccontextmanager, redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.schema import CreateTable

from app.database.models import AnalysisCase, Base, ModuleExecution, Signal
from app.database.repository import AnalysisRepository, SQLAlchemyAnalysisRepository
from app.services.context import AnalysisFailure


class MetadataContractTests(unittest.TestCase):
    def checks(self, model):
        return " ".join(
            str(item.sqltext)
            for item in model.__table__.constraints
            if isinstance(item, CheckConstraint)
        )

    def test_three_postgresql_tables_compile_without_connection(self):
        self.assertEqual({"analysis_case", "signal", "module_execution"}, set(Base.metadata.tables))
        for table in Base.metadata.sorted_tables:
            with self.subTest(table=table.name):
                ddl = str(CreateTable(table).compile(dialect=postgresql.dialect()))
                self.assertIn("CREATE TABLE", ddl)
                self.assertIn("UUID", ddl)
                self.assertFalse(table.c.id.nullable)

    def test_children_reference_case_and_cascade(self):
        for model in (Signal, ModuleExecution):
            key = next(iter(model.__table__.c.case_id.foreign_keys))
            self.assertEqual("analysis_case.id", key.target_fullname)
            self.assertEqual("CASCADE", key.ondelete)
            self.assertFalse(model.__table__.c.case_id.nullable)
            self.assertTrue(any("case_id" in index.columns for index in model.__table__.indexes))

    def test_risk_score_null_and_hard_authority_constraints_declared(self):
        self.assertIn("risk_score IS NULL", self.checks(AnalysisCase))
        checks = self.checks(Signal)
        self.assertIn("source = 'rule'", checks)
        self.assertIn("severity IN ('high','critical')", checks)
        self.assertIn("char_length(evidence_masked) <= 320", checks)

    def test_duplicate_module_execution_constraint_declared(self):
        unique = [
            set(item.columns.keys())
            for item in ModuleExecution.__table__.constraints
            if isinstance(item, UniqueConstraint)
        ]
        self.assertIn({"case_id", "module"}, unique)

    def test_only_metadata_fields_and_jsonb_are_mapped(self):
        for table in Base.metadata.tables.values():
            self.assertFalse(
                {"raw_url", "raw_input", "prompt", "transcript", "file", "api_key"}
                & set(table.columns.keys())
            )
        self.assertIsInstance(AnalysisCase.__table__.c.entities_masked.type, JSONB)
        self.assertIsInstance(Signal.__table__.c.contributors.type, JSONB)
        self.assertTrue(AnalysisCase.__table__.c.created_at.type.timezone)

    def test_repository_protocol_exposes_async_save(self):
        self.assertTrue(AnalysisRepository._is_protocol)
        self.assertTrue(inspect.iscoroutinefunction(AnalysisRepository.save_analysis))

    def test_latest_shared_signal_code_and_error_contract_fit_metadata(self):
        self.assertEqual(80, Signal.__table__.c.code.type.length)
        self.assertIn("NO_SPEECH_DETECTED", self.checks(ModuleExecution))


def bundle(case_id=None):
    case = AnalysisCase(
        id=case_id,
        input_type="url",
        status="ANALYZED",
        category="PHISHING",
        risk_level="SUSPICIOUS",
        risk_score=None,
        analysis_mode="RULES_ONLY",
        entities_masked={
            "urls": ["https://192.0.2.10"],
            "phones_masked": [],
            "bank_accounts_masked": [],
        },
    )
    signal = Signal(
        case_id=None,
        module="phishing",
        code="URL_IP_HOST",
        severity="medium",
        hard=False,
        source="rule",
        confidence="high",
        message_vi="URL dùng IP.",
        evidence_masked="https://192.0.2.10",
        contributors=[],
    )
    execution = ModuleExecution(
        case_id=None, module="phishing", status="SUCCEEDED", safe_error_code=None
    )
    return case, [signal], [execution]


class FakeSessionFactory:
    """Record transaction entry/exit; this does not implement a database."""

    def __init__(self, failure=None, fail_at=2):
        self.events = []
        self.failure = failure
        self.fail_at = fail_at
        self.flushes = 0
        self.session = SimpleNamespace(
            add=Mock(side_effect=self.add),
            add_all=Mock(side_effect=self.add_all),
            flush=AsyncMock(side_effect=self.flush),
        )

    def add(self, row):
        self.events.append("add")

    def add_all(self, rows):
        self.events.append("add_all")

    async def flush(self):
        self.flushes += 1
        self.events.append("flush")
        if self.failure is not None and self.flushes == self.fail_at:
            raise self.failure

    @asynccontextmanager
    async def begin(self):
        self.events.append("begin")
        try:
            yield self.session
        except BaseException:
            self.events.append("rollback")
            raise
        else:
            self.events.append("commit")
        finally:
            self.events.append("close")


class RepositoryTransactionTests(unittest.IsolatedAsyncioTestCase):
    async def assert_failure(self, call):
        with self.assertRaises(AnalysisFailure) as raised:
            await call
        self.assertEqual("PERSISTENCE_UNAVAILABLE", raised.exception.code)
        self.assertNotIn("fixture-driver-secret", str(raised.exception))
        return raised.exception

    async def test_save_binds_generated_uuid_and_flushes_parent_then_children_atomically(self):
        factory = FakeSessionFactory()
        case, signals, executions = bundle()
        result = await SQLAlchemyAnalysisRepository(session_factory=factory).save_analysis(
            case, signals, executions
        )
        self.assertIsNone(result)
        self.assertIsInstance(case.id, UUID)
        self.assertTrue(all(row.case_id == case.id for row in [*signals, *executions]))
        self.assertEqual(
            ["begin", "add", "flush", "add_all", "flush", "commit", "close"], factory.events
        )
        factory.session.add.assert_called_once_with(case)
        factory.session.add_all.assert_called_once_with([*signals, *executions])
        self.assertEqual(2, factory.session.flush.await_count)

    async def test_preassigned_uuid_and_matching_children_are_preserved(self):
        case_id, factory = uuid4(), FakeSessionFactory()
        case, signals, executions = bundle(case_id)
        for row in [*signals, *executions]:
            row.case_id = case_id
        await SQLAlchemyAnalysisRepository(session_factory=factory).save_analysis(
            case, signals, executions
        )
        self.assertEqual(case_id, case.id)
        self.assertTrue(all(row.case_id == case_id for row in [*signals, *executions]))
        self.assertEqual(1, factory.events.count("commit"))

    async def test_mismatched_child_fk_is_rejected_before_opening_session(self):
        for index in (0, 1):
            with self.subTest(child=index):
                factory = FakeSessionFactory()
                case, signals, executions = bundle(uuid4())
                wrong_id = uuid4()
                row = [*signals, *executions][index]
                row.case_id = wrong_id
                await self.assert_failure(
                    SQLAlchemyAnalysisRepository(session_factory=factory).save_analysis(
                        case, signals, executions
                    )
                )
                self.assertEqual([], factory.events)
                self.assertEqual(wrong_id, row.case_id)

    async def test_duplicate_module_execution_is_rejected_before_session(self):
        factory = FakeSessionFactory()
        case, signals, executions = bundle()
        executions.append(
            ModuleExecution(
                case_id=None, module="phishing", status="FAILED", safe_error_code="MODULE_FAILED"
            )
        )
        await self.assert_failure(
            SQLAlchemyAnalysisRepository(session_factory=factory).save_analysis(
                case, signals, executions
            )
        )
        self.assertEqual([], factory.events)

    async def test_flush_failure_reaches_transaction_rollback_and_safe_error(self):
        for fail_at in (1, 2):
            with self.subTest(flush=fail_at):
                factory = FakeSessionFactory(RuntimeError("fixture-driver-secret"), fail_at)
                error = await self.assert_failure(
                    SQLAlchemyAnalysisRepository(session_factory=factory).save_analysis(*bundle())
                )
                self.assertTrue(error.__suppress_context__)
                self.assertEqual(["rollback", "close"], factory.events[-2:])
                self.assertNotIn("commit", factory.events)

    async def test_session_factory_failure_is_mapped_without_driver_details(self):
        factory = SimpleNamespace(begin=Mock(side_effect=RuntimeError("fixture-driver-secret")))
        await self.assert_failure(
            SQLAlchemyAnalysisRepository(session_factory=factory).save_analysis(*bundle())
        )
        factory.begin.assert_called_once_with()

    async def test_cancellation_propagates_after_transaction_exit(self):
        factory = FakeSessionFactory(asyncio.CancelledError(), fail_at=2)
        with self.assertRaises(asyncio.CancelledError):
            await SQLAlchemyAnalysisRepository(session_factory=factory).save_analysis(*bundle())
        self.assertEqual(["rollback", "close"], factory.events[-2:])
        self.assertNotIn("commit", factory.events)


class OfflineMigrationTests(unittest.TestCase):
    def test_alembic_upgrade_renders_postgresql_sql_without_connection_or_dsn(self):
        sql, output = StringIO(), StringIO()
        config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"), output_buffer=sql)
        synthetic_dsn = (
            "postgresql+asyncpg://fixture-user:fixture-password@migration.invalid/fixture-db"
        )
        with (
            patch.dict(os.environ, {"DATABASE_URL": synthetic_dsn}),
            redirect_stdout(output),
            redirect_stderr(output),
            patch(
                "socket.socket.connect", side_effect=AssertionError("Network forbidden")
            ) as connect,
            patch("socket.getaddrinfo", side_effect=AssertionError("DNS forbidden")) as dns,
            patch(
                "sqlalchemy.ext.asyncio.create_async_engine",
                side_effect=AssertionError("Offline migration must not create an engine"),
            ) as engine,
        ):
            command.upgrade(config, "head", sql=True)
        rendered = sql.getvalue()
        for table in ("analysis_case", "signal", "module_execution"):
            self.assertIn("CREATE TABLE " + table, rendered)
        self.assertIn("NO_SPEECH_DETECTED", rendered)
        self.assertIn("code VARCHAR(80)", rendered)
        self.assertIn("ON DELETE CASCADE", rendered)
        for private in (synthetic_dsn, "fixture-password", "migration.invalid"):
            self.assertNotIn(private, rendered + output.getvalue())
        connect.assert_not_called()
        dns.assert_not_called()
        engine.assert_not_called()


if __name__ == "__main__":
    unittest.main()
