# ShipCODE SENTINAL — Scam Assistant/OCR và tích hợp chung

Nguyên Khang bàn giao Assistant/OCR cho Trung Nghĩa; Voice optional do đồng đội phụ trách riêng. HTTP chung hiện đã nối Assistant, Phishing, Job Scam và repository PostgreSQL. Detector không tự tạo server, database, SDK client hoặc quyết định risk cuối. Contract tại [docs/api.md](../../../../docs/api.md); hướng dẫn rule/nguồn tại [README.md](README.md), [REFERENCE_GUIDE.md](REFERENCE_GUIDE.md) và [SOURCES.md](SOURCES.md).

## Chạy và thử

Hai terminal, bắt đầu từ repo root. Nếu server đã chạy thì mở URL, không khởi động thêm một bản.

```sh
# Terminal backend
cd backend
uv sync --frozen --extra qr
uv run --frozen --extra qr uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

```sh
# Terminal frontend
cd frontend/web
npm ci
npm run dev
```

Mở **http://127.0.0.1:5173/#/message**. Vite proxy `/api` đến cổng 8000; có thể đổi `VITE_API_PROXY_TARGET` trong `.env.local` phía web. Backend dùng Python 3.12 và `backend/uv.lock`, gồm `google-genai==2.34.0`; không cài SDK/venv production riêng cho Assistant.

Root `.env.example` dùng mặc định dev `AI_PROVIDER=mock`, `GEMINI_MODEL=gemini-3-flash-preview`, `ALLOW_EXTERNAL_MEDIA=false`; `.env` local có thể bật Gemini/OCR thật. Tên biến giống nhau nhưng giá trị không cần giống template an toàn. Mock không chứng minh Gemini/OCR thật. Muốn gọi thật cần `AI_PROVIDER=gemini`, key hợp lệ và model/quota phù hợp; muốn OCR ngoài còn cần `ALLOW_EXTERNAL_MEDIA=true` và quyền gửi ảnh. **Restart backend sau khi sửa cấu hình**; server cũ vẫn giữ provider/quyền media đã nạp. Không copy key sang `VITE_*`, Git hoặc chat. Strip metadata không che thông tin trong pixel; người dùng cần che trước khi gửi.

- Dán `Ngân hàng yêu cầu gửi mã OTP cho tôi để xác minh tài khoản.` → cảnh báo kèm quote và việc cần làm.
- Dán `Không nên tiết lộ hay gửi mã OTP cho người lạ.` → kiểm tra phủ định/lời phòng tránh; không suy ra yêu cầu cung cấp OTP.
- Tải `fixtures/images/otp_request.png` ở thư mục module → đọc ảnh rồi phân tích cùng pipeline.
- Tải `fixtures/images/unreadable.png` → chưa đủ dữ liệu, không SAFE. Nhập thêm một yêu cầu OTP cạnh ảnh mờ vẫn được cảnh báo từ lời nhập nhưng trạng thái PARTIAL vì chưa đọc được ảnh.
- Nội dung bình thường có thể nhận “Chưa thấy dấu hiệu rõ ràng”; AI thiếu ngữ cảnh thì NEED_REVIEW, không ép chuyển thành SAFE.
- Ảnh QR được thử giải mã local trước, URL giải được đi qua Phishing; không cần Gemini để đọc QR. Text/OCR có URL scheme, `www.` hoặc bare domain công khai được helper nhận offline bằng PSL rồi chạy thêm Phishing. Không mở link/DNS/redirect; bare domain được thêm HTTPS nội bộ để parse, không chứng minh đích hỗ trợ HTTPS.
- Input/hint tuyển dụng chạy Job Scam; ảnh gợi ý Job vẫn giữ Assistant và dùng chung text đã trích xuất. Voice optional có luồng riêng do đồng đội phụ trách, nằm ngoài phạm vi tài liệu này.

Kiểm tra backend không gọi AI: **http://127.0.0.1:8000/api/v1/health**. API này là liveness, không xác nhận model/quota/DB ready.

## Luồng input → output

Text → validate → trích entity trong RAM → Assistant/Job/Phishing theo nội dung và hint → provider structured khi phù hợp → kiểm schema/quote/phủ định → ghép ModuleResult theo policy server → validate AnalysisResponse → lưu metadata đã che → UI/Telegram optional.

Ảnh → kiểm bytes/đuôi/MIME/size/pixels bằng helper TK → bind handle đúng case → QR local trước → OCR tối đa một lần khi được phép → ghép lời nhập kèm có nhãn nguồn → cùng pipeline text. OCR chưa đủ vẫn giữ incomplete; tổng nội dung sau ghép vượt 10.000 ký tự thì cắt và báo giới hạn. Tệp tạm được cleanup kể cả lỗi/cancel; không lưu raw ảnh/OCR text/prompt vào repository.

Hard floor chỉ từ rule nằm trong allowlist server; model luôn `hard=false`, không tự set risk/score. Provider lỗi/timeout vẫn giữ rule có chứng cứ, đánh `PARTIAL`/`UNKNOWN` theo coverage; thiếu bước cần thiết không được coi là `SAFE`. Repository lưu case/signals/executions trong transaction chung. Database đã cấu hình mà lưu thất bại → `PARTIAL`, hạ `SAFE` thành `UNKNOWN`; chưa cấu hình database thì trả giới hạn chưa lưu, không giả có lịch sử.

### Biên lai/hóa đơn: chỉ đánh giá nội dung

`receipt.py` yêu cầu dấu hiệu loại chứng từ và ít nhất hai nhãn trường, như số tiền/mã giao dịch/tài khoản/thời gian/ngân hàng. `receipt_assessment` chỉ trả tên nhãn đã thấy và cờ extraction; không trả các giá trị của trường. `settlement` và `image_authenticity` luôn `UNVERIFIED`.

Chức năng này không nối ngân hàng, xác nhận tiền đã vào, kiểm hóa đơn hợp pháp hay nhận diện ảnh chỉnh sửa. API/schema không cho assessment này nhận `SAFE`; cảnh báo OTP/thúc ép vẫn được giữ, OCR thiếu vẫn incomplete. Người dùng phải tự kiểm tra tiền trong ứng dụng ngân hàng và đối chiếu đơn vị phát hành qua kênh chính thức.

## File và chỗ bàn giao

| File từ repo root | Vai trò |
| --- | --- |
| `backend/app/main.py` | Entrypoint FastAPI, cấu hình env ở startup, health/analyze, validation/error/body/origin/rate/concurrency limits |
| `backend/app/schemas/http.py` | Request/response v1 strict; PreparedInput chung tiếp tục là kiểu nội bộ |
| `backend/app/api/analysis.py` | HTTP JSON/multipart, QR/OCR một lần, routing, ghép kết quả và persistence |
| `backend/app/modules/scam_assistant/integration.py` | Chuyển context/schema sang provider chung; cùng budget, không thêm SDK/client |
| `backend/app/modules/scam_assistant/receipt.py` | Nhận diện nhãn chứng từ, trả trạng thái chưa xác minh |
| `backend/app/services/ai_provider/provider.py`, `vision.py` | Cùng transport/key pool/retry/budget cho text và ảnh; vision chỉ nhận active ValidatedFile với external_ai_allowed |
| `backend/app/services/preprocessing/image.py` | Kiểm kết quả chép chữ, mode và giới hạn; hỗ trợ ExtractionResult chung |
| `backend/app/services/preprocessing/text.py` | Trích entity/URL bằng PSL offline; không fetch URL |
| `backend/app/database/repository.py` | Lưu metadata case/signals/executions bằng transaction |
| `backend/app/bots/telegram.py` | Client tùy chọn gọi lại HTTP chung, không nhân bản detector/risk logic |
| `backend/tests/test_http.py` | Kiểm API, upload, privacy, lỗi, ngân sách, cleanup/cancel; fake provider được ghi rõ, không phải bằng chứng Gemini thật |
| `backend/pyproject.toml`, `backend/uv.lock` | Dependency chung đã khóa; không có SDK production riêng cho Assistant |
| `frontend/web/src/lib/analysisClient.ts`, `apiResponse.ts` | JSON/multipart, module hint, timeout/cancel, validate và map response; không tính risk tại client |

Shared API/schema/fusion/dependency vẫn theo ownership tích hợp của team. Nội dung này mô tả source đang có, không cấp quyền sửa file chung cho agent.

## Telegram tùy chọn

Tạo bot qua BotFather, lưu `TELEGRAM_BOT_TOKEN` trong root `.env`, gửi `/start` bằng chat private. Dùng Python của `backend/.venv` đã sync; từ `backend/`:

```sh
python -B -m app.bots.telegram --discover-chat
# Điền ID private vừa nhận vào TELEGRAM_ALLOWED_CHAT_IDS trong root .env.
python -B -m app.bots.telegram --run
```

Trên PowerShell có thể thay `python` bằng `.venv/Scripts/python.exe`. `--discover-chat` chỉ
dùng lúc chưa có poller: đọc ID private pending một lần, không in nội dung/username,
gửi reply hoặc cập nhật offset. Khi bot đã chạy, gửi **`/id`** ngay trong chat private
để lấy ID của chính mình; không chạy thêm `--discover-chat` hoặc poller thứ hai.

Mặc định `TELEGRAM_PUBLIC_DEMO=false`: chỉ phân tích chat trong allowlist. Người chưa
có quyền nhận thông báo kèm Chat ID của họ, tối đa một thông báo/phút, để gửi cho Nghĩa.
Thêm các ID số vào `TELEGRAM_ALLOWED_CHAT_IDS`, cách nhau bằng dấu phẩy, rồi restart bot.
Token BotFather chỉ đặt ở `TELEGRAM_BOT_TOKEN`; Chat ID không phải token hoặc tên bot.

**Demo công khai được Nghĩa duyệt:** đặt `TELEGRAM_PUBLIC_DEMO=true` trong root `.env`
và restart bot. Mọi người có thể nhắn riêng, không cần có tên trong allowlist; nhóm/bot
và sender không khớp vẫn bị bỏ qua. `.env.example` giữ `false` để tránh vô tình mở bot
trên máy khác. Quay về `false` rồi restart để chỉ nhận team. `TELEGRAM_BACKEND_URL`
mặc định `http://127.0.0.1:8000`, chỉ cho HTTP loopback. Bot đọc `.env` lúc khởi động;
backend và poller là hai tiến trình riêng, phải cùng chạy. Không cần mở port Internet
cho long polling, nhưng máy phải có mạng và không ngủ.

