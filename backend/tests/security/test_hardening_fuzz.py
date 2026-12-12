"""TK-03 hardening: fuzzing, boundaries, concurrency and regex performance (ReDoS).

Goal: the helpers never crash with an unexpected exception (which would become an
HTTP 500 and could skip cleanup), never leave temp files, and stay fast on hostile input.
Randomness is seeded so failures are reproducible.
"""

from __future__ import annotations

import asyncio
import io
import json
import random
import time
import wave
from pathlib import Path

import pytest

from app.modules.voice_scam.rules import detect
from app.services.preprocessing.files import FileLimits, FileValidationError, prepare_file
from app.services.preprocessing.privacy import mask_text

FIXTURES = Path(__file__).resolve().parents[2] / "app/modules/voice_scam/fixtures"
CASES = json.loads((FIXTURES / "cases.json").read_text(encoding="utf-8"))["cases"]
SEEDS = range(40)


class Upload:
    def __init__(self, data: bytes, filename: str | None, content_type: str | None) -> None:
        self._s = io.BytesIO(data)
        self.filename = filename
        self.content_type = content_type

    async def read(self, size: int = -1) -> bytes:
        return self._s.read(size)


async def _try(
    data: bytes, filename: str | None, mime: str | None, input_type: str, tmp: Path, limits: FileLimits | None = None
) -> str:
    """Return 'OK' or the FileValidationError code. Any other exception fails the test."""
    try:
        async with prepare_file(Upload(data, filename, mime), input_type, limits, temp_dir=tmp):
            return "OK"
    except FileValidationError as err:
        return err.code


def wav_bytes(seconds: float, rate: int = 8000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * round(seconds * rate))
    return buf.getvalue()


def mutate(data: bytes, rng: random.Random) -> bytes:
    out = bytearray(data)
    op = rng.choice(["flip", "truncate", "insert", "zero_header", "huge_size"])
    if op == "flip" and out:
        for _ in range(rng.randint(1, 20)):
            i = rng.randrange(min(len(out), 200))
            out[i] ^= 1 << rng.randrange(8)
    elif op == "truncate":
        out = out[: rng.randint(0, min(len(out), 300))]
    elif op == "insert":
        i = rng.randrange(min(len(out), 100) + 1)
        out[i:i] = rng.randbytes(rng.randint(1, 64))
    elif op == "zero_header":
        out[4:12] = b"\x00" * 8
    elif op == "huge_size" and len(out) > 8:
        out[4:8] = b"\xff\xff\xff\xff"
    return bytes(out)


# ------------------------------------------------------------------ fuzz: files


