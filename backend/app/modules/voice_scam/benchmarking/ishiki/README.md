# Ishiki Compact — VSASV pilot riêng của Trung Nghĩa

Đây là pipeline nghiên cứu; chưa thay detector của backend production. Chạy từ root repo.
Không tải Full 318M, distilled dataset, hoặc thực thi Hugging Face remote code.

## Model và cách học

- Repository: `ishiki-labs/ishiki-deepfake-0.5`, license MIT theo model card.
- Revision: `e318dc00cb9f4595dc688e54b1d276eee927bc79`.
- Compact checkpoint: `model.safetensors`, 353.566.128 byte.
- SHA-256: `842bec5f849c44709c1937be8b89b243722adbd45409a7246424b44a0db6ece6`.
- Config SHA-256: `647affb7ef7a0818a9e330a278824d6f02b5eb5dc2b1bfdfd70785a379c6f74c`.
- Compact encoder/backend có 86.749.578 tham số; tổng tensor parameter được đăng ký là
  88.373.434 khi tính cả auxiliary head upstream. Không dùng số tham số làm metric chất lượng.

Adapter tái sử dụng phần tensor đã đọc từ upstream, giữ hash nguồn và thông báo license
trong `_runtime.py`. Nó đóng băng model, trích 14 thành phần trước routing, rồi học một
linear head `14 -> 1` gồm **15 tham số**. Đây là frozen-feature/head-only adaptation,
**không phải fine-tune toàn bộ backbone hoặc nguyên auxiliary head của upstream**.
Smoke kiểm autograd/optimizer của head, model gốc không đổi, feature deterministic và
cached routing bằng direct routing. Khả năng thích nghi có thể hạn chế; validation quyết định
dùng head mới hay giữ pretrained baseline. Không giả vờ đã đạt chất lượng giọng Việt.

Input mono được resample polyphase về 16 kHz, lấy 64.600 mẫu đầu, tile nếu ngắn hơn.
Peak normalization floor 0,15 nằm trong runtime upstream. Transformer/bridge dùng FP16
autocast trên CUDA; đường khác giữ FP32. Score cao hơn nghĩa là nhiều bằng chứng spoof,
không phải xác suất đã calibration.

## Dataset và tính độc lập

Dùng canonical `dataset_manifest.jsonl` + `dataset_info.json` đã VERIFIED trên **Volume riêng**.
Tên mặc định `shipcode-vsasv-shared` là tên lịch sử của Volume tài khoản Nghĩa; các thành viên
dùng Volume/account riêng, không phụ thuộc Volume này.

- VSASV revision: `92de668616780ed4f3d7f58a82262f82b56b4557`.
- Manifest SHA-256: `970025d1dcbfeb392689dea6b8fd3ec0fd827f2ce24433e351b0fb69fe539093`.
- Pilot: train 5.600, validation 800, calibration 400, pilot evaluation 1.200.
- Epoch/route chọn bằng validation AUC; threshold chọn trên calibration/raw với evaluator chung.
- Pilot evaluation nằm trong development; không dùng final test để chọn model/ngưỡng.
- Candidate 50k gốc giữ nguyên. `full-v3/` thay mẫu lỗi có kiểm chứng theo seed, cùng split/nhãn,
  giữ pilot bất biến. Chỉ `VERIFIED_FULL` sau validation đủ audio mới được dùng cho full training.
- Speaker/hash leakage được kiểm; quan hệ recording gốc giữa các speaker chưa xác minh.

## Chạy và theo dõi

Modal SDK dùng khi kiểm chứng: 1.7.0. Image Python 3.12, Torch 2.11.0+cu128,
NumPy 2.5.5, SciPy 1.16.3, Safetensors 0.5.3, huggingface-hub 0.36.0 và FFmpeg.
Model public được tải bằng CPU với revision/hash cố định; inference không tự tải lại.

```powershell
$env:VSASV_VOLUME_NAME = 'shipcode-vsasv-shared'
modal run --detach --profile trungnghia1862 `
  backend/app/modules/voice_scam/benchmarking/ishiki/modal_app.py::orchestrate `
  --run-id pilot-v1 --spent-usd 2.60

modal app list --profile trungnghia1862 --json
modal app logs <APP_ID> --profile trungnghia1862
modal volume ls shipcode-vsasv-shared /artifacts/ishiki/pilot-v1 --json
```

