# ShipCODE SENTINAL — phần backend của Nguyên Khang (NK-02)

Đã nối web → API local → provider Gemini chung cho tin nhắn và ảnh PNG/JPEG. Model local: `gemini-3.5-flash-lite`. Đã thử thật bằng Chrome desktop/mobile và kiểm thử offline; không coi đây là nghiệm thu ba module/DB/triển khai production. [Cách chạy, file thay đổi, kiểm thử và phần bàn giao](INTEGRATION.md). [Lịch sử diagnostic riêng](LIVE_TESTS.md) được giữ để không trộn kết quả SDK cũ với HTTP thật.

## Đối chiếu và giải thích hiện hành

Đã có bộ tham chiếu `knowledge.json`: 12 quy tắc, 8 mẫu hành vi, 8 nguồn công khai theo từng rule. Backend trả reason có quote + cơ chế; web cho mở điều kiện/counterexample/nguồn và phân biệt rule/AI. Không đổi API/risk_score hoặc kiểm blacklist. Cách cập nhật, demo, trade-off và test tại [REFERENCE_GUIDE.md](REFERENCE_GUIDE.md); nguồn/repo đã kiểm tại [SOURCES.md](SOURCES.md).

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
  M --> F[Tổng hợp một module và HTTP response v1]
```

- Rules chạy trước, có xử lý phủ định, lời cảnh báo, Unicode tiếng Việt và OTP viết `O.T.P`/ký tự ẩn. Các heuristic này có giới hạn, không hiểu hết tiếng Việt.
- Rule mạnh không bị AI xóa/hạ mức chỉ vì AI trả “không thấy dấu hiệu”. Model luôn `hard=false`.
- Bốn nhóm rule có thể tạo hard khi đúng yêu cầu trực tiếp: OTP, mật khẩu/PIN, phí nhận thưởng/mở khóa, tiền “điều tra/tài khoản an toàn”. Nội dung trích lại để hỏi được giữ cảnh báo nhưng không tạo hard floor. Entrypoint local hiện chỉ bật ba mã đầu qua allowlist server; mã điều tra chưa bật hard ở HTTP. Long + Trung Khang cần review policy trước release chung.
- Text gửi AI đi qua `privacy.mask_text` chung và lớp lọc evidence của module. Bộ lọc phụ che thêm số, bí mật dạng token và bỏ path/query/fragment của URL trong quote; việc này có thể làm mất bớt chi tiết hữu ích.
- Model chỉ chọn code trong catalog, quote và confidence. Schema sai, quote bịa, quote bỏ mất phủ định, field `hard/risk` do model tự thêm đều bị từ chối. Quote chỉ được chuẩn hóa hoa/thường, khoảng trắng và Unicode tương đương khi đối chiếu; không bỏ dấu tiếng Việt để “hợp thức hóa” bằng chứng.
- Một lần phân tích text gọi provider tối đa một lần; module không retry. Ảnh có tối đa một lần extraction + một lần text analysis, timeout mỗi bước tối đa 30 giây. `provider_context` gốc được chuyển nguyên vẹn để provider/orchestrator quản lý deadline và tổng ngân sách chung.
- Provider thiếu/lỗi/timeout → `PARTIAL`, `coverage_complete=false`, giữ dấu hiệu rule. Không có signal khi chưa đủ coverage không được coi là SAFE.
- `build_guidance` trả tối đa 3 lý do, 3 hành động, 2 câu hỏi bổ sung. Tất cả câu chữ do server định sẵn. Nguồn đi kèm chỉ là hướng dẫn phòng tránh chung, không phải tra cứu/xác minh trường hợp vừa gửi.

## 3. File nào làm việc gì?

| File | Vai trò |
| --- | --- |
| `detector.py` | `analyze`, ghép rule + provider, lỗi/fallback, dedup, `analyze_image` tiện dụng |
| `rules.py`, `normalization.py` | Điều kiện theo ngữ cảnh và giữ vị trí quote trong nội dung gốc |
| `model_output.py`, `evidence.py` | JSON strict, loại field lạ/quote sai/phủ định, che quote trả ra |
| `prompts.py` | Prompt có phiên bản và JSON schema cho task `scam_assistant` |
| `catalog.py`, `guidance.py` | 12 nhóm dấu hiệu và hướng dẫn tiếng Việt kiểm soát được |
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

Image helper phải chạy trong `validated_media`/vòng đời upload, gọi vision một lần và tái sử dụng text; không cho module tự resolve path client. Phần nối hiện tại ở `services/analysis.py`, chỉ tổng hợp một module. Long tiếp tục global routing/fusion; provider/entity helpers của Nghĩa đã được inject và kiểm thử. Không có field câu hỏi bổ sung/background links mới trong public response.

Ảnh chứa PII trong pixel vẫn có thể gửi ra Google dù đã bỏ metadata. Web thông báo trước thao tác; không log/lưu raw ảnh/OCR text. Schema hợp lệ không chứng minh ảnh được đọc chính xác. Chi tiết và giới hạn tại [INTEGRATION.md](INTEGRATION.md).

## 5. Chạy nhanh và kiểm tra

Từ repo root, Python 3.12 và uv:

```sh
cd backend
uv sync --frozen
uv run --frozen pytest -q app/modules/scam_assistant/tests tests/test_http.py
uv run --frozen python -m app.modules.scam_assistant.evaluate
```

Dùng dependency đã khóa của team. Test offline không cần key, không tự gọi SDK thật. Bộ test đầy đủ và kết quả tại INTEGRATION.md; diagnostic opt-in cũ ở mục 6.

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

## 6. Kiểm thử Gemini thật và model local

Đã xác thực key, lấy danh sách model của tài khoản và thử structured text/vision thật bằng Google SDK. Kết quả, lỗi 504/timeout và các ca PARTIAL được ghi ở [LIVE_TESTS.md](LIVE_TESTS.md). Không coi mọi lần gọi AI là thành công chỉ vì có kết nối.

Cấu hình chỉ ở root `.env` đã ignore, quyền đọc/ghi `0600`. `.env.example` giữ key trống. Module runtime vẫn nhận provider qua context; **không có provider production thứ hai** trong module.

```dotenv
AI_PROVIDER=gemini
GEMINI_MODEL=gemini-3.5-flash-lite
```

Không dán key vào terminal/chat, không đưa key vào `VITE_*`. SDK diagnostic dùng API `v1`, thinking `low`, output tối đa 2048 tokens, timeout 30 giây/call, deadline 60 giây/case, tối đa 3 call/case, không retry ngầm/tools/function calling. Đây là cấu hình diagnostic lịch sử; provider chung dùng SDK đã khóa và đã có smoke test HTTP/vision riêng ở INTEGRATION.md. Model có trong model list không tự chứng minh modality/quota đã chạy.

Chạy lại **chỉ khi muốn gọi API thật**, từ repo root, venv test riêng ở mục 5:

```sh
/tmp/sentinal-nk-tests/bin/python -m pip install google-genai==3.9.0 python-dotenv==1.2.4
PYTHONPATH=backend /tmp/sentinal-nk-tests/bin/python -m app.modules.scam_assistant.tests.live_gemini --live --report /tmp/sentinal-gemini-report.json
```

Mặc định đọc model/key từ `.env`. `--quick` chỉ thử một text; `--case sa20 --case image-ordinary.png` chạy riêng các ca cần kiểm tra; `--model` thử model khác mà không sửa config; `--interval 4` giảm nhịp gọi giữa ca. Không truyền `--live` thì dừng trước khi tải credentials/gọi SDK. Suite pytest thường không chạy lệnh này.

`tests/live_gemini.py` là **test transport**: gọi SDK thật, inject kết quả vào module/image helper thật và dùng upload/privacy chung. Nó không được app import, không đăng ký vào registry runtime, không thay thế adapter chung của Nghĩa. Chỉ gửi 8 text và 3 ảnh synthetic đã xác định; không đọc file người dùng tùy ý hoặc gọi URL từ tin nhắn. Report không chứa key, header, prompt đầy đủ hay SDK error message; snippets được mask. Model có thể trả PARTIAL hợp lệ khi thiếu ngữ cảnh; báo cáo giữ các expectation không đạt thay vì đổi test cho xanh.

## 7. Hiểu và phản biện đúng thực tế

- **“AI có thể tự bịa bằng chứng rồi kết luận không?”** Model chỉ đề xuất tín hiệu, quote phải khớp text đã cung cấp và qua kiểm tra ngữ cảnh. Điều này giảm bịa quote; chưa chứng minh AI luôn hiểu đúng nghĩa. Fusion thuộc Long.
- **“Mất Gemini có dùng được không?”** Text vẫn có rule và hướng dẫn, nhưng trạng thái PARTIAL. Ảnh chưa đọc được thì cần nhập text/chụp lại; không dùng transcript mẫu thay ảnh người dùng.
- **“Biên lai có giúp xác nhận đã chuyển tiền chưa?”** Chỉ nhận diện nội dung/thúc ép. Người nhận phải kiểm tra giao dịch trong ứng dụng/kênh tài khoản chính thức; module không nối ngân hàng.

Còn hạn chế: câu nói vòng vo, tiếng lóng/ngoại ngữ, thông tin phân tán nhiều câu, ngữ cảnh quan hệ thật, nhiễu/ảnh crop, thông tin nhạy cảm ngoài pattern che hiện có. Chưa có hiệu chỉnh thống kê trên dữ liệu thực; 44 mẫu tự tạo không đại diện người dùng Việt Nam. Xem [fixtures](fixtures/README.md) và [nguồn tham khảo](SOURCES.md).
