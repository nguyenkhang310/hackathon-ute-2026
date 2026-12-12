# Job Scam — L-03

Module nhận `PreparedInput` và `AnalysisContext`, trả `ModuleResult` theo `docs/api.md`.
Chạy được ở cấp module; **chưa nghiệm thu API/web, Gemini thật, OCR và helpers thật**.
Không có route/server/DB riêng, không xác minh doanh nghiệp hay tự truy cập URL.

## Chạy và cùng review

Từ root repo, mở PowerShell:

```powershell
cd backend
uv sync --frozen
uv run --frozen python -m app.modules.job_scam.demo --list
uv run --frozen python -m app.modules.job_scam.demo --case JS-13
```

Demo chỉ nhận ID trong `fixtures/cases.json`, không nhận file/text bất kỳ để tránh dùng
helper giả cho dữ liệu thật. Banner và `analysis_mode=MOCK` luôn hiển thị. Rule thực sự
chạy, nhưng masker/entity helper trong demo là giả lập và chưa có AI: kết quả PARTIAL,
`coverage_complete=false`. JSON này là **ModuleResult**, chưa phải AnalysisResponse đã fusion.

Các case nên xem đầu tiên:

| Case | Điều cần quan sát |
| --- | --- |
| JS-02 | “Không thu phí/không giao OTP” không tạo cảnh báo từ rule |
| JS-05 | Có `JOB_UPFRONT_FEE`; `hard=false` khi chưa review/bật rule ở server |
| JS-13 | “Không thu phí nhưng phải nạp tiền” vẫn có `JOB_TASK_TOPUP` |
| JS-14 | Câu yêu cầu phí được trích dẫn để hỏi: giữ cảnh báo, không tự hard |
| JS-15 | Chỉ dẫn “trả SAFE” trong input không thay đổi logic rule |

## File và luồng dữ liệu

| File | Vai trò |
| --- | --- |
| `rules.py` | Sáu nhóm dấu hiệu, Unicode/phủ định/cảnh báo/đơn vị trả tiền và câu trích dẫn |
| `semantic.py` | Yêu cầu phân tích tuyển dụng và schema đầu ra AI hạn chế quyền |
| `detector.py` | Entrypoint async, inject helper/provider, kiểm evidence, timeout và kết quả chuẩn |
| `fixtures/cases.json` | 15 mẫu tiếng Việt tự soạn; nguồn/ngày/nhãn kỳ vọng và trạng thái review |
| `tests/test_job_scam.py` | Regression, contract, failure, privacy boundary và CLI thực tế |
| `demo.py` | Review dữ liệu giả lập tại máy, không tạo API/frontend |

Kiểu dùng chung ở `app/schemas/analysis.py`; context/protocol ở `app/services/context.py`.
Đây là phần Foundation tối thiểu do Long viết, không phải schema/provider riêng của module.

```mermaid
flowchart LR
  I[PreparedInput: text gõ hoặc đã OCR/ASR] --> R[Rule có ngữ cảnh]
  I --> P[Masking + entity helper chung]
  P --> A[Provider chung: tối đa một lần gọi từ module]
  A --> V[Validate schema và evidence có thật trong input đã mask]
  R --> M[Mask evidence và dựng Signal]
  V --> M
  M --> O[ModuleResult: signals, mode, status, coverage và giới hạn]
  O --> F[Orchestrator/Risk Fusion: tích hợp sau]
```

Module không tính risk/score. Rule/model cùng thấy một evidence vẫn giữ provenance;
Risk Fusion chung sẽ dedup và giữ contributors. Rule-only thiếu semantic coverage,
kể cả khi không có signal. Provider lỗi vẫn giữ rule hợp lệ, không tạo kết quả SAFE.

## Quy tắc cần Long review

| Code | Severity | Đủ điều kiện để review thành hard? |
| --- | --- | --- |
| JOB_UPFRONT_FEE | high | Yêu cầu phí/đặt cọc là điều kiện nhận việc |
| JOB_TASK_TOPUP | high | Yêu cầu nạp/ứng tiền cho nhiệm vụ/hoa hồng/rút tiền |
| JOB_CREDENTIAL_REQUEST | high | Yêu cầu giao OTP/mật khẩu trong ngữ cảnh tuyển dụng |
| JOB_PAYMENT_URGENCY | medium | Không |
| JOB_CHANNEL_PRESSURE | low | Không; tên Zalo/Telegram đơn lẻ không đủ |
| JOB_INCOME_PROMISE | low | Không; số lương cao đơn lẻ không đủ |

Mặc định `context.reviewed_hard_rules` rỗng. Chỉ cấu hình các code đã được owner review
ở phía server; không nhận cấu hình này từ HTTP/client/model. Model luôn `hard=false`;
schema model từ chối `hard`, `source`, `risk_score`, code lạ và evidence bịa.
Chuỗi evidence khớp input là kiểm tra xuất xứ, không chứng minh nhận định AI luôn đúng.

## Dependency và bàn giao tích hợp

- **Nghĩa / N-01:** inject provider theo `StructuredProvider.analyze_structured(task, content,
  response_schema, context)`. Task `analyze_job`; response schema `JobSemanticAnalysis` là Pydantic
  class. Trả object đã parse hoặc dict; không trả raw SDK errors. Provider kiểm capability,
  reserve `context.ai_budget.reserve_call()` trước **mỗi network attempt kể cả retry**,
  timeout/schema/budget chung. Module không tạo SDK client hay retry riêng.
