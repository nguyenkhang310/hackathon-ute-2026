"""Local CLI; no server, database or automatic environment-file loading."""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import TextIO

from pydantic import ValidationError

from app.modules.job_scam.ai import GeminiJobProvider
from app.modules.job_scam.domain import JobReport, JobSubmission
from app.modules.job_scam.service import JobScamModule, make_context
from app.modules.job_scam.sources import OfficialSourceClient, SourceFailure
from app.modules.job_scam.verification import ReferenceCatalog
from app.services.context import AnalysisFailure


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description="Kiểm tra tuyển dụng — phạm vi Job Scam.")
    inputs = result.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--text", help="Nội dung tự soạn; dùng --stdin cho dữ liệu riêng tư.")
    inputs.add_argument("--stdin", action="store_true")
    inputs.add_argument("--input", type=Path, help="File UTF-8, tối đa 10.000 ký tự.")
    inputs.add_argument("--image", type=Path, help="Ảnh PNG/JPEG, cần cho phép AI bên ngoài.")
    result.add_argument("--company", help="Tên doanh nghiệp được khai trong tin.")
    result.add_argument("--title", help="Tên vị trí được khai trong tin.")
    result.add_argument("--provider", choices=("rules", "gemini"), default="rules")
    result.add_argument("--allow-external-ai", action="store_true")
    result.add_argument(
        "--verify-live", action="store_true", help="Đọc các nguồn chính thức đã đăng ký."
    )
    result.add_argument("--catalog", type=Path, help="Danh mục nguồn do người vận hành quản lý.")
    return result


def read_text(stream: TextIO) -> str:
    value = stream.read(10_001)
    if not value.strip() or len(value) > 10_000:
        raise ValueError("INPUT_INVALID")
    return value


async def execute(args: argparse.Namespace) -> JobReport:
    provider = None
    if args.provider == "gemini":
        if not args.allow_external_ai:
            raise AnalysisFailure("PROVIDER_UNAVAILABLE")
        provider = GeminiJobProvider(
            api_key=os.environ.get("GEMINI_API_KEY", ""),
            model=os.environ.get("GEMINI_MODEL", ""),
        )
    context = make_context(provider, external_ai_allowed=args.allow_external_ai)
    catalog = ReferenceCatalog.load(args.catalog)

    def source_factory(hosts: frozenset[str], deadline: float) -> OfficialSourceClient:
        return OfficialSourceClient(
            allowed_hosts=hosts,
            deadline=deadline,
            search_key=os.environ.get("BRAVE_SEARCH_API_KEY"),
        )

    module = JobScamModule(
        catalog=catalog,
        source_factory=source_factory if args.verify_live else None,
    )
    if args.image is not None:
        if args.company or args.title:
            raise ValueError("INPUT_INVALID")  # Claims should be taken from the image itself.
        return await module.assess_image(args.image, context)
    if args.stdin:
        text = read_text(sys.stdin)
    elif args.input is not None:
        with args.input.open(encoding="utf-8-sig") as source:
            text = read_text(source)
    else:
        text = args.text
    return await module.assess(
        JobSubmission(text=text, company_name=args.company, job_title=args.title),
        context=context,
    )


def main() -> int:
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = parser().parse_args()
    try:
        report = asyncio.run(execute(args))
    except AnalysisFailure as exc:
        print(json.dumps({"error_code": exc.code, "risk_level": "UNKNOWN"}, ensure_ascii=False))
        return 2
    except (ValueError, OSError, UnicodeError, ValidationError, SourceFailure):
        print(json.dumps({"error_code": "INPUT_OR_CONFIG_INVALID", "risk_level": "UNKNOWN"}))
        return 2
    print(report.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
