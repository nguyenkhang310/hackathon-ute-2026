# Wav2Vec2 DeepVoice — Nguyên Khang

## Trạng thái

- Smoke H100 hoàn tất với 128 mẫu VSASV thật, cân bằng 64 bonafide và 64 spoof.
- Pilot 8.000 mẫu cần `dataset_manifest.jsonl`, `dataset_info.json` ở trạng thái
  `VERIFIED` và SHA-256 do chủ protocol bàn giao. Đây là điều kiện để so cùng
  cohort với các model khác. Full 50.000 mẫu cần xác nhận riêng.

## Model và luồng dữ liệu

Checkpoint [mo-thecreator/Deepfake-audio-detection][model] dùng
[`Wav2Vec2ForSequenceClassification`][config], 12 lớp encoder, hidden size 768,
projector 768 → 256 và classifier 256 → 2. Model có 94.569.090 tham số
float32. Cấu hình gốc ghi Transformers 4.39.3 và model card công bố Apache 2.0.
Accuracy 0,9882 trên card thiếu thông tin tập đánh giá đủ để suy ra chất lượng
tiếng Việt. [Config đã pin][config], [checkpoint Safetensors][weights].

- Revision `e4d9874b493362149cec96ced85f00b00b1a04c0`.
- SHA-256 trọng số `6eaf9d5638b6e32ffa93ba784523d664d37d4105021e83dedcdd5f99a2505f25`.
- Audio mono → resample 16 kHz → cửa sổ 4 giây → chuẩn hóa từng cửa sổ
  rồi pad số 0 bên phải. Checkpoint dùng group norm và xử lý không có attention
  mask. Cửa sổ 4 giây là lựa chọn của adapter vì card chưa ghi độ dài train.
  Adapter offline nhận 0,25–15 giây. Cohort theo protocol chung dài 2–15 giây.
  [Tài liệu Wav2Vec2][transformers].
- Score bằng trung bình `fake_logit − real_logit` của các cửa sổ. Nhãn nguồn
  `fake = 0`, `real = 1`. Điểm cao hơn nghiêng về spoof. Model nhận waveform.
  Manifest cung cấp nhãn để tính loss, cùng speaker và attack type để chia tập
  và báo metrics.
- Freeze toàn backbone, tắt SpecAugment/dropout, tối ưu 197.378 tham số trong
  projector và classifier bằng AdamW `3e-4`. H100 dùng BF16 khi hỗ trợ, loss
  FP32. Microbatch mặc định 8, tích lũy 4 lượt. Tối đa 2 epoch pilot và lưu
  head có validation loss thấp nhất, dừng khi epoch sau thiếu cải thiện.

## Chạy trên Modal

Chạy từ root repo trong Modal profile cá nhân. Volume mặc định
`shipcode-nk-wav2vec2-v1` và secret mặc định `huggingface-secret`. Secret chứa
`HF_TOKEN` có quyền đọc VSASV. Máy train dùng checkpoint đã tải vào Volume.
[Dataset VSASV, CC BY-NC 4.0][dataset], [Hoang et al., Interspeech 2024][paper].

```bash
VOICE=backend/app/modules/voice_scam
modal profile current
modal run -d "$VOICE/wav2vec2/prepare_modal.py" --stage both
modal run -d "$VOICE/wav2vec2/train_modal.py" --mode smoke
modal app list
```

Mỗi lệnh chạy in app ID trên dòng `View run at`. Dùng ID đó trong Terminal
khác để theo dõi trực tiếp. Với app khác, thay ID bằng ID mới.

```bash
modal app logs ap-Nt2scv4L6Yxst9gqINqyiX -f --timestamps
```

Khi đã có hai file protocol riêng và SHA-256 từ chủ dataset, chạy tuần tự.
File và hash phải khớp nhau theo [protocol chung](../BENCHMARK.md).

```bash
VOICE=backend/app/modules/voice_scam
export VSASV_VOLUME_NAME=shipcode-nk-wav2vec2-v1
export VSASV_HF_SECRET=huggingface-secret
export VSASV_PROTOCOL_DIR="/duong-dan-rieng/thu-muc-protocol"
PILOT_SHA="<sha256-da-khoa-cua-nghia>"
modal run -d "$VOICE/benchmarking/prepare_shared.py" --mode replicate --target 8000
modal run "$VOICE/benchmarking/prepare_shared.py" --mode verify --target 8000 --manifest-sha "$PILOT_SHA"
modal run -d "$VOICE/wav2vec2/train_modal.py" --mode pilot --manifest-sha "$PILOT_SHA" --epochs 1
```

Baseline và checkpoint fine-tune cùng chạy evaluator chung. Threshold dựa trên
400 mẫu calibration/raw, mục tiêu FPR tối đa 15% trên calibration. Báo riêng
1.200 mẫu pilot evaluation với raw, telephone và MP3 64k. Metrics gồm recall,
precision, F1, FPR, FNR, EER, ROC-AUC, coverage, attack type và latency.
Threshold và evaluation pilot phục vụ phát triển. Test cuối vẫn được giữ riêng.
Pilot giới hạn 2 giờ H100, tương đương tối đa khoảng 8,58 USD tiền GPU theo
giá niêm yết, cộng CPU, RAM, Volume và dữ liệu. [Modal pricing][pricing].

