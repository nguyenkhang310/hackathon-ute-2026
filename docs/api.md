# ShipCODE SENTINAL — API contract v1

**Bổ sung hiện hành — NK-V01, user duyệt 12/12/2026:** cùng `POST /api/v1/analyze` đã mở
audio WAV/MP3, không mở server thứ hai. Request thêm `audio_processing=local_only|external_ai`,
mặc định local_only; response thêm `voice_assessment` nullable, không đổi field cũ. Mọi audio
giữ authenticity UNKNOWN và không SAFE vì chưa hiệu chỉnh acoustic trên tiếng Việt. Xem
[contract chi tiết Voice và bàn giao app](../backend/app/modules/voice_scam/API.md).
NK-V02 bổ sung optional `voice_assessment.acoustic_summary` (điểm theo thời lượng, min/max,
padding và cờ xu hướng trái chiều); chưa phải probability hoặc xác thực tiếng Việt. Công cụ
benchmark offline/provenance tách khỏi API, không tự bật trạng thái validated.
Các mô tả audio dừng bên dưới là mốc trước yêu cầu mở lại; video vẫn chưa hỗ trợ.

**Trạng thái hiện thực:** một HTTP `app.main:app` nối Scam Assistant, Job Scam và Hybrid Phishing; dùng schema/context/budget/provider chung, persistence masked metadata qua PostgreSQL. Writer tích hợp theo team: Long; lượt ghép này do người dùng giao Nghĩa trực tiếp. Đổi contract phải cập nhật schema, test, tài liệu và caller.

`schemas/analysis.py` giữ interface nội bộ `PreparedInput`, `ModuleResult`, `Signal`; `schemas/http.py` giữ response public `AnalysisResponse` cùng optional `phishing_details`. Request text/URL/job và multipart được kiểm strict tại `api/analysis.py`. `AnalysisContext` inject mask/entity/provider/deadline, cùng budget tối đa ba attempts. Hard-rule allowlist do server quyết định, không nhận từ HTTP.

**Bổ sung tiếp quản Scam Assistant — Nghĩa, 12/12/2026:** response có
`receipt_assessment` nullable khi nội dung text/OCR có dấu hiệu biên lai hoặc hóa đơn.
Không đổi `PreparedInput`/`ModuleResult` hoặc schema DB. Telegram là client riêng gọi cùng
HTTP API, không có bộ phân loại, provider hoặc database riêng.

| Field trong `receipt_assessment` | Contract |
| --- | --- |
| `document_type` | `transfer_receipt` hoặc `invoice` |
| `observed_fields` | 2–8 tên nhãn đã thấy: `amount`, `transaction_reference`, `account`, `timestamp`, `bank`, `merchant`, `tax_code`, `invoice_reference`; không trả giá trị gốc |
| `extraction_complete` | Độ đầy đủ của bước đọc nội dung, không phải xác nhận chứng từ thật |
| `settlement`, `image_authenticity` | Luôn `UNVERIFIED`; không xác minh tiền vào, hóa đơn hợp lệ hoặc ảnh chỉnh sửa |

Có report chứng từ thì không trả `SAFE`: không có dấu hiệu lừa đảo vẫn `UNKNOWN` và
cần đối chiếu app ngân hàng/đơn vị phát hành. Dấu hiệu ép giao hàng hoặc xin OTP vẫn
giữ mức cảnh báo từ fusion; OCR thiếu vẫn incomplete. Report này chỉ phân tích nội dung,
không phải mô hình phát hiện ảnh biên lai giả. Xem cách chạy bot và giới hạn tại
[Scam Assistant integration](../backend/app/modules/scam_assistant/INTEGRATION.md).

**Cập nhật phạm vi 12/12/2026:** Voice/audio dừng, Trung Khang cùng Long làm Job Scam độc lập theo plan mục 3.4/8. Các enum/type `voice_scam`, `audio`, task `analyze_voice` và mô tả ASR bên dưới giữ cho tương thích/lịch sử; không có cam kết hỗ trợ hiện tại và không phải việc mới của TK. Routing/audio không bật cho tới quyết định mở lại và nghiệm thu riêng. Không đổi field/enum runtime trong đợt phân công này.

## Phạm vi HTTP local đã triển khai — 12/12/2026

- `GET /api/v1/health` chỉ liveness; `POST /api/v1/analyze` nhận JSON text/URL/job và PNG/JPEG image/QR multipart. Audio/Voice/video trả 415; schema sai/field lạ/JSON trùng key trả 422, không echo input.
- Text → Scam Assistant; job → `JobScamModule.assess()` (catalog, không fetch source trực tiếp); thêm Phishing nếu có URL. Text/image có job hint thêm Job Scam; image vẫn giữ Scam Assistant. QR URL đi Phishing, QR plain text đi Scam Assistant. Chưa tự nhận diện tuyển dụng từ text thiếu hint.
- Ảnh được kiểm bytes/MIME/size/pixels và scope handle; thử QR local rồi OCR một lần nếu server cho phép. Typed context có nhãn nguồn, ảnh đọc thiếu vẫn incomplete. Tổng text tối đa 10.000 ký tự; file PNG/JPEG tối đa 10 MiB/20 MP. Metadata ảnh được strip trước gửi Gemini, pixel vẫn có thể chứa PII.
- Một provider pool và budget/deadline chung. Model không set hard; hard rule Scam Assistant được server review. Ghép nhiều detector giữ mức risk cao nhất, không để kết quả âm tính hạ cảnh báo khác. Phishing không trả SAFE; generic chỉ có thể SAFE khi REAL, đầy đủ và không signal.
- Admission tối đa 4 request trước nhận body, 20 request/phút/socket-peer/process; body tối đa 10 MiB+128 KiB, nhận trong 30 giây; analysis 60 giây. Chỉ loopback, Origin local 5173/4173, Host localhost/127.0.0.1/testserver; không dùng forwarded header làm danh tính. Response no-store/nosniff; chưa auth/public history/production deployment.
- Sau fusion, repository ghi một transaction masked metadata. DB lỗi giữ evidence, trả PARTIAL + PERSISTENCE_UNAVAILABLE; SAFE hạ UNKNOWN nếu trạng thái không còn đầy đủ. Chưa cấu hình DB thì ghi limitation, không giả đã lưu.

## 1. HTTP và transport

- `GET /api/v1/health`: liveness; không gọi Gemini, không trả secrets hoặc hứa DB đã ready.
- `POST /api/v1/analyze`: entrypoint duy nhất; nhận JSON hoặc multipart tùy input, trả `AnalysisResponse` khi phân tích có kết quả/trạng thái nghiệp vụ.