Bot chỉ nhận text hoặc ảnh/caption, không audio/Voice. Giới hạn 5 yêu cầu/phút/chat,
20 lượt phân tích/phút cho cả bot, xử lý tuần tự; quá ngưỡng trả thông báo chờ. Bộ nhớ
theo dõi chat và thông báo có giới hạn 256 chat mỗi loại, không loại bỏ rate limit
đang hiệu lực để nhận chat mới. Đây là giới hạn hỗ trợ demo, không phải chống DDoS.
Ảnh có giới hạn 10 MiB, không tự mở URL. Output plain text tách kết luận, lý do, hướng
xử lý và giới hạn bằng dòng trống; Việt hóa trạng thái, ghi rõ giả lập nếu MOCK,
che dữ liệu và tắt link preview. Hóa đơn/biên lai luôn nhắc chưa xác minh ảnh/giao dịch.
Telegram nhận nội dung người dùng; nếu bật OCR ngoài thì Google có thể nhận pixel ảnh.
Chỉ thử bằng dữ liệu tổng hợp hoặc đã được phép. `getMe` đã xác nhận đúng bot và chat
xác nhận của Nghĩa đã đi qua API thật rồi nhận reply; xem checkpoint bên dưới.
Test MockTransport không thay thế kiểm tra thành viên/ảnh gửi từ điện thoại thật.

