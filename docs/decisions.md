# ShipCODE SENTINAL — Quyết định và điểm chưa xác minh

**Writer tích hợp:** Long. “Đã chọn” nghĩa là chọn trong kế hoạch, không phải đã triển khai/kiểm chứng. Chỉ đổi quyết định dùng chung sau khi báo owner bị ảnh hưởng và cập nhật contract/caller/tests.

## D-01 — Tên, phạm vi và MVP — ĐÃ CHỌN

- Tên hiển thị **ShipCODE SENTINAL**, identifier kỹ thuật dùng `shipcode_sentinal`/`shipcode-sentinal`.
- Anti-Scam trước, đủ bốn detector; frontend web responsive. Ba nhóm chức năng người dùng và bốn module được phân biệt trong brief để tránh xung đột quy tắc MVP tối đa ba tính năng chính.
- Native, bot, extension, video, history, ScamGraph, LLM Gateway và Agent Security sau Gate 4, không tự bắt đầu.

## D-02 — Source và stack — ĐÃ CHỌN, PHIÊN BẢN CHƯA KHÓA

- Một modular monolith `backend/app/`, Python 3.12, FastAPI + Pydantic; không import từ thư mục phân công có dấu gạch ngang.
- Frontend React + TypeScript + Vite, Vitest/Testing Library, Node 22 đáp ứng engines của package được chọn; npm lock tại `frontend/web/`.
- Backend uv với `backend/pyproject.toml`/`uv.lock`, Ruff, pytest, mypy. Long chọn và thử versions trước khi ghi vào README.
- PostgreSQL, SQLAlchemy 2 và Alembic. Nghĩa đề xuất driver/session; Long chốt cách gọi sync qua threadpool hoặc async nhất quán trước N-03. Không chạy I/O DB blocking trực tiếp trong async event loop.
- Không thêm Redis/Celery/vector DB/Neo4j hoặc hạ tầng phụ khi chưa cần. Background cleanup có thể thuộc process demo; giới hạn multi-instance phải ghi rõ.
- Cơ sở cấu trúc: [FastAPI multiple files](https://fastapi.tiangolo.com/tutorial/bigger-applications/). Yêu cầu runtime web phải kiểm lại theo [Vite guide](https://vite.dev/guide/) lúc cài.

## D-03 — AI provider — ADAPTER ĐÃ CHỌN, MODEL/KEY CHƯA XÁC MINH

- Một adapter `google-genai`, model từ `GEMINI_MODEL`, key chỉ backend. Không chép model ID từ ví dụ chưa thử với tài khoản team.
- Nghĩa xác minh text/structured output/image/audio của model thực tế và ghi ngày/model/quota/smoke test an toàn. Dựa tài liệu [Google GenAI SDK](https://github.com/googleapis/python-genai), không suy ra mọi model cùng hỗ trợ mọi modality.
- Mặc định `AI_PROVIDER=mock` cho phát triển; UI/response phải hiện MOCK. Không key trong chế độ gemini là typed error, không tự chuyển mock rồi che giấu.
- Output có schema validation; provider không tạo risk score, không sửa hard flag, không được gọi tool. Model chỉ phân tích dữ liệu không tin cậy.
- Mock OCR/STT chỉ trả fixture giả lập đã xác định; file bất kỳ không được nhận nội dung mẫu như kết quả thật.

## D-04 — Transport và file — ĐÃ CHỌN, LIMIT CẦN KIỂM THỬ

- Một analyze endpoint: JSON cho text/URL/job, multipart cho image/QR/audio. Không có upload/history endpoint riêng trong P0.
- Text 10000 ký tự, URL 2048 ký tự; file 10 MiB; ảnh 20 triệu pixel; audio 60 giây. PNG/JPEG/WAV/MP3 là định dạng mục tiêu, chưa xác nhận hỗ trợ trước test decoder/provider.
- Streaming file limit và request overhead phải giới hạn; không đọc toàn bộ upload không giới hạn rồi mới kiểm size. Kiểm extension/MIME/bytes/decoder, decompression và duration.
- Temp private, filename ngẫu nhiên, cleanup trong finally. TK đề xuất TTL cleanup 5 phút cho file bỏ dở; phải xử lý cả crash/process restart và không xóa file đang xử lý hợp lệ.
- Không fetch URL, truy redirect, tự mở QR hoặc gửi link đi reputation service khi chưa có nguồn/ủy quyền riêng.

## D-05 — AI timeout/budget — MẶC ĐỊNH CẦN ĐO

- Timeout từng call 30 giây, toàn analysis 60 giây; tối đa 1 retry cho lỗi tạm thời, tối đa 3 network calls AI/case **gồm retry**.
- Dùng một counter/deadline chung trong context; OCR/STT chỉ chạy một lần và tái sử dụng. Khi hết budget, giữ bằng chứng rule/other module và báo thiếu phần phân tích.
- Request cap không đồng nghĩa giới hạn tiền chính xác. Budget tài khoản/quota và giá model chưa xác minh; Nghĩa/Long ghi cấu hình thực tế trước dùng REAL.
- Phần bị timeout phải hủy/chốt cleanup; không tiếp tục call ngầm vô hạn sau response.

## D-06 — Risk Fusion P0 — ĐÃ CHỌN, CHƯA HIỆU CHỈNH THỐNG KÊ

Risk score P0 luôn **null**; dùng rule định tính, không bịa trọng số/độ chính xác.

1. Chuẩn hóa/dedup theo `code + masked evidence chuẩn hóa`; giữ module/source contributors, severity mạnh nhất và hard hợp lệ. Không nhân số lượng cùng một câu thành nhiều bằng chứng độc lập.
2. Nếu có rule `hard=true` mức high/critical đã review, có evidence phù hợp ngữ cảnh → **DANGEROUS**. Model/reputation không tự đặt hard. Model không được hạ risk floor.
3. Không có hard floor nhưng có ít nhất một tín hiệu cảnh báo hợp lệ → **SUSPICIOUS**. Tín hiệu yếu như lương cao/TLD lạ không tự thành kết luận DANGEROUS.
4. Không có cảnh báo, mọi bước cần thiết của các module được chọn đã hoàn thành, có đủ input/evidence để đánh giá và không phải giả lập → **SAFE**, lời hiển thị “Chưa thấy dấu hiệu rõ ràng”. Không đảm bảo nguồn là thật/an toàn.
5. Không có evidence hữu ích hoặc thiếu bước cần thiết mà chưa có cảnh báo → **UNKNOWN/NEED_REVIEW**, không SAFE. Noisy OCR/ASR và provider fail không được coi như nội dung trống bình thường.
6. Một phần module/stage lỗi nhưng còn evidence → **PARTIAL**; risk vẫn theo bằng chứng: hard floor DANGEROUS, warning SUSPICIOUS, không đủ thì UNKNOWN. `PARTIAL` không có quyền ghi SAFE nếu bước bắt buộc còn thiếu.
7. Mock chỉ minh họa expected result của fixture giả lập, luôn MOCK/limitation; không được dùng test/mock output để kết luận input thật.

Module chỉ được đặt `coverage_complete=true` khi hoàn tất pipeline đã định nghĩa cho loại input đó. Phishing chỉ phân tích chuỗi có thể hoàn tất mà không cần model. Scam/job cần bước model nếu thiết kế module dựa vào nó; audio/ảnh cần extraction tương ứng. Rule-only fallback thiếu bước cần thiết là coverage incomplete dù không tìm thấy rule.

Ví dụ strong rule có thể review: **yêu cầu đóng phí để được bắt đầu công việc**, **đề nghị giao OTP/mật khẩu**. Phải phân biệt yêu cầu thực với phủ định, lời khuyên phòng tránh hoặc trích dẫn để hỏi. Không gán hard chỉ vì xuất hiện từ khóa.

Các mức này là chính sách MVP để test, không phải xác suất lừa đảo hoặc benchmark. Thay đổi phải thêm regression tests trong L-02 và thông báo UI/module owner.

## D-07 — Privacy/persistence — ĐÃ CHỌN

- Lưu case/signals/module execution tối thiểu, masked evidence/entity, mode/status/timestamp; không raw input, full transcript, audio/image/video, model prompt hoặc secret.
- Không public case/history/download; case ID không thay auth. Nếu thêm tính năng này sau Gate 4, TK/Long phải thiết kế account/session/ownership/retention riêng.
- Trước model phải giảm PII không cần thiết khi khả thi. Ảnh gửi OCR/vision và raw audio gửi STT/multimodal vẫn có thể chứa PII trước extraction: phải thông báo và xác minh chính sách, không hứa đã che toàn bộ file.
- P0 chưa cần liên kết raw phone/account thành graph. Hash/HMAC hoặc correlation chỉ thêm khi có mục đích hợp lệ, nguồn/retention và task riêng.

## D-08 — Baseline security — CHỌN MỤC TIÊU, CHƯA TRIỂN KHAI

- CORS allowlist cấu hình, secrets env, generic errors, redacted logs và upload limits. Provider structured output không thay runtime validation.
- Endpoint phân tích công khai: mục tiêu 30 request/phút/IP cho demo; cần test thực tế và giới hạn kích thước/budget song song. In-memory limit chỉ một process; reverse proxy/trustProxy phải cấu hình đúng và được kiểm chứng.
- Không quảng bá rate limit như chống DDoS toàn diện. Không thêm auth độc lập cho từng module. P0 không lưu dữ liệu riêng tư truy cập lại qua ID công khai.

## D-09 — Các điểm mở phải xác minh

| ID | Việc còn mở | Owner | Cách tiếp tục khi chưa rõ |
| --- | --- | --- | --- |
| O-01 | Deadline, hình thức nộp, quyền dùng AI API và code/dữ liệu chuẩn bị | Long + Nguyên Khang | Ghi xác nhận thể lệ; không tự invent trọng số/giờ nộp |
| O-02 | Gemini model, API key, modality, quota/budget | Nghĩa | Adapter/mock/rules trước; mode và lỗi rõ |
| O-03 | Driver/session PostgreSQL và môi trường DB | Nghĩa + Long, Long chốt | Interfaces/repository test trước; chưa claim PostgreSQL verified |
| O-04 | QR decoder, MIME aliases, audio metadata/duration và OCR thực tế | Nghĩa/TK/NK theo owner | Chỉ bật định dạng đã thử; fallback unknown rõ |
| O-05 | Allowlist/reputation dataset, nguồn/ngày/license | Nghĩa | Heuristic trên chuỗi, không bịa nguồn/độ tin |
| O-06 | Hosting/domain/HTTPS/CORS/proxy/rollback | Long + NK + TK | Demo local, tài liệu lệnh/backup; deploy khi được phép |
| O-07 | Mô hình xác thực deepfake chuyên dụng | Trung Khang | Chỉ voice-scam transcript, ghi giới hạn |
| O-08 | Retention của metadata theo môi trường demo | Nghĩa + Trung Khang | Dữ liệu giả lập, không mở history; chốt trước dữ liệu thật |

Khi đóng điểm mở, ghi ngày, người quyết định, bằng chứng/config an toàn, ảnh hưởng contract và trade-off. Không đưa key hoặc payload thật vào đây.
