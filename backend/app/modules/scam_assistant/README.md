# ShipCODE SENTINAL — Scam Assistant và OCR

Nguyên Khang bàn giao phần Scam Assistant/OCR cho Trung Nghĩa; Voice optional do đồng đội phụ trách riêng. HTTP chung đã nối Assistant, Phishing, Job Scam và persistence. Module này dùng provider chung và dependency khóa trong `backend/uv.lock`, gồm `google-genai==2.34.0`; Gemini là dịch vụ ngoài, không phải model local. Cấu hình mẫu hiện dùng `gemini-3-flash-preview`, mặc định dev `AI_PROVIDER=mock`. [Cách chạy và giới hạn hiện hành](INTEGRATION.md); [LIVE_TESTS.md](LIVE_TESTS.md) chỉ lưu diagnostic lịch sử, không chứng minh cấu hình hiện tại đã chạy live.

## Đối chiếu và giải thích hiện hành

`knowledge.json` có 12 quy tắc, 8 mẫu hành vi, 8 nguồn công khai (4 Việt Nam, 4 FTC). Backend trả reason có quote và cơ chế; web cho mở điều kiện/counterexample/nguồn và phân biệt rule/AI. Đây là hướng dẫn hành vi, không phải blacklist, xác minh người gửi hoặc bộ luật pháp lý. Cách cập nhật tại [REFERENCE_GUIDE.md](REFERENCE_GUIDE.md); provenance tại [SOURCES.md](SOURCES.md).

## 1. Module giúp người dùng làm gì?

Người dùng dán tin nhắn hoặc gửi ảnh chụp. Module tìm yêu cầu đáng ngờ, chỉ ra đoạn nội dung liên quan và gợi ý việc cần làm tiếp theo bằng tiếng Việt ngắn gọn.

| Nhóm dấu hiệu | Ví dụ | Mã |
| --- | --- | --- |
| Xin mã xác thực | “Gửi mã OTP cho tôi” | `SA_OTP_REQUEST` |
| Xin mật khẩu/PIN | “Cung cấp mật khẩu…” | `SA_PASSWORD_REQUEST` |
| Nhập mã qua link | “Nhập OTP vào đường dẫn…” | `SA_OTP_LINK_ENTRY` |
| Mượn danh cơ quan/ngân hàng | Kèm yêu cầu tiền/mã và ngữ cảnh thúc ép | `SA_AUTHORITY_PRESSURE` |
| Ép chuyển tiền gấp | “Chuyển tiền trong 5 phút” | `SA_URGENT_TRANSFER` |
| Cản xác minh | Vừa xin tiền/mã vừa yêu cầu giữ bí mật | `SA_SECRECY_REQUEST` |
| Người thân gặp nạn | Xin tiền kèm cấp cứu, số mới… | `SA_FAMILY_EMERGENCY` |
| Điều khiển thiết bị | Cài AnyDesk/chia sẻ màn hình liên quan tài khoản | `SA_REMOTE_CONTROL_REQUEST` |
| Phí trước để nhận thưởng | Đóng phí nhận thưởng, hoàn tiền, mở khóa | `SA_ADVANCE_FEE_REWARD` |
| “Tài khoản an toàn” | Chuyển tiền phục vụ điều tra | `SA_TRANSFER_FOR_INVESTIGATION` |
| Thúc ép bằng biên lai | Tự nhận đã chuyển tiền rồi ép giao hàng | `SA_RECEIPT_PRESSURE` |
| Chuyển thêm/chuyển trả | Yêu cầu chuyển tiếp sang tài khoản khác | `SA_EXTRA_PAYMENT_REQUEST` |

Đây là dấu hiệu cần xem xét. Chúng không xác minh người gửi là ai, người đó phạm tội, hoặc biên lai có giao dịch thật. Yêu cầu chuyển tiền gấp giữa người quen vẫn có thể hợp lệ.

## 2. Luồng đang có trong code

```mermaid
flowchart LR
  T[Text đã chuẩn bị] --> R[Quy tắc theo ngữ cảnh]
  I[Ảnh đã qua prepare_file] --> V[Adapter vision chung]
  V --> T
  T --> P[Che dữ liệu văn bản]
  P --> A[Provider structured chung]
  A --> C[Kiểm tra schema và trích dẫn]
  R --> M[ModuleResult]
  C --> M
  M --> G[Gợi ý xác minh ngắn]
  M --> F[API chung và Fusion với Phishing hoặc Job]
  F --> D[Metadata đã che trong PostgreSQL]
  F --> W[Web hoặc Telegram optional]
```

