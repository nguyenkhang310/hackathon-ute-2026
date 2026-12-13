"""LLM Gateway: policy at the request/response boundary of the shared provider.

``GatewayProvider`` wraps the provider already injected in ``AnalysisContext``. It
keeps the same task allowlist, AnalysisBudget, deadline and error contract:

- input BLOCK  -> provider is never called; raises ``AnalysisFailure`` so detectors
  keep their verified rule signals (risk is still decided by rules/fusion).
- provider failure (timeout, budget, invalid JSON, unavailable) -> event, re-raised.
- output BLOCK -> ``AnalysisFailure("INVALID_PROVIDER_OUTPUT")``; REDACT returns the
  sanitized object of the same shape.

Media methods (image/audio/URL reading) are forwarded under the existing
server-controlled permission (pixels and sound cannot be text-inspected); the text
they return is inspected like any untrusted data: credentials are redacted and
instruction-override text is flagged before any module uses it.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from app.modules.ai_defense.events import (
    KNOWN_TASKS,
    DataOrigin,
    EventStore,
    decision_severity,
    decision_status,
)
from app.modules.ai_defense.policy import (
    MEDIA_TASKS,
    InputDecision,
    OutputDecision,
    inspect_input,
    inspect_media_text,
    inspect_output,
)
from app.services.context import AnalysisFailure

_KNOWN_ERRORS = frozenset(
    {
        "PROVIDER_UNAVAILABLE",
        "PROVIDER_TIMEOUT",
        "INVALID_PROVIDER_OUTPUT",
        "BUDGET_EXCEEDED",
        "UNSUPPORTED_MODALITY",
        "EXTRACTION_FAILED",
    }
)


class GatewayBlocked(AnalysisFailure):
    """Policy stop. Uses the existing error contract so detectors fall back to rules."""

    def __init__(self, decision: InputDecision | OutputDecision, code: str) -> None:
        super().__init__(code)  # type: ignore[arg-type]
        self.decision = decision


@dataclass(frozen=True)
class GatewayScope:
    """Who the events belong to and how they are labelled."""

    owner: str
    store: EventStore
    data_origin: DataOrigin = "LIVE"


def _correlation(context: object) -> str | None:
    value = getattr(context, "request_id", None)
    return value if isinstance(value, str) else None


def _elapsed(start: float) -> int:
    return max(0, int((time.monotonic() - start) * 1000))


class GatewayProvider:
    """Transparent for every attribute it does not guard (e.g. ``analysis_mode``)."""

    def __init__(self, inner: Any, scope: GatewayScope) -> None:
        self._inner = inner
        self._scope = scope

    @property
    def inner(self) -> Any:
        return self._inner

    def _record(self, **fields: Any) -> None:
        self._scope.store.record(
            self._scope.owner, source="LLM_GATEWAY", data_origin=self._scope.data_origin, **fields
        )

    async def analyze_structured(
        self, task: str, content: str, response_schema: Any, context: Any
    ) -> object:
        from app.modules.ai_defense.events import new_id

        call_id = new_id("gwc")
        correlation = _correlation(context)
        start = time.monotonic()
        verdict = inspect_input(task, content, response_schema=response_schema)
        self._record(
            event_code="GATEWAY_INPUT_DECISION",
            status=decision_status(verdict.decision),
            severity=decision_severity(verdict.decision),
            decision=verdict.decision,
            stage="input",
            reasons=list(verdict.reasons),
            task=verdict.task,
            correlation_id=correlation,
            gateway_call_id=call_id,
            provider_called=not verdict.blocked,
            latency_ms=_elapsed(start),
        )
        if verdict.blocked:
            raise GatewayBlocked(verdict, "PROVIDER_UNAVAILABLE")
        try:
            output = await self._inner.analyze_structured(
                task, verdict.forwarded, response_schema, context
            )
        except AnalysisFailure as failure:
            self._error(call_id, task, correlation, start, str(failure.code))
            raise
        except TimeoutError:
            self._error(call_id, task, correlation, start, "PROVIDER_TIMEOUT")
            raise
        except asyncio.CancelledError:
            self._error(call_id, task, correlation, start, "CANCELLED")
            raise
        except Exception:
            self._error(call_id, task, correlation, start, "PROVIDER_UNAVAILABLE")
            raise
        checked = inspect_output(output, response_schema)
        self._record(
            event_code="GATEWAY_OUTPUT_DECISION",
            status=decision_status(checked.decision),
            severity=decision_severity(checked.decision),
            decision=checked.decision,
            stage="output",
            reasons=list(checked.reasons),
            task=verdict.task,
            correlation_id=correlation,
            gateway_call_id=call_id,
            provider_called=True,
            latency_ms=_elapsed(start),
        )
        if checked.blocked:
            raise GatewayBlocked(checked, "INVALID_PROVIDER_OUTPUT")
        if checked.decision == "ALLOW" or checked.sanitized is None:
            return output
        if isinstance(output, BaseModel):
            return type(output).model_validate(checked.sanitized)
        return checked.sanitized

    def _error(
        self, call_id: str, task: str, correlation: str | None, start: float, code: str
    ) -> None:
        self._record(
            event_code="GATEWAY_PROVIDER_ERROR",
            status="ERROR",
            severity="medium",
            stage="output",
            task=task if task in KNOWN_TASKS else "UNREGISTERED",
            error_code=code
            if code in _KNOWN_ERRORS or code == "CANCELLED"
            else "PROVIDER_UNAVAILABLE",
            correlation_id=correlation,
            gateway_call_id=call_id,
            provider_called=True,
            latency_ms=_elapsed(start),
        )

    def __getattr__(self, name: str) -> Any:
        # Only reached for attributes not defined above; missing ones stay missing.
        inner = self.__dict__.get("_inner")
        value = getattr(inner, name)
        if name in MEDIA_TASKS and callable(value):
            return self._media(name, value)
        return value

    def _media(self, name: str, method: Callable[..., Awaitable[Any]]) -> Callable[..., Any]:
        async def guarded(*args: Any, **kwargs: Any) -> Any:
            from app.modules.ai_defense.events import new_id

            call_id = new_id("gwc")
            context = args[1] if len(args) > 1 else kwargs.get("context")
            correlation = _correlation(context)
            # Shared-assistant adapters pass their own context; resolve the shared one.
            if correlation is None:
                correlation = _correlation(getattr(context, "shared_context", None))
            start = time.monotonic()
            reason = (
                "URL_FETCH_BY_PROVIDER"
                if name == "read_job_posting"
                else "MEDIA_TEXT_POLICY_NOT_APPLICABLE"
            )
            self._record(
                event_code="GATEWAY_MEDIA_FORWARDED",
                status="ALLOWED",
                severity="low",
                decision="ALLOW",
                stage="input",
                reasons=[reason],
                task=name,
                correlation_id=correlation,
                gateway_call_id=call_id,
                provider_called=True,
            )
            try:
                result = await method(*args, **kwargs)
            except AnalysisFailure as failure:
                self._error(call_id, name, correlation, start, str(failure.code))
                raise
            except TimeoutError:
                self._error(call_id, name, correlation, start, "PROVIDER_TIMEOUT")
                raise
            except asyncio.CancelledError:
                self._error(call_id, name, correlation, start, "CANCELLED")
                raise
            return self._inspect_media(result, name, call_id, correlation, start)

        return guarded

    def _inspect_media(
        self, result: Any, name: str, call_id: str, correlation: str | None, start: float
    ) -> Any:
        """The text a provider read from pixels, sound or a web page is untrusted data:
        credentials are removed before any module, model or screen sees it."""
        if isinstance(result, str):
            text: Any = result
        elif isinstance(result, dict):
            text = result.get("text")
        else:
            text = getattr(result, "text", None)
        if not isinstance(text, str) or not text:
            return result
        checked = inspect_media_text(text)
        self._record(
            event_code="GATEWAY_OUTPUT_DECISION",
            status=decision_status(checked.decision),
            severity=decision_severity(checked.decision),
            decision=checked.decision,
            stage="output",
            reasons=list(checked.reasons),
            task=name,
            correlation_id=correlation,
            gateway_call_id=call_id,
            provider_called=True,
            latency_ms=_elapsed(start),
        )
        if checked.sanitized == text:
            return result
        if isinstance(result, str):
            return checked.sanitized
        if isinstance(result, dict):
            return {**result, "text": checked.sanitized}
        if isinstance(result, BaseModel):
            return type(result).model_validate({**result.model_dump(), "text": checked.sanitized})
        return result


def guard_provider(provider: Any, scope: GatewayScope | None) -> Any:
    """Wrap once; ``None`` provider or missing scope keeps the original behavior."""
    if provider is None or scope is None or isinstance(provider, GatewayProvider):
        return provider
    return GatewayProvider(provider, scope)
