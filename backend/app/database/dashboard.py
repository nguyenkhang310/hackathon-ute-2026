"""Private read-only PostgreSQL/evaluation snapshot. Run: python -m app.database.dashboard."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from typing import Any
from uuid import UUID

from dotenv import load_dotenv
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url

from app.core.database import create_database_runtime
from app.database.models import AnalysisCase, ModuleExecution, Signal
from app.modules.phishing.rules import URLValidationError, validate_url
from app.services.preprocessing.privacy import mask_text

ROOT = Path(__file__).resolve().parents[3]
PRIVATE_OUTPUT = ROOT / "docs-nghia" / "evaluation"
_URL = re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://[^\s<>\"'`]+")


def output_path(value: str, *, root: Path = ROOT) -> Path:
    path = Path(value)
    resolved = (path if path.is_absolute() else root / path).resolve()
    base = (root / "docs-nghia" / "evaluation").resolve()
    if not resolved.is_relative_to(base) or resolved.suffix.lower() != ".html":
        raise ValueError("Output must be an HTML file under docs-nghia/evaluation")
    return resolved


def local_database_url(value: str) -> str:
    try:
        url = make_url(value)
        if (
            url.drivername != "postgresql+asyncpg"
            or url.host not in {"127.0.0.1", "localhost"}
            or not url.database
            or url.query
        ):
            raise ValueError
    except Exception:
        raise ValueError("Dashboard accepts only an explicit local PostgreSQL URL") from None
    return value


def _safe(value: Any, limit: int = 500) -> str:
    # Typed database metadata is not user text: phone masking would corrupt
    # timestamps and UUIDs that happen to contain a long digit sequence.
    if isinstance(value, (datetime, UUID)):
        return escape(str(value)[:limit], quote=True)

    def origin(match: re.Match[str]) -> str:
        try:
            return validate_url(match.group()).public_url
        except URLValidationError:
            return "[URL đã ẩn]"

    return escape(mask_text(_URL.sub(origin, str(value)))[:limit], quote=True)


async def read_snapshot(database_url: str) -> dict[str, Any]:
    runtime = create_database_runtime(local_database_url(database_url))
    try:
        async with runtime.session_factory.begin() as session:
            await session.execute(text("SET TRANSACTION READ ONLY"))
            await session.execute(text("SET LOCAL statement_timeout = '5s'"))
            counts = {}
            for model in (AnalysisCase, Signal, ModuleExecution):
                counts[model.__tablename__] = await session.scalar(
                    select(func.count()).select_from(model)
                )
            risks = {
                level: count for level, count in (await session.execute(
                    select(AnalysisCase.risk_level, func.count()).group_by(AnalysisCase.risk_level)
                )).all()
            }
            statuses = {
                status: count for status, count in (await session.execute(
                    select(AnalysisCase.status, func.count()).group_by(AnalysisCase.status)
                )).all()
            }
            cases = list((await session.execute(
                select(
                    AnalysisCase.id, AnalysisCase.created_at, AnalysisCase.input_type,
                    AnalysisCase.status, AnalysisCase.risk_level, AnalysisCase.analysis_mode,
                ).order_by(AnalysisCase.created_at.desc(), AnalysisCase.id).limit(50)
            )).mappings())
            ids = [row["id"] for row in cases]
            signals = list((await session.execute(
                select(
                    Signal.case_id, Signal.module, Signal.code, Signal.severity,
                    Signal.message_vi, Signal.evidence_masked,
                ).where(Signal.case_id.in_(ids)).order_by(Signal.case_id, Signal.id).limit(200)
            )).mappings()) if ids else []
            executions = list((await session.execute(
                select(
                    ModuleExecution.case_id, ModuleExecution.module,
                    ModuleExecution.status, ModuleExecution.safe_error_code,
                ).where(ModuleExecution.case_id.in_(ids))
                .order_by(ModuleExecution.case_id, ModuleExecution.id).limit(200)
            )).mappings()) if ids else []
        return {
            "created_at": datetime.now(UTC), "counts": counts,
            "risks": risks, "statuses": statuses,
            "cases": cases, "signals": signals, "executions": executions,
        }
    finally:
        await runtime.close()


def read_evaluation(path: Path) -> dict[str, Any]:
    try:
        if path.stat().st_size > 1_048_576:
            return {}
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def _number(value: Any, *, percent: bool = False) -> str:
    if type(value) not in {int, float} or not math.isfinite(value) or value < 0:
        return "—"
    if percent:
        return f"{value * 100:.2f}%"
    return str(value) if type(value) is int else f"{value:,.3f}"


def _table(rows: list[Any], columns: list[tuple[str, str]]) -> str:
    headings = "".join(f"<th>{escape(label)}</th>" for _, label in columns)
    body = "".join(
        "<tr>" + "".join(f"<td>{_safe(row.get(key, ''))}</td>" for key, _ in columns) + "</tr>"
        for row in rows
    )
    if not body:
        body = f'<tr><td colspan="{len(columns)}">Chưa có bản ghi trong phạm vi này.</td></tr>'
    return (
        f'<div class="scroll"><table><thead><tr>{headings}</tr></thead>'
        f'<tbody>{body}</tbody></table></div>'
    )


def _bars(values: dict[str, Any]) -> str:
    valid = {k: v for k, v in values.items() if type(v) is int and v >= 0}
    total = sum(valid.values()) or 1
    return "".join(
        f'<div class="bar"><span>{_safe(label)}</span>'
        f'<meter min="0" max="{total}" value="{count}">{count}</meter><b>{count}</b></div>'
        for label, count in valid.items()
    ) or "<p>Chưa có dữ liệu.</p>"


def render_snapshot(snapshot: dict[str, Any], evaluation: dict[str, Any]) -> str:
    totals = "".join(
        f'<div class="count"><strong>{_number(snapshot.get("counts", {}).get(name))}</strong>'
        f'<span>{name}</span></div>' for name in ("analysis_case", "signal", "module_execution")
    )
    metric_rows, matrices = [], []
    tests = evaluation.get("test", {})
    if not isinstance(tests, dict):
        tests = {}
    for name, label in (("rule", "Rule-based"), ("ml", "ML model"), ("hybrid", "Hybrid OR")):
        result = tests.get(name)
        if not isinstance(result, dict):
            continue
        latency = result.get("latency", {})
        metric_rows.append({
            "method": label, "precision": _number(result.get("precision"), percent=True),
            "recall": _number(result.get("recall"), percent=True),
            "f1": _number(result.get("f1"), percent=True),
            "p95": _number(latency.get("p95_ms") if isinstance(latency, dict) else None),
        })
        matrix = result.get("confusion_matrix_tn_fp_fn_tp")
        if (
            isinstance(matrix, list) and len(matrix) == 2
            and all(isinstance(row, list) and len(row) == 2 for row in matrix)
            and all(type(v) is int and v >= 0 for row in matrix for v in row)
        ):
            tn, fp, fn, tp = matrix[0] + matrix[1]
            matrices.append(
                f'<section><h3>{label}</h3><table><tr><th>Thực tế / Dự đoán</th>'
                f'<th>Lành</th><th>Phishing</th></tr><tr><th>Lành</th><td>TN {tn}</td>'
                f'<td>FP {fp}</td></tr><tr><th>Phishing</th><td>FN {fn}</td><td>TP {tp}</td>'
                '</tr></table></section>'
            )
    metrics = _table(metric_rows, [
        ("method", "Phương pháp"), ("precision", "Precision"), ("recall", "Recall"),
        ("f1", "F1"), ("p95", "p95 CPU (ms)"),
    ]) if metric_rows else "<p>Chưa có benchmark.json hợp lệ. Không có số đo để báo cáo.</p>"
    cases = _table(snapshot.get("cases", [])[:50], [
        ("id", "Case ID"), ("created_at", "UTC"), ("input_type", "Input"),
        ("status", "Trạng thái"), ("risk_level", "Cảnh báo"), ("analysis_mode", "Mode"),
    ])
    signals = _table(snapshot.get("signals", [])[:200], [
        ("case_id", "Case ID"), ("module", "Module"), ("code", "Code"),
        ("severity", "Mức"), ("message_vi", "Giải thích"), ("evidence_masked", "Bằng chứng đã che"),
    ])
    executions = _table(snapshot.get("executions", [])[:200], [
        ("case_id", "Case ID"), ("module", "Module"), ("status", "Trạng thái"),
        ("safe_error_code", "Mã lỗi an toàn"),
    ])
    return f'''<!doctype html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';
style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>ShipCODE SENTINAL · Dữ liệu &amp; Evaluation</title><style>
body{{font:16px/1.55 system-ui,sans-serif;margin:0;background:#eef1f6;color:#17213a}}
main{{max-width:1180px;margin:auto;padding:28px 20px}}h1,h2,h3{{color:#01072e}}
h1{{font-size:30px}}h2{{margin-top:32px}}p{{max-width:85ch}}
.note{{border-left:5px solid #f29100;padding:12px 18px;background:#fff4df}}
.counts,.matrices,.groups{{display:flex;gap:16px;flex-wrap:wrap}}
.count{{padding:18px 24px;background:white;border-radius:12px;flex:1}}
.count strong{{display:block;font-size:30px;color:#01072e}}.count span{{font-size:14px}}
table{{border-collapse:collapse;width:100%;background:white;font-size:13px}}
th,td{{padding:10px;text-align:left;border-bottom:1px solid #dce2ec;
vertical-align:top;overflow-wrap:anywhere;max-width:340px}}
th{{background:#e4e9f2}}.scroll{{overflow:auto}}.matrices section{{flex:1;min-width:260px}}
.groups section{{flex:1;min-width:260px}}
.bar{{display:flex;gap:12px;align-items:center;margin:8px 0}}
.bar span{{min-width:125px}}meter{{flex:1}}footer{{margin-top:32px;color:#53617a}}
</style></head><body><main><h1>ShipCODE SENTINAL · Dữ liệu &amp; Evaluation</h1>
<p>Snapshot UTC: {_safe(snapshot.get('created_at', ''))}. Chỉ đọc; dữ liệu riêng trên máy này.</p>
<p class="note">Không publish file này. Đây là ảnh chụp metadata đã che,
không phải lịch sử công khai.
Không lưu hoặc hiển thị raw input, ảnh, prompt hay credential. Chạy lại CLI để cập nhật.</p>
<h2>N-03 · Database</h2><div class="counts">{totals}</div>
<div class="groups"><section><h3>Mức cảnh báo</h3>{_bars(snapshot.get('risks', {}))}</section>
<section><h3>Trạng thái xử lý</h3>{_bars(snapshot.get('statuses', {}))}</section></div>
<h3>50 case mới nhất</h3>{cases}<h3>Bằng chứng thuộc 50 case này (tối đa 200)</h3>{signals}
<h3>Module / mã lỗi thuộc 50 case này (tối đa 200)</h3>{executions}
<h2>N-04 · Evaluation</h2><p>Model: {_safe(evaluation.get('model_id', 'Chưa có'))}.</p>
<p class="note">Đánh giá nội bộ, test được tái dùng sau audit (exploratory),
chưa phải lockbox độc lập.
Split theo domain chưa gặp; một nguồn PhiUSIIL 2024. Hybrid OR chưa gồm Threat Intelligence/Gemini.
Latency chỉ CPU ấm, không gồm network/API/UI; xác suất model chưa hiệu chuẩn.</p>
{metrics}<div class="matrices">{''.join(matrices)}</div>
<footer>Đọc PostgreSQL trong transaction READ ONLY. Không thao tác ghi/xóa/reset database.</footer>
</main></body></html>'''


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="docs-nghia/evaluation/dashboard.html")
    args = parser.parse_args()
    try:
        path = output_path(args.output)
        load_dotenv(ROOT / ".env", override=False, interpolate=False)
        database_url = local_database_url(os.getenv("DATABASE_URL", ""))
        snapshot = asyncio.run(read_snapshot(database_url))
        evaluation = read_evaluation(PRIVATE_OUTPUT / "benchmark.json")
        html = render_snapshot(snapshot, evaluation)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html, encoding="utf-8")
    except Exception:
        print("Không tạo được snapshot. Kiểm tra DB local, migration và đường dẫn output riêng.")
        return 1
    print(f"Đã tạo snapshot chỉ đọc: {path.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