- Rules chạy trước, có xử lý phủ định, lời cảnh báo, Unicode tiếng Việt và OTP viết `O.T.P`/ký tự ẩn. Các heuristic này có giới hạn, không hiểu hết tiếng Việt.
- Rule mạnh không bị AI xóa/hạ mức chỉ vì AI trả “không thấy dấu hiệu”. Model luôn `hard=false`.
- Bốn nhóm rule có thể tạo hard khi đúng yêu cầu trực tiếp: OTP, mật khẩu/PIN, phí nhận thưởng/mở khóa, tiền “điều tra/tài khoản an toàn”. Nội dung trích lại để hỏi được giữ cảnh báo nhưng không tạo hard floor. Entrypoint local hiện chỉ bật ba mã đầu qua allowlist server; mã điều tra chưa bật hard ở HTTP. Long + Trung Khang cần review policy trước release chung.
- Text gửi AI đi qua `privacy.mask_text` chung và lớp lọc evidence của module. Bộ lọc phụ che thêm số, bí mật dạng token và bỏ path/query/fragment của URL trong quote; việc này có thể làm mất bớt chi tiết hữu ích.
- Model chỉ chọn code trong catalog, quote và confidence. Schema sai, quote bịa, quote bỏ mất phủ định, field `hard/risk` do model tự thêm đều bị từ chối. Quote chỉ được chuẩn hóa hoa/thường, khoảng trắng và Unicode tương đương khi đối chiếu; không bỏ dấu tiếng Việt để “hợp thức hóa” bằng chứng.
- Một lần phân tích text gọi provider tối đa một lần; module không retry. Ảnh có tối đa một lần extraction + một lần text analysis, timeout mỗi bước tối đa 30 giây. `provider_context` gốc được chuyển nguyên vẹn để provider/orchestrator quản lý deadline và tổng ngân sách chung.
- Provider thiếu/lỗi/timeout → `PARTIAL`, `coverage_complete=false`, giữ dấu hiệu rule. Không có signal khi chưa đủ coverage không được coi là SAFE.
- URL có scheme, `www.` hoặc bare domain công khai được helper nhận offline bằng PSL; bare domain nhận HTTPS nội bộ để parse, không chứng minh đích hỗ trợ HTTPS. Không mở link, sửa chữ OCR hoặc đoán `hxxp`. URL trong text/OCR được orchestrator đưa thêm qua Phishing, không để detector gọi nhau.
- `build_guidance` trả tối đa 3 lý do, 3 hành động, 2 câu hỏi bổ sung. Tất cả câu chữ do server định sẵn. Nguồn đi kèm chỉ là hướng dẫn phòng tránh chung, không phải tra cứu/xác minh trường hợp vừa gửi.

## 3. File nào làm việc gì?

| File | Vai trò |
| --- | --- |
| `detector.py` | `analyze`, ghép rule + provider, lỗi/fallback, dedup, `analyze_image` tiện dụng |
| `rules.py`, `normalization.py` | Điều kiện theo ngữ cảnh và giữ vị trí quote trong nội dung gốc |
| `model_output.py`, `evidence.py` | JSON strict, loại field lạ/quote sai/phủ định, che quote trả ra |
| `prompts.py` | Prompt có phiên bản và JSON schema cho task `scam_assistant` |
| `catalog.py`, `guidance.py` | 12 nhóm dấu hiệu và hướng dẫn tiếng Việt kiểm soát được |
| `receipt.py` | Nhận diện nội dung biên lai/hóa đơn, chỉ trả loại nhãn đã thấy và trạng thái chưa xác minh |
| `contracts.py` | Protocol/TypedDict và adapter nội bộ cho dependency injection; không phải HTTP schema thứ hai |
| `../../services/preprocessing/image.py` | Ảnh PNG/JPEG đã validate → gọi vision chung → kiểm tra extraction |
| `fixtures/`, `tests/`, `evaluate.py` | Mẫu tự tạo, kiểm thử độc lập và đánh giá rule có nêu ca sai |