## Kiểm chứng thực tế

**Checkpoint sửa OCR/runtime ngày 12/12/2026:** Manager chạy scoped backend gồm Phishing,
Job, Assistant, provider, database, bot và `tests`: sau merge `1104676`, **1.743 passed +198 subtests**,
84,56 giây, gồm 9 tests PostgreSQL thật. Sau merge tiếp `aabd4b9`, **96 tests** posting/HTTP
Job/HTTP ảnh/visual contract đạt trong 6,67 giây; không rerun toàn repo native/Voice.
Web **66 tests**, TypeScript/build và extension
**8 tests** đạt. Một warning Starlette/httpx deprecation; không chứng minh toàn repo
Voice Windows đã chạy. Ruff/mypy file API đã đạt.

Backend thật đã restart với Gemini/media bật: bốn ca synthetic qua HTTP + Gemini + DB
đều đạt kỳ vọng. Lời phòng tránh OTP `SAFE/ANALYZED` (11.531 ms); ảnh biên lai ép giao
hàng `SUSPICIOUS/ANALYZED` (19.266 ms), hóa đơn `UNKNOWN/NEED_REVIEW` (14.641 ms),
ảnh không đọc được `UNKNOWN/NEED_REVIEW` (2.437 ms). Hai loại chứng từ giữ `UNVERIFIED`.
Chrome thật gửi hai ảnh và kiểm thông báo nhìn thấy trên desktop/mobile 390px, không
tràn ngang. Bot thật @shipcode_sentinel_bot đã nhận text và ảnh trong private allowlist,
gọi API thật rồi gửi reply thành công; ảnh trả DANGEROUS/ANALYZED/REAL và nhận diện
biên lai chuyển tiền. Không suy ra tính xác thực ảnh/giao dịch. OCR tắt/thiếu provider/timeout/hết budget có regression riêng; caption OTP
vẫn nguy hiểm và giữ thông báo ảnh thiếu dữ liệu. Đây là smoke synthetic, không đo
accuracy OCR, phát hiện chỉnh sửa ảnh hoặc xác thực giao dịch. Reviewer xác nhận
finding thông báo ảnh bị che đã đóng trong source; không phải Gatekeeper PASS.

