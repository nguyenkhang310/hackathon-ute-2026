# Benchmark local — VSASV và protocol NK-V02

Xem [RESEARCH_NOTES.md](RESEARCH_NOTES.md) để biết ý tưởng paper được áp dụng và giới hạn.
Tool sẵn sàng không có nghĩa đã benchmark dataset. Không có số EER/accuracy VSASV trước
khi tải được dữ liệu có quyền, xác minh schema/nhãn và chấm đủ tập held-out.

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
channel, official_split. Không biết thì `unknown`; không nhờ Gemini đoán dialect/identity.
pair_id chỉ dùng khi thật–giả đã xác minh cùng speaker/nội dung/source; không tạo quan hệ giả.
Một pair phải nhất quán speaker_id/origin_id. Không dùng official test để calibration.

Một file/ID/hash không lặp; speaker/origin/pair không lọt qua hai split. Cả PCM sau decode
cũng được kiểm trùng: duplicate làm INTEGRITY_FAILED, không xuất metric đẹp từ phần còn lại.
Nếu hai corpus chứa cùng người nhưng ID khác, cần audit bổ sung; namespace không tự giải quyết
trùng danh tính. Không tuyên bố source-disjoint nếu metadata không xác minh được recording gốc.

## 3. Chạy benchmark trên M1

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

Đường dẫn là vị trí dự kiến, chưa có manifest VSASV hợp lệ khi chưa tải nguồn. Mỗi run dùng
output mới để giữ evidence. Dataset/report local bị gitignore. Không đổi cả hai split để đạt
con số mong muốn. Hạn mức parser 5.000 file/4 MiB CSV; file dùng cùng 10 MiB/60s và quality
gate như runtime. Pilot nên bắt đầu vài trăm mẫu từ nhiều người nói/generator.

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
