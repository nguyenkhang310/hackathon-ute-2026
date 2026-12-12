# Voice — AASIST-L local thử nghiệm

Đợt NK-V02: đã đọc VietPrism và bổ sung công cụ benchmark/provenance, kiểm rò rỉ dữ liệu,
phân tích nhóm, kiểm stress codec và `acoustic_summary` trong runtime. Xem
[cách chạy benchmark](BENCHMARK.md) và [ý tưởng áp dụng/giới hạn paper](RESEARCH_NOTES.md).
Đã xác minh quyền/schema và chạy **171 mẫu VSASV thật** trong giới hạn đĩa. Kết quả
[pilot 12/12](VSASV_PILOT.md): raw bỏ sót 39/44 spoof và báo nhầm 3/48 mẫu thật ở tập
held-out; checkpoint hiện tại chưa đạt để kết luận giọng Việt thật/giả. Dữ liệu giữ 57.8 MB,
peak tạm 195.2 MB; không tải toàn corpus. Không tự triển khai threshold thử nghiệm.

Nguyên Khang mở lại theo yêu cầu người dùng 12/12/2026; không phục hồi code TK đã xóa.
Mục tiêu NK-V01: chạy model có trọng số trên Mac Apple Silicon RAM 8 GB, nối cùng backend,
tách âm thanh nghi tổng hợp khỏi nội dung lừa đảo. Native app do session khác làm.

## Cài và chạy trên Mac

Cần backend Foundation hiện có, Python 3.12 arm64, uv và FFmpeg trong PATH. Đã thử trên máy
arm64/RAM 8 GiB/macOS 26.3.1 hiện tại. Không yêu cầu CUDA, không thay backend/uv.lock.

Từ repo root:

```sh
uv venv --python backend/.venv/bin/python backend/app/modules/voice_scam/.venv
uv pip sync --python backend/app/modules/voice_scam/.venv/bin/python \
  --require-hashes backend/app/modules/voice_scam/requirements-macos.lock
cd backend
app/modules/voice_scam/.venv/bin/python -m app.modules.voice_scam.assets
app/modules/voice_scam/.venv/bin/python -m app.modules.voice_scam.local /duong-dan/ban-ghi.wav
```

Installer tải duy nhất trọng số AASIST-L 426.428 bytes từ commit gốc và kiểm SHA-256.
Inference không tải model/mã qua mạng. Model và venv bị gitignore, không push lên repo.
Khóa optional macOS gồm torch 2.11.0, NumPy 2.5.5 và dependency có hash; không coi lock này
là đã kiểm chứng trên Windows/Linux. Chạy CPU mặc định, 2 threads, một window mỗi lượt.
`--device mps` chỉ để thử tương thích; không mặc định tăng tốc vì lượt đầu chậm hơn CPU.

Chạy backend vẫn như trước: `cd backend && uv run --frozen uvicorn app.main:app --host 127.0.0.1 --port 8000`.
Backend gọi worker subprocess cùng source, không import torch vào tiến trình API. Worker
deadline 25 giây, decoder 15 giây, cả request 60 giây; hủy/chết thì thu hồi process và upload.

## Luồng và file

Upload → validation chung/handle private → worker FFmpeg giới hạn WAV/MP3 → mono 16 kHz →
gate độ dài/energy/clipping → window 64.600 samples → AASIST-L eval/inference_mode → logits
và timestamp. Im lặng/âm lượng thấp không gửi ASR. Energy không chứng minh có lời nói.

Nếu opt-in external_ai: provider Gemini chung chép lời có schema/has_speech → orchestration
gọi Scam Assistant hiện có → quote/rule/source và cảnh báo. Audio không được che PII toàn bộ.
Model giọng không gọi module khác, không có SDK client/DB/server riêng. Shared provider giữ
budget tối đa 3 calls kể cả retry; bình thường ASR + semantic dùng 2 calls.

| File | Vai trò |
| --- | --- |
| `vendor/aasist.py`, LICENSE, NOTICE | Kiến trúc upstream MIT giữ nguyên byte; không phải code detector tự viết |
| `model_manifest.json`, `aasist_l.json`, `assets.py` | Commit/SHA-256/config và tải model chủ động |
| `local.py` | CLI và CPU/MPS inference; bytes/decoder giới hạn, không network |
| `summary.py`, `benchmarking/` | Score cả file theo thời lượng, protocol/metric/strata và tải snapshot có giới hạn |
| `requirements-local.txt`, `requirements-macos.lock` | Optional model dependencies, không chạm lock chung |
| `contracts.py`, `worker.py` | Output có kiểm enum/số hữu hạn/timestamp; process timeout/cancel, không truyền key vào worker |
| `API.md` | Contract và hướng dẫn session app |
| `tests/` | Validation, consent, quality, model thật, cleanup, timeout và hồi quy |

