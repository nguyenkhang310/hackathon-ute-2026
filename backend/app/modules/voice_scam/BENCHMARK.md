# Benchmark local — VSASV và protocol NK-V02

Xem [RESEARCH_NOTES.md](RESEARCH_NOTES.md) để biết ý tưởng paper được áp dụng và giới hạn.
Đã chạy pilot thật: xem [kết quả và giới hạn](VSASV_PILOT.md). Raw bỏ sót 39/44 spoof,
báo nhầm 3/48 thật; checkpoint chưa đạt cho kết luận giọng Việt thật/giả. Các fixture chỉ kiểm
công cụ, không dùng làm metric sản phẩm.

## Pilot tiết kiệm đĩa đã chạy

Đã xác minh quyền tải bằng token và HTTP 206 tại revision
`92de668616780ed4f3d7f58a82262f82b56b4557`. Dataset card có 220.963 rows, khoảng 69 GB nén,
215 GB giải mã; **không tải/materialize toàn bộ**. Importer mới đặt trần 256 MiB dữ liệu trên
đĩa, giữ tối đa 64 MiB audio và một shard tạm tối đa 160 MiB, xóa shard tạm sau mỗi lượt.
Không xóa PDF/user audio hoặc file app. Cần đọc snapshot metadata trước, không chấp nhận
snapshot revision chưa review.

Schema nguồn đã đọc: `file` là đường dẫn mẫu, **`label` là ID người nói**, `utt_type` là
`bonafide|voice_conversion|adversarial_attack`; `audio` là struct array float64/sampling_rate,
không phải bytes WAV. Không dùng cột label làm nhãn thật/giả. Importer kiểm nhãn khớp prefix
file, giữ nguyên utterance 2–15 giây, lưu float32 WAV (không int16-quantize/clip/normalize).

```sh
# Từ repo root: optional worker env riêng, không thay backend/uv.lock.
uv pip sync --python backend/app/modules/voice_scam/.venv/bin/python --require-hashes \
  backend/app/modules/voice_scam/requirements-benchmark-macos.lock
cd backend
app/modules/voice_scam/.venv/bin/python -m app.modules.voice_scam.benchmarking.import_vsasv \
  --output app/modules/voice_scam/benchmark-data/vsasv-pilot-001 --per-class 48
app/modules/voice_scam/.venv/bin/python -m app.modules.voice_scam.benchmarking.evaluate \
  --manifest app/modules/voice_scam/benchmark-data/vsasv-pilot-001/manifest.csv \
  --audio-root app/modules/voice_scam/benchmark-data/vsasv-pilot-001 \
  --output app/modules/voice_scam/benchmark-output/vsasv-pilot-001 --stress
```

Các directory phải mới; pilot-001 đã dùng thì chọn suffix khác. Source selection cố định
8 shard dựa trên size/schema/type probes trước khi nhìn score. Sampling hash ID, cap người
nói/lớp, split hash speaker độc lập nội dung, có audit mẫu bị loại trước scoring. Per-class là
mục tiêu, không ép đủ bằng cách chọn mẫu theo kết quả. Pilot không phải phân bố toàn corpus.

Lượt đầu chuẩn bị **171 mẫu / 26 speaker IDs**, giữ 57.8 MB, peak dữ liệu tạm 195.2 MB.
Gồm calibration 48 bonafide/31 spoof, evaluation 48 bonafide/44 spoof. Các shard tải tuần tự
có tổng lưu lượng mạng lớn hơn dung lượng giữ trên đĩa; source_receipt ghi cả hai riêng.
Không tạo transcript-matched pairs hoặc dialect giả: nguồn thiếu các metadata đó. origin_id
dùng speaker proxy và ghi origin_scope rõ; không tuyên bố recording-disjoint. Đây là custom
speaker split từ official **train** release, không phải điểm leaderboard/official VLSP test.

## 1. Quyền dữ liệu và token