Với JSON `input_type=job`, gửi `text` khi dán nội dung hoặc `url` khi dán link bài công khai.
Backend thử đọc HTML/dữ liệu `JobPosting`. Nếu bài chưa đọc được, chế độ `url` có thể dùng Gemini
URL Context một lần cho link HTTPS công khai đủ điều kiện khi server bật Gemini.
Payload cũ gửi một link duy nhất bằng `text` vẫn thử đọc trực tiếp. Bài đọc qua URL được chấm
rule local; `job_details.read_method` cho biết đường đọc. Xem
[phạm vi và cách thử](../backend/app/modules/job_scam/README.md#dán-link-bài-tuyển-dụng-trên-web).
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
| text | Bắt buộc với `input_type=text`; với `job` gửi đúng một trong `text` hoặc `url`. Text không rỗng, tối đa TEXT_MAX_CHARS (10.000 ký tự mặc định) |
| url | Tối đa 2.048 ký tự. `input_type=url` phân tích HTTP/HTTPS. `input_type=job` chỉ thử đọc bài từ HTTPS công khai |
| module_hint | null hoặc `phishing`, `scam_assistant`, `voice_scam`, `job_scam`; không vô hiệu hóa routing bắt buộc; không ép Voice chạy khi không có audio |
| source | `web` hoặc `manual`, chỉ metadata, không cấp quyền |
| language | `vi` |

Từ chối field lạ, binary/base64, URL scheme không hỗ trợ và JSON có input_type file. Không nhận risk/severity/hard/provider/key do client tự khai. Hint mâu thuẫn loại input đã biết (ví dụ Voice với text) trả 422; nếu loại input hợp lệ nhưng extraction không đủ dữ liệu thì NEED_REVIEW, không tạo nội dung để đáp ứng hint.

### Multipart: image, QR

Form fields: `input_type` = `image` hoặc `qr`; một `file`; `text` ngữ cảnh tùy chọn theo cùng giới hạn; `module_hint` tùy chọn; `source=web`; `language=vi`. QR giải mã local. Audio/video trả 415; hint Voice bị từ chối. Ảnh OCR chỉ bật khi Gemini được cấu hình và server đặt `ALLOW_EXTERNAL_MEDIA=true`; mặc định tắt. Không nhận một JSON body và multipart file như thể cùng một transport.

Server kiểm số file, size trong khi đọc, extension/MIME/nội dung, pixels hoặc duration rồi tạo handle nội bộ. Không dùng filename người gửi làm đường dẫn. Temp phải xóa ở mọi đường thoát; TTL cleanup xử lý sau crash.

HTTP hiện tại nhận PNG/JPEG; UPLOAD_MAX_MB=10 tính MiB, IMAGE_MAX_PIXELS=20000000. Các helper audio cũ giữ cho tương thích, HTTP audio/video trả 415. MIME alias chỉ chấp nhận khi bytes/decoder khớp.

Ví dụ JSON cho URL và multipart cho QR local:

```sh
curl -X POST http://localhost:8000/api/v1/analyze \
  -H 'Content-Type: application/json' \
  -d '{"input_type":"url","url":"https://bank-login.invalid/verify","source":"manual","language":"vi"}'
```

```sh
curl -X POST http://localhost:8000/api/v1/analyze \
  -F 'input_type=qr' \
  -F 'source=manual' \
  -F 'language=vi' \
  -F 'file=@qr-demo.png;type=image/png'
```

Thay `qr-demo.png` bằng ảnh QR của bạn; không mở URL đích. Nghĩa có fixture riêng ignored tại `docs-nghia/test-fixtures/`; QR HTTP/DB đã được kiểm theo status Nghĩa.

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

#### Binding L-01 cho N-01/N-02/TK-02 — Long chốt 12/12/2026

```python
from app.schemas.analysis import (
    PreparedInput, ExtractedEntities, Entities, Signal, ModuleResult, ExtractionResult,
)
from app.services.context import AnalysisContext, AnalysisBudget, AnalysisFailure
```

Đây là type thực thi, `extra='forbid'` và strict; dùng trực tiếp class chung, không tạo schema riêng trong module. Field đúng các bảng ở tài liệu này; source tại `app/schemas/analysis.py`. `entities` trong ModuleResult dùng **Entities** đã mask, không dùng ExtractedEntities chứa raw URL.

| Field/property trong context | Nghĩa và cách dùng thực thi |
| --- | --- |
| `mask_text` / `privacy_filter` | Cùng một callable TK-01 được inject; không có identity fallback production |
| `extract_entities` | Callable N-02 được inject; trả ExtractedEntities, URL raw chỉ RAM |
| `prepared_entities` | Cache theo một case; orchestration trích xuất trước khi chạy song song |
| `provider` | Adapter N-01 được inject; không tạo client trong detector |
| `budget` / `ai_budget` | **Cùng một object AnalysisBudget**, tối đa 3 attempts/case gồm retry; không tạo thêm CallBudget(3) ở module/provider |
| `deadline_monotonic` | Alias read-only tới `budget.deadline`; mặc định monotonic +60 s |
| `provider_timeout_seconds` | 30 s; mỗi call/retry còn bị chặn bởi deadline chung |
| `external_ai_allowed` | Mặc định false; chỉ server bật sau khi có quyền/config hợp lệ, không nhận từ HTTP |
| `module_result_factory` | Bridge tạm = class ModuleResult thật; khuyến nghị N-02 chuyển sang import trực tiếp ở trên |
| `validated_file` / `get_validated_file(file_id)` | File private của case đang xử lý; từ chối handle khác/đã thoát scope |
| `request_id`, `reviewed_hard_rules` | ID case nội bộ và allowlist hard rule đã review phía server |

Provider gọi `context.ai_budget.reserve_call()` **trước mỗi network attempt**, dùng chung deadline kể cả retry/backoff. Budget hết → `AnalysisFailure('BUDGET_EXCEEDED')`; safe failure chung có `.code`. N-01 dùng ProviderError kế thừa AnalysisFailure; không truyền SDK message. Provider đã dùng cùng AnalysisBudget của context, không cộng hai bộ đếm.

Task đang hỗ trợ: `analyze_job`, `analyze_scam`, `explain_evidence`; `analyze_voice` đã tắt. Job dùng `analyze_job` với Pydantic class JobSemanticAnalysis; Scam Assistant dùng instruction/schema được code server cho phép. Không chọn task từ nội dung người dùng. Phishing có giải thích evidence tùy chọn sau policy D-11, cùng budget; Gemini không đổi risk. N-01 tắt retry trong SDK (`HttpRetryOptions(attempts=1)` ở bản đã khóa); adapter quản lý tối đa một retry có reserve, tránh retry ngầm vượt 3 calls.

**Bàn giao TK-02 lịch sử, đã dừng theo phạm vi mới:** model_output.py hiện dùng task `voice_scam_transcript_analysis` và RESPONSE_SCHEMA dạng dict. Khi viết analyze(), TK gọi `analyze_voice`, chuyển wire schema sang Pydantic class `extra='forbid'` trong module mình rồi giữ parse_model_output để kiểm evidence. Nghĩa đăng ký TASK_INSTRUCTIONS_VI với `analyze_voice`; không mở task tùy ý. Đây là bàn giao owner, chưa sửa file TK hoặc chạy provider thật.

#### Session và repository N-03 — async đã chốt

SQLAlchemy 2 **async**, driver `asyncpg`; URL bắt buộc `postgresql+asyncpg://...`. Không dùng sync Session/threadpool cho repository này. `app/core/database.py` cung cấp:

```python
from app.core.database import create_database_runtime

runtime = create_database_runtime(database_url)  # không connect khi khởi tạo
session_factory = runtime.session_factory      # async_sessionmaker[AsyncSession]
# N-03 triển khai class dưới đây trong database/repository.py:
repository = SQLAlchemyAnalysisRepository(session_factory=session_factory)
await repository.save_analysis(case, signals, executions)
# Shutdown, sau khi mọi task kết thúc:
await runtime.close()
```

SQLAlchemyAnalysisRepository đã hiện thực trong `app/database/repository.py`. Constructor keyword `session_factory`; `save_analysis(case, signals, executions)` là async, trả None sau commit thành công. Case/signals/executions dùng model N-03; không tạo bộ ORM thứ hai. HTTP lifecycle nhận repository, detector/context không nhận session.

Repository sở hữu **một transaction/lần save**: `async with self.session_factory.begin() as session:` → map/add case + signals + executions → flush nếu cần → commit khi thành công, rollback khi exception/cancellation. Không commit từng row hoặc dùng chung AsyncSession giữa các task. Chỉ mở session sau inference/fusion, tránh giữ connection trong lúc chờ AI. Caller await save; lỗi lưu map PERSISTENCE_UNAVAILABLE, không báo lưu thành công. L-04 nối caller khi có source N-03.

`backend/alembic.ini` trỏ tới migrations, không chứa DSN. `migrations/env.py` async lấy DATABASE_URL từ process env, NullPool và `connection.run_sync(...)`; revision `0001_analysis_metadata` do N-03 sở hữu. Máy Nghĩa đã upgrade head và kiểm PostgreSQL 17.12 thật, gồm save/rollback/constraint/concurrency/cancellation. Không suy ra máy khác đã có database; cách cấu hình/migrate ở README.

#### QR và file/privacy boundary

`app/services/media.py:validated_media(...)` ghép TK-01 với context, không mở route media. Khi owner đã nghiệm thu modality, orchestration dùng:

```python
async with validated_media(upload, 'qr', context, FileLimits()) as file:
    # Chỉ trong scope; PreparedInput mang file_id, không mang path/bytes.
    prepared = PreparedInput(input_type='qr', file_id=file.file_id)
    validated = context.get_validated_file(file.file_id)
    # Decoder N-02 nhận ValidatedFile -> ExtractionResult.
    # URL/text decode trả orchestrator để route; không mở URL đích.
```

Path/bytes chỉ trong ValidatedFile và scope private; không serialize context/file/PreparedInput thành HTTP/DB/log. Await helper trong scope; không spawn task giữ file sau response. Hết scope: clear handle rồi TK cleanup cả thành công/lỗi/cancellation. QR đã qua HTTP/DB thật; OCR của bản merge kiểm bằng fake provider và file thật local, live Gemini sau merge chưa kiểm. ASR đã dừng.

QR chọn `Pillow` + `zxing-cpp` local qua optional extra `qr` (`uv sync --frozen --extra qr`), không OpenCV/torch. ML hiện dùng hostname Random Forest 64 cây với artifact JSON local; Logistic Regression là baseline so sánh, xem D-11. Training extra dùng scikit-learn, runtime không cần sklearn/torch/transformers. PSL dùng `TLDExtract(suffix_list_urls=(), cache_dir=None, include_psl_private_domains=True)` lấy snapshot tldextract đi kèm; không dùng mặc định fetch PSL. Thiếu decoder/PSL/bước ML đã bật → PARTIAL/coverage=false; không bật ML rồi âm thầm fallback complete.

Phishing chuỗi URL hoàn tất rules/PSL được SUCCEEDED + RULES_ONLY nếu đủ coverage thiết kế. Nếu sau này bật inference local thật: mode REAL, coverage/status vẫn độc lập. ASR REAL đã dùng nhưng semantic lỗi vẫn REAL/PARTIAL; chỉ rules không có output model thật thì RULES_ONLY. Thiếu dependency không tự đổi thành MOCK.

Long xác nhận Voice bắt buộc = speech_presence → ASR → rules → semantic model + kiểm output. SOUND chỉ là năng lượng; UNKNOWN ở MP3 cần ASR `has_speech=true`. SILENT/no speech → không ASR hoặc không dùng transcript; ExtractionResult(text=None, complete=false, has_speech=false, error_code=NO_SPEECH_DETECTED). Complete đòi extraction và semantic parse hoàn tất, có lời và không output bị loại. Hết quota/model lỗi → coverage=false, giữ hard/warning từ rule, không SAFE. Số đo rule-only/expected_risk hiện tại của TK không phải risk sản phẩm; TK đổi nhãn rõ ở file mình sở hữu.

Media **đã bật QR local; OCR cần opt-in server**: TK/NK/Nghĩa phải xác minh decoder/OCR/STT/provider thật, quyền gửi binary có PII, capability và lỗi/cleanup xuyên suốt. Mask_text chỉ che text, không biến ảnh/audio thành file đã khử PII.

### Giao diện đã thống nhất để các writer triển khai

| Interface | Writer | Đầu ra và ràng buộc |
| --- | --- | --- |
| `analyze(input_data: PreparedInput, context: AnalysisContext) -> ModuleResult` (async) | Mỗi module | Chỉ detector; không HTTP/DB/cross-import detector |
| `prepare_file(upload, input_type, limits)` (async context manager) | Trung Khang | `ValidatedFile`: handle/path private, MIME, size, metadata; cleanup khi thoát; typed validation errors |
| `mask_text(text: str) -> str` | Trung Khang | Deterministic, dùng cho log/evidence/entity; không giả định audio binary đã mask |
| `extract_entities(text: str) -> ExtractedEntities` | Nghĩa | URL candidate trong RAM + phone/account đã mask; không network |
| `extract_entities_bounded(text: str) -> tuple[ExtractedEntities, bool]` | Nghĩa | Helper nội bộ OCR/QR: giữ tối đa 100 URL đầu và trả cờ đủ URL; false bắt buộc PARTIAL. Vẫn từ chối sai kiểu/quá 10.000 ký tự, raw URL chỉ trong RAM; không thay hành vi strict của extract_entities |
| `decode_qr(file: ValidatedFile, context: AnalysisContext) -> ExtractionResult` (async) | Nghĩa | Decode local một lần trong preprocessing, trả text URL/plain cho orchestrator; unreadable → complete=false/QR_UNREADABLE, không fetch đích |
| `extract_image_text(file: ValidatedFile, context) -> ExtractionResult` (async) | Nguyên Khang | Qua provider chung; text/origin/complete/limitations; ảnh mờ không bịa chữ |
| `transcribe_audio(file: ValidatedFile, context) -> ExtractionResult` (async) | Trung Khang | Qua provider chung; giới hạn modality/duration; không bịa transcript |
| `provider.analyze_structured(task, content, response_schema, context)` (async) | Nghĩa | Payload đúng schema hoặc typed failure; task allowlist, không tools/function calling |
| `provider.extract_image_text(file, context)` / `provider.transcribe_audio(file, context)` (async) | Nghĩa | Adapter capability + timeout/budget chung; extraction schema như trên |
| `await repository.save_analysis(case, signals, executions)` | Nghĩa | AsyncSession/asyncpg; constructor nhận session_factory, một transaction/lần save; binding ở trên |

`ExtractionResult` đã có trong schemas/analysis.py: `text: str|null`, `complete: bool`, `analysis_mode: REAL|RULES_ONLY|MOCK`, `limitations_vi: list[str]`, `error_code: ErrorCode|null`, `has_speech: bool|null` (ASR, OCR/QR để null). Complete cần nonempty text và không lỗi; has_speech=false không được có transcript. Lỗi mới `NO_SPEECH_DETECTED`: thiếu lời nói, không phải xác nhận an toàn. Thiếu/noisy OCR/ASR không được đổi thành chữ bịa đặt.

Typed provider failures: `PROVIDER_UNAVAILABLE`, `PROVIDER_TIMEOUT`, `UNSUPPORTED_MODALITY`, `INVALID_PROVIDER_OUTPUT`, `BUDGET_EXCEEDED`; helper/module có thể dùng `EXTRACTION_FAILED`, `QR_UNREADABLE`, `MODULE_TIMEOUT`, `MODULE_FAILED`; persistence dùng `PERSISTENCE_UNAVAILABLE`. Không chứa key, prompt, URL raw hoặc SDK stack trong public payload. Long định nghĩa type chung; owner triển khai mapping. Thêm code mới phải ghi nghĩa, không trả nguyên message SDK.

### Job Scam độc lập — bổ sung 12/12/2026

Theo yêu cầu Long, `JobScamModule(...).analyze(PreparedInput, AnalysisContext)` là bound method
cho pipeline content + đối chiếu nguồn; trả **ModuleResult hiện có**, không đổi public API.
`app.modules.job_scam.analyze` cũ giữ content-only để tương thích. `JobReport`/CLI chỉ là báo
cáo riêng phạm vi Job, không thay `AnalysisResponse` hoặc Risk Fusion chung. Registry có thể
inject provider/helper chung; adapter độc lập chỉ thuộc Job, không buộc module khác dùng.

Nguồn thuộc catalog server review, không nhận host/key/catalog tùy ý từ HTTP. Signal mới
`JOB_CONTACT_DOMAIN_MISMATCH`, `JOB_APPLICATION_DOMAIN_MISMATCH`,
`JOB_OFFICIAL_SALARY_MISMATCH` có source reputation, hard=false; chúng mô tả khác biệt với
nguồn, không khẳng định doanh nghiệp lừa đảo. Danh mục gồm FPT/Vietcombank/BIDV/Thế Giới Di Động theo catalog hiện hành, chưa tra cứu
pháp lý hoặc danh tính. Thiếu nguồn/role/semantic/extraction → coverage=false, không SAFE;
chỉ khớp tên vị trí mà thiếu link bài ứng tuyển tương ứng chưa đủ coverage. Chi tiết nguồn,
giới hạn network/OCR và lệnh chạy nằm tại README Job Scam. HTTP image/QR đã ghép; external OCR cần ALLOW_EXTERNAL_MEDIA=true.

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
| risk_score | P0 luôn null; chưa có calibration để trả xác suất/risk score toàn case; `job_details.risk_index` là chỉ số tiêu chí riêng của Job Scam |
| analysis_mode | MOCK nếu bước cần thiết dùng mock; RULES_ONLY khi chỉ dùng rules; REAL khi inference ML local hoặc AI thật được dùng, không có mock; không đồng nghĩa Gemini đã được gọi; vẫn đọc status/coverage |
| signals | Signals đã mask/dedup, giữ contributors |
| reasons_vi / recommendations_vi | Mỗi mảng tối đa 3 câu ngắn, không đưa lời đảm bảo; evidence vẫn nằm trong signals |
| modules_run | Module đã được gọi/attempt một lần; không liệt kê module chỉ xuất hiện trên UI |
| module_statuses | Mỗi module đã attempt: `{module, status, error_code}`; cùng enum ModuleResult |
| limitations_vi | Thiếu dữ liệu, provider/decoder lỗi, mock, voice authenticity chưa hỗ trợ; không chứa internals |
| job_details | Object tùy chọn cho Job Scam, `null` với response không có nội dung Job để chấm; cấu trúc bên dưới |

ANALYZED: mọi bước cần thiết cho case đã xử lý, vẫn có thể UNKNOWN nếu evidence không đủ. PARTIAL: mất một phần module/stage nhưng còn kết quả hữu ích. NEED_REVIEW: input hợp lệ nhưng chưa đủ evidence/không đọc được/không có bước cần thiết. ERROR: toàn bộ xử lý bị lỗi kiểm soát được và không có kết quả; UI cho retry. Lỗi hạ tầng/HTTP ngoài luồng phân tích dùng envelope mục 6.

Mock có thể minh họa risk của **fixture giả lập đã biết**, nhưng không là kết luận cho file/input thật bất kỳ. Chưa có model trong chế độ gemini không được đổi nhãn thành mock âm thầm. Quy tắc fusion và điều kiện SAFE ở decisions D-06.

### Job Scam scorecard — TK-J04, bổ sung 12/12/2026

`job_details` là trường cộng thêm của `AnalysisResponse`, do `schemas/http.py` nhận dạng dưới
dạng JSON object như `phishing_details`. Backend tạo từ `Scorecard` trong
`modules/job_scam/scorecard.py` khi có text tuyển dụng để đánh giá, kể cả text OCR đọc được.
Không có text để chấm thì `job_details=null`. Frontend cũ có thể bỏ qua trường này; UI Job
muốn hiển thị đầy đủ cần đọc các field sau:

| Field trong `job_details` | Kiểu và ý nghĩa |
| --- | --- |
| `version` | Chuỗi phiên bản bộ tiêu chí; hiện là `job-criteria-2026-12-12` |
| `risk_index` | Số nguyên `0..100`, hoặc `null` chỉ khi không có chữ nào ngoài đường link hoặc ảnh không đọc được; tin ngắn/thiếu tên công ty vẫn được chấm. Là tổng theo tiêu chí và sàn/trần, **không phải xác suất lừa đảo** |
| `band`, `band_vi` | `LOW|CAUTION|HIGH|VERY_HIGH|INSUFFICIENT` và nhãn tiếng Việt; `INSUFFICIENT` đi với `risk_index=null` |
| `index_note_vi`, `headline_vi` | Giải thích giới hạn của chỉ số và câu tóm tắt; headline có thể xuất hiện ở `reasons_vi[0]` |
| `criteria` | Mảng tiêu chí theo bảng dưới; có cả `HIT` và `CLEAR` để người dùng thấy đã xét gì |
| `wage` | Object phân tích lương hoặc `null` khi không có mức lương rõ ràng để quy đổi; `wage.explanation_vi` là dòng giải thích cần hiển thị nếu có |
| `floors_vi` | Các sàn/trần đã áp dụng cho chỉ số, không phải luật nâng `risk_level` |
| `verify_steps_vi`, `not_checked_vi` | Bước người dùng nên tự xác minh và những điều hệ thống chưa kiểm chứng |
| `read_method`, `read_note_vi` | Trường HTTP bổ sung. Nguồn là `CONTENT\|IMAGE\|HTML\|JSONLD\|GEMINI\|UNREADABLE`, kèm ghi chú tùy chọn |
| `information_gap` | `missing_percent` bằng 20 × số mục chưa thấy, cùng `fields[]` gồm `{label_vi, present}`. Kiểm tên đơn vị, mô tả công việc, địa điểm, lương, cách ứng tuyển. Chưa đọc được gì ngoài link thì 100%. Độc lập với `risk_index` và việc xác minh doanh nghiệp |

Mỗi phần tử `criteria` có `code`, `group`, `label_vi`, `status: HIT|CLEAR`, `points`
(điểm thực cộng/trừ), `max_points` (trọng số cấu hình), `detected_by[]`
(`rule|model|reputation|scorecard`), `evidence` (trích dẫn đã che hoặc `null`), `why_vi`,
`advice_vi`, và `basis[]` gồm `{title, url}`. Link căn cứ có thể là nguồn sơ cấp hoặc thứ cấp;
UI giữ nguyên tên nguồn, không gọi mọi link là xác minh pháp lý. `wage` có `quote`, `unit`,
`min_vnd`/`max_vnd`, `hours_per_day`, `hours_assumed`, `hourly_min`/`hourly_max`,
`average_hourly`, `minimum_hourly_lowest`, `ratio_min`/`ratio_max`, `band`/`band_vi`,
`easy_work`, `skilled`, `commission_based`, `points`, `explanation_vi`. Các phép quy đổi
hoặc giả định nằm trong `explanation_vi`; số giờ mặc định phải được nói rõ khi
`hours_assumed=true`. `commission_based=true` khi con số cao nhất chủ yếu là hoa hồng/thưởng
và tin có lương cơ bản ở mức bình thường: không cộng điểm (tối đa 5 nếu kèm "việc nhẹ/không cần
kinh nghiệm") và `explanation_vi` nêu rõ lương cơ bản.

Câu lệnh nhắm vào AI trong tin (prompt injection) được ghi là tiêu chí `PROMPT_INJECTION`
(chỉ số tối thiểu 25, band `CAUTION`) nhưng **không** tạo signal Job Scam và không đổi
`risk_level` (quyết định JA-27, 12/12). Khi bước AI của Job lỗi/hết hạn mức/quá thời gian,
backend chạy lại chỉ bằng luật và vẫn trả `job_details` (thêm giới hạn "Bước phân tích AI
lỗi…"); chỉ khi cả hai lần đều lỗi mới trả `job_details=null` với lý do "Hệ thống gặp lỗi…".

Chỉ số không thay `risk_level`: `risk_score` vẫn `null`, và band `VERY_HIGH` tự nó không làm
response thành `DANGEROUS`. Quy tắc hard/fusion ở D-06 vẫn quyết định nhãn rủi ro. Tín hiệu
bổ sung của scorecard hiện luôn `hard=false`; cùng một mã phí/nạp tiền/OTP không được cộng
trùng khi detector Job đã phát mã đó. `job_details` không chứng minh danh tính người tuyển,
nội dung trong link, hay tính thật của bài đăng.

**Bổ sung 12/12 tối (TK, additive, không đổi field cũ):**

- *AI duyệt tín hiệu từ khóa.* Khi chạy REAL, Job gửi kèm các tín hiệu luật tìm được; Gemini trả
  thêm `rule_reviews` (nội bộ, không ra HTTP) với `CONFIRMED|NOT_A_DEMAND`. Tín hiệu bị AI gỡ
  biến mất khỏi `signals`/`criteria` và được ghi vào `limitations_vi` ("AI đã xem lại tín hiệu
  từ khóa … không phải yêu cầu ứng viên; đã bỏ"). Mẫu đòi tiền rõ ràng (nạp tiền để nhận việc,
  phí giữ chỗ/hồ sơ, đặt cọc, OTP/mật khẩu…) **không** gỡ được. Khi AI đã đọc tin, scorecard chỉ
  tự thêm tiêu chí tiền từ từ khóa nếu khớp mẫu rõ ràng đó. AI lỗi → luật như cũ.
- *Mã tín hiệu mới* (hard=false, source rule/model): `JOB_DOCUMENT_HOLD`, `JOB_SECRECY_PRESSURE`,
  `JOB_MINOR_TARGETING`, `JOB_ABROAD_LURE`. `JOB_WAGE_ANOMALY` không còn được scorecard phát
  thêm; lương chỉ cộng điểm ở tiêu chí `WAGE`.
- *Tra mã số thuế.* Tin ghi rõ "MST/mã số thuế/mã số doanh nghiệp: 10 hoặc 13 số" → backend tra
  `api.vietqr.io/v2/business/{mst}` (timeout 4–5 s, cache 6 giờ, chỉ gửi MST). Tiêu chí mới nhóm E:
  `TAX_NOT_FOUND` (+25, signal `JOB_TAX_INVALID`), `TAX_INACTIVE` (+20, `JOB_TAX_INACTIVE`),
  `TAX_NAME_MISMATCH` (+20, `JOB_TAX_MISMATCH`); nhóm H: `TAX_VERIFIED` (−10). Có một trong ba tiêu
  chí xấu → chỉ số tối thiểu 50. Chỉ so tên khi tin có tên công ty ("Công ty: X" hoặc "Công ty
  TNHH/CP X …"); MST thật mà tin không ghi tên → không cộng/trừ điểm, bước xác minh nêu tên đăng
  ký. Các signal này source `reputation`, hard=false. Dịch vụ lỗi/hết
  giờ/mã trả khác → **không** coi là "không tồn tại", chỉ ghi vào `not_checked_vi`. Tắt bằng env
  `JOB_TAX_LOOKUP=off`.
- *Lương theo nghề.* `wage` thêm `market_label_vi`, `market_median_million`, `market_p90_million`
  (triệu/tháng; `null` nếu không đoán được nghề hoặc trả theo đơn). Nguồn: 4.700 tin VietJobs
  (MIT, 7/2025) trong `modules/job_scam/wage_market.json`. Mức thấp của tin ≤ p90 của nghề và
  không phải hoa hồng → `WAGE` 0 điểm; `explanation_vi` nêu trung vị/p90.
- *Chống nhầm từ đồng dạng khi bỏ dấu.* Tin có dấu: "tiến/tiên", "chuyên/chuyến", "kiểm tra",
  "dao động", "hợp đồng"… không còn khớp các luật tiền/phí. Câu mô tả nhiệm vụ của vị trí (vd
  "thu chi tiền mặt", "kiểm tra hồ sơ thanh toán") không tính là đòi tiền ứng viên; tín hiệu bị bỏ
  được ghi trong `limitations_vi`.

### Hybrid Phishing đã triển khai — bổ sung 12/12/2026

`AnalysisResponse` có thể có `phishing_details`; frontend cũ được phép bỏ qua. Response được kiểm bằng Pydantic `schemas/http.py:AnalysisResponse`; frontend kiểm Zod và HTTP tests kiểm contract. Shared `ModuleResult` không đổi.

| Nhánh | Fields |
| --- | --- |
| ml | `status: ok/unavailable/invalid`, `probability_phishing: number|null`, `threshold: number|null` (hữu hạn, 0..1), `predicted_phishing: boolean|null`, `model_id: string|null` |
| rules | `status: ok/partial/unavailable`, `signal_count: integer` |
| threat_intelligence | `status: MATCH/NO_MATCH/UNAVAILABLE/SKIPPED_SENSITIVE/NOT_CONFIGURED`, `provider`, `checked_at`, `threat_types[]`, `limitations_vi[]` |
| stages | Mảng `{name: rules/ml/threat_intelligence/gemini, status, detail_vi}` |
| explanation_vi | Chuỗi tùy chọn, chỉ có khi Gemini giải thích thành công |
| url_findings | Mảng tùy chọn, tối đa 10 phần tử `{display_url, ascii_hostname, unicode_hostname, parts[], observations[]}`; chỉ origin đã che, không raw URL |
| evaluation | Snapshot aggregate tùy chọn, chỉ trả khi `model_id` khớp model đang chạy: dataset/provenance, trạng thái `EXPLORATORY_REUSED_TEST_SPLIT`, số URL/domain chưa gặp, threshold, 21 feature names, methods và limitations; không chứa mẫu URL/weights |

Mỗi observation gồm `{code, severity, start, end, message_vi, example_vi}`; tối đa 12/URL.
`start/end` là khoảng `[start,end)` trên chuỗi **ASCII display_url**, có thể chồng lấp; không áp
tọa độ lên Unicode hostname. UI gạch đỏ cho medium trở lên, vàng cho low, nối số tới giải thích.
`example_vi` là minh họa, không phải nguồn cảnh báo hoặc bằng chứng đang quan sát. Control chars
không được hiển thị; Unicode mixed-script/confusable là heuristic hữu hạn, chưa đầy đủ UTS #39.

`parts` tùy chọn gồm `{kind: scheme|subdomain|domain|host|port, start, end}` liên tiếp, phủ hết
`display_url` đã che theo cùng quy ước ASCII `[start,end)`. Domain chính theo PSL offline có
private suffix; host bị mask hoặc không có suffix xác định giữ một phần `host`. Không trả lại
path/query/fragment để phục vụ animation. Web hỗ trợ hover, chạm và focus bàn phím; tôn trọng
reduced motion. `evaluation.methods[]` có precision/recall/F1, p95 CPU ấm (null nếu chưa đo),
matrix `[[TN,FP],[FN,TP]]`; hàng thực tế, cột dự đoán, nhãn dương phishing. Web đóng mặc định
“Chi tiết mô hình”; benchmark chỉ là thăm dò, không gồm TI/Gemini/network và không chứng minh
RF OR rule tốt hơn RF. Không tự dùng snapshot của model khác khi chưa có report tương ứng.

Với nhiều URL, ML hiển thị ước lượng lớn nhất; không phải xác suất rủi ro toàn case và chưa hiệu chuẩn. Model hiện dùng hostname-only; rules vẫn đọc toàn URL trong RAM. Tối đa 10 URL/case; vượt hoặc thiếu ML/TI/extraction → PARTIAL. Không tự truy cập website/redirect.

Policy riêng Hybrid Phishing tại `services/phishing_pipeline.py` (D-11): verified TI MATCH → DANGEROUS (`source=reputation`, `hard=false`); ML positive/rule medium trở lên/hai low khác nhau sau dedup → SUSPICIOUS; còn lại UNKNOWN. Không trả SAFE. `risk_score=null`. Đây là bổ sung phạm vi Phishing, chưa thay shared fusion của Long.

Gemini mặc định tắt. Khi bật, nhận code/message/source của bằng chứng, không nhận URL hoặc text người dùng trong bước giải thích; không có quyền đổi risk. Response schema enum được tạo riêng từ catalog bằng chứng, backend kiểm membership trước hiển thị; không nhận lời giải thích tự do bịa blacklist. Timeout 15 giây và budget chung tính retry/rotation. Lỗi Gemini/TI không chặn rules/ML; DB lỗi trả PARTIAL + PERSISTENCE_UNAVAILABLE. Live explanation đã kiểm 1 attempt/9,862 giây với evidence synthetic, không đại diện OCR/Job/Assistant live.

Safe Browsing v5 chỉ nhận root/`www` thuộc registrable domain công khai theo PSL offline, không path/query/fragment/userinfo/port/IP hoặc subdomain khác. URL không phù hợp → SKIPPED_SENSITIVE. Chỉ so root làm giảm coverage; không cam kết phát hiện mọi URL chứa token. Local registry chỉ nhận entry có xác minh và hạn dùng; không đưa test dataset vào threat registry. NO_MATCH không chứng minh an toàn. Adapter live `https://example.com/` đã trả HTTP 200/NO_MATCH; hỗ trợ response JSON và Protobuf với strict bounded parser. Positive response wire đã kiểm bằng URL test chính thức Google qua API, chưa phải positive live toàn adapter root-only.

Chrome extension tùy chọn dùng cùng endpoint, JSON `source=manual`, không server riêng. Origin chỉ
được chấp nhận khi `CHROME_EXTENSION_ID` ở backend khớp chính xác 32 ký tự `[a-p]`; biến trống
tắt extension origin. Không wildcard `chrome-extension://*`, không gửi key ra extension.

Giới hạn HTTP hiện thực: 20 request/phút/socket-peer/process; tối đa 4 request nhận body đồng thời, request thứ 5 trả 503 trước khi đọc body. Body tối đa 10 MiB +128 KiB overhead, nhận trong 30 giây; analysis 60 giây. Không tin forwarded header; cần cấu hình lại theo deployment/proxy, không coi đây là chống DDoS hoàn chỉnh. Health là liveness, không xác minh readiness bằng inference/DB/API ngoài.

Các fixture response dùng chung: [docs/examples](examples). Không có sample nào là kết quả thực thi.

## 5. Routing xác định

| Input sau preprocessing | Module bắt buộc / bổ sung |
| --- | --- |
| url | Phishing |
| text | Scam Assistant; thêm Phishing nếu có URL, thêm Job Scam khi module_hint=job_scam |
| job | Job Scam; thêm Phishing nếu có URL |
| image | OCR một lần → cùng routing text; job hint thêm Job Scam, không bỏ Scam Assistant |
| qr | Decode local: URL → Phishing; plain text → routing text; unreadable → NEED_REVIEW |
| audio | Ngoài phạm vi hiện tại; routing ASR/Voice giữ lịch sử, chưa bật |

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

Envelope hiện thực: `{ "error": { "code": "SAFE_CODE", "message_vi": "Thông báo ngắn" } }`; `request_id` chưa được trả ở tất cả lỗi transport, client không được bắt buộc field này. Không raw body, stack, path hay model prompt. Request validation handler loại nội dung input khỏi lỗi mặc định.

Không public history trong P0. DB lưu masked metadata; temp xóa ở mọi nhánh; API JSON và multipart đều có giới hạn. Không gửi credentials/PII không cần thiết sang Gemini. Ảnh qua vision/OCR và audio qua ASR có thể chứa PII trước extraction: không tuyên bố đã mask toàn bộ file; thông báo và xác minh quyền xử lý trước khi bật real provider.

## Phishing investigations — mở rộng sau P0

Cùng app FastAPI, không server/database riêng. POST `/api/v1/phishing/graph` dùng guard Origin/Host/loopback, rate 20 request/phút/peer/process và admission chung. Body tối đa 32 KiB; response no-store/nosniff. Không auth/public history, chưa phục vụ production. Graph không đổi risk của `/analyze` và không lưu case.

### POST /api/v1/phishing/graph

JSON strict `{ "urls": ["https://shop.example.com/", "https://login.example.com/"] }`: 1–10 chuỗi, mỗi chuỗi 1–2048 ký tự, không field lạ. Chuỗi sai URL bị bỏ qua, có thể trả nodes rỗng; cấu trúc JSON sai trả 422. Response:

```json
{
  "scope": "CURRENT_INPUT",
  "nodes": [
    {"id": "u0", "origin": "https://shop.example.com"},
    {"id": "u1", "origin": "https://login.example.com"}
  ],
  "edges": [{"source": "u0", "target": "u1", "relation": "SAME_REGISTERED_DOMAIN"}]
}
```

Ví dụ giả lập. PSL offline gồm private suffix, nên hai tenant `alice.github.io`/`bob.github.io` không bị gộp. Bỏ path/query/fragment/userinfo và dedup origin trước xuất; hostname có redaction bị bỏ để tránh nối giả. Edge không chứng minh chung owner, danh tính hay nhóm lừa đảo. Không đọc database/history/case của người khác, không DNS/HTTP.

### Tính năng đã bỏ và xử lý ảnh hiện hành

Theo phản hồi Nghĩa 12/12/2026, đã gỡ endpoint `/api/v1/phishing/redirects` (404), worker Docker HEAD và cờ `PHISHING_REDIRECT_ENABLED`. Không còn field `visual_assessment` hoặc signal `SCREENSHOT_BRAND_DOMAIN_REVIEW`; chữ nhắc thương hiệu trong ảnh không tự tạo phán đoán giả mạo. OCR/QR/receipt và phân tích URL từ OCR vẫn hoạt động qua pipeline chung. Nhận diện thương hiệu từ ảnh chụp toàn trang chưa triển khai.

OCR hoặc tổng chữ kèm ảnh vượt 100 URL: giữ tối đa 100 candidate trong RAM, trả PARTIAL thay vì làm mất kết quả module khác. Không cắt chữ chỉ để giảm URL; vẫn xét trong tối đa 10.000 ký tự. Phishing chỉ kiểm tối đa 10 URL. Cảnh báo hard/DANGEROUS đã có được giữ; không thêm module Phishing chỉ từ tên thương hiệu. Category MULTI khi có hơn một module thực sự chạy. JSON text/URL vẫn strict, quá giới hạn trả 422.

### Kết quả URL không phát hiện nguy cơ

Phishing chỉ trả `SAFE`, `ANALYZED`, `REAL` khi tất cả URL trong phạm vi đã qua validation/rules, local ML hợp lệ âm tính và TI `NO_MATCH`, extraction đủ, không có signal. Web/extension ghi **Chưa phát hiện rủi ro**, không chứng nhận website chính chủ. Một bước thiếu, URL nhạy cảm bị bỏ tra cứu, quá 10 URL, model/TI lỗi hoặc persistence lỗi thì không giữ SAFE; báo UNKNOWN/PARTIAL nếu chưa có bằng chứng đáng ngờ. ML positive/rule đáng ngờ/TI MATCH và hard floor của module khác giữ nguyên. Gemini chỉ giải thích, không cấp SAFE.

## AI Defense — Nhánh 1 (TK, bổ sung 12/12/2026)

Contract đầy đủ, ví dụ thật và giới hạn: `backend/app/modules/ai_defense/README.md` +
`fixtures/contract_examples.json`; client TS `frontend/web/src/lib/aiDefenseClient.ts`.
Prefix `/api/v1/ai-defense`, cùng error envelope.

| Route | Mục đích |
| --- | --- |
| `GET /gateway/overview` | Thống kê Gateway 24 giờ theo event thật, policy chỉ đọc |
| `POST /gateway/inspect` | Demo nội bộ của cùng policy (mặc định không gọi AI) |
| `GET /events` | Security Logs có lọc, scope theo chủ thể |
| `POST /proposals`, `GET /proposals[/{id}]` | Đề xuất thao tác an toàn từ kết quả phân tích (`case_id`) hoặc fixture |
| `POST /proposals/{id}/decision` | `APPROVE`/`REJECT`; 409 khi hết hạn/đã quyết định |

Thay đổi tương thích ngược với `/analyze`: mọi lệnh gọi AI trong lượt phân tích đi qua
`GatewayProvider` (cùng task allowlist, `AnalysisBudget`, deadline, mã lỗi); response
`AnalysisResponse` không đổi; `case_id` là `correlation_id` của event. Chưa có auth: chủ thể mặc
định là `local-demo` (backend chỉ phục vụ localhost) — blocker trước khi public.

Bổ sung 13/12 (policy `aidef-2026.12.13-1`), vẫn tương thích ngược:
- Chữ đọc từ ảnh/ghi âm/trang web được Gateway soát trước khi dùng (che khóa bí mật, gắn cờ câu
  lệnh chèn); phản hồi `/analyze` qua bộ lọc cuối trước khi trả về mọi client. Event mới
  `RESPONSE_GUARD_DECISION` (task `analysis_response`), reason mới `MEDIA_SECRET_REDACTED`,
  `MEDIA_INJECTION_IN_DATA`, `RESPONSE_SECRET_REDACTED`.
- Mọi phản hồi API có thêm header bảo mật, trong đó `Cache-Control: no-store` và CSP
  `default-src 'none'` (API chỉ trả JSON).

## Trợ lý SENTINAL + SENTINAL Live (TK, bổ sung 13/12/2026)

Additive, không đổi `/analyze`. Code: `backend/app/api/assistant.py`,
`backend/app/services/assistant/`; test `backend/tests/test_assistant.py`. App dùng qua
`frontend/app/src/sellerpilot/source/api/client.ts`. Cần Long/NK review vì có sửa `main.py`
(include router + `app.state.assistant`).

| Route | Mục đích |
| --- | --- |
| `GET /api/v1/assistant/status` | `{chat: "ai"\|"basic", live: "available"\|"unavailable"}` |
| `POST /api/v1/assistant/chat` | Body `{messages: [{role: "user"\|"assistant", text}]}` (≤16 lượt, ≤4.000 ký tự/lượt, ≤64 KB, lượt cuối là `user`). Trả `{answer, checks[], actions[], suggestions[], mode: "ai"\|"fallback"}` |
| `WS /api/v1/assistant/live` | Relay giọng nói tới Gemini Live. Client gửi `{type:"start", language:"vi"\|"en", voice:"female"\|"male"}` rồi `audio` (PCM 16-bit, 8–48 kHz, base64), `mute`, `cancel`, `finish` |

- **Tool cố định** (chat và Live dùng chung): `check_message` → `/analyze` `input_type=text`,
  `check_link` → `input_type=url`, `check_job` → `input_type=job` (chỉ chữ), `open_check` → chỉ
  hiện nút mở form có sẵn (ảnh, QR, bản ghi âm DeepVoice). Không có shell, SQL, URL tùy ý hay
  endpoint do model chọn. Tool gọi `/analyze` trong tiến trình (ASGI) bằng IP người dùng thật,
  nên giữ nguyên validation, rate limit, risk fusion và AI Defense egress.
- **Grounding:** nội dung model đưa vào tool phải khớp lời người dùng (chat: tin nhắn gốc, model
  chỉ thấy bản đã che; Live: transcript). Không khớp → tool từ chối, detector không chạy.
- **`checks[]`:** `{id, tool, kind, subject (đã che), status: "done"|"error", result:
  AnalysisResponse|null, error_vi}`. Mức rủi ro hiển thị lấy từ `result`, không từ lời model. Nếu
  có kết quả `DANGEROUS` mà câu trả lời trấn an, server thay bằng tóm tắt từ kết quả.
- **Không có Gemini/hết quota:** chat chạy thẳng `check_message`/`check_link` trên nội dung đủ dài
  (`mode: "fallback"`) hoặc hỏi lại nội dung; không bịa câu trả lời.
- **Live events (server → app):** `ready`, `audio_received`, `audio` (PCM 24 kHz base64),
  `transcript {role, text, final, turn_id}`, `checking {label}`, `check_result {check}`,
  `check_cancelled`, `action {action}`, `interrupted`, `audio_end`, `turn_end`,
  `turn_saved {turn}` (dạng ChatData, có `checks`/`actions`), `error {code?, message, retryable?}`,
  `finished`, `ended`.
- **Cấu hình (.env, chỉ server):** `GEMINI_ASSISTANT_MODEL` (trống → `GEMINI_MODEL`),
  `GEMINI_LIVE_MODEL` (mặc định `gemini-4-live`, theo tài liệu Gemini ngày 13/12/2026),
  `ASSISTANT_ENABLED`. Key Gemini không ra frontend; không dùng ephemeral token vì relay qua backend.
- **Giới hạn:** chat 12 lượt/phút/IP, 4 lượt đồng thời; Live 1 phiên/IP, tối đa 3 phiên, 10 phút/phiên;
  WebSocket chỉ nhận Origin localhost hoặc không có Origin (app native). Chưa có auth (giống `/analyze`).
