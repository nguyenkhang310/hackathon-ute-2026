# ShipCODE SENTINAL — API contract v1

**Trạng thái:** đặc tả đã chốt cho L-01; endpoint/schema chưa được triển khai. **Writer:** Long. Đổi field/enum phải cập nhật tài liệu, Pydantic, fixture, test và caller liên quan cùng một thay đổi.

## 1. HTTP và transport

- `GET /api/v1/health`: liveness; không gọi Gemini, không trả secrets hoặc hứa DB đã ready.
- `POST /api/v1/analyze`: entrypoint duy nhất; nhận JSON hoặc multipart tùy input, trả `AnalysisResponse` khi phân tích có kết quả/trạng thái nghiệp vụ.
- P0 chưa có upload endpoint riêng, public history, tải file hay đọc case bằng ID. `file_id` là handle nội bộ sau khi server kiểm file; client không tự truyền đường dẫn/handle.
- UI công khai chưa cần account. Thêm history/private case sau này phải có auth + ownership, không dùng case ID khó đoán thay phân quyền.

### JSON: text, URL, job

```json
{
  "input_type": "text",
  "text": "Tin nhắn cần kiểm tra",
  "module_hint": null,
  "source": "web",
  "language": "vi"
}
```

| Field | Quy tắc |
| --- | --- |
| input_type | JSON chỉ `text`, `url`, `job` |
| text | Bắt buộc, không rỗng sau trim với text/job; tối đa TEXT_MAX_CHARS (mặc định 10000 ký tự) |
| url | Bắt buộc với url, một chuỗi tối đa 2048 ký tự; chỉ phân tích http/https; không tự truy cập |
| module_hint | null hoặc `phishing`, `scam_assistant`, `voice_scam`, `job_scam`; không vô hiệu hóa routing bắt buộc; không ép Voice chạy khi không có audio |
| source | `web` hoặc `manual`, chỉ metadata, không cấp quyền |
| language | `vi` |

Từ chối field lạ, binary/base64, URL scheme không hỗ trợ và JSON có input_type file. Không nhận risk/severity/hard/provider/key do client tự khai. Hint mâu thuẫn loại input đã biết (ví dụ Voice với text) trả 422; nếu loại input hợp lệ nhưng extraction không đủ dữ liệu thì NEED_REVIEW, không tạo nội dung để đáp ứng hint.

### Multipart: image, QR, audio

Form fields: `input_type` = `image`, `qr` hoặc `audio`; một `file`; `text` ngữ cảnh tùy chọn theo cùng giới hạn; `module_hint` tùy chọn; `source=web`; `language=vi`. QR truyền ảnh; video chưa hỗ trợ (415). Không nhận một JSON body và multipart file như thể cùng một transport.

Server kiểm số file, size trong khi đọc, extension/MIME/nội dung, pixels hoặc duration rồi tạo handle nội bộ. Không dùng filename người gửi làm đường dẫn. Temp phải xóa ở mọi đường thoát; TTL cleanup xử lý sau crash.

Định dạng dự kiến: PNG/JPEG và WAV/MP3; UPLOAD_MAX_MB=10 tính MiB, IMAGE_MAX_PIXELS=20000000, AUDIO_MAX_SECONDS=60. Các mức này cần TK-01 kiểm trên thư viện/hosting thật; chưa kiểm thì không tuyên bố đã hỗ trợ. MIME alias chỉ chấp nhận khi bytes/decoder khớp.

Ví dụ lệnh **sau Foundation và sau khi owner tạo fixture audio**:

```sh
curl -X POST http://localhost:8000/api/v1/analyze \
  -H 'Content-Type: application/json' \
  -d '{"input_type":"url","url":"https://bank-login.invalid/verify","source":"manual","language":"vi"}'
```

```sh
curl -X POST http://localhost:8000/api/v1/analyze \
  -F 'input_type=audio' \
  -F 'source=manual' \
  -F 'language=vi' \
  -F 'file=@backend/app/modules/voice_scam/fixtures/demo.wav;type=audio/wav'
```

