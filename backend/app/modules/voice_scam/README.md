# Voice — Ishiki Compact local demo và baseline

## Demo hiện hành trên Windows — Ishiki pilot 8k

Theo yêu cầu demo ngày 13/12/2026, runtime đã hỗ trợ **Ishiki Compact 86.8M** với
backbone đóng băng và classification head đã học trên pilot. Đây là đánh giá thử nghiệm,
không xác thực danh tính, không trả xác suất giọng giả. Baseline AASIST-L vẫn được giữ
để tương thích; cấu hình local của Nghĩa chọn Ishiki, không chạy AASIST-L cho request này.

Trong `.env` tại repo root đặt `VOICE_MODEL_ID=ishiki-deepfake-0.5-compact` rồi restart API.
Không commit `.env` hoặc các artifact dưới `docs-nghia/`. Các đường dẫn mặc định:

| Thành phần | Đường dẫn từ repo root |
| --- | --- |
| Backbone Compact | `docs-nghia/models/ishiki/model.safetensors` |
| Config backbone | `docs-nghia/models/ishiki/source/config.json` |
| Head + metadata | `docs-nghia/voice-data/ishiki/pilot-h100-v1/best_checkpoint/` |
| Threshold calibration | `docs-nghia/voice-data/ishiki/pilot-h100-v1/threshold.json` |

Có thể đổi bằng cấu hình server `VOICE_ISHIKI_CHECKPOINT`, `VOICE_ISHIKI_CONFIG`,
`VOICE_ISHIKI_RUN_DIR`. Worker kiểm revision, SHA-256 backbone/config/head/metadata/ngưỡng
và reload probe; sai hash thì từ chối. Không tải model hoặc thực thi mã tải về khi inference.
Máy mới phải nhận đủ artifact đúng hash; chỉ pull source chưa đủ để chạy model.

Đóng gói/chuyển máy, cài worker Windows và demo đầy đủ các kênh:
[hướng dẫn demo chung](../../../../docs/DEMO_GUIDE.md).

Worker dùng môi trường riêng `backend/app/modules/voice_scam/.venv` có Torch CPU, NumPy
và `safetensors==0.8.0` (xem `requirements-local.txt`); không cài Torch vào backend venv.
FFmpeg phải có trong PATH. Từ hai terminal PowerShell:

```powershell
# Terminal 1, từ repo root; không chạy thêm nếu cổng 8000 đang có API đúng phiên bản.
cd backend
.venv/Scripts/python.exe -B -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

```powershell
# Terminal 2, từ repo root
cd frontend/web
npm run dev -- --host 127.0.0.1
```

Mở `http://127.0.0.1:5173/#/voice`, kéo thả hoặc chọn WAV/MP3 (2–60 giây, tối đa
10 MB), nghe lại rồi bấm **Kiểm tra giọng nói**. Màn hình có animation khi phân tích và
nút Hủy; không hiển thị phần trăm tiến độ giả. Kết quả tách hai phần:

- **Âm thanh:** dấu hiệu giả giọng theo Ishiki pilot, tên model và thời lượng đã xét.
  Điểm thô/ngưỡng và giới hạn nằm trong **Chi tiết kết quả**, mặc định thu gọn.
- **Nội dung lời nói:** transcript và cảnh báo nội dung nếu có. Ô **Gửi bản ghi tới
  Gemini để phân tích nội dung** mặc định tắt; chỉ gửi audio khi người dùng tích và server
  cho phép. Chọn tệp khác hoặc xóa tệp sẽ bỏ consent của tệp trước.