Module không tạo server, DB hoặc SDK client. Core detector dùng standard library và helper privacy/files; `integration.py` chuyển sang Pydantic/schema/provider chung. HTTP/vision dùng dependency đã khóa trong backend/uv.lock. Test mặc định cần pytest và Pydantic để kiểm chứng tương thích kết quả có `model_dump()`; không cần SDK/key Gemini. Diagnostic LIVE là lệnh riêng, có guard `--live`, cần SDK/key và có thể phát sinh phí/quota.

## 4. Long và Nghĩa tích hợp như thế nào?

Contract chung ở [docs/api.md](../../../../docs/api.md). Shared context/schema/provider đã có. Điểm nối thực thi là `integration.analyze_shared`, không truyền thẳng GeminiProvider vào protocol cũ của detector:

```python
from app.modules.scam_assistant.integration import analyze_shared

# prepared_input: schema PreparedInput chung; context: AnalysisContext chung.
# Giữ cùng instance context để chia sẻ deadline, budget và active file handle.
module_result = await analyze_shared(prepared_input, context)
```

Adapter chuyển task nội bộ `scam_assistant` sang task chung `analyze_scam`, schema Pydantic Observation; key/client/retry vẫn ở provider chung. `analyze_shared` áp dụng allowlist hard server, validate ModuleResult và giới hạn 64 signals. Không nhận mode/budget/hard policy từ HTTP.

Image helper chạy trong `validated_media`/vòng đời upload; HTTP thử QR local trước, OCR một lần khi được phép, rồi tái sử dụng text. `api/analysis.py` điều phối Assistant/Phishing/Job, ghép kết quả và lưu metadata đã che qua repository chung. Không có server, DB hoặc provider riêng cho Assistant. Long giữ phần tích hợp chung; Nghĩa phụ trách module và provider/data theo phân công mới.

OCR ngoài cần Gemini thật, `ALLOW_EXTERNAL_MEDIA=true` và quyền gửi ảnh; mặc định tắt. Bỏ metadata không che PII trong pixel. Web/Telegram nhắc người dùng che trước; không log/lưu raw ảnh/OCR text. Schema hợp lệ không chứng minh OCR chính xác.

`receipt_assessment` chỉ xuất hiện khi có dấu hiệu tài liệu và ít nhất hai nhãn trường. `settlement` và `image_authenticity` luôn `UNVERIFIED`; không trả giá trị tiền/tài khoản/mã giao dịch từ helper này. Chưa xác minh tiền đã vào, hóa đơn hợp lệ hoặc ảnh bị chỉnh sửa. API không cho kết quả có assessment này thành `SAFE`, vẫn giữ cảnh báo OTP/thúc ép nếu có và giữ incomplete khi OCR thiếu. Chi tiết tại [INTEGRATION.md](INTEGRATION.md).

## 5. Chạy nhanh và kiểm tra

Từ repo root, Python 3.12 và uv:

```sh
cd backend
uv sync --frozen
uv run --frozen pytest -q app/modules/scam_assistant/tests tests/test_http.py
uv run --frozen python -m app.modules.scam_assistant.evaluate
```

Dùng dependency đã khóa của team. Test offline không cần key, không tự gọi SDK thật. Kết quả scoped và giới hạn tại INTEGRATION.md; diagnostic lịch sử không phải hướng dẫn cài runtime riêng.

Thử rule-only, không cần key:

```sh
PYTHONPATH=backend python3.12 - <<'PY'
import asyncio, json
from app.modules.scam_assistant import AssistantContext, PreparedText, analyze, build_guidance
result = asyncio.run(analyze(PreparedText('Ngân hàng yêu cầu gửi mã OTP cho tôi.'), AssistantContext()))
print(json.dumps({'module': result, 'guidance': build_guidance(result)}, ensure_ascii=False, indent=2))
PY
```

Đây là kiểm tra module trong terminal. Endpoint/web end-to-end text/ảnh hiện có; lệnh chạy và bằng chứng ở [INTEGRATION.md](INTEGRATION.md).

## 6. Gemini và Telegram tùy chọn