Các lệnh chưa được chạy; `demo.wav` là fixture owner phải cung cấp, không phải file đang có.

## 2. Schema nội bộ và helper interface

Long tạo schema chung trong `backend/app/schemas/`. Tất cả enum/field dưới đây có cùng nghĩa ở API, module, DB và frontend.

### PreparedInput

- `input_type`: `text|url|image|qr|audio|job` (video bị chặn ở boundary).
- `text`: text dùng phân tích (gõ/OCR/transcript), null khi chưa có; giữ nguồn gốc để không lẫn OCR/ASR với input gõ.
- `urls`: danh sách URL được parse trong RAM; raw URL chỉ dùng phân tích tại chỗ, không log/persist/trả query nhạy cảm.
- `file_id`: handle private nội bộ hoặc null; không nhận từ HTTP JSON, không lộ path trong response.
- `extraction_source`: `user_text|ocr|transcript|qr|url|null`.
- `extraction_complete`: bool; false nếu không đủ text/ảnh mờ/audio không rõ/decoder lỗi.
- `module_hint`, `source`, `language`: đã validate từ transport.

Detector dùng nội dung đã chuẩn bị và origin, không từ chối text OCR/QR/transcript chỉ vì input_type ban đầu khác text. Orchestrator chỉ gọi detector phù hợp dữ liệu đã có.

### AnalysisContext

Có case/request ID, config/clock deadline, provider adapter, counters giới hạn, kết quả preprocessing dùng chung và trạng thái dependency. Không truyền credential ra frontend hoặc module result. Chỉ orchestrator quản lý persistence/file lifecycle.

### Giao diện đã thống nhất để các writer triển khai

| Interface | Writer | Đầu ra và ràng buộc |
| --- | --- | --- |
| `analyze(input_data: PreparedInput, context: AnalysisContext) -> ModuleResult` (async) | Mỗi module | Chỉ detector; không HTTP/DB/cross-import detector |
| `prepare_file(upload, input_type, limits)` (async context manager) | Trung Khang | `ValidatedFile`: handle/path private, MIME, size, metadata; cleanup khi thoát; typed validation errors |
| `mask_text(text: str) -> str` | Trung Khang | Deterministic, dùng cho log/evidence/entity; không giả định audio binary đã mask |
| `extract_entities(text: str) -> ExtractedEntities` | Nghĩa | URL candidate trong RAM + phone/account đã mask; không network |
| `extract_image_text(file: ValidatedFile, context) -> ExtractionResult` (async) | Nguyên Khang | Qua provider chung; text/origin/complete/limitations; ảnh mờ không bịa chữ |
| `transcribe_audio(file: ValidatedFile, context) -> ExtractionResult` (async) | Trung Khang | Qua provider chung; giới hạn modality/duration; không bịa transcript |
| `provider.analyze_structured(task, content, response_schema, context)` (async) | Nghĩa | Payload đúng schema hoặc typed failure; task allowlist, không tools/function calling |
| `provider.extract_image_text(file, context)` / `provider.transcribe_audio(file, context)` (async) | Nghĩa | Adapter capability + timeout/budget chung; extraction schema như trên |
| `repository.save_analysis(case, signals, executions)` | Nghĩa | Một transaction; Long chốt sync/async gọi tương ứng trước N-03, không DB blocking trong event loop |

`ExtractionResult` gồm `text: str|null`, `complete: bool`, `analysis_mode: REAL|RULES_ONLY|MOCK`, `limitations_vi: list[str]`, `error_code: str|null`. Thiếu/noisy OCR/ASR không được đổi thành chuỗi bịa đặt.

Typed provider failures: `PROVIDER_UNAVAILABLE`, `PROVIDER_TIMEOUT`, `UNSUPPORTED_MODALITY`, `INVALID_PROVIDER_OUTPUT`, `BUDGET_EXCEEDED`; helper/module có thể dùng `EXTRACTION_FAILED`, `QR_UNREADABLE`, `MODULE_TIMEOUT`, `MODULE_FAILED`; persistence dùng `PERSISTENCE_UNAVAILABLE`. Không chứa key, prompt, URL raw hoặc SDK stack trong public payload. Long định nghĩa type chung; owner triển khai mapping. Thêm code mới phải ghi nghĩa, không trả nguyên message SDK.