Lấy App ID từ lần submit thực tế. `--spent-usd` là mức đã sử dụng trước run, cần cập nhật
từ billing hiện tại; không phải số dư được SDK bảo đảm. Budget 30 USD, reserve 5 USD,
reservation cho run tối đa 10 USD; deadline mặc định 05:30 13/12/2026 giờ Việt Nam.
Mỗi stage tối đa ba attempts, chỉ một L4 container. CPU nonpreemptible bị tính 3 lần
CPU/RAM; GPU không dùng tùy chọn này. Timeout giới hạn chi phí, không bảo đảm credit còn lại.

Controller pilot lịch sử tự spawn và đợi các stage: CPU chuẩn bị -> L4 smoke + frozen features
-> CPU train 2 epoch -> calibration/benchmark/export -> CPU process mới reload checkpoint.
Head nhỏ được train trên CPU để không giữ GPU cho phép tính 15 tham số.
GPU được giải phóng sau extraction. App đã submit và app còn sống là hai trạng thái khác nhau;
xem `controller.json`/`progress.json`, không suy ra thành công từ tên app.

### Pipeline H100 hiện hành

Full run hỗ trợ **2–3 H100 trích đặc trưng song song**. Mỗi CPU worker chuẩn bị một phần
audio theo phép chia xen kẽ xác định, giữ nguyên manifest và preprocessing. Phần nào xong
thì controller gọi H100 cho phần đó ngay; không giữ GPU chờ CPU. Các worker ghi thư mục
riêng. Chỉ sau khi đủ cả cohort, controller kiểm checksum, ID không trùng/thiếu, nguồn audio
và thứ tự chuẩn rồi ghép features; một H100 tiếp tục train head, calibration, benchmark và export.
Không nhân ba lượt huấn luyện trên cùng dữ liệu hoặc dùng test để chọn model.

```powershell
$env:PYTHONPATH = 'D:\hackathon\backend'
modal run --detach --profile trungnghia1862 `
  -m app.modules.voice_scam.benchmarking.ishiki.full_run::parallel `
  --run-id <RUN_ID_MOI> --workers 3
```

Chỉ submit sau khi kiểm kê job và xác nhận không có pipeline full khác hoạt động. CLI kiểm
đúng workspace, lấy tổng gross metered cost (compute, Volume, egress) và chỉ nhận snapshot
không quá 9 USD, cộng dự toán tối đa 16 USD cho run để giữ mục tiêu 25 USD. Snapshot không
phải số dư credit. Mỗi CPU part giới hạn 1 giờ, mỗi H100 part 30 phút, tối đa 3 container;
không retry tự động. Controller deadline 05:30 ngày 13/12/2026 UTC+7. Checkpoint feature mỗi
1.024 mẫu và cuối phần; model arithmetic và FP16 upstream không đổi. Poll hết thời gian
chờ được coi là PENDING; timeout thực sự của worker vẫn là lỗi.

Theo dõi `/artifacts/ishiki/<run-id>/parallel_controller.json` và
`/artifacts/ishiki/<run-id>-p0/` đến `-p2/` (`progress.json`, `gpu_report.json`).
Controller chạy detached và ghi call ID trước/sau spawn. Khi run lỗi, giữ artifacts và
đối chiếu các child call trước recovery; không submit lại run ID hoặc xóa cache mù.
Full 50k chỉ được chạy khi `full-v3/dataset_info.json` có `status=VERIFIED_FULL`.

Luồng một H100 bên dưới vẫn được giữ để dùng khi không cần chia extraction.

Pilot H100 tái sử dụng frozen features đã kiểm chứng; cập nhật head trên CUDA, tối đa ba epoch,
early stopping theo validation. Không trích lại feature L4 đã có. FP32 phù hợp head 15 tham số;
backbone giữ preprocessing/FP16 đã khóa, không tự chuyển BF16 làm lệch cache.

```powershell
$env:PYTHONPATH = 'D:\hackathon\backend'
modal run --detach --profile trungnghia1862 `
  -m app.modules.voice_scam.benchmarking.ishiki.full_run::full `
  --run-id full-v1 --dataset-app-id <CPU_DATASET_APP_DANG_CHAY>
```

