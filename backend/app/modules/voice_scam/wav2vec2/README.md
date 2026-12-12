# Wav2Vec2 DeepVoice — Nguyên Khang

## Trạng thái

- Smoke H100 hoàn tất với 128 mẫu VSASV thật, cân bằng 64 bonafide và 64 spoof.
- Pilot 8.000 mẫu đã có manifest `VERIFIED` và đang dùng SHA-256
  `970025d1dcbfeb392689dea6b8fd3ec0fd827f2ce24433e351b0fb69fe539093`.
  Trong cùng manifest, 42.000 dòng ngoài pilot còn `PROVISIONAL`. Chỉ xem xét
  full sau khi chủ protocol xác minh audio của cohort đó.

## Job tự điều phối ngày 12/12

### Full 50.000 mẫu

Lượt Full dùng đúng revision VSASV và giữ 8.000 mẫu pilot. Bộ ban đầu có
50.000 dòng metadata với SHA-256 `970025d1dcbfeb392689dea6b8fd3ec0fd827f2ce24433e351b0fb69fe539093`.
CPU kiểm từng WAV, tiếp tục từ receipt đã commit và ghi cả mẫu bị loại.
Theo phê duyệt của Nguyên Khang, CPU chỉ thay mẫu lỗi bằng mẫu hợp lệ
cùng split, nhãn và loại tấn công. Mỗi lần thay có ID gốc và ID mới trong
`replacement_map.jsonl`. Nếu thiếu nguồn thay đúng nhóm, pipeline báo
`BLOCKED_SAME_GROUP` và giữ kết quả pilot.

Job này cấp H100 chỉ khi cohort Full đủ 50.000 WAV xác minh. Train sử
dụng 35.000 mẫu và warm-start từ checkpoint pilot. Dùng 5.000 mẫu để chọn
epoch và 2.500 mẫu để chốt ngưỡng. 7.500 mẫu final test giữ riêng, chỉ
kiểm tính toàn vẹn audio. Mọi artifact Full nằm trên Volume riêng.

Kiểm tra danh sách gốc hoàn tất lúc 00:05:45 ngày 13/12/2026, giờ Việt Nam.
Trong 50.000 dòng có 45.423 WAV hợp lệ và 4.577 dòng cần thay. Trong đó
4.276 mẫu ngoài khoảng 2–15 giây và 301 mẫu trùng SHA-256.

| Split | Tổng dòng | Audio hợp lệ | Cần thay | Replay thiếu nguồn thay |
| --- | ---: | ---: | ---: | ---: |
| train | 35.000 | 31.641 | 3.359 | 20 |
| validation | 5.000 | 4.574 | 426 | 12 |
| calibration | 2.500 | 2.327 | 173 | 0 |
| final test | 7.500 | 6.881 | 619 | 2 |
| Tổng | 50.000 | 45.423 | 4.577 | 34 |

Inventory cùng revision có 760 replay, tất cả đã nằm trong danh sách
gốc. Bước kiểm điều kiện trả `BLOCKED_SAME_GROUP` vì 34 replay ngoài
chuẩn không có mẫu thay cùng loại. CPU đã xác minh đủ 4.543 mẫu thay cho
các nhóm còn lại lúc 00:13:15. Tổng cộng sẵn sàng 49.966 WAV. Manifest Full
mới và lượt GPU chờ đủ 34 chỗ replay. 8.000 WAV pilot vẫn giữ nguyên
từng SHA-256 theo đối chiếu với manifest gốc.

```bash
modal app logs ap-6Ddbi4Lbe8oGBr59VwyDWm -f --timestamps
modal app logs ap-7swULUN0i15kQNbD4pjHCG -f --timestamps
modal app logs ap-7IHjTRiKPUyBfv3xMmMNGF -f --timestamps
```

### Pilot 8.000 mẫu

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

### Kết quả pilot đã hoàn tất

Controller trả `COMPLETED_PILOT` lúc 23:28:46 giờ Việt Nam. Modal cấp H200
cho yêu cầu H100 và billing ghi theo giá H100. App ghi nhận 2,33 USD metered,
trong đó GPU 2,16 USD. Controller tiếp tục chạy sau khi lệnh `spawn()` đã
thoát và gọi riêng CPU export để nạp lại best checkpoint.
[Chính sách GPU Modal][gpu-upgrade].

Evaluation raw có 1.200 mẫu, cân bằng 600 bonafide và 600 spoof. Cả hai
checkpoint chấm đủ 100%. Ngưỡng chọn từ 400 mẫu calibration/raw riêng biệt.

| Metric raw | Pretrained | Fine-tuned epoch 2 |
| --- | ---: | ---: |
| ROC-AUC | 0,230 | 0,759 |
| EER | 70,0% | 30,5% |
| Accuracy | 39,7% | 62,8% |
| Precision spoof | 6,9% | 75,1% |
| Recall spoof | 1,7% | 38,2% |
| F1 spoof | 0,027 | 0,506 |
| FPR | 22,3% | 12,7% |
| FNR | 98,3% | 61,8% |

Ngưỡng fine-tuned là `0.8143024146556854`. Confusion matrix có TP 229,
FP 76, TN 524, FN 371. Recall raw theo nhóm là 25,7% voice conversion
(72/280), 45,7% adversarial attack (128/280) và 72,5% replay (29/40). Cùng
ngưỡng, recall còn 4,2% telephone và 16,5% MP3 64k. Đây là benchmark phát
triển. Final test vẫn giữ riêng và phần full 50k còn `PROVISIONAL`.

Train cache trích 12,82 mẫu/s trên 5.600 mẫu, thời gian 437 s. Đọc và kiểm
hash WAV chiếm 367 s, decode 15 s, encoder và pooling 17 s. Hai epoch của
head trên cache chạy 0,64 s, đo riêng khỏi trích đặc trưng, validation và
ghi checkpoint. Nếu giữ tốc độ này, riêng bước trích 35.000 mẫu train
tốn khoảng 45,5 phút. Chuẩn bị audio full, đánh giá và export tính riêng.

Fine-tuned raw p50/p95 trên GPU là 19,7/25,2 ms. Container Modal CPU 2
threads nạp checkpoint khoảng 2,73 giây, raw p50/p95 là 853/1.326 ms trên
12 mẫu. Bản đã tải về được đối chiếu SHA-256 và nạp thử thành công trên Mac M1.
Checkpoint tốt nhất và latest có cùng SHA-256:
`b125fe3b14de8db4eb393bdbe8f91df1f1344e32545272e3d473b1b44ab251b2`.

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
[gpu-upgrade]: https://modal.com/docs/guide/gpu#automatic-upgrades-to-h200s