Các số dưới đây là **lịch sử checkpoint trước**; artifact local ở đường dẫn đã nêu
được cập nhật checkpoint mới, không dùng số lịch sử thay cho kết quả mới nhất.

Các kết quả dưới đây do QA/Manager chạy và bàn giao ngày 12/12/2026; người cập nhật tài liệu không tự chạy lại toàn bộ suite hoặc tự nhận nghiệm thu độc lập.

| Phạm vi | Kết quả quan sát | Giới hạn |
| --- | --- | --- |
| Bot/receipt/HTTP | 62 passed + 34 subtests | Unit/integration giả lập provider/Telegram; không phải bot live |
| Hồi quy scoped backend | 183 passed + 63 subtests | Chỉ nhóm test được giao; không phải toàn backend |
| Web | 63 passed; build thành công | Không thay thế thử camera/điện thoại vật lý |
| HTTP + Gemini thật, model `gemini-3-flash-preview` | 4/4 ca đạt kỳ vọng, tổng 5 attempts | Dữ liệu tổng hợp, database tắt trong lượt này; không phải accuracy benchmark |

Lượt Gemini hiện hành:

| Ca | Kết quả HTTP 200 / REAL | Attempts | Thời gian |
| --- | --- | --- | --- |
| Lời phòng tránh OTP | `SAFE / ANALYZED` | 1 | 11.050 ms |
| Mạo danh cơ quan, xin OTP | `DANGEROUS / PARTIAL`, giữ hai rule OTP và mạo danh | 1 | 9.677 ms |
| Ảnh biên lai kèm thúc ép | `SUSPICIOUS / ANALYZED`, năm nhãn trường, hai cờ `UNVERIFIED` | 2 | 19.280 ms |
| Ảnh không đọc được | `UNKNOWN / NEED_REVIEW`, `EXTRACTION_FAILED` | 1 | 3.292 ms |

