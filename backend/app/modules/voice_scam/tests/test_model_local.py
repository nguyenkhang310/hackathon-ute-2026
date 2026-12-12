"""Optional real weights/decoder tests. Run in the documented local model environment."""

import shutil
import wave

import pytest

np = pytest.importorskip("numpy", reason="optional local model environment")
pytest.importorskip("torch", reason="optional local model environment")

from app.modules.voice_scam.local import (  # noqa: E402
    RATE,
    WINDOW,
    LocalAasist,
    VoiceError,
    decode_audio,
    quality_error,
    windows,
)

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg is required")


def wav(tmp_path, samples):
    path = tmp_path / "audio.wav"
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, RATE, 0, "NONE", "PCM"))
        stream.writeframes((samples * 32767).astype("<i2").tobytes())
    return path


def test_windowing_preserves_tail_and_deterministic_upstream_repeat_padding():
    samples = np.arange(WINDOW + 100, dtype=np.float32)
    chunks = list(windows(samples))
    assert len(chunks) == 2 and chunks[1][1] == len(samples)
    assert all(len(chunk) == WINDOW for _, _, chunk in chunks)
    assert np.array_equal(chunks[1][2][:100], samples[-100:])


@pytest.mark.parametrize(
    "samples,code",
    [
        (np.zeros(3 * RATE, dtype=np.float32), "SILENT_OR_TOO_QUIET"),
        (np.ones(RATE, dtype=np.float32) * 0.1, "AUDIO_TOO_SHORT"),
        (np.ones(3 * RATE, dtype=np.float32), "AUDIO_CLIPPED"),
    ],
)
def test_quality_gates(samples, code):
    assert quality_error(samples) == code


def test_decoder_respects_60_second_limit(tmp_path):
    path = wav(tmp_path, np.zeros(61 * RATE, dtype=np.float32))
    with pytest.raises(VoiceError, match="AUDIO_TOO_LONG"):
        decode_audio(path)


def test_real_weights_cpu_deterministic_and_silence_not_scored(tmp_path):
    model = LocalAasist("cpu")
    t = np.arange(3 * RATE) / RATE
    path = wav(tmp_path, 0.1 * np.sin(2 * np.pi * 220 * t))
    first, second = model.assess(path), model.assess(path)
    assert first.segments == second.segments
    assert first.status == "SCORED_UNVALIDATED" and first.authenticity == "UNKNOWN"
    assert first.vietnamese_validated is False
    assert np.isfinite(first.segments[0].spoof_logit)
    silence = model.assess(wav(tmp_path, np.zeros(3 * RATE, dtype=np.float32)))
    assert silence.error_code == "SILENT_OR_TOO_QUIET" and not silence.segments


@pytest.mark.parametrize("condition", ["telephone", "mp3_64k"])
def test_bounded_offline_stress_transforms(condition):
    from app.modules.voice_scam.benchmarking.evaluate import transform

    t = np.arange(3 * RATE) / RATE
    samples = (0.1 * np.sin(2 * np.pi * 400 * t)).astype(np.float32)
    result = transform(samples, condition)
    assert np.isfinite(result).all() and 2 * RATE <= len(result) <= len(samples)
    assert not np.array_equal(samples[: len(result)], result)