Phần nối tối thiểu nằm trong api/analysis.py, voice_slots của main.py, schemas/http.py và
services/analysis.py. Tái sử dụng ASR/validation do Nghĩa đã cung cấp trong provider chung;
không tạo adapter SDK khác. Không đổi Job/Phishing/database/global hard rules. ModuleResult
content vẫn là Scam Assistant; âm thanh có section voice_assessment riêng, không giả evidence.

ASR cần cả `audio_processing=external_ai` của request và `ALLOW_EXTERNAL_MEDIA=true` phía
server. Thiếu một trong hai vẫn chỉ chấm local; không bật lại quyền server từ client.
Audio prototype chưa ghép persistence hoặc Phishing cho URL trong transcript; trả limitation.

## Trạng thái và dữ liệu Việt

**NK-V01 có runtime/API, NK-V02 đã chạy pilot nhưng chưa đạt chất lượng.** Model gốc huấn
luyện trên ASVspoof 2019 LA, chưa fine-tune trên giọng Việt. `authenticity=UNKNOWN`,
`vietnamese_validated=false`; score không phải xác suất; toàn bộ audio không được SAFE.
Nhận ra một bản TTS tiếng Việt không chứng minh chống voice-cloning mới tốt. Không phát hiện
mọi replay, partial spoof, danh tính người nói hoặc lừa đảo chỉ từ waveform. Không có video.

Nguồn ưu tiên NK-V02: [VSASV của HuSTeP](https://huggingface.co/datasets/hustep-lab/VSASV-Dataset)
(CC BY-NC 4.0, gated; tác giả thông báo một phần dữ liệu thiếu) và
[SEA-Spoof](https://huggingface.co/datasets/Jack-ppkdczgx/SEA-Spoof) có tiếng Việt nhưng yêu cầu
duyệt nghiên cứu phi thương mại. Đã dùng token được cấp quyền để lấy subset VSASV; chưa tải
SEA-Spoof. Pilot tách speaker, giữ ngưỡng calibration cho evaluation, đo EER/FPR/FNR và stress
codec. Metadata dialect/generator/recording/transcript-pair còn thiếu; không tự đoán. Đây là
custom split từ bản train, không phải official test; xem VSASV_PILOT.md trước khi demo.

## Nguồn và giấy phép

- [NAVER AASIST](https://github.com/clovaai/aasist), commit
  `a04c9863f63d44471dde8a6abcb3b082b07cd1d1`, MIT; license/notice giữ ở vendor.
- Kiến trúc/config không đổi; adapter mới bỏ ràng buộc CUDA trong entrypoint upstream, chỉ
  nạp state_dict với weights_only=True và checksum đúng. Luồng dài dùng nhiều window, khác
  protocol một crop upstream nên không dùng số EER upstream làm metric của sản phẩm.
- Lớp 0 spoof, lớp 1 bonafide. Model preference là so logits, chưa calibrated. Khung ngắn
  repeat-pad theo data_utils của upstream; không suy diễn localization forensic.
- Demo TTS Linh tự soạn và benchmark subset VSASV có nhãn/quyền truy cập, theo điều kiện
  phi thương mại của nguồn. Không dùng cuộc gọi người dùng, không clone danh tính, không đưa
  audio hoặc metadata nhận diện từng mẫu vào Git.

## Kiểm thử và phản biện

Backend thông thường: `cd backend && uv run --frozen pytest -q`. Optional model tests tách riêng:

```sh
cd backend
uv pip install --python app/modules/voice_scam/.venv/bin/python pytest==9.2.0
app/modules/voice_scam/.venv/bin/python -m pytest -q app/modules/voice_scam/tests/test_model_local.py
```

Kết quả/lệnh thực tế và giới hạn ghi tại status NK; xem API.md để test request. Mẫu docs là
fixture, không thay thế bằng chứng gọi Gemini/model thật.

- **Vì sao chưa trả % giọng giả?** Logit chưa hiệu chỉnh theo phân phối giọng Việt; cần tập
  calibration và evaluation tách người nói, không thể diễn giải softmax thành độ đúng.
- **Giọng model đánh là bonafide có an toàn không?** Không. Người thật vẫn lừa đảo, detector
  có thể bỏ sót giọng giả; cảnh báo lời nói và xác thực âm thanh là hai nhánh riêng.
- **Vì sao không dùng nguyên repo CUDA?** Mac không có CUDA; dùng kiến trúc/trọng số MIT được
  pin, wrapper CPU/MPS riêng và test thực tế. Không sửa score/risk để demo đẹp hơn.
