"""Phishing orchestration for the shared HTTP boundary; targets are never fetched."""

from __future__ import annotations

import asyncio
import json
import math
import os
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, create_model

from app.modules.phishing.investigations import request_graph
from app.modules.phishing.presentation import model_evaluation, url_finding
from app.modules.phishing.rules import URLValidationError, analyze_url, validate_url
from app.schemas.analysis import PreparedInput, Signal
from app.services.context import AnalysisContext
from app.services.preprocessing.text import redact_labelled_secrets, redact_url_candidates

MAX_PIPELINE_URLS = 10
_TI_STATUSES = {"MATCH", "NO_MATCH", "UNAVAILABLE", "SKIPPED_SENSITIVE", "NOT_CONFIGURED"}


def public_text(value: str, context: AnalysisContext) -> str:
    """Remove full URL paths/queries/userinfo BEFORE applying the shared masker."""

    def safe_origin(raw: str) -> str:
        try:
            return validate_url(raw if "://" in raw else "https://" + raw).public_url
        except URLValidationError:
            return "[URL đã ẩn]"

    return redact_labelled_secrets(context.mask_text(redact_url_candidates(value, safe_origin)))


def predict_local(raw: str) -> dict[str, Any]:
    """Lazy import: missing optional local model must not prevent API startup."""
    try:
        from app.modules.phishing.ml import predict_url

        return predict_url(raw)
    except Exception:
        return {"status": "unavailable"}


async def lookup_threat(raw: str) -> dict[str, Any]:
    try:
        from app.modules.phishing.threats import lookup_url

        async with asyncio.timeout(8):
            return await lookup_url(raw)
    except Exception:
        return {"status": "UNAVAILABLE"}


def _ml_result(result: dict[str, Any]) -> dict[str, Any]:
    empty = {
        "status": "unavailable",
        "probability_phishing": None,
        "threshold": None,
        "predicted_phishing": None,
        "model_id": None,
    }
    if result.get("status") != "ok":
        empty["status"] = "invalid" if result.get("status") == "invalid" else "unavailable"
        return empty
    probability, threshold = result.get("probability_phishing"), result.get("threshold")
    if not isinstance(probability, (int, float)) or isinstance(probability, bool):
        return empty
    if not isinstance(threshold, (int, float)) or isinstance(threshold, bool):
        return empty
    if (
        any(
            type(v) not in {int, float} or not math.isfinite(v) or not 0 <= v <= 1
            for v in (probability, threshold)
        )
        or type(result.get("predicted_phishing")) is not bool
    ):
        return empty
    if result["predicted_phishing"] != (probability >= threshold):
        return empty
    return {
        "status": "ok",
        "probability_phishing": probability,
        "threshold": threshold,
        "predicted_phishing": result["predicted_phishing"],
        "model_id": str(result.get("model_id") or "local-url-model")[:120],
    }


def _ti_result(result: dict[str, Any], context: AnalysisContext) -> dict[str, Any]:
    status = result.get("status", "UNAVAILABLE")
    if status not in _TI_STATUSES:
        status = "UNAVAILABLE"
    return {
        "status": status,
        "provider": public_text(str(result["provider"]), context)[:100]
        if result.get("provider")
        else None,
        "checked_at": str(result["checked_at"])[:40] if result.get("checked_at") else None,
        "threat_types": [
            public_text(str(v), context)[:80] for v in result.get("threat_types", [])[:10]
        ],
        "limitations_vi": [
            public_text(str(v), context)[:300] for v in result.get("limitations_vi", [])[:10]
        ],
    }


class EvidenceExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    explanation_vi: str = Field(min_length=1, max_length=1200)


def _explanation_options(signals: list[dict[str, Any]]) -> list[str]:
    """Constrain AI wording to verified backend facts, not unsupported claims.

    Gemini selects presentation from a small server-owned catalog. In particular
    a schema-valid sentence cannot invent a blacklist lookup or an authority.
    """
    catalog = {
        "URL_IP_HOST": "Liên kết dùng địa chỉ IP thay tên miền; hãy đối chiếu qua kênh chính thức.",
        "URL_IDN_HOST": (
            "Tên miền có Unicode/Punycode. Unicode có thể hợp lệ; cần đọc kỹ cách viết."
        ),
        "URL_MIXED_SCRIPT_HOST": (
            "Tên miền trộn bảng chữ khác nhau. Một số ký tự nhìn giống chữ Latin "
            "nhưng dẫn tới tên miền khác; hãy so sánh cả dạng Punycode."
        ),
        "URL_CONFUSABLE_HOST": (
            "Tên miền chứa ký tự Unicode có hình dáng gần giống chữ Latin. "
            "Đây là dấu hiệu cần xác minh, chưa chứng minh giả mạo một thương hiệu."
        ),
        "URL_USERINFO": "Phần trước dấu @ có thể gây nhầm lẫn; hostname sau dấu @ mới là đích.",
        "URL_ML_PHISHING": (
            "Model local nhận thấy đặc trưng URL giống mẫu phishing đã học. "
            "Ước lượng chưa hiệu chuẩn và model vẫn có thể báo nhầm hoặc bỏ sót."
        ),
        "URL_THREAT_INTELLIGENCE_MATCH": (
            "Nguồn threat intelligence đã trả kết quả khớp. "
            "Hãy dừng nhập thông tin và xác minh qua kênh độc lập."
        ),
    }
    options = list(dict.fromkeys(catalog.get(s["code"], s["message_vi"]) for s in signals))[:6]
    combined = " ".join(options)
    if combined and len(combined) <= 1200:
        options.append(combined)
    return list(dict.fromkeys(options))


