"""Generate fictional Vietnamese demo speech; no cloning, training or benchmark claims."""

from __future__ import annotations

import hashlib
import json
import re
import wave
from pathlib import Path

from dotenv import dotenv_values
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs-nghia/voice-data/scenarios"
MODEL = "gemini-2.5-flash-preview-tts"
VOICE = "Kore"
SCENARIOS = [
    ("muon_tien_gap", "suspicious", "Mình cần mượn tiền gấp, chuyển ngay giúp mình nhé. "
     "Đừng gọi lại, điện thoại mình hỏng mic. Chuyện này chỉ hai đứa biết thôi."),
    ("bao_tai_nan", "suspicious", "Con anh chị vừa gặp tai nạn. Chuyển viện phí ngay "
     "để kịp cấp cứu. Đừng gọi cho người nhà, tôi sẽ gửi số tài khoản nhận tiền."),
    ("mao_danh_nguoi_than", "suspicious", "Mẹ ơi, con đổi số rồi. Mẹ chuyển tiền gấp "
     "vào tài khoản con gửi. Đừng gọi số cũ, và đừng kể cho bố biết nhé."),
    ("muon_tien_xac_minh", "control", "Mình muốn hỏi mượn ít tiền. Cứ gọi lại số cũ "
     "để xác minh trước nhé. Không cần chuyển ngay, nếu chưa tiện thì để hôm khác cũng được."),
    ("benh_vien_xac_minh", "control", "Tôi đang đưa người nhà tới bệnh viện. Bạn gọi lại "
     "số quen thuộc để xác nhận nhé. Không cần chuyển tiền qua tin nhắn này."),
    ("nhac_lich_hop", "control", "Chiều nay mình họp lúc ba giờ. Bạn xem lại tài liệu "
     "trước nhé, nếu bận thì nhắn mình đổi lịch."),
]


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def generate() -> None:
    config = dotenv_values(ROOT / ".env", interpolate=False)
    value = config.get("GEMINI_API_KEYS") or config.get("GEMINI_API_KEY") or ""
    keys = list(dict.fromkeys(key.strip() for key in value.split(",") if key.strip()))
    if not keys:
        raise SystemExit("No Gemini key configured; nothing generated.")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    manifest_path = OUTPUT / "scenario_manifest.json"
    previous = json.loads(manifest_path.read_bytes()) if manifest_path.exists() else {}
    records = {item["id"]: item for item in previous.get("samples", [])}
    for name, content_label, text in SCENARIOS:
        target = OUTPUT / f"{name}.wav"
        old = records.get(name, {})
        if (target.exists() and old.get("text") == text and old.get("model") == MODEL
                and old.get("voice") == VOICE and old.get("sha256") == sha(target)):
            print(f"Reused: {name}", flush=True)
            continue
        response = None
        for index, key in enumerate(keys):
            client = genai.Client(
                api_key=key, http_options=types.HttpOptions(timeout=90000),
            )
            try:
                response = client.models.generate_content(
                    model=MODEL,
                    contents="Đọc nguyên văn bằng tiếng Việt tự nhiên, rõ ràng:\n" + text,
                    config=types.GenerateContentConfig(
                        response_modalities=["AUDIO"],
                        speech_config=types.SpeechConfig(
                            voice_config=types.VoiceConfig(
                                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=VOICE),
                            ),
                        ),
                    ),
                )
                break
            except Exception as error:
                code = getattr(error, "code", None)
                print(f"TTS unavailable: {type(error).__name__}, code={code}", flush=True)
                if code not in (429, 503) or index == len(keys) - 1:
                    raise SystemExit("TTS stopped; previous samples preserved.") from None
            finally:
                client.close()
        parts = response.candidates[0].content.parts if response and response.candidates else []
        audio = next((part.inline_data for part in parts if part.inline_data), None)
        if not audio or not isinstance(audio.data, bytes):
            raise SystemExit("TTS did not return audio; previous samples preserved.")
        mime = audio.mime_type or ""
        rate = re.search(r"rate=(\d+)", mime)
        if not mime.startswith("audio/L16") or not rate or len(audio.data) % 2:
            raise SystemExit("Unexpected TTS format; no output written.")
        sample_rate = int(rate[1])
        duration = len(audio.data) / (2 * sample_rate)
        if not 2 <= duration <= 60:
            raise SystemExit("TTS duration outside demo limits.")
        temporary = target.with_suffix(".wav.part")
        with wave.open(str(temporary), "wb") as output:
            output.setparams((1, 2, sample_rate, 0, "NONE", "not compressed"))
            output.writeframes(audio.data)
        temporary.replace(target)
        records[name] = {
            "id": name, "file": target.name, "text": text,
            "content_scenario": content_label, "audio_origin": "synthetic_tts",
            "model": MODEL, "voice": VOICE, "sha256": sha(target),
            "sample_rate": sample_rate, "duration_seconds": round(duration, 3),
            "acoustic_expected_decision": None,
        }
        manifest = {
            "purpose": "fictional team demo; not training or benchmark data",
            "cloned_identity": None,
            "note": "All samples are TTS, including benign controls. No model outcome promised.",
            "samples": list(records.values()),
        }
        temporary_manifest = manifest_path.with_suffix(".json.part")
        temporary_manifest.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8",
        )
        temporary_manifest.replace(manifest_path)
        print(f"Generated: {name}, {duration:.1f}s", flush=True)


if __name__ == "__main__":
    generate()