Số đo chỉ là bốn ca smoke, không chứng minh độ chính xác thực tế hay SLA. Artifact local của Manager: `docs-nghia/evaluation/assistant-shared-live.json` (không cần đưa dữ liệu/key lên Git). [LIVE_TESTS.md](LIVE_TESTS.md) và `tests/live_gemini.py` là diagnostic lịch sử, không phải hướng dẫn cài SDK/model khác cho sản phẩm hiện hành.

Lệnh có thể dùng để chạy lại nhóm chức năng liên quan, từ `backend/` với môi trường đã sync:

```sh
uv run --frozen --extra qr pytest -q app/bots/test_telegram.py app/modules/scam_assistant/tests/test_receipt.py tests/test_http.py
uv run --frozen --extra qr pytest -q app/modules/scam_assistant/tests
uv run --frozen --extra qr python -m app.modules.scam_assistant.evaluate
```

`evaluate` dùng 44 tình huống tự tạo để kiểm tín hiệu rule; không đo chất lượng OCR/Gemini hay độ chính xác trên người dùng thực. Không gộp số này với đánh giá URL/ML của Phishing. Chưa có chứng từ tài chính được xác minh hoặc triển khai public từ những lượt test trên. Telegram live mới xác minh riêng tại checkpoint mới, không suy ra từ unit test lịch sử.

## Giới hạn và trade-off

Core module vẫn có protocol để unit test; `integration.py` chuyển sang contract production chung. Việc nối HTTP/routing/persistence không tự chứng minh mọi dependency ngoài đã ready; test phải ghi riêng DB thật, fake provider và Gemini thật.

API local giới hạn mặc định 20 request/phút/process, 4 phân tích đồng thời, body 10 MiB + 128 KiB trước parser; upload tối đa 10 MiB/20 MP. Text tối đa 10.000 ký tự, 60 giây/case, 30 giây/call, tối đa 3 attempts gồm retry/rotation. Chưa có quota theo tài khoản hoặc bằng chứng chống DDoS toàn hệ thống. Mặc định bind loopback và origin dev; không dùng cấu hình này làm bản triển khai public.

Text được mask trước AI và output nhưng không bảo đảm lọc được mọi dạng PII. Strip EXIF/metadata không che số điện thoại/tài khoản nằm trong pixel; web thông báo ảnh/nội dung sẽ gửi Google và nhắc che trước. AI có thể đọc sai/chưa hiểu ngữ cảnh; quote khớp chỉ giảm bịa dẫn chứng, không chứng minh suy luận đúng. Biên lai không xác nhận tiền đã vào. Hủy ở browser dừng chờ/kết nối phía client; không bảo đảm hủy tác vụ đã tới Google hay hoàn quota.

## Nắm để giải thích

- **Vì sao không để Gemini tự quyết định DANGEROUS?** Model chỉ đưa signal có quote; server kiểm schema/ngữ cảnh và áp dụng rule/policy. Model không có quyền set hard/risk/score.
- **Gemini lỗi có bị mất cảnh báo không?** Rule có chứng cứ vẫn giữ; kết quả PARTIAL/UNKNOWN theo dữ liệu còn lại, không SAFE khi thiếu bước cần thiết.
- **Đã có ảnh nghĩa là xác minh được giao dịch chưa?** Chưa. Hệ thống đọc và đánh giá nội dung, cần kiểm tra giao dịch qua tài khoản/kênh chính thức.