def _signal(
    code: str,
    message: str,
    source: Literal["model", "reputation"],
    evidence: str,
) -> dict[str, Any]:
    return Signal(
        module="phishing",
        code=code,
        severity="high" if source == "reputation" else "medium",
        hard=False,
        source=source,
        message_vi=message,
        evidence=evidence,
        confidence="medium",
    ).model_dump()


async def analyze_phishing(prepared: PreparedInput, context: AnalysisContext) -> dict[str, Any]:
    """Return the public v1 result plus optional, evidence-only phishing_details.

    A clean, fully covered result is SAFE (no risk detected by these checks),
    never a certificate of authenticity. Missing stages remain UNKNOWN/PARTIAL.
    ML probabilities describe the classifier, not a calibrated product risk score.
    """
    extracted = context.prepared_entities or context.extract_entities(prepared.text or "")
    candidates = list(dict.fromkeys(prepared.urls or extracted.urls))
    limitations = [
        "Chỉ phân tích chuỗi URL; không mở website hoặc theo chuyển hướng.",
        "Kết quả không phải cam kết an toàn hoặc kết luận pháp lý.",
    ]
    incomplete = not prepared.extraction_complete or len(candidates) > MAX_PIPELINE_URLS
    if len(candidates) > MAX_PIPELINE_URLS:
        limitations.append("Chỉ kiểm tra tối đa 10 URL; các URL còn lại chưa được phân tích.")
    valid: list[str] = []
    origins: list[str] = []
    signals: list[dict[str, Any]] = []
    for raw in candidates[:MAX_PIPELINE_URLS]:
        try:
            observed = analyze_url(raw)
        except URLValidationError:
            incomplete = True
            limitations.append("Có URL không hợp lệ hoặc giao thức chưa được hỗ trợ.")
            continue
        valid.append(raw)
        origins.append(observed["url"])
        signals.extend(observed["signals"])
    rule_count = len(signals)
    rules_status = "partial" if incomplete else "ok"

    # One worker performs bounded inference; no detached file/URL tasks.
    def infer_all() -> list[dict[str, Any]]:
        return [_ml_result(predict_local(raw)) for raw in valid]

    ml_results = await asyncio.to_thread(infer_all) if valid else []
    ml = max(
        (v for v in ml_results if v["status"] == "ok"),
        key=lambda v: v["probability_phishing"],
        default=_ml_result({}),
    )
    ml_complete = bool(ml_results) and all(v["status"] == "ok" for v in ml_results)
    if any(v["status"] == "ok" and v["predicted_phishing"] for v in ml_results):
        signals.append(
            _signal(
                "URL_ML_PHISHING",
                "Model URL local phát hiện đặc trưng đáng ngờ.",
                "model",
                "Bộ phân loại local vượt ngưỡng phishing; đây không phải xác suất lừa đảo chung.",
            )
        )
    if not ml_complete:
        incomplete = True
        limitations.append("Model URL local chưa khả dụng hoặc chưa kiểm tra hết URL.")
    if any(v["status"] == "ok" for v in ml_results):
        limitations.append(
            "Model thử nghiệm trên PhiUSIIL 2024, có lệch nguồn dữ liệu; "
            "ước lượng chưa hiệu chuẩn, cần kiểm chứng thực tế."
        )

    ti_results = [
        _ti_result(v, context) for v in await asyncio.gather(*(lookup_threat(raw) for raw in valid))
    ]
    priority = {
        "MATCH": 5,
        "UNAVAILABLE": 4,
        "SKIPPED_SENSITIVE": 3,
        "NOT_CONFIGURED": 2,
        "NO_MATCH": 1,
    }
    ti = max(ti_results, key=lambda v: priority[v["status"]], default=_ti_result({}, context))
    ti = {
        **ti,
        "threat_types": sorted({t for v in ti_results for t in v["threat_types"]}),
        "limitations_vi": list(
            dict.fromkeys(text for v in ti_results for text in v["limitations_vi"])
        )[:10],
    }
    if ti["status"] == "MATCH":
        signals.append(
            _signal(
                "URL_THREAT_INTELLIGENCE_MATCH",
                "URL khớp nguồn threat intelligence đã kiểm tra.",
                "reputation",
                "Nguồn reputation trả kết quả khớp; không truy cập website đích.",
            )
        )
    if not ti_results or any(v["status"] not in {"MATCH", "NO_MATCH"} for v in ti_results):
        incomplete = True
        limitations.append("Threat intelligence chưa kiểm tra đầy đủ; vẫn giữ rule và model local.")
    limitations.extend(ti["limitations_vi"])

    # Deduplicate before counting low signals, including repeated URL evidence.
    signals = list({(s["code"], s["evidence"]): s for s in signals}.values())
    for signal in signals:
        signal["evidence"] = public_text(signal["evidence"], context)[:320]
        signal["message_vi"] = public_text(signal["message_vi"], context)[:240]
    risk = "UNKNOWN"
    if ti["status"] == "MATCH":
        risk = "DANGEROUS"
    elif (
        any(s["severity"] in {"medium", "high", "critical"} for s in signals)
        or sum(s["severity"] == "low" for s in signals) >= 2
    ):
        risk = "SUSPICIOUS"
    elif valid and not incomplete and not signals:
        risk = "SAFE"
    details: dict[str, Any] = {
        "graph": request_graph(valid),
        "url_findings": [url_finding(raw) for raw in valid],
        "ml": ml,
        "rules": {"status": rules_status, "signal_count": rule_count},
        "threat_intelligence": ti,
        "stages": [
            {"name": "rules", "status": rules_status, "detail_vi": "Kiểm tra chuỗi URL tại chỗ."},
            {
                "name": "ml",
                "status": "ok" if ml_complete else "unavailable",
                "detail_vi": "Model URL local; xác suất model không phải điểm rủi ro sản phẩm.",
            },
            {
                "name": "threat_intelligence",
                "status": ti["status"],
                "detail_vi": "Tra cứu nguồn; không truy cập URL đích.",
            },
            {"name": "gemini", "status": "disabled", "detail_vi": "Giải thích AI đang tắt."},
        ],
    }
    evaluation = model_evaluation(ml["model_id"])
    if evaluation is not None:
        details["evaluation"] = evaluation
    if os.getenv("PHISHING_GEMINI_EXPLANATIONS", "false").lower() == "true":
        stage = details["stages"][-1]
        if context.provider is None or not context.external_ai_allowed or not signals:
            stage.update(
                status="unavailable", detail_vi="Chưa có provider/quyền/bằng chứng phù hợp."
            )
        else:
            try:
                # No URLs, user text, secrets or risk decision enter the explanation prompt.
                evidence = [
                    {"code": s["code"], "message_vi": s["message_vi"], "source": s["source"]}
                    for s in signals
                ]
                options = _explanation_options(signals)
                output_schema = create_model(
                    "GroundedEvidenceExplanation",
                    __base__=EvidenceExplanation,
                    explanation_vi=(
                        str,
                        Field(
                            min_length=1,
                            max_length=1200,
                            json_schema_extra={"enum": [option for option in options]},
                        ),
                    ),
                )
                async with asyncio.timeout(min(15, context.budget.seconds_remaining())):
                    output = await context.provider.analyze_structured(
                        "explain_evidence",
                        json.dumps(evidence, ensure_ascii=False),
                        output_schema,
                        context,
                    )
                if isinstance(output, BaseModel):
                    output = output.model_dump()
                explanation = EvidenceExplanation.model_validate(output).explanation_vi
                if explanation not in options:
                    raise ValueError("Ungrounded explanation")
                details["explanation_vi"] = public_text(explanation, context)
                stage.update(
                    status="ok", detail_vi="AI chọn lời giải thích trong các câu backend xác minh."
                )
            except Exception:
                stage.update(
                    status="unavailable", detail_vi="AI lỗi; quyết định local được giữ nguyên."
                )
                limitations.append(
                    "Gemini chưa giải thích được; mức nguy cơ vẫn từ bằng chứng backend."
                )
    module_status = "PARTIAL" if incomplete else "SUCCEEDED"
    return {
        "case_id": context.request_id,
        "status": "PARTIAL" if incomplete else ("NEED_REVIEW" if risk == "UNKNOWN" else "ANALYZED"),
        "category": "PHISHING" if candidates else "UNKNOWN",
        "risk_level": risk,
        "risk_score": None,
        "analysis_mode": "REAL" if any(v["status"] == "ok" for v in ml_results) else "RULES_ONLY",
        "signals": signals[:200],
        "reasons_vi": [s["message_vi"] for s in signals[:3]]
        or [
            "Chưa phát hiện rủi ro qua quy tắc URL, model local và nguồn cảnh báo."
            if risk == "SAFE"
            else "Chưa kiểm tra đủ dữ liệu để đánh giá liên kết."
        ],
        "recommendations_vi": [
            "Không nhập mật khẩu, OTP hoặc chuyển tiền từ liên kết chưa xác minh.",
            "Tự mở ứng dụng hoặc website chính thức để kiểm tra qua kênh độc lập.",
        ],
        "entities": {
            "urls": list(dict.fromkeys(origins)),
            "phones_masked": extracted.phones_masked,
            "bank_accounts_masked": extracted.bank_accounts_masked,
        },
        "modules_run": ["phishing"],
        "module_statuses": [
            {
                "module": "phishing",
                "status": module_status,
                "error_code": "EXTRACTION_FAILED" if not prepared.extraction_complete else None,
            }
        ],
        "limitations_vi": list(dict.fromkeys(limitations)),
        "phishing_details": details,
    }