1. Đăng nhập và chấp nhận điều kiện tại [VSASV](https://huggingface.co/datasets/hustep-lab/VSASV-Dataset).
   Đây là dữ liệu CC BY-NC 4.0; tác giả ghi bản công bố thiếu một phần so với paper.
2. Tạo token quyền đọc phù hợp tại [HF tokens](https://huggingface.co/settings/tokens).
   Nếu fine-grained, cấp quyền đọc repo được phép, không cần write. Xem
   [tài liệu token](https://huggingface.co/docs/hub/security-tokens).
3. Đặt `HF_TOKEN` vào `.env` **root**, cùng nơi chứa GEMINI_API_KEY, không ở `.env.example`,
   frontend hoặc chat. Tool không tự bấm đồng ý, tạo tài khoản hoặc xin quyền hộ người dùng.

Probe từ backend (base .venv có httpx/dotenv, không cần torch):

```sh
cd backend
.venv/bin/python -m app.modules.voice_scam.benchmarking.vsasv
```

AUTH_REQUIRED: thiếu token; ACCESS_NOT_GRANTED: chưa có quyền; RATE_LIMITED: chờ theo nguồn,
không lặp vô hạn. METADATA_ONLY chỉ liệt kê snapshot, chưa chứng minh đọc/chấm audio.

Sau khi xem file thực tế, tải **một shard có tên chính xác từ listing**, không tải cả 69 GB:

```sh
.venv/bin/python -m app.modules.voice_scam.benchmarking.vsasv \
  --download-file data/TEN_SHARD_THUC_TE.parquet --max-mib 256
```

Tên trên là placeholder. Tool pin commit, cap byte, không ghi đè file, SHA-256 nếu nguồn có
LFS hash, receipt đi kèm; không giải nén/chạy mã từ dataset. Redirect CDN không nhận HF token.
Token không xuất hiện trong JSON hoặc error. Nếu shard quá lớn, dừng để chọn cách đọc subset
phù hợp; không tự gỡ giới hạn để tải hàng chục GB. Chỉ dựng importer sau khi xem schema và
protocol thực tế; không đoán cột label/speaker hoặc suy nhãn từ tên thư mục.

## 2. Manifest đã kiểm chứng

CSV UTF-8 cần các cột:

| Bắt buộc | Ý nghĩa |
| --- | --- |
| id, path | ID mẫu và đường dẫn WAV/MP3 tương đối dưới audio-root |
| label | Chỉ `bonafide` hoặc `spoof`, xác minh mapping gốc |
| split | `calibration` hoặc `evaluation`, không trộn người nói/nguồn |
| speaker_id, origin_id | ID nguồn có provenance; mọi biến thể của cùng bản gốc cùng nhóm |
| sha256 | Hash file, không tạo nhãn giả cho file chưa biết |
| dataset, revision | Corpus và revision thực tế, không gắn tên VSASV cho fixture |

Optional: pair_id, dialect, generator, code_switching (`yes/no/unknown`), similarity (0..1),
channel, official_split, attack_type, origin_scope. Không biết thì `unknown`; không nhờ Gemini đoán dialect/identity.
pair_id chỉ dùng khi thật–giả đã xác minh cùng speaker/nội dung/source; không tạo quan hệ giả.
Một pair phải nhất quán speaker_id/origin_id. Không dùng official test để calibration.

Một file/ID/hash không lặp; speaker/origin/pair không lọt qua hai split. Cả PCM sau decode
cũng được kiểm trùng: duplicate làm INTEGRITY_FAILED, không xuất metric đẹp từ phần còn lại.
Nếu hai corpus chứa cùng người nhưng ID khác, cần audit bổ sung; namespace không tự giải quyết
trùng danh tính. Không tuyên bố source-disjoint nếu metadata không xác minh được recording gốc.

## 3. Chạy benchmark local

Dùng optional model env đã cài trong README. Chạy một model CPU giữ trong RAM, từng file,
không gọi Gemini, không upload dữ liệu, không train/fine-tune. Chọn subset trước khi xem điểm.

```sh
cd backend
app/modules/voice_scam/.venv/bin/python -m app.modules.voice_scam.benchmarking.evaluate \
  --manifest app/modules/voice_scam/benchmark-data/manifest.csv \
  --audio-root app/modules/voice_scam/benchmark-data/audio \
  --output app/modules/voice_scam/benchmark-output/run-001 \
  --max-false-alarm 0.05 --stress
```

Đường dẫn ví dụ cần đổi theo manifest/audio-root thực tế; lệnh pilot-001 ở trên đã chạy.
Mỗi run dùng output mới để giữ evidence. Dataset/report local bị gitignore. Không đổi split để đạt
con số mong muốn. Hạn mức parser 5.000 file/4 MiB CSV; file dùng cùng 10 MiB/60s và quality
gate như runtime. Pilot nên bắt đầu vài trăm mẫu từ nhiều người nói/generator.

Trên Windows dùng optional Python `app/modules/voice_scam/.venv/Scripts/python.exe` và FFmpeg
trong PATH theo [README](README.md). `peak_rss_bytes` có thể là `null` nếu hệ điều hành không
cung cấp bộ đo RSS của benchmark. Chỉ so latency khi ghi cùng thiết bị, số threads và phạm vi đo.

## 4. Đọc kết quả

- `scores.json`: mọi mẫu/condition, điểm hoặc lỗi, metadata không chứa transcript/path/key.
- `report.json`: metric đầy đủ, provenance/hash implementation, model/dataset, coverage/lỗi.
- `report.md`: bản dễ đọc. Số liệu synthetic fixture không được dùng làm accuracy sản phẩm.

Primary condition là raw sau decode/resample chung, không denoise/loudness-enhance. Score
định trước: trung bình `(spoof_logit - bonafide_logit)` theo thời lượng gốc mỗi window, **cao
hơn là nghi spoof hơn**. Min/max/conflicting_segments chỉ diagnostic; không tự chọn cách
aggregate tốt nhất sau khi xem đáp án test.

Threshold được chọn trên calibration/raw để ưu tiên miss thấp trong giới hạn false alarm
đã chỉ định. **5% là target trên calibration, không phải cam kết FPR trên evaluation.** Threshold
khóa cho raw và hai stress phụ: lọc/resample mô phỏng telephone, MP3 64 kbps. Các điều kiện này
không tái tạo đầy đủ Zalo/Telegram/cuộc gọi thật và không tune threshold riêng theo nhãn test.

EER nội suy ROC có xử lý tie, AUC, confusion matrix, FPR/FNR, balanced accuracy; báo theo
dialect/code-switch/channel, generator (pool chung và matched subset), similarity nếu có,
paired ranking. Thiếu một lớp thì metric N/A; lỗi và coverage mỗi lớp vẫn giữ. Nhóm ít mẫu có
warning, không gọi là kết luận fairness chắc chắn. EER per-group chỉ là diagnostic, không
lấy threshold từ nhóm đó để công bố FPR đẹp.

AUC < .5 báo kiểm tra orientation/nhãn/domain shift, không đảo dấu tự động. Nếu calibration
thiếu một lớp hoặc không có held-out, báo INCOMPLETE_DATA và vẫn giữ scores/lỗi. Không có
model/decoder không được thành một score mặc định. Chấm warm có p50/p95 riêng, không gồm
decode/load và không được gọi là HTTP latency; model load và peak RSS ghi riêng.

## 5. Điều kiện chưa đủ để release

Tool luôn ghi PILOT_NOT_PRODUCTION_VALIDATION, không tự bật vietnamese_validated hoặc đổi
authenticity UNKNOWN. Cần review chất lượng/nguồn, cỡ mẫu, nhiễu/codec/generator chưa thấy,
CI theo người nói, kiểm định độc lập và ngưỡng nghiệp vụ trước khi nâng trạng thái. Benchmark
hiện chưa có bootstrap CI hoặc speaker verification; không suy điểm fake thành xác suất.

## 6. Kết quả cần kèm theo checkpoint mới

Dùng cùng tập evaluation tiếng Việt đã khóa để so sánh các ứng viên. Tách người nói và bản ghi
gốc giữa train, validation, calibration và evaluation theo metadata xác minh được. Báo revision
và fingerprint split, quyền dùng dữ liệu, số mẫu/người nói mỗi lớp, loại spoof, codec và giới hạn.
Định nghĩa score và chiều spoof trước khi xem nhãn evaluation. Khóa threshold từ calibration
rồi báo EER/AUC, confusion matrix, FPR/FNR và coverage theo từng lớp và điều kiện, kể cả ca
worker lỗi. Bổ sung CPU latency có cả cold start và warm run, thiết bị, threads và RAM nếu đo.

Các bước xử lý của model mới được ghi trong manifest của model đó. Báo cáo VSASV hiện có là
mốc chẩn đoán baseline sau khi đã xem kết quả. Khi chọn model từ một tập đã xem, cần một tập
evaluation độc lập mới để xác nhận lựa chọn. Format bàn giao model và ví dụ manifest ở
[Voice README](README.md#chọn-model-và-bàn-giao-checkpoint).

## 7. VSASV protocol v2: bốn account Modal độc lập

### Bắt đầu nhanh — shared infrastructure

Từ root repo, dùng Python 3.12 và Modal CLI `1.7.0` (đã smoke test):

```powershell
git pull --ff-only origin main
python -m pip install modal==1.7.0
modal setup
```

Tạo Secret cá nhân trong Modal Dashboard, chứa `HF_TOKEN` có quyền dataset; không gửi token
qua chat hoặc đặt token trong lệnh lưu history. Image CPU tự cài dependency khóa tại
`prepare_shared.py`: httpx 0.29.0, python-dotenv 1.2.4, pyarrow 26.0.1, numpy 2.5.5.
Không thay dependency/lock production. Evaluator dùng môi trường backend hiện có
(`uv sync --frozen --group dev` từ `backend/`); baseline cần optional Voice environment riêng.
Script chuẩn bị chỉ khai báo CPU; mỗi model tự cấu hình GPU/model dependencies sau.
Muốn dùng data trong GPU job riêng: mount `modal.Volume.from_name('<volume-cua-ban>')`
tại `/data`, đọc `/data/vsasv-shared-v1/`; reload trước khi đọc cập nhật và commit sau khi
ghi checkpoint. Không cần tài khoản hoặc Volume của Nghĩa.

### Pilot 8k đã khóa

Lượt CPU `ap-hKr6LgBgTOdk32L2gWmEEZ` hoàn tất 8.000 audio. Container khác,
`ap-twV0DjKUBh7rHPA8YxywfF`, đã dùng reader training đọc và kiểm hash đủ 8.000 mẫu.
Manifest SHA-256 hiện hành:
`970025d1dcbfeb392689dea6b8fd3ec0fd827f2ce24433e351b0fb69fe539093`.
Hai file canonical ở máy owner là `docs-nghia/voice-data/protocol/dataset_manifest.jsonl`
và `dataset_info.json`; chuyển riêng cho các thành viên có quyền dataset. File manifest
chứa 50.000 candidate metadata rows, trong đó đúng 8.000 rows có pilot membership đã VERIFIED.
`status=PROVISIONAL` tổng thể dành cho FULL chưa validate; `pilot_status=VERIFIED` cho pilot.
Reader chỉ lấy các rows thuộc pilot; FULL audio chưa được chạy.

| Pilot partition | Audio | Speaker | Bonafide | Spoof |
| --- | ---: | ---: | ---: | ---: |
| train | 5.600 | 341 | 2.800 | 2.800 |
| validation | 800 | 26 | 400 | 400 |
| calibration | 400 | 23 | 200 | 200 |
| evaluation | 1.200 | 32 | 600 | 600 |

Tổng 422 speaker, 10,35 giờ audio; 4.000 bonafide, 1.716 voice conversion,
1.716 adversarial attack và 568 replay. Giữ sample rate nguồn 16.000 hoặc 40.000 Hz.
Speaker/ID/hash isolation đã kiểm; quan hệ recording gốc còn NOT VERIFIED.
Smoke đã tái tạo trên Volume rỗng; full pilot đã đọc kiểm trong container khác trên Volume
owner. Chưa tái tải toàn bộ pilot trên một tài khoản khác. Mỗi member chạy replicate/verify
trên Volume riêng và đối chiếu cùng hash trước khi training.

Nhận hai file protocol qua kênh riêng; khi `pilot_status=PROVISIONAL` chỉ chuẩn bị adapter và smoke,
chưa train/evaluate chính thức. Tự chạy `protocol` cũng tạo candidate từ revision/seed cố định,
nhưng mọi người phải đối chiếu hash của owner trước khi dùng cùng cohort.

```powershell
$env:VSASV_VOLUME_NAME = '<volume-smoke-rieng>'
$env:VSASV_HF_SECRET = '<secret-cua-ban>'
$env:VSASV_PROTOCOL_DIR = '<thu-muc-hai-file-protocol>'
modal run backend/app/modules/voice_scam/benchmarking/prepare_shared.py --mode smoke --target 8
```

Smoke tải thật 8 mẫu đủ hai nhãn/bốn partition, kiểm source shard/WAV hash, parser và
resume không tải lại; lưu trong `vsasv-shared-v1/smoke/`. Đây là SMOKE_ONLY, không được gọi
là pilot chính thức. Nếu clip candidate không đạt quality gate, smoke fail rõ; owner phải
validate/reselect cohort, không tự bỏ kiểm tra audio. Dùng Volume smoke riêng mỗi protocol.

Đã thực thi trên Modal CPU, app `ap-ytuNcts9k5aq1Qcn9112mi`: 8 mẫu, 6 shard,
447.743.172 byte tải, resume 0 byte, `SMOKE_VERIFIED`. Manifest smoke SHA-256
`e19fdd7e1b7a4f152b00e477954f9f32a46b4d92106f53fec00b15fb602c44c7`.
Volume mới rỗng tái tạo đúng SHA-256 và 8 audio trong app `ap-KJA2ojJL3bY89k21Jzojiq`.
Container CPU khác đọc dữ liệu đã commit và kiểm đủ 8 WAV trong app `ap-mkfP2FpxEMhTqRD4EJV1t2`.
Sau khi thêm trường rate/duration, app `ap-Ffz1rRnDzdVUGcp87A15S8` tái tạo từ Volume rỗng
và app `ap-QUPkZTanjgIBsYvbRUzeTc` kiểm lại đủ 8 mẫu. SHA-256 của định dạng manifest cập nhật:
`c93a3bd7d377b63e6450447023eeb8b40e54bda33876ea6abed12fde0dccf35c`.
Chạy verify sau smoke và dùng SHA-256 từ output smoke của bạn:

```powershell
$smokeSha = '<sha256-manifest-smoke>'
modal run backend/app/modules/voice_scam/benchmarking/prepare_shared.py --mode verify --target 8 --manifest-sha $smokeSha
```

Evaluator cũng chạy với manifest thật và score tổng hợp có đánh dấu rõ để kiểm metrics;
kết quả chất lượng sẽ lấy từ từng model. Các lần chạy Modal trên dùng account Nghĩa.
Focused shared tests Windows có 182 test đạt, 3 skip do môi trường. Ca artifact đã chạy riêng với
PyTorch/Safetensors thật, ca NumPy đã chạy trong Voice env. Strict mypy của training và
evaluator đạt, phần data preparation còn lỗi annotation cũ. Candidate lịch sử đủ 8.000 metadata rows, SHA-256
`1003a71c5856903c6fe190d0783f4baa8eb9513f88c198633cda6831413d2723`,
đã được thay bằng hash pilot khóa ở trên. Không dùng hash candidate cũ để train.

Phân công: Nghĩa — Ishiki Deepfake 0.5 Compact 86.8M; Long — DF Arena 1B;
Trung Khang — Tamarillo Voice Deepfake Guard Base; Nguyên Khang —
`mo-thecreator/Deepfake-audio-detection`. AASIST-L chỉ là baseline, không fine-tune.
SEA-Spoof đã hủy. Mỗi người dùng account, Secret, Volume, GPU và credit riêng.
Không có Volume dùng chung giữa các tài khoản; chỉ chia sẻ protocol và script.

Dataset [VSASV](https://huggingface.co/datasets/hustep-lab/VSASV-Dataset), revision khóa
`92de668616780ed4f3d7f58a82262f82b56b4557`, CC-BY-NC-4.0, gated.
Modal đọc inventory và tải shard theo đúng revision này, kể cả khi nhánh mặc định thay đổi.
Dùng nghiên cứu phi thương mại, giữ attribution, không công khai audio hoặc token.
[Paper Interspeech 2024](https://www.isca-archive.org/interspeech_2024/hoang24b_interspeech.html).
Từng thành viên phải có quyền truy cập phù hợp, không chuyển token giữa tài khoản.

Khảo sát metadata đủ 432 shard, 220.963 mẫu, 1.141 speaker:

| utt_type | Số mẫu | Binary label |
| --- | ---: | --- |
| bonafide | 98.305 | bonafide |
| voice_conversion | 60.949 | spoof |
| adversarial_attack | 60.949 | spoof |
| replay | 760 | spoof |

`label` gốc là speaker ID. Nguồn không có utt_type TTS, không được suy diễn mọi spoof là
AI deepfake. Ưu tiên báo kết quả voice_conversion, vẫn giữ các nhóm còn lại riêng.
Metadata khảo sát truyền 29.793.611 byte; không tải toàn bộ 69,22 GB chỉ để khảo sát.
Card cho biết bản phát hành thiếu một phần so với paper, không có taxonomy generator/dialect.

### Cohort và ranh giới pilot/final

| Partition | FULL candidate | PILOT |
| --- | ---: | ---: |
| train | 35.000 | 5.600 |
| validation | 5.000 | 800 |
| calibration | 2.500 | 400 |
| final test / pilot evaluation | 7.500 | 1.200 |

Full speaker split cố định theo SHA-256 với seed `shipcode-vsasv-shared-v1`.
Pilot train thuộc full train, pilot calibration thuộc full calibration. Pilot validation
và pilot evaluation đều thuộc full validation, nhưng tách speaker bằng subpartition cố định.
**Không có final test trong pilot.** Full test không dùng chọn checkpoint/ngưỡng;
validation phục vụ chọn checkpoint, calibration chỉ chốt threshold.

Loại khỏi final test speaker xuất hiện trong tám shard pilot cũ (30 speaker bị loại bảo thủ
vì không có manifest 171 mẫu cũ tại checkout). Kiểm ID và checksum trùng. Nguồn chưa xác minh
original recording/matched pair của mọi chuyển đổi: chỉ chứng minh speaker-disjoint;
**recording-disjointness còn NOT VERIFIED**. Không gọi đây là official held-out benchmark.

`dataset_manifest.jsonl` khóa dataset/revision, source shard/hash/byte size, row ID, source file,
sample ID, speaker, utt_type, binary label, full partition, pilot partition, audio path/hash,
sample rate, duration, provenance và status từng row. `dataset_info.json` có manifest SHA-256, count/speaker từng
partition, quota, seed, giới hạn và trạng thái. Full cohort luôn PROVISIONAL khi chưa validate
full audio. Pilot chỉ VERIFIED khi đủ quota, không leakage/trùng và mọi pilot WAV đã xác minh.
Không thay tên file candidate thành final để bỏ qua bước này.

Audio: IEEE float32 WAV tại sample rate gốc, không int16 quantization/resample/denoise.
Nguồn float64 chuyển float32 theo importer cũ; không tuyên bố bit-exact so với float64 nguồn.
Cohort mono, finite, 2–15 giây, RMS từ 0,001, WAV tối đa 10 MiB. Mỗi model tự preprocessing phù hợp.
Archive gzip nén lossless các WAV đã xuất. Các clip ngoài cohort có rejection reason.

### Chủ protocol: tạo candidate, chốt pilot

Chạy từ root, Python có Modal CLI. Secret cá nhân chứa HF_TOKEN, không in token.
Các lệnh dưới không khai báo GPU. Không chạy hai audio writer cùng lúc trên cùng Volume.
Job metadata có thể đọc receipt immutable và xuất file protocol riêng khi exporter cũ đang chạy.

```powershell
$env:VSASV_VOLUME_NAME = '<volume-ca-nhan>'
$env:VSASV_HF_SECRET = '<secret-ca-nhan>'
modal run -d backend/app/modules/voice_scam/benchmarking/prepare_shared.py --mode protocol --target 8000
modal run -d backend/app/modules/voice_scam/benchmarking/prepare_shared.py --mode pilot --target 8000
New-Item -ItemType Directory -Force docs-nghia/voice-data/protocol | Out-Null
modal volume get <volume-ca-nhan> /vsasv-shared-v1/dataset_manifest.jsonl docs-nghia/voice-data/protocol/dataset_manifest.jsonl
modal volume get <volume-ca-nhan> /vsasv-shared-v1/dataset_info.json docs-nghia/voice-data/protocol/dataset_info.json
```

`protocol` dùng cache metadata; nếu chưa có mới khảo sát. `pilot` tái sử dụng WAV/receipt cũ,
chỉ đọc shard có mẫu pilot còn thiếu. Nếu source clip không hợp lệ, owner ghi rejection và
chọn mẫu thay thế từ cùng FULL candidate và đúng nhóm speaker. Không dùng model score
để chọn mẫu. Bản 5k/20k cũ chỉ là cache lịch sử, không phải cohort training hiện hành.
Đợt 5k đã xuất 4.527 mẫu/134 speaker, 1.490.455.272 byte audio trong 531,39 giây build;
đọc 55 shard/5.804.541.545 byte. Không cộng con số này thành pilot 8k.

### Ba thành viên khác: tái tạo đúng pilot trên Modal riêng

Nhận hai file protocol từ owner qua kênh riêng; kiểm SHA-256 khớp dataset_info. Chờ
`pilot_status=VERIFIED` trước khi train. Không cần tải audio từ máy Nghĩa.

```powershell
modal profile activate <profile-cua-ban>
$env:VSASV_VOLUME_NAME = '<volume-rieng-cua-ban>'
$env:VSASV_HF_SECRET = '<secret-rieng-co-HF_TOKEN>'
$env:VSASV_PROTOCOL_DIR = '<thu-muc-chi-chua-hai-file-protocol>'
$pilotSha = '970025d1dcbfeb392689dea6b8fd3ec0fd827f2ce24433e351b0fb69fe539093'
if ((Get-FileHash "$env:VSASV_PROTOCOL_DIR/dataset_manifest.jsonl").Hash -ne $pilotSha) { throw 'Sai SHA-256 manifest' }
modal run -d backend/app/modules/voice_scam/benchmarking/prepare_shared.py --mode replicate --target 8000
# Chờ app replicate hoàn tất VERIFIED rồi chạy verify.
modal run backend/app/modules/voice_scam/benchmarking/prepare_shared.py --mode verify --target 8000 --manifest-sha $pilotSha
```

Script chỉ mount hai file protocol, benchmarking và hai file metadata asset phụ thuộc,
không mount repo/.env/optional venv. Manifest trên `/protocol`, Volume riêng trên `/data`;
WAV nằm `/data/vsasv-shared-v1/audio/`. Khi replicate đủ mẫu, script ghi nguyên cặp protocol
vào Volume cá nhân, giữ đúng byte của manifest. Hash shard và WAV phải khớp canonical manifest.
Resume dùng lại receipt/audio đúng hash. Không xóa cache hay đổi account âm thầm.
Nếu một mẫu lỗi, replication report là PARTIAL, liệt kê missing sample IDs; không tự thay
mẫu hoặc bỏ khỏi denominator. Owner phân biệt lỗi tải tạm thời với lỗi dữ liệu thật và
phát hành lại manifest/info cùng hash mới cho cả bốn người nếu phải đổi cohort.
So sánh benchmark khi các báo cáo cùng manifest hash. `verify --target 8000` đã thực thi
với manifest khóa trên container khác. `replicate --target 8000` cũng đã thực thi trong
app `ap-QPAJZYo3D7lkDIB0wUelLd`, nhận protocol qua `/protocol`, giữ cùng manifest hash,
missing IDs rỗng và tải thêm 0 byte trên cache owner. Đây là kiểm chứng resume 8k.
Mở rộng 50k hiện dừng ở metadata candidate trong `protocol`.
Full audio và final evaluator sẽ cần lượt xác minh riêng sau khi team duyệt.

### GPU smoke và tích hợp adapter

Giữ `VSASV_VOLUME_NAME` trỏ vào Volume đã `SMOKE_VERIFIED`. Từ root repo:

```powershell
modal run -d backend/app/modules/voice_scam/benchmarking/train_smoke.py --manifest-sha $smokeSha
```

Image smoke dùng Python 3.12, PyTorch `2.11.0+cu128`, NumPy `2.5.5`, Safetensors `0.5.3`.
Modal L4 đã chạy forward/loss/backward/optimizer với hai mẫu train, rồi reload và so
inference trên hai mẫu pilot evaluation. App `ap-1M4np9ZL1xEW5wHq2n5TGy` đo 0,224 s/step,
8,92 mẫu/s, peak RSS 5.464.633.344 byte, peak VRAM PyTorch allocated 17.048.064 byte.
Đây là số đo model tuyến tính smoke. Bốn adapter cần kiểm thử và pin dependency riêng.

| Owner | Adapter | Việc ở adapter |
| --- | --- | --- |
| Nghĩa | Ishiki Compact | Dùng encoder/head trainable và preprocessing của checkpoint. |
| Long | DF Arena 1B | Review code/checkpoint riêng và xác minh lớp spoof của checkpoint. |
| Trung Khang | Tamarillo Base | Giữ feature extractor, attention mask và class mapping của model. |
| Nguyên Khang | mo-thecreator Wav2Vec2 | Giữ feature extractor, attention mask và class mapping của model. |

Mỗi owner dùng script Modal riêng. Khi có adapter, mount Volume pilot tại `/data`,
`volume.reload()`, gọi `load_cohort(root, pilot_sha)` với `root = Path('/data/vsasv-shared-v1')`.
Dùng `AudioDataset(root, entries, 'train')` và `'validation'` riêng cho train/chọn checkpoint,
`seed_training` cho seed, `loss` và `spoof_score` của `training.ModelAdapter` nếu phù hợp.
Adapter tự chọn batching, resample, window, freeze/unfreeze và loss. `test` trong reader
là **pilot evaluation**, thuộc development. Lệnh train phụ thuộc script riêng của từng owner.

Mỗi lượt xuất tạo thư mục riêng chứa `model.safetensors` và `artifact.json`, dùng
`save_artifact` và `load_artifact` rồi nạp tensor với `strict=True`. Ghi model revision,
adapter revision, preprocessing và manifest SHA-256. Khi phát hành model, bổ sung
threshold/calibration từ evaluator. Dùng SHA-256 checkpoint đã công bố để reload, giữ
thư mục artifact bất biến và một writer. `volume.commit()` sau khi hoàn tất báo cáo.

```powershell
$artifact = '<duong-dan-artifact-tu-output>'
$localArtifacts = 'docs-nghia/voice-data/artifacts'
New-Item -ItemType Directory -Force $localArtifacts | Out-Null
modal volume get $env:VSASV_VOLUME_NAME "/$artifact" $localArtifacts
```

Modal CLI đặt thư mục run theo tên cuối của `$artifact` bên trong `$localArtifacts`.

Nếu Modal báo `AUTH_REQUIRED` hoặc `ACCESS_NOT_GRANTED`, kiểm tra Secret và quyền gated
trên đúng profile. Nếu sai SHA-256, tải lại cặp protocol từ cùng một lần bàn giao.
Nếu reader thấy `PROVISIONAL`, chờ owner khóa cohort. Nếu Volume chưa thấy dữ liệu, kiểm
tên Volume, app prepare đã commit và gọi reload trong app mới. Thiếu dependency adapter
thì kiểm pin trên image riêng trước khi chạy pilot.

### Evaluator chung

Mỗi model xuất JSONL: một metadata row rồi đúng calibration/raw và evaluation ×
raw/telephone/mp3_64k. Thiếu/thừa/trùng row bị từ chối. Ca inference lỗi phải có score null,
để coverage giảm. Ngưỡng duy nhất từ calibration/raw, giữ cho mọi attack type/codec.

```json
{"type":"metadata","schema_version":2,"manifest_sha256":"<64hex>","model_id":"<id>","model_revision":"<revision>","checkpoint_sha256":"<64hex>","score_direction":"higher_is_spoof","latency_scope":"warm_end_to_end"}
{"id":"<sample_id>","condition":"raw","score":0.3,"latency_ms":12.0}
```

Schema v2 yêu cầu `higher_is_spoof`; adapter chuẩn hóa chiều theo class mapping đã xác minh.
Schema v1 vẫn đọc theo chiều đã khai báo. Có thể ghi `peak_rss_bytes`, `peak_vram_bytes`,
`hardware` và `memory_scope` trong metadata. Trường tài nguyên chưa đo để `null`.
Score là margin/raw output. Stress recipe ở evaluate.transform,
model tự preprocessing riêng. Latency warm gồm decode/preprocess/inference, không tính tải
model hoặc tạo stress fixture; chỉ so cùng thiết bị/threads hoặc tách bảng CPU/GPU.

```powershell
cd backend
.venv/Scripts/python.exe -m app.modules.voice_scam.benchmarking.score_manifest --manifest ../docs-nghia/voice-data/protocol/dataset_manifest.jsonl --scores ../docs-nghia/voice-data/ishiki.jsonl --output ../docs-nghia/voice-data/ishiki-report.json
```

Ngưỡng mặc định chốt trên calibration/raw với FPR mục tiêu ≤ 15%. Báo FPR thật trên
pilot evaluation. Đo Accuracy, Precision, Recall, F1, FPR, FNR, confusion matrix,
EER, ROC-AUC, coverage từng lớp, latency p50/p95. Báo cáo đánh dấu final test `NOT_EVALUATED`.
Báo riêng VC/adversarial/replay so với bonafide, chung threshold; không suy TTS. CSV legacy
vẫn được hỗ trợ. JSONL có pilot PROVISIONAL bị từ chối toàn bộ, không tự bỏ row để nâng điểm.
Evaluator sẵn sàng không có nghĩa bốn model đã benchmark hoặc đạt chất lượng tiếng Việt.

Baseline AASIST-L có thể xuất JSONL v2 trên Windows với optional Voice env và FFmpeg.
Từ `backend/`, dùng thư mục `$audioRoot` chứa manifest và thư mục con `audio/` đúng hash:

```powershell
app/modules/voice_scam/.venv/Scripts/python.exe -B -m app.modules.voice_scam.benchmarking.score_manifest --manifest "$audioRoot/dataset_manifest.jsonl" --baseline-audio-root $audioRoot --output "$audioRoot/aasist-scores.jsonl"
.venv/Scripts/python.exe -B -m app.modules.voice_scam.benchmarking.score_manifest --manifest "$audioRoot/dataset_manifest.jsonl" --scores "$audioRoot/aasist-scores.jsonl" --output "$audioRoot/aasist-report.json"
```

Đã chạy hai bước trên với các mẫu VSASV smoke và checkpoint AASIST-L thật. Raw, telephone
và MP3 đều có coverage 2/2 ở pilot evaluation smoke. Cỡ mẫu này xác minh pipeline xuất điểm.
