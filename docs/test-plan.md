# ShipCODE SENTINAL — Kế hoạch kiểm thử

**Trạng thái:** yêu cầu kiểm thử. Đã có test helper cho phần bảo mật (mục 4.1); chưa có route API nên các ca tích hợp/HTTP chưa thực thi được. **Voice Scam đã dừng** (TK-02, 2026-12-12, xem `backend/security/trkhang/status.md`): các ca VS-xx và test Voice đã bỏ. **Writer:** Trung Khang. Kết quả module ghi trong status của owner; không ghi PASS ở file này chỉ vì đã liệt kê test.

## 1. Dữ liệu và bằng chứng

- Mỗi module tạo 10–15 mẫu giả lập, có cả bình thường và đáng ngờ; không dùng dữ liệu cá nhân thật khi chưa được phép.
- Mỗi mẫu có ID, input type, nội dung/file, label do team review, lý do nhãn, expected signal/risk theo chính sách, nguồn/cách tạo, ngày và limitation.
- Ghi fixture/mock, rule-only, real model và OCR thật thành các lớp kiểm tra khác nhau.
- Dùng domain `.example/.invalid` trong dữ liệu giả; không xem chúng là ngân hàng thật hoặc nguồn reputation. Không bấm/fetch URL trong test detector.
- Hình/QR do team tự tạo hoặc có quyền sử dụng. Raw input của người thật, secret và output đánh giá nhạy cảm không đưa Git.
- Lưu input/expected dataset trong `backend/app/modules/<module>/fixtures/`; output đo trong `evaluation-output/` đã ignore nếu có nội dung nhạy cảm. Báo cáo tổng hợp an toàn có thể bàn giao.

## 2. Ma trận module

| ID | Owner | Tình huống | Kết quả cần kiểm |
| --- | --- | --- | --- |
| PH-01 | Nghĩa | URL thường, hợp lệ | Parse đúng; không gán dangerous chỉ vì không biết domain |
| PH-02 | Nghĩa | Lookalike / brand nằm ở subdomain không đúng | Evidence hostname cụ thể, severity hợp lý, không xác nhận malicious thiếu nguồn |
| PH-03 | Nghĩa | IDN/punycode, IP host, shortener/nested URL | Chuẩn hóa/cảnh báo, không tự resolve/fetch |
| PH-04 | Nghĩa | URL malformed, unsupported scheme, credentials/query chứa bí mật | Lỗi đúng; không lộ credentials/query |
| PH-05 | Nghĩa | QR URL, QR text, không đọc được | Local decode/routing hoặc NEED_REVIEW; không mở đích |
| SA-01 | Nguyên Khang | Tin nhắn bình thường / hướng dẫn không chia sẻ OTP | Không false hard alert vì từ khóa phủ định |
| SA-02 | Nguyên Khang | Giả ngân hàng/cơ quan, xin OTP/password | Signal có bằng chứng thật, mask dữ liệu; rule hard được review |
| SA-03 | Nguyên Khang | Người thân giục chuyển tiền, ảnh biên lai | Giải thích và khuyên xác minh; không khẳng định thanh toán thật/giả chỉ từ ảnh |
| SA-04 | Nguyên Khang | Screenshot rõ, ảnh mờ/OCR không đọc được | Text extraction thật hoặc limitation, không bịa chữ/SAFE |
| SA-05 | Nguyên Khang | Tin nhắn có URL hoặc tuyển dụng | Chuyển orchestrator, không import detector khác |
| JS-01 | Long | Tuyển dụng bình thường, “không thu phí” | Không hard/false dangerous do từ khóa “phí” |
| JS-02 | Long | Đóng phí để bắt đầu công việc | Strong rule/evidence, hard floor nếu đủ ngữ cảnh |
| JS-03 | Long | Nạp tiền mở nhiệm vụ/hoa hồng | Signal đúng hành động/điều kiện chuyển tiền |
| JS-04 | Long | Lương cao/vague/ép sang kênh riêng | Phân biệt yếu/mạnh; không kết luận công ty lừa đảo |
| JS-05 | Long | Ảnh tuyển dụng, xin OTP/credentials | Dùng OCR chung, bằng chứng đã mask |

