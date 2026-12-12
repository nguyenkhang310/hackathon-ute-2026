"""Opt-in real PostgreSQL integration; only test-owned UUIDs may be removed.

Set PHISHING_TEST_DATABASE_URL to an authorized, migrated PostgreSQL test DB.
This module never reads .env, prints credentials, creates schema or drops tables.
"""

import asyncio
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import create_database_runtime
from app.database.models import AnalysisCase, ModuleExecution, Signal
from app.database.repository import SQLAlchemyAnalysisRepository
from app.services.context import AnalysisFailure


@unittest.skipUnless(os.environ.get("PHISHING_TEST_DATABASE_URL"), "PostgreSQL opt-in not set")
class PostgreSQLRepositoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.owned_ids = set()
        self.owned_signal_ids = set()
        self.owned_execution_ids = set()
        self.runtime = create_database_runtime(os.environ["PHISHING_TEST_DATABASE_URL"])
        self.repository = SQLAlchemyAnalysisRepository(session_factory=self.runtime.session_factory)
        self.addAsyncCleanup(self.runtime.close)
        self.addAsyncCleanup(self.cleanup_owned_rows)
        try:
            async with self.runtime.session_factory() as session:
                await session.execute(select(AnalysisCase.id).limit(0))
        except Exception:
            raise AssertionError(
                "Authorized PostgreSQL test database unavailable/unmigrated"
            ) from None

    async def cleanup_owned_rows(self):
        if self.owned_ids or self.owned_signal_ids or self.owned_execution_ids:
            async with self.runtime.session_factory.begin() as session:
                if self.owned_signal_ids:
                    await session.execute(
                        delete(Signal).where(Signal.id.in_(self.owned_signal_ids))
                    )
                if self.owned_execution_ids:
                    await session.execute(
                        delete(ModuleExecution).where(
                            ModuleExecution.id.in_(self.owned_execution_ids)
                        )
                    )
                await session.execute(
                    delete(AnalysisCase).where(AnalysisCase.id.in_(self.owned_ids))
                )

    def case(self, **updates):
        case_id = uuid4()
        self.owned_ids.add(case_id)
        values = dict(
            id=case_id,
            input_type="url",
            status="ANALYZED",
            category="PHISHING",
            risk_level="SUSPICIOUS",
            risk_score=None,
            analysis_mode="RULES_ONLY",
            entities_masked={"urls": ["https://192.0.2.10"], "phones_masked": []},
        )
        values.update(updates)
        return AnalysisCase(**values)

    def signal(self, **updates):
        values = dict(
            id=uuid4(),
            module="phishing",
            code="URL_IP_HOST",
            severity="medium",
            hard=False,
            source="rule",
            confidence="high",
            message_vi="URL dùng IP; đây là dữ liệu thử tổng hợp.",
            evidence_masked="https://192.0.2.10",
            contributors=[],
        )
        values.update(updates)
        self.owned_signal_ids.add(values["id"])
        return Signal(**values)

    def execution(self, **updates):
        values = dict(id=uuid4(), module="phishing", status="SUCCEEDED", safe_error_code=None)
        values.update(updates)
        self.owned_execution_ids.add(values["id"])
        return ModuleExecution(**values)

    async def count(self, model, case_id):
        column = AnalysisCase.id if model is AnalysisCase else model.case_id
        async with self.runtime.session_factory() as session:
            return await session.scalar(
                select(func.count()).select_from(model).where(column == case_id)
            )

    async def assert_failed_save(self, case, signals=(), executions=()):
        with self.assertRaises(AnalysisFailure) as raised:
            await self.repository.save_analysis(case, signals, executions)
        self.assertEqual("PERSISTENCE_UNAVAILABLE", raised.exception.code)
        self.assertEqual("PERSISTENCE_UNAVAILABLE", str(raised.exception))

    async def test_save_and_read_atomic_masked_bundle(self):
        case, signal, execution = self.case(), self.signal(), self.execution()
        await self.repository.save_analysis(case, [signal], [execution])
        async with self.runtime.session_factory() as session:
            saved = await session.get(AnalysisCase, case.id)
            self.assertEqual("SUSPICIOUS", saved.risk_level)
            self.assertIsNone(saved.risk_score)
            self.assertEqual(case.entities_masked, saved.entities_masked)
            self.assertIsNotNone(saved.created_at)
            self.assertIsNotNone(await session.get(Signal, signal.id))
            self.assertIsNotNone(await session.get(ModuleExecution, execution.id))
        self.assertEqual(case.id, signal.case_id)
        self.assertEqual(case.id, execution.case_id)

    async def test_bad_child_rolls_back_parent_already_flushed(self):
        case = self.case()
        await self.assert_failed_save(case, [self.signal(source="unapproved")], [self.execution()])
        for model in (AnalysisCase, Signal, ModuleExecution):
            self.assertEqual(0, await self.count(model, case.id))

    async def test_database_foreign_key_rejects_orphan(self):
        absent_id = uuid4()
        with self.assertRaises(IntegrityError):
            async with self.runtime.session_factory.begin() as session:
                session.add(self.signal(case_id=absent_id))
                await session.flush()
        self.assertEqual(0, await self.count(Signal, absent_id))

    async def test_hard_signal_cannot_be_authorized_by_model(self):
        case = self.case()
        await self.assert_failed_save(
            case, [self.signal(source="model", hard=True, severity="high")]
        )
        self.assertEqual(0, await self.count(AnalysisCase, case.id))

    async def test_evidence_length_constraint_rolls_back_bundle(self):
        case = self.case()
        await self.assert_failed_save(case, [self.signal(evidence_masked="x" * 321)])
        self.assertEqual(0, await self.count(AnalysisCase, case.id))

    async def test_uncalibrated_score_and_invalid_risk_are_rejected(self):
        for updates in ({"risk_score": 0.8}, {"risk_level": "CERTAINLY_SAFE"}):
            with self.subTest(field=next(iter(updates))):
                case = self.case(**updates)
                await self.assert_failed_save(case)
                self.assertEqual(0, await self.count(AnalysisCase, case.id))

    async def test_duplicate_uuid_preserves_original_bundle(self):
        case = self.case()
        await self.repository.save_analysis(case, [self.signal()], [self.execution()])
        duplicate = self.case(id=case.id, risk_level="DANGEROUS")
        await self.assert_failed_save(duplicate, [self.signal()])
        async with self.runtime.session_factory() as session:
            self.assertEqual("SUSPICIOUS", (await session.get(AnalysisCase, case.id)).risk_level)
        self.assertEqual(1, await self.count(Signal, case.id))
        self.assertEqual(1, await self.count(ModuleExecution, case.id))

    async def test_concurrent_saves_use_separate_transactions(self):
        cases = [self.case() for _ in range(5)]
        await asyncio.gather(
            *(
                self.repository.save_analysis(case, [self.signal()], [self.execution()])
                for case in cases
            )
        )
        for case in cases:
            for model in (AnalysisCase, Signal, ModuleExecution):
                self.assertEqual(1, await self.count(model, case.id))

    async def test_cancellation_after_real_parent_flush_rolls_back(self):
        case = self.case()
        reached_child_flush = asyncio.Event()
        original_flush = AsyncSession.flush
        flush_count = 0

        async def controlled_flush(session, *args, **kwargs):
            nonlocal flush_count
            flush_count += 1
            if flush_count == 2:
                reached_child_flush.set()
                await asyncio.Event().wait()
            return await original_flush(session, *args, **kwargs)

        # Only scheduling is controlled; the parent INSERT and rollback use PostgreSQL.
        with patch.object(AsyncSession, "flush", controlled_flush):
            task = asyncio.create_task(
                self.repository.save_analysis(case, [self.signal()], [self.execution()])
            )
            try:
                await asyncio.wait_for(reached_child_flush.wait(), timeout=5)
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
        for model in (AnalysisCase, Signal, ModuleExecution):
            self.assertEqual(0, await self.count(model, case.id))


if __name__ == "__main__":
    unittest.main()