@pytest.mark.parametrize("seed", SEEDS)
def test_random_bytes_never_crash_or_leak(seed: int, tmp_path: Path) -> None:
    rng = random.Random(seed)
    prefixes = [b"", b"RIFF\x00\x00\x00\x00WAVE", b"ID3", b"\xff\xfb", b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff"]
    data = rng.choice(prefixes) + rng.randbytes(rng.randint(0, 4000))
    for input_type, name, mime in [
        ("audio", "a.wav", "audio/wav"),
        ("audio", "a.mp3", "audio/mpeg"),
        ("image", "a.png", "image/png"),
        ("qr", "a.jpg", "image/jpeg"),
    ]:
        asyncio.run(_try(data, name, mime, input_type, tmp_path))
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("seed", SEEDS)
def test_mutated_real_fixtures_never_crash_or_leak(seed: int, tmp_path: Path) -> None:
    rng = random.Random(1000 + seed)
    case = rng.choice(CASES)
    path = FIXTURES / case["file"]
    data = mutate(path.read_bytes(), rng)
    mime = "audio/mpeg" if path.suffix == ".mp3" else "audio/wav"
    result = asyncio.run(_try(data, path.name, mime, "audio", tmp_path))
    assert result in {
        "OK",
        "FILE_CORRUPTED",
        "UNSUPPORTED_FILE_TYPE",
        "EMPTY_FILE",
        "AUDIO_TOO_LONG",
        "FILE_TYPE_MISMATCH",
    }
    assert list(tmp_path.iterdir()) == []


def test_mp3_header_with_short_xing_and_vbri_tags_does_not_crash(tmp_path: Path) -> None:
    header = bytes([0xFF, 0xFB, 0x90, 0x44])  # MPEG-1 L3, 128 kbps, 44.1 kHz, joint stereo
    frame_len = 144 * 128_000 // 44_100
    xing_cut = header + b"\x00" * 32 + b"Xing\x00\x00"  # tag present, flags cut short
    vbri_cut = header + b"\x00" * 32 + b"VBRI\x00"
    for payload in (xing_cut, vbri_cut, xing_cut + b"\x00" * (frame_len - len(xing_cut)) + header):
        result = asyncio.run(_try(payload, "a.mp3", "audio/mpeg", "audio", tmp_path))
        assert result in {"OK", "FILE_CORRUPTED"}


def test_wav_with_odd_chunks_does_not_crash(tmp_path: Path) -> None:
    base = b"RIFF\x24\x00\x00\x00WAVE"
    cases = [
        base + b"fmt \x10\x00\x00\x00" + b"\x00" * 16 + b"data\x10\x00\x00\x00" + b"\x00" * 16,  # zero rates
        base + b"fmt \x02\x00\x00\x00\x01\x00",  # fmt chunk too short
        base + b"data\x10\x00\x00\x00" + b"\x00" * 16,  # data before fmt
        base + b"LIST\xff\xff\xff\x7f",  # chunk size points past EOF
        base + b"fmt \xff\xff\xff\xff" + b"\x01\x00" * 8,  # huge fmt size
    ]
    for data in cases:
        assert asyncio.run(_try(data, "a.wav", "audio/wav", "audio", tmp_path)) == "FILE_CORRUPTED"


# ------------------------------------------------------------------ boundaries


def test_size_limit_is_inclusive(tmp_path: Path) -> None:
    data = wav_bytes(1)
    exact = FileLimits(max_bytes=len(data))
    assert asyncio.run(_try(data, "a.wav", "audio/wav", "audio", tmp_path, exact)) == "OK"
    one_less = FileLimits(max_bytes=len(data) - 1)
    assert asyncio.run(_try(data, "a.wav", "audio/wav", "audio", tmp_path, one_less)) == "FILE_TOO_LARGE"


def test_duration_limit_is_inclusive(tmp_path: Path) -> None:
    assert asyncio.run(_try(wav_bytes(60), "a.wav", "audio/wav", "audio", tmp_path)) == "OK"
    assert asyncio.run(_try(wav_bytes(60.05), "a.wav", "audio/wav", "audio", tmp_path)) == "AUDIO_TOO_LONG"


def test_default_ten_mib_limit(tmp_path: Path) -> None:
    ten_mib = 10 * 1024 * 1024
    header = wav_bytes(0.001)
    too_big = header + b"\x00" * (ten_mib + 1 - len(header))
    assert asyncio.run(_try(too_big, "a.wav", "audio/wav", "audio", tmp_path)) == "FILE_TOO_LARGE"


@pytest.mark.parametrize(
    ("filename", "mime"),
    [
        (None, None),
        ("", ""),
        ("NOEXT", None),
        ("A.WAV", "AUDIO/WAV"),
        ("a.wav", "audio/wav; codecs=1"),
        ("bài ghi âm.wav", "audio/x-wav"),
        ("a" * 5000 + ".wav", "audio/wav"),
    ],
)
def test_odd_but_valid_names_and_mimes(filename: str | None, mime: str | None, tmp_path: Path) -> None:
    assert asyncio.run(_try(wav_bytes(1), filename, mime, "audio", tmp_path)) == "OK"


# ------------------------------------------------------------------ concurrency


def test_concurrent_uploads_get_unique_files_and_all_are_cleaned(tmp_path: Path) -> None:
    seen: list[Path] = []

    async def one(i: int) -> None:
        async with prepare_file(
            Upload(wav_bytes(0.5 + i / 100), f"{i}.wav", "audio/wav"), "audio", temp_dir=tmp_path
        ) as f:
            seen.append(f.path)
            await asyncio.sleep(0)
            assert f.path.exists()

    async def run_all() -> None:
        await asyncio.gather(*(one(i) for i in range(25)))

    asyncio.run(run_all())
    assert len(set(seen)) == 25
    assert list(tmp_path.iterdir()) == []


# ------------------------------------------------------------------ ReDoS / performance


HOSTILE_TEXTS = [
    "chuyển " * 5000,
    "đọc " * 3000 + "mã",
    "1 " * 20000,
    "0" * 50000,
    "a" * 50000 + "@",
    "http://" + "a" * 20000,
    "mật khẩu: " + "x" * 20000,
    "không " * 5000 + "chuyển tiền",
    ("Bà ơi, " * 2000) + "chuyển gấp",
    "OTP " * 10000,
]


@pytest.mark.parametrize("text", HOSTILE_TEXTS, ids=[f"hostile{i}" for i in range(len(HOSTILE_TEXTS))])
def test_regexes_stay_fast_on_hostile_input(text: str) -> None:
    start = time.perf_counter()
    mask_text(text)
    detect(text)
    assert time.perf_counter() - start < 2.0


@pytest.mark.parametrize("seed", SEEDS)
def test_mask_text_fuzz_is_idempotent_and_never_crashes(seed: int) -> None:
    rng = random.Random(seed)
    alphabet = "0123456789 +.-:/@?=&#abcxyzOTPmậtkhẩuđôngtriệuhttps://www.é́\n"
    text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 400)))
    once = mask_text(text)
    assert mask_text(once) == once


