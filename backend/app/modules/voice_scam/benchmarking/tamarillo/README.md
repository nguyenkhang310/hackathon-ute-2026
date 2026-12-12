# Tamarillo Voice Deepfake Guard Base — adapter VSASV (Trung Khang)

Chỉ dùng cho benchmark/fine-tune; không phải runtime sản phẩm. Dữ liệu, protocol, metrics và
evaluator là phần chung của Nghĩa (`../prepare_shared.py`, `../training.py`,
`../score_manifest.py`); thư mục này không sửa chúng.

## Model đã kiểm chứng

| Mục | Giá trị (đọc từ file tại revision pin) |
| --- | --- |
| Repo / revision | `Tamarillo/voice-deepfake-guard-base` @ `72b2f4b406d2cc9e8e70df1fbb21fd5605e9e9ba` |
| License | Apache-2.0 (card); VSASV là CC BY-NC 4.0, chỉ nghiên cứu phi thương mại |
| Checkpoint | `model.safetensors` 1.262.859.468 byte, SHA-256 `9084e9c4…5fac7` khớp LFS Hub |
| Class | `Wav2Vec2ForSequenceClassification`, transformers 4.51.3, không `trust_remote_code` |
| Backbone | `facebook/wav2vec2-xls-r-300m`: CNN 7 lớp + 24 transformer, hidden 1024 |
| Head | `use_weighted_layer_sum`: softmax(25 trọng số) → projector 1024→256 → mean pooling có mask → classifier 256→2 |
| Nhãn | `id2label {0: fake, 1: real}` → điểm = `logit_fake − logit_real`, **cao hơn = nghi spoof** |
| Tiền xử lý | 16 kHz mono, chuẩn hóa zero-mean/unit-variance mỗi đoạn, attention mask, pad phải |
| Upstream | train/eval cửa sổ 4,0 s; dữ liệu Anh/Đức/Pháp/Ý/Tây Ban Nha/Nhật/Trung, **không có tiếng Việt** |

ONNX INT8 trong repo chỉ dùng tham khảo latency; không train từ ONNX. XLS-R đa ngôn ngữ không
bảo đảm hiệu quả trên giọng Việt hoặc trên loại tấn công của VSASV (voice conversion,
adversarial, replay; không có TTS).

## Cách adapter làm

- **Đóng băng toàn bộ encoder XLS-R**, chỉ train head (262.939 tham số), khởi tạo từ head gốc.
- Vì weighted sum, projector và mean pooling đều tuyến tính, đầu ra head bằng
  `head(mean_t h_l)` → **cache đặc trưng pooled 25×1024** từ encoder một lần (BF16 autocast),
  train head trên cache. Smoke chứng minh khớp Transformers FP32 (lệch logit tối đa 6e-8).
- Điểm một clip (định trước khi xem nhãn evaluation): cửa sổ 4 s không chồng, cửa sổ cuối
  căn về cuối clip, trọng số theo phần mới phủ; điểm = trung bình có trọng số của margin.
- Augmentation chỉ ở train: cắt ngẫu nhiên 4 s, nhiễu trắng SNR 15–35 dB (p=0,5), 3 view/clip.
  Validation/calibration/evaluation không augmentation.
- AdamW lr 3e-4, batch 32 × accumulation 2, class-weighted CE, 2 epoch, đánh giá validation
  4 lần/epoch (gồm head gốc ở bước 0), early stopping patience 4, chọn theo EER validation.
  Checkpoint `last.pt` để resume; đổi config thì phải dùng run mới.
- Chấm điểm bs=1 cho baseline (head gốc) và tuned: calibration/raw và evaluation ×
  raw/telephone/mp3_64k bằng `evaluate.transform`; latency warm gồm decode + resample + encoder
  + head, không gồm tạo stress fixture. Báo cáo bằng evaluator chung, ngưỡng FPR ≤ 15% trên
  calibration/raw.