Trên máy Nghĩa đã tải 6 mẫu có nhãn vào `docs-nghia/voice-data/demo/`:
`bonafide_01.wav` đến `bonafide_03.wav`, `voice_conversion_01.wav` đến
`voice_conversion_03.wav`. `demo_manifest.json` giữ source revision, sample ID, nhãn và
SHA-256 đã đối chiếu. Chọn 3 mẫu đầu mỗi lớp theo sample ID trong pilot evaluation,
thời lượng 3–8 giây, không lọc theo điểm model. Đây là mẫu development để demo đường
chạy, không phải benchmark độc lập hoặc final test; không dùng 6 mẫu để công bố accuracy.
Audio/manifest riêng không nằm trong Git; máy khác phải nhận dữ liệu qua kênh được phép.

Đã chạy inference thật CPU Windows và HTTP integration, khoảng 8–9 giây/request ở máy
kiểm thử, gồm decode và khởi động worker. Chỉ xét **4,0375 giây đầu**, repeat-pad đoạn ngắn;
toàn bộ file vẫn phải qua validation/quality gate. CPU FP32 khác số học GPU benchmark;
chưa đo lại chất lượng toàn cohort trên CPU. Pilot còn yếu với MP3/kênh điện thoại.

Kết quả trả `SCORED_PILOT`, `authenticity=UNKNOWN`, `vietnamese_validated=false` và
`pilot_detection`; không tự biến thành kết luận SAFE. Chi tiết contract xem [API.md](API.md).
Đợt bàn giao portable ngày 13/12: **374 test backend Voice/shared HTTP đạt, 5 skip**
(hai quyền symlink Windows, ba thiếu môi trường NumPy/training trong backend venv).
Đây không phải bằng chứng các test skip đã đạt. Frontend checkpoint `825269d`:
**96 test / 5 file** và build TypeScript/Vite đạt. Lệnh backend từ `backend/`:

```powershell
.venv/Scripts/python.exe -B -m pytest app/modules/voice_scam/tests tests/test_http.py tests/test_http_job.py -q
```

Frontend từ `frontend/web/`: `npm test -- --run`, rồi `npm run build`.
Upload HTTP thật trước đó trả 200/REAL: mẫu bonafide 8,03 giây, mẫu voice conversion
8,22 giây. Browser Chromium tự động trong đợt UI mới cũng gửi file qua API thật:
`bonafide_01.wav` trả `BONAFIDE_LIKE`, `voice_conversion_01.wav` trả `SPOOF_LIKE`,
đều `SCORED_PILOT`, khoảng 2–3 giây mỗi lượt tại máy kiểm thử. Đây là smoke latency,
không phải p95 hoặc độ chính xác trên dữ liệu độc lập. Gemini ASR live chưa kiểm lại
trong đợt UI; test consent chủ động chặn request trước khi gửi audio ra ngoài.
Browser smoke còn kiểm file sai định dạng, loading/Hủy, consent mặc định tắt và reset
khi đổi tệp, chi tiết đóng sẵn, viewport điện thoại 390 × 844 không tràn ngang và không
có lỗi JavaScript. Bằng chứng riêng: `docs-nghia/voice-data/demo/ui-smoke-report.json`.
Kiểm tiếp 4 file còn lại bằng HTTP local: đều 200/REAL/SCORED_PILOT; có một false
positive ở `bonafide_02.wav`. Giữ nguyên cả 6 mẫu và kết quả trong
`additional-demo-results.json`; không suy ra accuracy từ demo nhỏ này.

Khi full checkpoint hoàn thành: tải vào vị trí riêng, kiểm hash/revision/preprocessing và
threshold đi cùng checkpoint, kiểm regression rồi cập nhật manifest deployment trong
`assets.py` cùng metadata hợp lệ. Không thay riêng file weights hoặc dùng threshold pilot
cho full model. Giữ bản pilot đang chạy đến khi bản mới vượt kiểm tra; không chờ full để demo.

## Baseline AASIST-L — lịch sử và cách chạy riêng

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

## Cài và chạy trên Windows x64

Cần backend Foundation, Python 3.12 x64, `uv`, `curl.exe` và FFmpeg trong PATH.
Từ `backend/`, mở PowerShell và cài vào môi trường riêng của worker:

```powershell
uv venv --python .venv/Scripts/python.exe app/modules/voice_scam/.venv
$voicePython = 'app/modules/voice_scam/.venv/Scripts/python.exe'
$torchWheel = 'https://download-r2.pytorch.org/whl/cpu/torch-2.11.0%2Bcpu-cp312-cp312-win_amd64.whl#sha256=1abeaa46fa7532ed35ed79146f4de5d7a9d4b30462c98052ea4ddfe781ea3eca'
uv pip install --python $voicePython --default-index https://pypi.org/simple "torch @ $torchWheel" 'numpy==2.5.5' 'pytest==9.2.0'
& $voicePython -B -m app.modules.voice_scam.assets
& $voicePython -B -m pytest -q app/modules/voice_scam/tests/test_model_local.py
& $voicePython -B -m app.modules.voice_scam.local 'D:\path\recording.wav'
```

Lệnh trên dùng wheel CPU chính thức có SHA-256 cố định cho Windows x64/Python 3.12;
NumPy và pytest có pin phiên bản, dependency bắc cầu do uv giải từ PyPI. Khóa hash
macOS vẫn dành riêng cho macOS. Bước `assets` là tải thủ công AASIST-L baseline.
Trên Windows amd64/Python 3.12.6, bộ test model thật đã nạp checkpoint đã kiểm SHA-256,
giải mã WAV, chạy CPU cho điểm hữu hạn và kiểm transform codec. Tập này không đo độ chính
xác tiếng Việt.

`.gitattributes` trong module giữ nguyên byte đã pin. `vendor/aasist.py`, `vendor/LICENSE`,
`vendor/NOTICE` gốc dùng LF và `aasist_l.json` gốc dùng CRLF. Nếu checkout trước bản sửa
báo `MODEL_CHECKSUM_MISMATCH`, từ repo root chạy `git ls-files --eol -- backend/app/modules/voice_scam/`.
Sau khi xác nhận các asset có hash sai chỉ do chuyển xuống dòng và không có chỉnh sửa
cần giữ, khôi phục đúng các file đó từ index bằng `git restore --worktree -- <đường-dẫn>`.

Từ `backend/`, chạy `uv run --frozen uvicorn app.main:app --host 127.0.0.1 --port 8000`.
Trên Windows dùng một worker và bỏ `--reload` để Uvicorn dùng Proactor event loop có hỗ trợ
subprocess. Backend không import torch vào tiến trình API. Bước kiểm tra âm thanh tối đa 18
giây, decoder tối đa 15 giây, acoustic worker tối đa 25 giây và cả request tối đa 60 giây.
Khi timeout/hủy, Windows thu hồi cây tiến trình qua Job Object, macOS/Linux qua process group,
sau đó request dọn tệp tạm.

## Luồng và file

Upload → validation chung/handle private → kiểm tra decode WAV/MP3, thời lượng, âm lượng và
clipping bằng FFmpeg, độc lập với checkpoint. Audio im lặng hoặc không đạt gate dừng ở đây.
Âm lượng đủ chỉ cho thấy có tín hiệu. Sau gate, acoustic worker đọc lại tệp đã xác thực và
dùng tiền xử lý của model đang chọn. AASIST-L dùng mono 16 kHz, cửa sổ 64.600 samples và trả
logit với timestamp.

Song song, nếu request có `external_ai` và server cho phép, provider Gemini chung chép lời
với `has_speech`. Scam Assistant dùng transcript để tìm dấu hiệu lừa đảo. Audio chưa che
hết PII. Acoustic lỗi vẫn có thể trả cảnh báo nội dung, ASR lỗi vẫn giữ quan sát âm thanh.
Model giọng không gọi module khác, không có SDK client/DB/server riêng. Shared provider giữ
budget tối đa 3 calls kể cả retry; bình thường ASR + semantic dùng 2 calls.