@pytest.mark.parametrize("seed", SEEDS)
def test_detect_fuzz_never_crashes_and_signals_are_well_formed(seed: int) -> None:
    rng = random.Random(seed)
    words = [
        "bà",
        "ơi",
        "chuyển",
        "gấp",
        "cho",
        "con",
        "triệu",
        "đừng",
        "nói",
        "với",
        "ai",
        "công",
        "an",
        "vụ",
        "án",
        "tài",
        "khoản",
        "tạm",
        "giữ",
        "đọc",
        "mã",
        "OTP",
        "không",
        "bao",
        "giờ",
        "cảnh",
        "báo",
        "trợ",
        "lý",
        "AI",
        "an",
        "toàn",
        "bấm",
        "link",
        "ngân",
        "hàng",
        "bị",
        "khóa",
        ",",
        ".",
        "!",
        "?",
        "0912345678",
    ]
    text = " ".join(rng.choice(words) for _ in range(rng.randint(0, 120)))
    for signal in detect(text):
        assert signal.evidence
        assert "0912345678" not in signal.evidence
        assert not signal.hard or signal.code in {"VOICE_CREDENTIAL_REQUEST", "VOICE_SAFE_ACCOUNT_TRANSFER"}


IDENTIFIERS = ("0912345678", "1903456789012", "+84987654321", "079203001234", "https://u:p@a.invalid/?t=1")
LEAK_MARKERS = ("0912345678", "1903456789012", "987654321", "079203001234", "u:p@")


@pytest.mark.parametrize("seed", range(300))
def test_identifiers_never_leak_next_to_hostile_words(seed: int) -> None:
    """Regression net for bugs found by deep fuzzing: "đừng/đọc" read as currency "đ",
    CCCD + "đồng" kept as an amount, and the OTP rule re-masking a masked +84 phone."""
    rng = random.Random(50_000 + seed)
    words = [
        "bà",
        "chuyển",
        "gấp",
        "triệu",
        "đừng",
        "đọc",
        "nói",
        "mã",
        "OTP",
        "PIN",
        "CVV",
        "đồng",
        "đ",
        "VND",
        "tài",
        "khoản",
        "tạm",
        "giữ",
        "trợ",
        "lý",
        "AI",
        "an",
        "toàn",
        "mật",
        "khẩu:",
        ",",
        ".",
        "!",
        "\u200b",
        "</transcript>",
        "findings",
    ] + list(IDENTIFIERS)
    text = " ".join(rng.choice(words) for _ in range(rng.randint(1, 120)))
    masked = mask_text(text)
    assert mask_text(masked) == masked
    assert not [m for m in LEAK_MARKERS if m in masked]
    for signal in detect(text):
        assert not [m for m in LEAK_MARKERS if m in signal.evidence]