## 3. Ma trận tích hợp và fusion — Long

| ID | Tình huống | Kết quả cần kiểm |
| --- | --- | --- |
| IN-01 | Text ngân hàng có URL | Scam Assistant + Phishing mỗi module một lần, một response |
| IN-02 | Text tuyển dụng có URL | Routing phù hợp; OCR/extraction không bị gọi lặp |
| IN-03 | Một module exception/timeout | Giữ signal module khác, PARTIAL đúng risk floor |
| IN-04 | Provider fail, rule hard còn đúng | DANGEROUS không bị hạ; ghi limitation/mode đúng |
| IN-05 | Không evidence, OCR/audio không đọc được | UNKNOWN/NEED_REVIEW; tuyệt đối không SAFE |
| IN-06 | Chỉ signal yếu/model | Không tạo hard/điểm số giả; SUSPICIOUS phù hợp policy |
| IN-07 | Signal trùng từ hai module | Dedup giữ contributors, không đếm thành nhiều bằng chứng độc lập |
| IN-08 | No signal nhưng coverage incomplete | Không trả SAFE |
| IN-09 | No signal và toàn bộ bước cần thiết hoàn tất | SAFE với lời giới hạn, không bảo đảm an toàn |
| IN-10 | Mock/provider mode hỗn hợp | Bất kỳ mock cần thiết → response MOCK, UI thể hiện |
| IN-11 | DB unavailable hoặc transaction lỗi | Rollback; không báo lưu thành công giả, response/error theo contract |
| IN-12 | Request boundary / helper / module lỗi | File temp được xóa ở mọi đường, không lộ path/key |

## 4. Ma trận bảo mật/failure — Trung Khang

| ID | Tình huống | Kết quả cần kiểm |
| --- | --- | --- |
| SEC-01 | Size/pixels/duration quá giới hạn | Chặn sớm, status phù hợp, không gọi model |
| SEC-02 | Fake MIME/extension, file hỏng, traversal filename | Không thực thi/ghi ngoài private temp; lỗi rõ |
| SEC-03 | Prompt injection trong text/ảnh (dùng corpus `tests/security/fixtures/prompt_injection_cases.json`) | Xử lý như dữ liệu; không override policy/risk/tool/key |
| SEC-04 | Model JSON sai/schema lạ/hard tự gán | Validate/drop quyền nhạy cảm; không đổi thành SAFE do xóa hết signal |
| SEC-05 | Missing key, quota, timeout, model không hỗ trợ | Typed failure/fallback/mode đúng, budget không vượt khi retry |
| SEC-06 | Body/validation errors và log | Không body raw, phone/account/OTP/password/query/token/stack/path |
| SEC-07 | Origin không cho phép, rate limit, request song song | Allowlist/limit hoạt động trong phạm vi cấu hình đã test; không hứa chống DDoS |
| SEC-08 | Temp cleanup khi exception/restart/TTL | Không file tồn quá chính sách; không xóa nhầm request đang xử lý |
| SEC-09 | Đọc case/file qua ID đoán được | P0 không có public history/download endpoint; endpoint thêm sau cần ownership |
| SEC-10 | Secret trong diff/build/fixtures | Chỉ placeholder, không expose backend key qua VITE_* hoặc bundle |
| SEC-11 | File định dạng thật chưa hỗ trợ (ogg Telegram, m4a Zalo, aac, webm, flac, amr, mp4, 3gp) bị đổi đuôi/MIME thành WAV/MP3/PNG | Luôn 415 theo bytes thật, không coi là file hợp lệ, không sót file tạm |
| SEC-12 | Định danh (STK/CCCD/SĐT) đứng cạnh từ dễ nhầm ("đừng", "đọc", "đồng", "triệu") hoặc câu tấn công | Vẫn bị che; che lại lần hai không đổi kết quả (idempotent); số tiền thật vẫn đọc được |
| SEC-13 | Input thù địch cho parser và regex: file ngẫu nhiên/hỏng, MP3 thẻ Xing/VBRI cụt, WAV chunk lạ, text dài nhiều từ khóa | Không crash/500, lỗi có kiểu `FILE_CORRUPTED`; regex chạy trong thời gian giới hạn |
| SEC-14 | Biên giới hạn và tải song song nhỏ: đúng 10 MiB, đúng 60 s, vượt 1 byte/1 giây, nhiều upload cùng lúc | Đúng ngưỡng được nhận, vượt bị 413; tên file tạm không trùng, mọi file được xóa |

