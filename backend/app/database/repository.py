"""Atomic async persistence of masked metadata using Long's session factory.

The caller must redact free text before constructing records. This repository
never stores raw inputs, opens inference calls, or shares sessions across saves.
"""

from collections.abc import Sequence
from typing import Protocol
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.services.context import AnalysisFailure

from .models import AnalysisCase, ModuleExecution, Signal


class AnalysisRepository(Protocol):
    async def save_analysis(
        self,
        case: AnalysisCase,
        signals: Sequence[Signal],
        executions: Sequence[ModuleExecution],
    ) -> None:
        """Save masked records atomically or raise a safe AnalysisFailure."""
        ...


class SQLAlchemyAnalysisRepository:
    def __init__(self, *, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def save_analysis(
        self,
        case: AnalysisCase,
        signals: Sequence[Signal],
        executions: Sequence[ModuleExecution],
    ) -> None:
        """One transaction per bundle; cancellation propagates after rollback.

        A caller may supply IDs or leave them unset. Never rebind a child already
        associated with a different case. Constraint/driver errors stay private.
        """
        try:
            if not isinstance(case, AnalysisCase):
                raise ValueError("Invalid case record")
            children: list[Signal | ModuleExecution] = [*signals, *executions]
            if any(not isinstance(row, Signal) for row in signals) or any(
                not isinstance(row, ModuleExecution) for row in executions
            ):
                raise ValueError("Invalid child record")
            if case.id is None:
                case.id = uuid4()
            if any(row.case_id is not None and row.case_id != case.id for row in children):
                raise ValueError("Mismatched case reference")
            if len({row.module for row in executions}) != len(executions):
                raise ValueError("Duplicate module execution")
            for row in children:
                row.case_id = case.id
            async with self.session_factory.begin() as session:
                session.add(case)
                # No relationships are declared: flush parent before child FKs.
                await session.flush()
                session.add_all(children)
                await session.flush()
        except Exception:
            # CancelledError is a BaseException and must keep propagating.
            raise AnalysisFailure("PERSISTENCE_UNAVAILABLE") from None