Chỉ gọi sau khi xác minh chưa có controller tương ứng đang chạy. `--dataset-app-id` theo dõi
protocol đã commit của job CPU hiện có, không khởi động downloader thứ hai. Bỏ tùy chọn này
chỉ khi không có dataset job hoạt động; controller mới tự spawn một CPU materialization job.
Pilot `h100_report.json` hoàn thành được tái sử dụng, không train trùng. Controller chạy remote:
đợi pilot + full-v3 -> CPU preprocessing -> H100 frozen features + train head -> calibration,
benchmark, export -> process mới kiểm checkpoint. Full test chỉ được đánh giá sau chọn model
bằng validation và chọn ngưỡng bằng calibration; không dùng kết quả test để chạy tối ưu lại.

Billing được đọc trước mỗi paid stage. Container không có quyền billing có thể dùng snapshot
đã đọc thành công lúc submit, còn mới trong sáu giờ và compute không quá 1 USD. Snapshot sai,
cũ hoặc thiếu thì chặn stage mới. Không truyền account token vào container. Reservation cộng dồn
dưới 10 USD, thêm dự phòng 5 USD trên ngân sách 30 USD; đây là giới hạn dự toán, không phải
hard spending cap do Modal cung cấp. CPU full timeout hai giờ, H100 full 30 phút, retries=0;
controller dừng nhận stage không kịp deadline 05:30. Không giữ H100 khi chờ dataset.
`full_controller.json` lưu child call IDs và reservation trước spawn; `SUBMITTING` cần đối chiếu
thực tế trước recovery, không tự mở thêm job. Kết quả full nằm `/artifacts/ishiki/<run-id>/`.

## Resume và lấy kết quả

Output canonical: `/artifacts/ishiki/<run-id>/` trong Volume. `prepared.npy` và partial feature
cache được hash/fingerprint theo manifest, audio, model và adapter. Giữ nguyên source/config
khi resume cùng run ID. Nếu source thay đổi, phải đối chiếu fingerprint trước khi tái sử dụng;
không xóa cache để che mismatch. Không submit controller mới khi controller/call cũ còn chạy.

Submit lại cùng lệnh chỉ khi đã xác minh controller trước dừng. `controller.json` giữ child
call IDs để nối lại; lỗi `SUBMITTING` hoặc lock chưa giải phóng cần đối chiếu call thực tế,
không xóa lock mù. Thay code/config khi stage đã hoàn thành cần review provenance riêng.

```powershell
modal volume get shipcode-vsasv-shared /artifacts/ishiki/pilot-v1/benchmark_report.md `
  docs-nghia/voice-data/ishiki/pilot-v1/benchmark_report.md
modal volume get shipcode-vsasv-shared /artifacts/ishiki/pilot-v1/metrics.json `
  docs-nghia/voice-data/ishiki/pilot-v1/metrics.json
modal volume get shipcode-vsasv-shared /artifacts/ishiki/pilot-v1/best_checkpoint `
  docs-nghia/voice-data/ishiki/pilot-v1/best_checkpoint
modal app stop <APP_ID> --profile trungnghia1862
```

Download vào đúng thư mục canonical, kiểm hash trước khi thay bản local. Không commit weights,
raw audio, dataset manifests cá nhân, cache hoặc token. Output gồm best/latest checkpoint,
inference.py, preprocessing/threshold/metrics JSON, baseline/head predictions, training log,
benchmark report, requirements, config và progress/controller. Threshold chỉ hợp với đúng route
và checkpoint đã ghi. `verify_head()` kiểm reload ở process mới trước khi hoàn tất pilot.
Lấy từng artifact cần dùng; `prepared.npy` và feature caches lớn có thể giữ trên Volume.
Không tải cả thư mục run chỉ để xem metrics.

Latency GPU là **warm preprocessed batch**, chia thời gian batch theo số mẫu, không bao gồm
decode/resample. CPU head latency không đại diện CPU end-to-end. Số chưa đo giữ NOT_MEASURED.

## Tổng hợp team

```powershell
cd backend
.venv/Scripts/python.exe -m app.modules.voice_scam.benchmarking.aggregate_results `
  --manifest ../docs-nghia/voice-data/protocol/dataset_manifest.jsonl `
  --evaluation-scope pilot_development `
  --model ishiki=../docs-nghia/voice-data/ishiki/pilot-v1/predictions.jsonl `
  --output-dir ../docs-nghia/voice-data/comparison/pilot-v1
```

Truyền file baseline_predictions.jsonl nếu validation chọn baseline. Các slot chưa có score
giữ NOT_AVAILABLE. Không so latency khác scope/hardware hoặc chọn model bằng số tham số.