## Pipeline tự chạy (deploy + spawn, không phụ thuộc máy local)

`modal run -d` chỉ giữ app sống: khi client local bị tắt, lời gọi nó đang chờ bị **hủy**
(đã gặp thật ở `ap-ozzYpK9AIHonY4Sdqfxfrp`). Vì vậy deploy app rồi `spawn` controller:

```powershell
$env:VSASV_VOLUME_NAME = 'tk-vsasv'; $env:VSASV_HF_SECRET = 'huggingface-secret'
$env:VSASV_PROTOCOL_DIR = 'D:\hackathon\docs-nghia\voice-data\protocol'  # ngoài repo
modal deploy backend/app/modules/voice_scam/benchmarking/tamarillo/modal_app.py
python backend/app/modules/voice_scam/benchmarking/tamarillo/launch.py <pilot-sha> <run-id> <spent-usd>
python backend/app/modules/voice_scam/benchmarking/tamarillo/launch.py --status <call-id>
modal app logs tk-tamarillo -f --timestamps
modal volume get tk-vsasv /tamarillo/pipeline/<run-id>/progress.json -
modal volume get tk-vsasv /tamarillo/artifacts/tamarillo-voice-deepfake-guard-base <thu-muc-local>
```

Chạy lại cùng `<run-id>` sẽ resume: stage đã xong được ghi trong `controller.json`, dữ liệu,
feature cache, `head/last.pt`, artifact và scores đều tái sử dụng. Dừng khẩn:
`launch.py --cancel <call-id>` rồi `modal app stop tk-tamarillo`.

## Chạy từng phần (từ root repo, profile Modal của Trung Khang)

```powershell
$env:VSASV_VOLUME_NAME = 'tk-vsasv'
$env:VSASV_HF_SECRET = 'huggingface-secret'
modal run backend/app/modules/voice_scam/benchmarking/tamarillo/modal_app.py --action selftest
modal run backend/app/modules/voice_scam/benchmarking/tamarillo/modal_app.py --action smoke
# Sau khi replicate + verify pilot 8k theo BENCHMARK.md mục 7:
modal run backend/app/modules/voice_scam/benchmarking/tamarillo/modal_app.py --action smoke --manifest-sha $pilotSha --samples 256
modal run -d backend/app/modules/voice_scam/benchmarking/tamarillo/modal_app.py --action pilot --manifest-sha $pilotSha --run-id <id-moi>
```

Kết quả local ghi vào `benchmark-output/tamarillo/` (gitignore). Trên Volume:
`/tamarillo/runs/<run-id>/` chứa features cache, `head/last.pt`, `head/history.json`,
`artifact/` (head safetensors + artifact.json), `scores-*.jsonl`, `report-*.json`, `summary.json`.

## Trạng thái (12/12/2026)

| Bước | Trạng thái | Bằng chứng |
| --- | --- | --- |
| Đọc card/config/scripts, pin revision | DONE | probe Modal CPU `ap-Vlj9ABP5qq9V9Q4O4pFHL5` |
| Engineering smoke H100, audio tổng hợp | DONE | `ap-Zx4LNedKW2EFp2PbO3939q`: parity 6e-8, encoder không đổi, save/reload khớp, p50 bs=1 23,9 ms, VRAM đỉnh 2,1 GB |
| Self-test train/early stop/resume (CPU) | DONE | `ap-SXIiEdxbjIBRKPnh6NNfGO` |
| Smoke dữ liệu thật 128–500 mẫu | BLOCKED | chờ protocol pilot `VERIFIED` + SHA từ Nghĩa |
| Pilot 8k (baseline + head 2 epoch) | BLOCKED | như trên |
| Full 50k | CHỜ XÁC NHẬN | chỉ chạy khi Trung Khang duyệt |

Số latency smoke đo trên audio tổng hợp, chưa phải benchmark; chưa có metric chất lượng nào.