## 3. ModuleResult và Signal

```json
{
  "module": "job_scam",
  "status": "SUCCEEDED",
  "coverage_complete": true,
  "signals": [],
  "entities": {"urls": [], "phones_masked": [], "bank_accounts_masked": []},
  "analysis_mode": "RULES_ONLY",
  "limitations_vi": [],
  "error_code": null
}
```

Ví dụ mô tả hình dạng, **không phải khẳng định rule-only đủ coverage cho job**. `coverage_complete` phải do yêu cầu module đã thực hiện quyết định; thiếu bước AI/OCR/ASR cần thiết thì false.

- `module`: `phishing|scam_assistant|voice_scam|job_scam`.
- `status`: `SUCCEEDED|PARTIAL|FAILED|NOT_SUPPORTED`.
- `analysis_mode`: `REAL|RULES_ONLY|MOCK`.
- `coverage_complete`: toàn bộ bước cần thiết cho input này đã xử lý; không đồng nghĩa chứng minh nội dung an toàn.
- `error_code`: null hoặc typed safe code; limitation giải thích ngắn bằng tiếng Việt.
- entities luôn đủ ba key, mảng rỗng khi không có. URL trả ra phải bỏ credentials và mask query/fragment nhạy cảm; phone/account luôn masked.

Mỗi Signal:

| Field | Type / nghĩa |
| --- | --- |
| module | Enum module, do detector gán |
| code | UPPER_SNAKE_CASE ổn định, owner định nghĩa và giải thích trong test |
| severity | `low|medium|high|critical` |
| hard | bool; chỉ rule đã review có evidence mạnh được set true; model không có quyền set |
| message_vi | Lý do tiếng Việt ngắn |
| evidence | Trích dẫn/fact quan sát được sau masking, tối đa 320 ký tự; model không được bịa dẫn chứng |
| source | `rule|model|reputation`; reputation chỉ khi có nguồn thật đã xác minh |
| confidence | `low|medium|high`, độ tin vào tín hiệu, không phải risk score |
| contributors | Fusion thêm danh sách `{module, source}` sau dedup; module có thể để mảng rỗng trước fusion |

Detector dựng module/source/hard, không tin model tự điền. Evidence phải khớp input hoặc extraction đã có; evidence bịa/invalid output là lỗi/partial, không im lặng xóa mọi dấu hiệu rồi trả SAFE. Với transcript, bằng chứng chỉ cho thấy nội dung đã nói, không xác minh người nói.

## 4. AnalysisResponse

```json
{
  "case_id": "demo-contract-unknown",
  "status": "NEED_REVIEW",
  "category": "UNKNOWN",
  "risk_level": "UNKNOWN",
  "risk_score": null,
  "analysis_mode": "MOCK",
  "signals": [],
  "reasons_vi": ["Chưa có đủ dữ liệu để đánh giá."],
  "recommendations_vi": ["Tạm dừng thao tác và xác minh qua kênh chính thức."],
  "entities": {"urls": [], "phones_masked": [], "bank_accounts_masked": []},
  "modules_run": [],
  "module_statuses": [],
  "limitations_vi": ["Ví dụ contract giả lập, chưa chạy hệ thống thật."]
}
```