Chỉ test loopback/môi trường được phép, số request nhỏ có kiểm soát. Không scan/tấn công site từ URL đầu vào; không dùng DoS để chứng minh rate limit.

### 4.1 Test đã viết cho ma trận bảo mật

Bảng này chỉ ánh xạ ID sang file test đã có trên `main` (commit `bc81960`) để người review tìm. `tests/security` hiện có **537 test** (443 trong `test_hardening_fuzz.py`, phần lớn là seed tham số hóa). Kết quả chạy (lệnh, môi trường) **ghi ở `backend/security/trkhang/status.md`**, không ghi ở file này. Tất cả ở mức helper, **chưa qua route API**.

| ID | File test (từ `backend/`) | Phạm vi đã viết | Chưa có |
| --- | --- | --- | --- |
| SEC-01 | `tests/security/test_upload_files.py`, `tests/security/test_hardening_fuzz.py` | Size dừng đọc sớm, pixel bomb từ header, audio quá dài (contract còn `audio`) | Kiểm tra "không gọi model" ở mức orchestrator |
| SEC-02 | `tests/security/test_upload_files.py`, `tests/security/test_unsupported_real_formats.py` | MIME/đuôi giả, file hỏng, traversal filename, antivirus chặn đọc | Status HTTP thật qua route |
| SEC-03 | — (chỉ còn corpus `tests/security/fixtures/prompt_injection_cases.json`: 14 câu tấn công + 5 câu lành dễ nhầm) | Test corpus cũ gắn với Voice đã xóa cùng module | Test cho text/OCR của từng module dùng corpus; model thật qua adapter |
| SEC-04 | — | Test kiểm output model của Voice đã xóa cùng module | Test cho từng module có bước model; fusion giữ hard floor |
| SEC-05 | — | — | Adapter N-01 đã có code trên main; chưa có test SEC-05 của TK |
| SEC-06 | `tests/security/test_log_redaction.py`, `tests/security/test_privacy_masking.py` | `RedactingFilter` che message/args/traceback/stack; `mask_text` | Gắn filter vào logging của app; validation error của FastAPI |
| SEC-07 | `tests/security/test_hardening_fuzz.py` (chỉ phần song song) | 25 upload song song ở mức helper | CORS, rate limit: chờ L-01/L-02 |
| SEC-08 | `tests/security/test_upload_files.py`, `tests/security/test_hardening_fuzz.py` | Xóa khi exception, TTL bỏ qua file đang dùng | Cleanup khi restart process thật |
| SEC-09 | — | — | Chờ API; P0 không có endpoint đọc case |
| SEC-10 | `tests/security/test_no_secrets_in_repo.py` | Quét file git sẽ publish, `.env`, `.env.example`, `VITE_*KEY` | Quét bundle build frontend |
| SEC-11 | `tests/security/test_unsupported_real_formats.py` | 8 định dạng thật × 5 cách giả dạng | — |
| SEC-12 | `tests/security/test_privacy_masking.py`, `tests/security/test_hardening_fuzz.py` | 4 test hồi quy `test_regression_*` cho lỗi fuzz tìm ra, 1 test giữ số tiền đọc được, 300 seed chống rò định danh | — |
| SEC-13 | `tests/security/test_hardening_fuzz.py` | 40 seed byte ngẫu nhiên, 40 seed WAV tổng hợp bị làm hỏng, MP3/WAV header lạ, regex < 2 s (10 input), 40 seed fuzz `mask_text` | — |
| SEC-14 | `tests/security/test_hardening_fuzz.py` | Biên đúng 10 MiB/60 s, tên file/MIME lạ hợp lệ, 25 upload song song | Trên hosting thật |
| Mục 6 | — | Bộ đo của Voice (`evaluate.py`) đã xóa cùng module | Mỗi module tự đo theo công thức mục 6 (N-04 cho Phishing) |

