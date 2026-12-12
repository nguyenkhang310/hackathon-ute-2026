"""In-memory provider doubles: deliberately no SDK or network."""

import asyncio
from collections.abc import Mapping

from app.modules.scam_assistant.contracts import ValidatedFileLike


def observation(
    code: str | None = None, quote: str = "", confidence: str = "high"
) -> dict[str, object]:
    return {
        "assessment": "has_signals" if code else "no_clear_signals",
        "signals": [{"code": code, "quote": quote, "confidence": confidence}] if code else [],
        "limitations": [],
    }


class Provider:
    def __init__(
        self,
        output: object = None,
        image: object = None,
        error: Exception | None = None,
        delay: float = 0,
    ):
        self.output = observation() if output is None else output
        self.image = image
        self.error, self.delay = error, delay
        self.calls: list[dict[str, object]] = []

    async def analyze_structured(
        self,
        task: str,
        content: object,
        response_schema: Mapping[str, object],
        context: object,
    ) -> object:
        self.calls.append(
            {
                "task": task,
                "content": content,
                "context": context,
                "schema": response_schema,
            }
        )
        await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return self.output

    async def extract_image_text(self, file: ValidatedFileLike, context: object) -> object:
        self.calls.append({"file": file, "context": context})
        await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return self.image


def extraction(text: str | None, complete: bool = True) -> dict[str, object]:
    return {
        "text": text,
        "complete": complete,
        "analysis_mode": "MOCK",
        "limitations_vi": [],
        "error_code": None,
    }