| File | Vai trò |
| --- | --- |
| `vendor/aasist.py`, LICENSE, NOTICE | Kiến trúc upstream MIT giữ nguyên byte; không phải code detector tự viết |
| `model_manifest.json`, `aasist_l.json`, `assets.py` | Metadata riêng theo model, chọn model từ cấu hình server, commit/SHA-256 và tải baseline chủ động |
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

## Chọn model và bàn giao checkpoint

Backend chọn model theo biến môi trường của **tiến trình server** `VOICE_MODEL_ID`, mặc định
`aasist-l`. Ví dụ PowerShell: `$env:VOICE_MODEL_ID = 'aasist-l'` rồi chạy backend. Các ID
`ishiki-deepfake-0.5-compact`, `tamarillo-voice-deepfake-guard` và `w2v2-aasist` đang chờ
adapter đã review. Chọn một ID đang chờ trả `MODEL_ADAPTER_UNAVAILABLE`; ID ngoài danh
sách trả `MODEL_SELECTION_INVALID`. Registry trong `assets.py` gắn từng ID đã triển khai
với adapter cục bộ và manifest. Hệ thống chỉ chấm bằng model được cấu hình khi adapter
của model đó đã có và checkpoint khớp hash.

Response `NEED_REVIEW` có thể vẫn mang metadata mặc định của AASIST-L để tương thích API.
Khi lỗi chọn model, `segments` rỗng và `acoustic_summary` là `null`; chưa có kết quả inference.

Các nhóm training bàn giao một gói gồm checkpoint suy luận, manifest JSON theo
[`model_manifest.json`](model_manifest.json), và báo cáo đánh giá theo [BENCHMARK.md](BENCHMARK.md).
Để ghép được, manifest và báo cáo cần có:

| Mục | Nội dung bắt buộc |
| --- | --- |
| Danh tính | `manifest_version`, `model_id`, tên model, nguồn bất biến/revision của kiến trúc và checkpoint, license và quyền phân phối checkpoint/dữ liệu, version Python và dependency suy luận. |
| Artifact | Đường dẫn **tương đối** dưới `.models/`, format tường minh, kích thước và SHA-256 của checkpoint và mọi asset model cần. Ưu tiên Safetensors hoặc state dict chỉ trọng số nạp với `weights_only=True`; nếu export format khác, bàn giao loader và giới hạn đã review. |
| Tiền xử lý | Sample rate, số kênh, scale/normalize, độ dài/stride cửa sổ hoặc quy tắc toàn file, padding/truncation. Nếu có feature extractor, pin cả code/config/weights. |
| Điểm thô | Tên score, thứ tự nhãn nếu có, chiều tăng/giảm tương ứng spoof, cách tổng hợp nhiều cửa sổ và cách xử lý đầu ra không hữu hạn. |
| Calibration | `status=unvalidated` và `threshold=null` khi chưa có bằng chứng. Khi có, ghi ngưỡng và chiều so sánh, phương pháp chọn ngưỡng, revision/fingerprint của split calibration, evaluation tách người nói và điều kiện codec. Không gắn ngưỡng AASIST-L vào model mới. |
| Smoke tái lập | Lệnh CPU offline, `[model_id, revision, SHA-256]` kỳ vọng, một fixture tổng hợp hợp lệ và output thô kỳ vọng trong dung sai, latency và peak RSS nếu đo được. |

Khi model thắng đã có artifact, thêm adapter đã review vào registry và đặt checkpoint local
theo manifest (ngoài Git). Adapter dùng format/preprocessing/score riêng, nhận file đã
qua boundary và trả JSON có danh tính model, trạng thái, thời lượng và quan sát hữu hạn
trong timeout hiện có. `VoiceReport` và UI hiện đọc chặt phần chẩn đoán AASIST-L; khi thêm
model, phải thống nhất bổ sung schema/output theo score thật của nó. Không gán điểm scalar
của model khác thành cặp logit AASIST-L. Bật ID sau khi test checksum, worker CPU,
failure/recovery và API qua model mới. Inference đọc asset local do người vận hành cài.