## Kết quả đã kiểm tra

| Phép đo | Kết quả |
| --- | --- |
| H100 80 GB, 128 mẫu, BF16 | Loss trung bình 5,7228, gradient norm tối đa 16,7005, 4 optimizer step |
| Trọng số | Backbone giữ nguyên, head thay đổi, nạp lại checkpoint cho cùng score trên 4 mẫu |
| Checkpoint H100 chạy offline | CLI nạp đúng SHA-256 và chấm được một WAV VSASV trên CPU Mac M1 |
| Thời gian và VRAM train | 40,17 giây, 3,19 mẫu/giây, đỉnh CUDA allocation 1,28 GiB |
| Checkpoint smoke | 378.302.328 byte, SHA-256 `693983e31d6682d8f6416530493246b5ef6694dc33d683fd0e29d53a9cddd089` |
| Manifest kỹ thuật | SHA-256 `151f53906617c9530b1d227ed2f24fe08500c29e301ff78621cc2ade4363ba26` |
| Modal metered, lần đã kiểm tra | H100 0,05005 USD, toàn app H100 0,05752 USD, gồm cả CPU/RAM/egress. Hai lượt chuẩn bị CPU thêm khoảng 0,00162 USD |
| Mac M1, upstream FP32, 2 threads | Load 373 ms, forward đầu 355 ms, peak RSS 806 MiB |
| Mac M1, 12 mẫu mỗi điều kiện, p50/p95 | Raw 186/392 ms, telephone 165/297 ms, MP3 64k 181/363 ms |
| Tương thích checkpoint upstream | Nạp strict và chạy CPU được với Transformers 4.39.3 và 4.57.6. Cùng tín hiệu kiểm tra cho score chênh dưới 0,000001 |
| Audio biên trên Mac | 0,30 giây và 8 kHz trả điểm hữu hạn. Từ chối 0,125 giây, tín hiệu im lặng, NaN, quá 15 giây và file hỏng |
| Hồi quy thư viện chung | 143 tests đạt |

Ca kỹ thuật dùng importer có sẵn trên VSASV revision
`92de668616780ed4f3d7f58a82262f82b56b4557`. Loss chứng minh đường train
chạy qua. Chất lượng phân loại, threshold pilot và ETA full 50k đợi số liệu pilot.
Latency CPU tính decode WAV và scoring sau khi model đã warm, bỏ thời gian
tạo bản mô phỏng codec. [Log smoke H100][smoke].

## Artifact và chạy offline

Volume riêng giữ pretrained tại `/wav2vec2/upstream`. Smoke ở
`/wav2vec2/runs/smoke-20261212T150751Z`. Mỗi pilot sẽ có checkpoint,
`preprocessing.json`, `threshold.json`, `training.json`, `summary.json`,
hai file `*-predictions.jsonl` và hai file `*-metrics.json`. Summary giữ
model revision, manifest hash, thời gian và ước tính chi phí. Dữ liệu và
trọng số giữ ở Volume hoặc `runs/` đã ignore.

```bash
VOICE=backend/app/modules/voice_scam
uv venv --python 3.12 "$VOICE/wav2vec2/.venv"
uv pip install --python "$VOICE/wav2vec2/.venv/bin/python" \
  torch==2.11.0 -r "$VOICE/wav2vec2/requirements.txt"
mkdir -p "$VOICE/wav2vec2/runs"
modal volume get shipcode-nk-wav2vec2-v1 /wav2vec2/upstream "$VOICE/wav2vec2/runs"
PYTHONPATH=backend "$VOICE/wav2vec2/.venv/bin/python" -m app.modules.voice_scam.wav2vec2.infer \
  "/duong-dan/audio.wav" --upstream "$VOICE/wav2vec2/runs/upstream"
```

CLI cần FFmpeg và FFprobe. Phân tích checkpoint đã export bằng
`--checkpoint <folder>` và `--checkpoint-sha256 <hash>`. CLI trả raw margin,
thời gian và trạng thái `UNKNOWN`. Với pilot, threshold và provenance được
lưu cạnh checkpoint để review riêng trước khi dùng trong sản phẩm.

[model]: https://huggingface.co/mo-thecreator/Deepfake-audio-detection
[config]: https://huggingface.co/mo-thecreator/Deepfake-audio-detection/blob/e4d9874b493362149cec96ced85f00b00b1a04c0/config.json
[weights]: https://huggingface.co/mo-thecreator/Deepfake-audio-detection/blob/e4d9874b493362149cec96ced85f00b00b1a04c0/model.safetensors
[transformers]: https://huggingface.co/docs/transformers/model_doc/wav2vec2
[dataset]: https://huggingface.co/datasets/hustep-lab/VSASV-Dataset
[paper]: https://www.isca-archive.org/interspeech_2024/hoang24b_interspeech.html
[pricing]: https://modal.com/pricing
[smoke]: https://modal.com/apps/buinguyennguyenkhang03102006/main/ap-Nt2scv4L6Yxst9gqINqyiX