| Field | Giá trị và cách dùng |
| --- | --- |
| case_id | Chuỗi opaque (UUID trong runtime); ID demo chỉ dùng fixture, không là cơ chế phân quyền |
| status | `ANALYZED|NEED_REVIEW|PARTIAL|ERROR` |
| category | `PHISHING|GENERIC_SCAM|VOICE_SCAM|JOB_SCAM|MULTI|UNKNOWN` |
| risk_level | `SAFE|SUSPICIOUS|DANGEROUS|UNKNOWN` |
| risk_score | P0 luôn null; chưa có calibration để trả số |
| analysis_mode | MOCK nếu bất kỳ bước cần thiết dùng mock; RULES_ONLY nếu không có call AI thật nhưng có rules; REAL nếu dùng AI thật, không có mock; vẫn phải đọc status/coverage |
| signals | Signals đã mask/dedup, giữ contributors |
| reasons_vi / recommendations_vi | Mỗi mảng tối đa 3 câu ngắn, không đưa lời đảm bảo; evidence vẫn nằm trong signals |
| modules_run | Module đã được gọi/attempt một lần; không liệt kê module chỉ xuất hiện trên UI |
| module_statuses | Mỗi module đã attempt: `{module, status, error_code}`; cùng enum ModuleResult |
| limitations_vi | Thiếu dữ liệu, provider/decoder lỗi, mock, voice authenticity chưa hỗ trợ; không chứa internals |

ANALYZED: mọi bước cần thiết cho case đã xử lý, vẫn có thể UNKNOWN nếu evidence không đủ. PARTIAL: mất một phần module/stage nhưng còn kết quả hữu ích. NEED_REVIEW: input hợp lệ nhưng chưa đủ evidence/không đọc được/không có bước cần thiết. ERROR: toàn bộ xử lý bị lỗi kiểm soát được và không có kết quả; UI cho retry. Lỗi hạ tầng/HTTP ngoài luồng phân tích dùng envelope mục 6.

Mock có thể minh họa risk của **fixture giả lập đã biết**, nhưng không là kết luận cho file/input thật bất kỳ. Chưa có model trong chế độ gemini không được đổi nhãn thành mock âm thầm. Quy tắc fusion và điều kiện SAFE ở decisions D-06.

Các fixture response dùng chung: [docs/examples](examples). Không có sample nào là kết quả thực thi.

## 5. Routing xác định

| Input sau preprocessing | Module bắt buộc / bổ sung |
| --- | --- |
| url | Phishing |
| text | Scam Assistant; thêm Phishing nếu có URL, thêm Job Scam nếu có dấu hiệu tuyển dụng |
| job | Job Scam; thêm Phishing nếu có URL |
| image | OCR một lần → cùng routing text; job hint thêm Job Scam, không bỏ Scam Assistant |
| qr | Decode local: URL → Phishing; plain text → routing text; unreadable → NEED_REVIEW |
| audio | ASR một lần → Voice Scam; thêm Phishing nếu transcript có URL, Job Scam nếu có dấu hiệu tuyển dụng |

Module hint chỉ thêm module phù hợp dữ liệu, không ghi đè kết quả và không gọi lại module đã có. QR không đọc được/audio thiếu transcript không đưa chuỗi rỗng vào rule rồi coi là SAFE. Không dùng LLM làm router duy nhất.

## 6. HTTP errors và privacy

| HTTP | Tình huống |
| --- | --- |
| 400 | Request body/transport hỏng không parse được |
| 413 | Quá size/pixels/duration theo giới hạn |
| 415 | Định dạng/MIME hoặc modality input không hỗ trợ tại boundary |
| 422 | Schema, field, enum, URL scheme hoặc input rỗng sai contract |
| 429 | Rate limit/budget endpoint; không gửi tiếp request model |
| 500/503 | Lỗi hạ tầng ngoài kết quả phân tích, thông báo generic |

Envelope: `{ "error": { "code": "SAFE_CODE", "message_vi": "Thông báo ngắn" }, "request_id": "opaque-id" }`. Không raw body, stack, path hay model prompt. Request validation handler phải loại nội dung input khỏi log/error mặc định.

Không public history trong P0. DB lưu masked metadata; temp xóa ở mọi nhánh; API JSON và multipart đều có giới hạn. Không gửi credentials/PII không cần thiết sang Gemini. Ảnh qua vision/OCR và audio qua ASR có thể chứa PII trước extraction: không tuyên bố đã mask toàn bộ file; thông báo và xác minh quyền xử lý trước khi bật real provider.
