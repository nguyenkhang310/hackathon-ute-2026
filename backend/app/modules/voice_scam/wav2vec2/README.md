# Wav2Vec2 DeepVoice — Nguyên Khang

## Trạng thái

- Smoke H100 hoàn tất với 128 mẫu VSASV thật, cân bằng 64 bonafide và 64 spoof.
- Pilot 8.000 mẫu đã có manifest `VERIFIED` và đang dùng SHA-256
  `970025d1dcbfeb392689dea6b8fd3ec0fd827f2ce24433e351b0fb69fe539093`.
  Trong cùng manifest, 42.000 dòng ngoài pilot còn `PROVISIONAL`. Chỉ xem xét
  full sau khi chủ protocol xác minh audio của cohort đó.

## Job tự điều phối ngày 12/12

App pilot `ap-uLnfFFW7hFjhMRigvFznL2` chạy dưới deployment riêng
`shipcode-nk-wav2vec2-autonomous`. Function call
`fc-01M9NF3FMSJF96D3NNZ58FWSR5` đã được submit bằng `spawn()`. Controller CPU
tiếp tục tải từ cache đã có, kiểm đủ 8.000 WAV, rồi mới cấp H100. Sau khi GPU
hoàn tất, một container CPU khác nạp lại checkpoint và đo latency.
[Dashboard app pilot][pilot], [Modal deployed functions][detach].

Hai lượt thử bằng local entrypoint detached đã nhận tín hiệu cancel sau khi
ngắt tiến trình submit. Checkpoint smoke và cache của chúng vẫn dùng lại
được. Deployment hiện tại chạy bằng Function Call độc lập.

```bash
modal app logs ap-uLnfFFW7hFjhMRigvFznL2 -f --timestamps
modal app list
modal volume ls shipcode-nk-wav2vec2-v1 /wav2vec2/artifacts/wav2vec2/pilot-20261212-nk
```

Tải artifact riêng vào thư mục local đã ignore sau khi `progress.json` báo
`COMPLETED_PILOT`. Để theo dõi khi chạy, tải riêng `progress.json`.

```bash
VOICE=backend/app/modules/voice_scam
mkdir -p "$VOICE/wav2vec2/runs"
modal volume get shipcode-nk-wav2vec2-v1 \
  /wav2vec2/artifacts/wav2vec2/pilot-20261212-nk "$VOICE/wav2vec2/runs"
```

Khi tạo deployment từ root, chỉ truyền thư mục hai file protocol đã xác minh.
Ở checkout hiện tại, hai file nằm trong `docs/`.

```bash
VOICE=backend/app/modules/voice_scam
VSASV_PROTOCOL_DIR="$PWD/docs" modal deploy \
  --name shipcode-nk-wav2vec2-autonomous "$VOICE/wav2vec2/train_modal.py"
```

Khi dừng một job giữa chừng, ghi lại app ID cũ và xác nhận đã dừng bằng
`modal app list`. Deploy lại, rồi submit cùng `run-id`, SHA và số epoch.
Resume đọc lại checkpoint đã commit và cache có checksum. Chỉ dùng
`--resume-stopped` khi có app cũ đã dừng.

```bash
VOICE=backend/app/modules/voice_scam
PILOT_SHA=970025d1dcbfeb392689dea6b8fd3ec0fd827f2ce24433e351b0fb69fe539093
uv run --no-project --python 3.12 --with modal==1.7.0 python "$VOICE/wav2vec2/submit.py" \
  --run-id pilot-20261212-nk --manifest-sha "$PILOT_SHA" --epochs 2 \
  --budget 10 --resume-stopped ap-uLnfFFW7hFjhMRigvFznL2
```

Lệnh dừng deployment hiện tại là `modal app stop ap-uLnfFFW7hFjhMRigvFznL2`.
Ctrl+C trong lệnh xem log chỉ thoát log.

Tại lúc submit deployment, tài khoản ghi 2,66659 USD metered và hóa đơn hiện 0 USD.
CLI cho biết mức sử dụng, chưa hiển thị số credit còn lại. Pilot dùng giới
hạn tăng thêm 10 USD, gồm phần dự trù CPU và lưu trữ, cùng deadline 05:30
giờ Việt Nam. Worker H100 có timeout tính theo giá của tài nguyên đã yêu
cầu. Controller giữ lại mốc đã lưu khi có lỗi, với tối đa hai retry có
phân loại cho CPU và một lần cấp H100 cho lượt chạy này.

### Đo H100 sau warm-up

Profiling dùng 64 mẫu kỹ thuật. H100 80 GB, parameter FP32, encoder BF16,
nhãn int64 và logits lớp dạng `[N, 2]`. Có 94.569.090 tham số, trong đó
197.378 được tối ưu và 94.371.712 được freeze. Peak CUDA allocated khoảng
2,01 GiB. GPU utilization chưa đo. [Log GPU profiling][profile].

| Đường xử lý | Tốc độ đo |
| --- | ---: |
| Smoke trước, gồm batch CUDA đầu tiên | 3,19 mẫu/s |
| Đường cũ, sau warm-up | 11,81 mẫu/s |
| Trích frozen features, microbatch 8 | 164,43 mẫu/s |
| Trích frozen features, microbatch 16 | 45,94 mẫu/s |

Ở microbatch 8, 64 mẫu mất 0,389 giây. Read/hash 0,045 s, decode 0,159 s,
resample 0,017 s, chuẩn hóa/pad 0,017 s, CPU→GPU 0,004 s và encoder/pool
0,145 s. Độ dài audio được chia thành cửa sổ cố định nên nhánh này chạy
thread pool 4 luồng và pin tensor đã batch. Pilot chọn microbatch 8 và
effective batch 32 cho đầu phân loại. Các con số 64 mẫu chỉ dùng chọn cấu hình.

Cache lấy mean từ last hidden state rồi chạy hai lớp tuyến tính ở FP32.
Pooling kết hợp theo cùng trục và dùng cùng pad, normalize, mask như trước.
Sai lệch logits đo được dưới 0,000001 so với tham chiếu FP32 trên cùng
encoder. Sai lệch tối đa so với forward BF16 nguyên bản là 0,0151.
Cache khóa theo revision, precision, cấu hình preprocessing, ID và hash WAV.

Smoke tối ưu cross entropy trên logits thô với hai nhãn `fake=0`,
`real=1`, reduction sum chia theo số mẫu mỗi lần cập nhật. Learning rate
0,0003, clip gradient tại 1,0, class weight mặc định. Norm 16,7 là số đo
trước clip. Sau 16 update trên cùng tập nhỏ, loss giảm 3,444 → 0,607.
Đây là phép kiểm optimizer và chiều nhãn. Chất lượng tiếng Việt lấy từ
baseline và fine-tuned trên pilot khóa.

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
[profile]: https://modal.com/apps/buinguyennguyenkhang03102006/main/ap-gXC6sgi3y09VZ2juw1Klyw
[pilot]: https://modal.com/apps/buinguyennguyenkhang03102006/main/deployed/shipcode-nk-wav2vec2-autonomous
[detach]: https://modal.com/docs/guide/trigger-deployed-functions