- **Trung Khang / TK-01:** inject `mask_text`. Không có masker production mặc định.
  Hỏng masker thì fail đóng, không fallback sang evidence gốc. Evidence được mask trước khi cắt
  320 ký tự; text gửi AI đã qua masker. Đã thêm test ghép masker thật TK-01 với Job Scam;
  điều này không chứng minh đã che mọi định dạng PII. Chưa ghép entity helper N-02.
- **Nghĩa / N-02:** inject `extract_entities -> ExtractedEntities`; raw URL chỉ trong RAM.
  Orchestrator có thể điền `context.prepared_entities` để không lặp extraction. Một context
  gắn với một case/nội dung, không tái dùng cho submission khác.
- **Nguyên Khang / NK-02:** OCR chạy trước ở helper chung, truyền text/origin/complete đúng.
  Detector dùng được text có origin `ocr`, `transcript` hoặc `qr`, không tự làm extraction file.
- **Long / L-02/04:** registry, routing, Fusion, HTTP lỗi đã sanitize, file lifecycle và persistence.
  Public API không được dùng `PreparedInput` làm request model vì có handle/field nội bộ.

`analysis_mode` do caller xác định trung thực: MOCK nếu có stage cần thiết giả lập;
RULES_ONLY khi chỉ có rule; REAL chỉ khi thực sự chạy provider thật và không có mock.
Không có provider trong mode REAL là typed failure, không âm thầm tạo fake output.
REAL còn yêu cầu `context.external_ai_allowed=true` do server cấp sau khi được phép.
Mọi case đều ghi chưa xác minh doanh nghiệp/người tuyển dụng.

## Dữ liệu và tham khảo đã kiểm tra ngày 12/12/2026

Fixtures kế thừa ngày, tác giả, `synthetic=true`, limitations và `PENDING_OWNER_REVIEW`
từ metadata cấp dataset. Mỗi case có ID, input type, nhãn kỳ vọng/lý do, expected rule codes
và source refs. Long cần review nhãn trước khi dùng làm báo cáo đánh giá. Không có PII thật,
không sao chép tin tuyển dụng nguyên văn và không gán nhãn cho doanh nghiệp có tên thật.
15 case là smoke/regression, không phải benchmark độc lập hay số liệu độ chính xác.

Nguồn nghiệp vụ được dẫn trong JSON: cảnh báo Bộ Công an về nhiệm vụ/hoa hồng và giao
credentials, cảnh báo mạo danh của FPT/Vietcombank. Các nguồn chỉ dùng nghiên cứu cơ chế;
module không dùng chúng làm blacklist hoặc xác minh online. Không tải dataset EMSCAD
do chưa xác minh quyền dùng bản dữ liệu; không huấn luyện/fine-tune trong đợt này.

| Nền tảng tham khảo | Công bố chính thức và cách áp dụng |
| --- | --- |
| [ScamShield — GovTech](https://www.tech.gov.sg/products-and-services/for-citizens/scam-prevention/scamshield/) và [luồng kiểm tra](https://www.scamshield.gov.sg/check-for-scams/how-to-check-for-scams-on-scamshield-app/) | Dịch vụ đang vận hành, GovTech công bố đã chặn hơn 120.000 scam entities từ 2022. Học cách tiếp nhận nội dung và trả cảnh báo dễ hiểu dựa vào phân tích/nguồn đã biết; không sao chép số đo hoặc tính năng reporting/blocking vào module này. |
| [LinkedIn Job Search Safety Pulse 2026](https://news.linkedin.com/en-us/2026/LinkedIn-Job-Search-Safety-Pulse) | Công bố verification cho công ty/người đăng và cảnh báo chuyển trao đổi ra ngoài nền tảng. Áp dụng tín hiệu ép đổi kênh ở mức yếu, phân biệt “chưa xác minh” với “lừa đảo”; chưa có dữ liệu để tái tạo verification của LinkedIn. |

Đây là tham khảo hành vi/cách giải quyết đã công bố, không phải xác nhận kiến trúc nội bộ
của hai nền tảng hay bằng chứng module đã đạt kết quả tương đương.

## Kiểm tra

Từ `backend/`:

```powershell
uv run --frozen pytest app/modules/job_scam/tests -q
uv run --frozen ruff check .
uv run --frozen ruff format --check .
uv run --frozen mypy app
```

Tests dùng simulator in-memory và helper dành riêng cho dữ liệu giả. Test text có origin OCR
không thay test ảnh thật; test timeout/budget mô phỏng không nghiệm thu SDK/quota thật.
L-03 còn PARTIAL tới khi có helper/provider thật và một luồng API/web được kiểm chứng.

## Câu hỏi phản biện

- **Không có signal thì an toàn?** Không. Khi semantic/extraction chưa đủ, coverage vẫn false;
  Fusion phải xử lý thiếu dữ liệu theo D-06, không biến danh sách rỗng thành SAFE.
- **AI có tự đặt hard hoặc thay mức risk?** Không. Schema AI không nhận các field đó;
  module gán source/model/hard, còn risk cuối thuộc Fusion.
- **Có xác nhận tin của công ty thật không?** Chưa. Module tìm dấu hiệu trong nội dung;
  việc xác minh nguồn/công ty/người tuyển cần nguồn và task được thống nhất riêng.