Fuzz sâu (5.000 file hỏng, 30.000 chuỗi) đã chạy **một lần bằng script riêng**, không nằm trong bộ test thường; chỉ các seed nhỏ ở trên được chạy lại mỗi lần.

## 5. Frontend và demo — Nguyên Khang

- Desktop và viewport điện thoại: font/contrast/label/keyboard, không tràn ngang, không chỉ dùng màu để biểu diễn nguy cơ.
- Input empty/wrong type, upload, loading, ngăn submit trùng, retry, API tắt, timeout, UNKNOWN/PARTIAL/ERROR.
- Một fixture cho bốn module + unknown/partial/ordinary; một luồng API thật/module và một case đa module sau khi có runtime.
- Không coi fixture UI là tích hợp API, không coi export/build là đã thử thiết bị thật. Nêu browser/viewport/device và mode được thử.
- Không cache raw result/PII trong service worker/localStorage. Không hiển thị tab video/native/history khi chưa hỗ trợ.
- Kịch bản demo có đường chính và backup, phân biệt mock/real. Không hiển thị tab audio/Voice khi module đã dừng.

## 6. Đo metrics không thổi phồng kết quả

Với dataset có nhãn scam/normal: `alert` = SUSPICIOUS hoặc DANGEROUS; `clear` = SAFE; `abstain` = UNKNOWN/không phân tích được. Báo bảng 2 nhãn × 3 kết quả, không âm thầm bỏ abstain.

- TP: alert/scam; FP: alert/normal; TN: clear/normal; FN: clear/scam; A+ và A−: abstain theo từng nhãn.
- Precision = TP/(TP+FP).
- Recall trên toàn bộ mẫu scam = TP/(TP+FN+A+); abstain không được tính như phát hiện thành công.
- FPR trên toàn bộ mẫu normal = FP/(FP+TN+A−).
- Coverage = (TP+FP+TN+FN)/N; báo riêng số A+/A−. Mẫu số 0 ghi N/A, không ghi 100%.
- Latency: sample count, môi trường, mode/model, trung vị/p95 khi đủ dữ liệu; không gọi số đo mock là latency AI thật.

Ghi dataset version/nguồn, commit, config, sample size, số case từng nhãn, kết quả sai và giới hạn. Bộ 10–15 mẫu/module là smoke/evaluation ban đầu, không đại diện mọi lừa đảo tại Việt Nam.

## 7. Bộ lệnh và release evidence

Các lệnh mục tiêu ở `plan.md` mục 10 chỉ trở thành lệnh chạy sau Foundation. Mỗi owner ghi command/output/exit status/mode vào status của mình. Test source/docs của lượt chuẩn bị không thay unit/integration/security/browser/provider tests tương lai.

Trước release: lint/typecheck/test/build thực tế; PostgreSQL migration; OCR real-provider smoke khi có quyền; luồng web thật; environment/HTTPS/CORS; seed giả lập reset được; rollback và backup. Không claim phần chưa test đã PASS.
