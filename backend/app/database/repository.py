"""Repository boundary awaiting Long's session/sync-async decision.

There is deliberately no database connection or pretend successful save here.
An implementation must insert the entire bundle in ONE transaction and roll it
back on any failure, mapping failures to PERSISTENCE_UNAVAILABLE without an SDK
or driver message. Async sessions or a sync repository in a worker thread are
both possible; the integration owner must select exactly one.
"""

from collections.abc import Awaitable, Sequence
from typing import Protocol
from uuid import UUID

from .models import AnalysisCase, ModuleExecution, Signal


class AnalysisRepository(Protocol):
    """Provisional return type, not a settled runtime session contract.

    Inputs must contain only masked metadata. No raw input, prompt, transcript,
    URL credentials/path/query/fragment or file content may be stored. Apply
    TK's privacy helper before constructing records; ORM types cannot establish
    that arbitrary free text has been redacted. Do not expose a public history.
    """

    def save_analysis(
        self,
        case: AnalysisCase,
        signals: Sequence[Signal],
        executions: Sequence[ModuleExecution],
    ) -> UUID | Awaitable[UUID]:
        """Persist atomically; concrete sync/async adapter remains BLOCKED."""
        ...
