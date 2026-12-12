import json, sys, httpx
from app.bots.telegram import _infer_module_hint, format_result
import sys as _s
text = _s.argv[1] if len(_s.argv) > 1 else "Bạn rủ qua Campuchia việc nhẹ lương cao, đóng 500k phí giữ suất."
fields = {"input_type": "text", "text": text, "source": "manual", "language": "vi"}
hint = _infer_module_hint(text)
if hint: fields["module_hint"] = hint
r = httpx.post(__import__("os").environ.get("SENTINAL_API", "http://127.0.0.1:8000") + "/api/v1/analyze", json=fields, timeout=70)
data = r.json()
out = {"status": r.status_code, "hint": hint, "risk": data.get("risk_level"), "category": data.get("category"), "reply": format_result(data)}
sys.stdout.reconfigure(encoding="utf-8")
print(json.dumps(out, ensure_ascii=False, indent=1))
