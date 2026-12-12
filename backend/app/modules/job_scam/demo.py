"""Review known synthetic fixtures only; never treats a stub masker as production privacy."""

import argparse
import asyncio
import json
import sys
from io import TextIOWrapper
from pathlib import Path
from typing import Any

from app.modules.job_scam.detector import analyze
from app.schemas.analysis import ExtractedEntities, PreparedInput
from app.services.context import AnalysisContext


def load_cases() -> list[dict[str, Any]]:
    data = json.loads((Path(__file__).parent / "fixtures" / "cases.json").read_text("utf-8"))
    if data.get("synthetic") is not True:
        raise ValueError("Demo accepts the known synthetic dataset only")
    cases: list[dict[str, Any]] = data["cases"]
    return cases


async def _run_case(case: dict[str, Any]) -> None:
    # These helpers are intentionally limited to the synthetic fixture demo.
    # Real input MUST use TK-01's masker and N-02's entity helper via the orchestrator.
    context = AnalysisContext(
        mask_text=lambda text: text,
        extract_entities=lambda _text: ExtractedEntities(),
        analysis_mode="MOCK",
    )
    prepared = PreparedInput(
        input_type=case["input_type"],
        text=case["text"],
        extraction_source="user_text",
        extraction_complete=True,
    )
    result = await analyze(prepared, context)
    print("DỮ LIỆU GIẢ LẬP — rule chạy thật; helper giả lập; chưa chạy AI/OCR/API.")
    print(result.model_dump_json(indent=2))


def main() -> None:
    if isinstance(sys.stdout, TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    cases = load_cases()
    parser = argparse.ArgumentParser(description="Review synthetic Job Scam fixtures (MOCK)")
    parser.add_argument("--case", choices=[case["id"] for case in cases], default="JS-13")
    parser.add_argument("--list", action="store_true", help="List synthetic case IDs")
    args = parser.parse_args()
    if args.list:
        for case in cases:
            print(f"{case['id']}: {case['label']} — {case['label_reason']}")
        return
    asyncio.run(_run_case(next(case for case in cases if case["id"] == args.case)))


if __name__ == "__main__":
    main()