Runtime dùng provider chung với SDK khóa `2.34.0`. Phát triển ưu tiên mock để tiết kiệm quota; mock không chứng minh OCR hay Gemini live. Khi muốn thử thật, người phụ trách cấu hình root `.env` đã ignore, cấp quyền xử lý dữ liệu và kiểm model/quota của tài khoản.

Cấu hình mẫu an toàn, không có key:

```dotenv
AI_PROVIDER=mock
GEMINI_MODEL=gemini-3-flash-preview
ALLOW_EXTERNAL_MEDIA=false
```

Để OCR thật cần `AI_PROVIDER=gemini`, key hợp lệ và `ALLOW_EXTERNAL_MEDIA=true`. Không đưa key vào `VITE_*`, Git hoặc chat. Timeout/deadline và ngân sách dùng chung, tối đa ba attempts/case tính retry/rotation; không bật tools. Model có trong danh sách không chứng minh modality/quota đã hoạt động.

Telegram dùng cùng backend, không cần SDK bổ sung. Tạo bot với BotFather, lưu `TELEGRAM_BOT_TOKEN` trong root `.env`, gửi `/start` cho bot bằng chat private. Khi backend đã chạy, từ `backend/`:

```sh
python -B -m app.bots.telegram --discover-chat
# Điền ID vừa nhận vào TELEGRAM_ALLOWED_CHAT_IDS trong root .env, rồi:
python -B -m app.bots.telegram --run
```

Python cần dùng môi trường `backend/.venv` đã sync; trên PowerShell có thể thay `python` bằng `.venv/Scripts/python.exe`. Discovery gọi Telegram một lần để in ID private pending, không in nội dung, gửi reply hoặc cập nhật offset. Chạy bot cần allowlist số; group/chat lạ bị bỏ qua, giới hạn 5 yêu cầu/phút/chat và xử lý tuần tự. `TELEGRAM_BACKEND_URL` chỉ cho HTTP loopback. Bot nhận text/ảnh-caption, không audio/Voice, không mở URL; output plain text đã che dữ liệu và tắt preview. Chưa kiểm Telegram live vì chưa có token bot.

`tests/live_gemini.py` và [LIVE_TESTS.md](LIVE_TESTS.md) giữ diagnostic lịch sử của NK, không được app import và không thay adapter chung. Không cài SDK/venv riêng theo kết quả lịch sử để chạy sản phẩm hiện tại. Ngày 12/12/2026, Manager đã kiểm HTTP + Gemini thật với `gemini-3-flash-preview`: bốn ca tổng hợp đạt kỳ vọng, tổng năm attempts; gồm lời phòng tránh OTP, mạo danh xin OTP, ảnh biên lai và ảnh không đọc được. Lượt này tắt database, không kiểm Telegram; thời gian/kết quả cụ thể tại [INTEGRATION.md](INTEGRATION.md). Đây là smoke test, không phải số đo accuracy.

## 7. Hiểu và phản biện đúng thực tế

- **“AI có thể tự bịa bằng chứng rồi kết luận không?”** Model chỉ đề xuất tín hiệu, quote phải khớp text đã cung cấp và qua kiểm tra ngữ cảnh. Điều này giảm bịa quote; chưa chứng minh AI luôn hiểu đúng nghĩa. Fusion thuộc Long.
- **“Mất Gemini có dùng được không?”** Text vẫn có rule và hướng dẫn, nhưng trạng thái PARTIAL. Ảnh chưa đọc được thì cần nhập text/chụp lại; không dùng transcript mẫu thay ảnh người dùng.
- **“Biên lai có giúp xác nhận đã chuyển tiền chưa?”** Chỉ nhận diện nội dung/thúc ép. Người nhận phải kiểm tra giao dịch trong ứng dụng/kênh tài khoản chính thức; module không nối ngân hàng.

Còn hạn chế: câu nói vòng vo, tiếng lóng/ngoại ngữ, thông tin phân tán nhiều câu, ngữ cảnh quan hệ thật, nhiễu/ảnh crop, thông tin nhạy cảm ngoài pattern che hiện có. Chưa có hiệu chỉnh thống kê trên dữ liệu thực; 44 mẫu tự tạo không đại diện người dùng Việt Nam. Xem [fixtures](fixtures/README.md) và [nguồn tham khảo](SOURCES.md).