## Trạng thái và dữ liệu Việt

**NK-V01 có runtime/API, NK-V02 đã chạy pilot nhưng chưa đạt chất lượng.** Model gốc huấn
luyện trên ASVspoof 2019 LA, chưa fine-tune trên giọng Việt. `authenticity=UNKNOWN`,
`vietnamese_validated=false`; score không phải xác suất; toàn bộ audio không được SAFE.
Nhận ra một bản TTS tiếng Việt không chứng minh chống voice-cloning mới tốt. Không phát hiện
mọi replay, partial spoof, danh tính người nói hoặc lừa đảo chỉ từ waveform. Không có video.

Nguồn hiện hành: [VSASV của HuSTeP](https://huggingface.co/datasets/hustep-lab/VSASV-Dataset)
(CC BY-NC 4.0, gated; tác giả thông báo một phần dữ liệu thiếu).
**Đã hủy kế hoạch SEA-Spoof** theo quyết định team. Bộ dữ liệu chung cho Ishiki Compact,
DF Arena 1B, Tamarillo Base và `mo-thecreator/Deepfake-audio-detection` dùng cùng
revision/manifest/protocol; **mỗi thành viên có Modal account, Secret, credit và Volume riêng**.
AASIST-L chỉ là baseline, không fine-tune. Kế hoạch hiện hành: pilot 8.000 trong development,
full candidate 50.000. Thành viên chạy `git pull origin main` từ root repo, rồi làm theo
[lệnh Windows cho CPU, GPU smoke, artifact và benchmark](BENCHMARK.md#7-vsasv-protocol-v2-bốn-account-modal-độc-lập).
Có thể bắt đầu adapter và smoke ngay. Huấn luyện pilot chỉ dùng manifest `VERIFIED` cùng SHA-256
do owner bàn giao qua kênh riêng. Full 50.000 hiện chỉ có kế hoạch chọn metadata.
Pilot tách speaker, giữ ngưỡng calibration cho evaluation, đo EER/FPR/FNR và stress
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

### Kết quả FIX-01–05 trên Windows x64

Từ `backend/`:

```powershell
.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider app/modules/voice_scam tests/test_http.py tests/integration/test_shared_boundary.py tests/security/test_upload_files.py app/services/ai_provider/test_provider.py -q
app/modules/voice_scam/.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider app/modules/voice_scam/tests/test_model_local.py -q
```

- Regression đạt 237 test và 59 subtest. Hai ca tạo symlink bị skip do quyền Windows.
  Ca thu thập suite model tùy chọn chạy riêng bằng Python của Voice, đạt 8/8 với checkpoint thật.
- Native Uvicorn một worker trả HTTP 200 và `SCORED_UNVALIDATED` trong 14,94 giây cho một
  WAV tổng hợp 3 giây. FastAPI TestClient cũng chạy inference thật với WAV và MP3. Đây là
  thời gian smoke test trên máy hiện tại, chưa phải benchmark latency.
- Ca consent, lỗi ASR và khôi phục cảnh báo nội dung dùng provider giả lập. Chưa chạy Gemini
  live hoặc regression macOS/Linux trong đợt này. Xem [API.md](API.md) để gửi request mẫu.

- **Vì sao chưa trả % giọng giả?** Logit chưa hiệu chỉnh theo phân phối giọng Việt; cần tập
  calibration và evaluation tách người nói, không thể diễn giải softmax thành độ đúng.
- **Giọng model đánh là bonafide có an toàn không?** Không. Người thật vẫn lừa đảo, detector
  có thể bỏ sót giọng giả; cảnh báo lời nói và xác thực âm thanh là hai nhánh riêng.
- **Vì sao không dùng nguyên repo CUDA?** Mac không có CUDA; dùng kiến trúc/trọng số MIT được
  pin, wrapper CPU/MPS riêng và test thực tế. Không sửa score/risk để demo đẹp hơn.
