# Scam Assistant — bản nối web/API local

Ngày 12/12/2026, Nguyên Khang cho phép bổ sung API chung và vision tối thiểu để test phần của mình. Dùng một backend và provider đã có của Nghĩa; không mở server riêng cho từng module. Job/Phishing chưa ghép vào HTTP; Voice đã dừng.

## Chạy và thử

Hai terminal, bắt đầu từ repo root. Nếu server đã chạy thì mở URL, không khởi động thêm một bản.

```sh
# Terminal backend
cd backend
uv sync --frozen
uv run --frozen uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

```sh
# Terminal frontend
cd frontend/web
npm ci
npm run dev
```

Mở **http://127.0.0.1:5173/#/message**. Vite proxy `/api` đến cổng 8000; có thể đổi `VITE_API_PROXY_TARGET` trong `.env.local` phía web. Root `.env` private phía backend cần `AI_PROVIDER=gemini`, `GEMINI_MODEL=gemini-3.5-flash-lite` và `GEMINI_API_KEY`; không copy key sang frontend, không commit `.env`.

- Dán `Ngân hàng yêu cầu gửi mã OTP cho tôi để xác minh tài khoản.` → cảnh báo kèm quote và việc cần làm.
- Tải `fixtures/images/otp_request.png` ở thư mục module → đọc ảnh rồi phân tích cùng pipeline.
- Tải `fixtures/images/unreadable.png` → chưa đủ dữ liệu, không SAFE. Nhập thêm một yêu cầu OTP cạnh ảnh mờ vẫn được cảnh báo từ lời nhập nhưng trạng thái PARTIAL vì chưa đọc được ảnh.
- Nội dung bình thường có thể nhận “Chưa thấy dấu hiệu rõ ràng”; AI thiếu ngữ cảnh thì NEED_REVIEW, không ép chuyển thành SAFE.
- Các form URL/QR/tuyển dụng vẫn mở cho team nối phần của mình. API local hiện trả 415 cho modality/hint chưa ghép; không fallback mock. Các trang quản lý/dashboard khác là prototype. Voice/video không được bật lại phía server.

Kiểm tra backend không gọi AI: **http://127.0.0.1:8000/api/v1/health**. API này là liveness, không xác nhận model/quota/DB ready.

## Luồng input → output

Text → validate → quy tắc trên nội dung → mask → Gemini structured → validate schema/quote/phủ định → ModuleResult → tổng hợp một module theo D-06 → validate AnalysisResponse → UI.

Ảnh → kiểm bytes/đuôi/MIME/size/pixels bằng helper TK → bind handle đúng case → bỏ metadata ảnh trong RAM → Gemini chép chữ → ghép lời nhập kèm có nhãn nguồn nếu có → cùng detector text. OCR chưa đủ vẫn giữ incomplete; tổng nội dung sau ghép vượt 10.000 ký tự thì cắt và báo giới hạn. Tệp tạm bị xóa khi thoát scope, kể cả lỗi/cancel; worker đọc ảnh được join trước cleanup. Không tạo file public, không mở URL, không ghi DB hoặc tự xác minh biên lai.

Hard floor chỉ từ ba rule server đã chọn: OTP, mật khẩu/PIN, phí nhận thưởng/mở khóa. Model luôn hard=false. Có URL nhưng chưa có Phishing: không SAFE. Provider lỗi vẫn giữ rule có chứng cứ; ảnh không đọc được không được suy thành tin bình thường.

## File và chỗ bàn giao

| File từ repo root | Vai trò |
| --- | --- |
| `backend/app/main.py` | Entrypoint FastAPI, cấu hình env ở startup, health/analyze, validation/error/body/origin/rate/concurrency limits |
| `backend/app/schemas/http.py` | Request/response v1 strict; PreparedInput chung tiếp tục là kiểu nội bộ |
| `backend/app/services/analysis.py` | Chuẩn bị text/ảnh, gọi Scam Assistant và tổng hợp tạm một module; Long mở rộng routing/fusion tại đây khi tích hợp |
| `backend/app/modules/scam_assistant/integration.py` | Chuyển context/schema sang provider chung; cùng budget, không thêm SDK/client |
| `backend/app/services/ai_provider/provider.py`, `vision.py` | Cùng transport/key pool/retry/budget cho text và ảnh; vision chỉ nhận active ValidatedFile với external_ai_allowed |
| `backend/app/services/preprocessing/image.py` | Kiểm kết quả chép chữ, mode và giới hạn; hỗ trợ ExtractionResult chung |
| `backend/tests/test_http.py` | Kiểm API, upload, privacy, lỗi, ngân sách, cleanup/cancel; fake provider được ghi rõ, không phải bằng chứng Gemini thật |
| `backend/pyproject.toml`, `uv.lock` | Thêm FastAPI/Uvicorn/multipart/Pillow; giữ python-dotenv và dependency của đồng đội |
| `frontend/web/src/lib/analysisClient.ts`, `apiResponse.ts` | JSON/multipart, module hint, timeout/cancel, validate và map response; không tính risk tại client |

Long giữ ownership tích hợp tiếp theo; Nghĩa tiếp tục provider/Phishing/data. Các file chung đã sửa được liệt kê ở bảng trên theo quyền bổ sung của người dùng; không sửa module Job/Phishing hoặc status của các bạn. Chưa triển khai global fusion ba module, persistence, auth riêng, bot hoặc deploy. Không suy ra đã có luồng Job/Phishing → web từ việc các form đã mở.

## Kiểm chứng thực tế

- `cd backend && uv sync --frozen && .venv/bin/pytest -q`: **1252 passed, 2 skipped**, sau khi pull Job Scam mới nhất `ec78f8b`. Hai skip cần optional QR extra, không phải test text/ảnh. Có một deprecation warning của Starlette TestClient/httpx; không che hoặc lọc warning.
- Ruff trên toàn bộ Scam Assistant/image helper/các file API/provider mới: PASS; `ruff format --check`: 34 file đúng định dạng. Mypy strict trên 18 file runtime của phần NK/API/provider đã qua; chạy lại 6 file tích hợp sau sửa context cũng qua.
- `cd frontend/web && npm test`: **20 passed**; `npm run build`: PASS (gồm TypeScript). Chart Tổng quan mới cũng build qua, giữ contract tests.
- HTTP thật với provider chung google-genai **2.34.0** và model **gemini-3.5-flash-lite**: text OTP DANGEROUS/ANALYZED/REAL; tin phòng tránh OTP SAFE/ANALYZED/REAL; ảnh OTP DANGEROUS/ANALYZED/REAL; ảnh mờ NEED_REVIEW/UNKNOWN/REAL. Lượt API đầu text ~0,98–1,40 giây, ảnh rõ ~1,98 giây, ảnh mờ ~1,05 giây. Mẫu synthetic nhỏ, không là SLA/accuracy benchmark.
- Chrome thật qua Vite proxy: gửi text và ảnh OTP, xem quote/actions, tin sinh hoạt trên viewport 390×844; không JS error/tràn ngang. Lỗi mạng giữ input, không nhảy sang mock; Hủy trở về form. 14 trang mở được; form Job/URL gửi đúng module_hint. Test UI dùng interception để thử lỗi/hint được tách khỏi bằng chứng live AI. Lượt cuối sau hỗ trợ lời nhập kèm: ảnh mờ + lời nhập OTP trả DANGEROUS/PARTIAL/REAL, giữ error EXTRACTION_FAILED; layout desktop nằm đúng cạnh sidebar, mobile không tràn.
- Một số tin bình thường từng nhận ambiguous_context/UNKNOWN; đã làm rõ prompt v2 rằng chưa xác minh danh tính không tự đồng nghĩa thiếu nội dung. Vẫn cho phép NEED_REVIEW nếu AI chưa đủ căn cứ, không đổi expected của unit test để ép SAFE. Lịch sử diagnostic SDK trước đó ở [LIVE_TESTS.md](LIVE_TESTS.md), không trộn số đo với transport mới.

Tất cả dữ liệu gửi AI trong kiểm thử là synthetic. Không thử PostgreSQL, QR decoder, audio, Telegram, tải thật từ website lạ hay production. Chrome headless responsive không thay thế thử trên điện thoại vật lý.

## Giới hạn và trade-off

Chọn thêm phần nối mỏng trên backend chung để có luồng test được ngay; Long còn cần ghép detector/routing/persistence đầy đủ. Không sao chép AI adapter riêng trong Scam Assistant. Core module vẫn có protocol để unit test, `integration.py` là chỗ chuyển sang contract production chung.

API local giới hạn 20 request/phút/process, 2 phân tích đồng thời, body 11 MiB trước parser; upload tối đa 10 MiB/20 MP. Text tối đa 10.000 ký tự, 60 giây/case, 30 giây/call, tối đa 3 attempts gồm retry. Chưa có quota theo tài khoản hoặc chống DDoS toàn hệ thống. Mặc định bind loopback và origin 5173; không dùng cấu hình này làm bản triển khai public.

Text được mask trước AI và output nhưng không bảo đảm lọc được mọi dạng PII. Strip EXIF/metadata không che số điện thoại/tài khoản nằm trong pixel; web thông báo ảnh/nội dung sẽ gửi Google và nhắc che trước. AI có thể đọc sai/chưa hiểu ngữ cảnh; quote khớp chỉ giảm bịa dẫn chứng, không chứng minh suy luận đúng. Biên lai không xác nhận tiền đã vào. Hủy ở browser dừng chờ/kết nối phía client; không bảo đảm hủy tác vụ đã tới Google hay hoàn quota.

## Nắm để giải thích

- **Vì sao không để Gemini tự quyết định DANGEROUS?** Model chỉ đưa signal có quote; server kiểm schema/ngữ cảnh và áp dụng rule/policy. Model không có quyền set hard/risk/score.
- **Gemini lỗi có bị mất cảnh báo không?** Rule có chứng cứ vẫn giữ; kết quả PARTIAL/UNKNOWN theo dữ liệu còn lại, không SAFE khi thiếu bước cần thiết.
- **Đã có ảnh nghĩa là xác minh được giao dịch chưa?** Chưa. Hệ thống đọc và đánh giá nội dung, cần kiểm tra giao dịch qua tài khoản/kênh chính thức.
