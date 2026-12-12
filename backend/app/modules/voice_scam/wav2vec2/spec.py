"""Model and preprocessing contract for the offline experiment."""

MODEL_ID = "mo-thecreator/Deepfake-audio-detection"
# Immutable commit verified against the publisher response.
MODEL_COMMIT = "e4d9874b493362149cec96ced85f00b00b1a04c0"
WEIGHTS_SHA256 = "6eaf9d5638b6e32ffa93ba784523d664d37d4105021e83dedcdd5f99a2505f25"
CONFIG_SHA256 = {
    "config.json": "137fdeaec6596cae32e126b1672657a49f5c3da45296584606807c1263a09b43",
    "preprocessor_config.json": "8cdfd65ff4115423185a1512bdae100e2e0cd744f5b322417429944aaafd0827",
}
ADAPTER_REVISION = "sentinal-wav2vec2-pilot-v1"
SAMPLE_RATE = 16_000
WINDOW_SAMPLES = 64_000
MIN_SAMPLES = 4_000
MAX_SECONDS = 15
LABEL_IDS = {"spoof": 0, "bonafide": 1}
PREPROCESSING = {
    "sample_rate_hz": SAMPLE_RATE,
    "channels": 1,
    "resampler": "scipy.signal.resample_poly",
    "window_samples": WINDOW_SAMPLES,
    "min_samples": MIN_SAMPLES,
    "max_seconds": MAX_SECONDS,
    "windows": "disjoint windows with a final end-aligned window if needed",
    "normalization": "upstream extractor zero mean, unit variance before right zero padding",
    "attention_mask": False,
    "score": "mean of window (fake_logit - real_logit)",
    "labels": LABEL_IDS,
}
