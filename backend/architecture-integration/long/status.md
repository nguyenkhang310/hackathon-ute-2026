# ShipCODE SENTINAL — Status của Long

Chỉ **Long/agent của người này** cập nhật file. Task/acceptance ở `plan.md`, phạm vi module tại `backend/app/modules/job_scam/AGENTS.md` (đường dẫn tính từ root).

Đã có lõi Job Scam, schema/context tối thiểu và demo fixture; kiểm thử module đã chạy.
Đã kiểm ghép Job Scam với masker thật TK-01 và lifecycle file theo case. **Chưa nghiệm thu API/web/OCR/provider/PostgreSQL thật.** Không dùng giả lập thay nghiệm thu tích hợp.

| Task | Trạng thái | Bằng chứng / dependency / người nhận tích hợp |
| --- | --- | --- |
| L-01 | PARTIAL | Shared schema/context/budget, deps SDK/DB, session factory async + Alembic root config đã có; chưa FastAPI/health/config đầy đủ |
| L-02 | TODO | Chưa bắt đầu triển khai |
| L-03 | PARTIAL | Lõi module và test đã chạy, chờ Long review; chưa có provider/helper thật và case API/web/OCR end-to-end |
| L-04 | PARTIAL | Binding file lifecycle/masker TK-01 và integration tests đã chạy; chờ N-01/N-02/N-03 source và L-02 để ghép API/persistence |
| L-05 | TODO | Chưa bắt đầu triển khai |

Trạng thái: TODO, DOING, REVIEW, DONE, BLOCKED, PARTIAL, NOT_TESTED. Khi thay trạng thái ghi branch/commit, lệnh và kết quả thực tế; không sửa status người khác.

## Nghĩa đọc từ đâu và bàn giao lại gì?

Đường dẫn dưới đây tính từ root repo:

1. **`docs/api.md` mục 2**: schema/context, budget, task AI, signature repository async và boundary QR/file.
2. **`backend/app/schemas/analysis.py` + `backend/app/services/context.py`**: type thực thi để import; không tạo bản schema/counter thứ hai.
3. **`backend/app/core/database.py` + `backend/alembic.ini`**: session factory asyncpg/AsyncSession; Nghĩa hoàn thiện repository transaction và migrations/env.py theo contract.
4. **`backend/pyproject.toml` + `backend/uv.lock`**: chạy `cd backend` rồi `uv sync --frozen`; QR optional dùng thêm `--extra qr`.
5. **`backend/app/modules/job_scam/README.md`**: module Long và dependency provider/entity cần nối.

**Long cần Nghĩa gửi lại:** commit/PR hoặc source N-01/N-02/N-03; provider hỗ trợ analyze_job và shared budget/safe errors; extract_entities trả ExtractedEntities; concrete repository async nhận session_factory, kèm lệnh migration và bằng chứng test trên lock chung. Hiện chưa có source này trong checkout nền 6fc6b34, chưa xác nhận tích hợp thật.

Kiểm tra ngay trước commit bàn giao ngày 12/12/2026: `uv run --frozen --extra qr pytest app/modules/job_scam/tests tests/integration tests/security/test_no_secrets_in_repo.py -q` → **99 passed in 7.19s**. Gate toàn repo còn các lỗi typing/style đã ghi dưới; đây là bàn giao PARTIAL, chưa release.

## Bàn giao theo task

### L-03 và phần dependency L-01 — 12/12/2026

- Branch/commit nền: `main` / `6bd246b`; thay đổi đang ở working tree, **chưa commit/push/deploy**.
- Giá trị: nhận diện yêu cầu phí nhận việc, nạp tiền nhiệm vụ, giao OTP/mật khẩu và tín hiệu bổ trợ trong text tuyển dụng; trả evidence/mode/coverage thay vì tự phán quyết risk.
- Source: `backend/app/modules/job_scam/` (`rules.py`, `semantic.py`, `detector.py`, `demo.py`, `fixtures/cases.json`, tests và README). Sáu code signal; 15 mẫu synthetic có source/ngày/nhãn kỳ vọng, tất cả còn PENDING_OWNER_REVIEW.
- Phần chung tối thiểu do Long viết: `app/schemas/analysis.py`, `app/services/context.py`, package init và `backend/pyproject.toml`/`uv.lock`. Không có provider/privacy/OCR/DB implementation riêng.
- Luồng: PreparedInput → rules → masking/entity helper inject → một lần gọi provider chung nếu bật → validate schema/evidence → ModuleResult. Lỗi provider/budget/timeout vẫn giữ rule; hỏng masker không fallback raw. Rule/model provenance để Fusion chung dedup. Chưa thực thi Fusion/AnalysisResponse.
- `hard` mặc định false; chỉ ba rule mạnh được cấu hình trong `context.reviewed_hard_rules` **sau owner review** mới có thể hard. Model không có quyền này; câu trích dẫn để hỏi không tự hard.
- Python đã dùng: 3.12.13. Version dependency đã thử trong lock: Pydantic 2.14.4, pytest 9.2.0, Ruff 0.17.7, mypy 1.20.2. Không cần credential để import/chạy fixture.

Kiểm tra đã chạy từ `backend/`:

| Lệnh | Kết quả quan sát được |
| --- | --- |
| `uv sync` / `uv sync --frozen` | Tạo venv/lock, cài 16 package; vòng frozen kiểm tra 16 package, exit 0 |
| `uv run --frozen pytest app/modules/job_scam/tests -q` | **66 passed**; test simulator/helper synthetic, không AI/OCR thật |
| `uv run --frozen pytest -q` | **66 passed in 3.77s** tại vòng kiểm tra cuối, exit 0 |
| `uv run --frozen ruff check .` | All checks passed, exit 0 |
| `uv run --frozen ruff format --check .` | 23 files already formatted, exit 0 |
| `uv run --frozen mypy app` | Success: no issues found in 12 source files, exit 0 |
| `uv run --frozen python -m app.modules.job_scam.demo --case JS-13` | JSON hợp lệ, có JOB_TASK_TOPUP, MOCK/PARTIAL/coverage=false; chạy được tiếng Việt trên Windows |

Các lỗi đã bắt/sửa bằng regression: nhầm “ứng viên” thành ứng tiền; negation với số tiền/đơn vị đồng; nộp hồ sơ miễn phí/không mất phí; gửi CV nhưng loại trừ OTP; quoted question không hard; Windows stdout encoding. Test CLI chạy bằng subprocess thật. Test network guard đặt sau lúc Windows tạo event-loop socket nội bộ, vẫn chặn connect trong detector.

Dependency và người nhận:

- **Nghĩa N-01:** implement provider theo `StructuredProvider`, task **`analyze_job`** (đã sửa khớp allowlist Nghĩa bàn giao), Pydantic response schema `JobSemanticAnalysis`; mỗi attempt/retry reserve budget chung. Gemini/capability/key/quota thật NOT_TESTED, chưa gọi API trả phí.
- **Trung Khang TK-01:** inject masker thật, review các đường privacy/error. Demo có helper giả chỉ cho fixtures và luôn MOCK. Giới hạn PII của helper thật NOT_TESTED.
- **Nghĩa N-02:** entity helper `ExtractedEntities`; context.prepared_entities dùng lại preprocessing để không gọi lặp. Không trả raw URLs/query/phone/account.
- **Nguyên Khang NK-02/03:** OCR trước detector và luồng API/web, cùng Long xác nhận bindings. Text gắn origin OCR trong test không chứng minh ảnh thật đã chạy.
- **Long L-02/04:** HTTP/registry/orchestrator/Fusion và persistence chưa triển khai. Chuẩn bị request/error handler riêng; PreparedInput không dùng làm public request schema.
- **Trung Khang:** test-plan là nguồn yêu cầu; trạng thái header “chưa có test suite” cần owner cập nhật khi tổng hợp các module, Long không sửa file này.

Giới hạn: chưa Search API/company verification, không ML training/RAG, không public server; heuristics và 15 fixture không đại diện mọi tin tiếng Việt. Bằng chứng khớp input không chứng minh nhận định AI chính xác. Chờ review nhãn/rule và dữ liệu độc lập; không báo precision/recall thực tế từ test đã dùng để chỉnh code.

Tham khảo cách giải quyết: ScamShield/GovTech và LinkedIn Job Search Safety Pulse 2026; link, phần áp dụng và giới hạn ở README module. Không khẳng định tái tạo kiến trúc nội bộ hoặc kết quả của họ.

Kiến thức/câu hỏi phản biện:

1. Không có signal có phải SAFE? Không; thiếu semantic/extraction thì coverage=false, Fusion xử lý UNKNOWN theo D-06.
2. AI có được tự hard/score? Không; schema giới hạn field và module gán provenance; risk cuối ở Fusion.
3. Công ty thật có xác nhận tin thật? Không; hiện chưa xác minh nguồn/ủy quyền người tuyển.

### L-01/L-04 — tháo dependency với Nghĩa và TK, 12/12/2026

**Nền Git:** đã fetch và fast-forward `main` từ 6bd246b lên **6fc6b34**, giữ thay đổi Long chưa commit. Đã kiểm remote heads và PR refs #1–#5: chỉ có các nhánh/PR TK, **chưa thấy source provider/phishing/database/migration Nghĩa mô tả**, status Nghĩa trên main vẫn TODO. REST API không auth trả 404 nên dùng bằng chứng Git đã auth; không kết luận Nghĩa chưa viết ở máy/clone khác. 38 tests Nghĩa báo chưa thể chạy lại ở checkout này. Không sửa file/status TK hoặc Nghĩa, chưa stage/commit/push/deploy.

**Đã cung cấp để owner tiếp tục không đợi quyết định của Long:**

| Owner nhận | Quyết định/source và bước cần làm |
| --- | --- |
| Nghĩa N-01/N-02 | Type thật `app/schemas/analysis.py`, context tại `services/context.py`; import ModuleResult trực tiếp, factory tạm cũng trả cùng class; dùng ai_budget.reserve_call(), deadline_monotonic, external_ai_allowed, privacy_filter. Không tạo counter riêng mỗi module. ProviderError kế thừa/map AnalysisFailure; source N-01 cần đối chiếu trước xác nhận tương thích |
| Nghĩa N-03 | Chốt asyncpg + AsyncSession; `core/database.py:create_database_runtime` cung cấp async_sessionmaker. Constructor repository `session_factory=...`, `await save_analysis(case, signals, executions) -> None`, repository sở hữu một transaction; root `alembic.ini` đã có, Nghĩa viết env.py/revision/concrete repository |
| Nghĩa N-02 | P0 URL rule-only, PSL offline tldextract; QR optional Pillow/zxing-cpp, decoder nhận ValidatedFile và trả ExtractionResult cho orchestration. Không URL fetch; chưa torch/transformers/ML hoặc explain_evidence sau fusion |
| TK-01/TK-02 | `services/media.py:validated_media` validate trước helper/model, handle chỉ trong case/scope, cleanup khi exception/cancel. ExtractionResult có has_speech, NO_SPEECH_DETECTED; Voice coverage cần ASR có lời + semantic model hoàn tất. Task analyze_voice, response Pydantic extra forbid; owner sửa binding trong module mình |

Binding chi tiết, snippet và giới hạn có một nguồn tại **docs/api.md mục 2**; versions/lý do/trade-off tại docs/decisions.md D-02/05/06. Engine tạo lazy, không connect khi import; session chỉ mở sau inference, không chia sẻ qua task. Chọn async hợp pipeline async; cần await transaction và tránh ORM lazy I/O. Media chưa mở, text masker không chứng minh binary đã khử PII. `docs-nghia/` chỉ được ignore qua `.git/info/exclude` trong clone này; Nghĩa phải cấu hình local ở clone của mình, không đổi .gitignore chung.

**File của Long trong đợt này:** schemas/analysis.py (ExtractionResult + safe code, giữ raw input khỏi repr), services/context.py (aliases/shared counter/file handle), core/database.py + core/__init__.py (engine/session factory), services/media.py + preprocessing/__init__.py (lifecycle binding), pyproject.toml/uv.lock/alembic.ini, task name Job Scam + README/test liên quan, 3 file tests/integration; cập nhật README/API/architecture/decisions/status Long. Không thêm ORM/adapter/provider thứ hai.

**Luồng đã kiểm:** Job input → rule → masker TK thật → ModuleResult partial (entity helper test stub, chưa AI); upload synthetic → prepare_file TK → active handle → speech_presence SILENT → no transcript/no AI → clear handle/cleanup. PSL snapshot và wheel QR được smoke offline; đây không phải N-02 end-to-end. Session factory tạo session khác nhau mà không gọi mạng; chưa DB transaction thật.

**Kết quả thực tế ngày 12/12/2026, từ backend/:**

- `uv sync --extra qr`: resolve/install thành công; google-genai 2.34.0, SQLAlchemy 2.0.49, Alembic 1.20.1, asyncpg 0.32.0, tldextract 5.4.0, Pillow 12.3.0, zxing-cpp 3.2.2. Pydantic giữ 2.14.4 đã thử; chưa chứng minh source Nghĩa tương thích bản này.
- `uv run --frozen --extra qr pytest -q`: **859 passed in 28.15s**, exit 0 (766 TK + 66 Job + 27 integration). Không Gemini/PostgreSQL thật.
- Scoped Ruff/format của phần Long đã pass; gate toàn repo đang có lỗi style/type trong code/tests TK theo config mới, xem ghi chú dưới. Không sửa assertion hay ignore lỗi để báo xanh.
- Lệnh scoped đã pass: `uv run --frozen --extra qr ruff check app/core app/schemas app/services/context.py app/services/media.py app/modules/job_scam tests/integration`; format cùng paths = 17 files already formatted; `uv run --frozen --extra qr mypy app/core app/schemas app/services/context.py app/services/media.py app/modules/job_scam/rules.py app/modules/job_scam/semantic.py app/modules/job_scam/detector.py app/modules/job_scam/demo.py` = Success, 10 source files.
- Vòng cuối `uv sync --frozen --extra qr` = Checked 47 packages, exit 0; `uv run --frozen --extra qr pytest tests/integration tests/security/test_no_secrets_in_repo.py -q` = **33 passed in 4.69s**, exit 0, sau cập nhật tài liệu và annotation MemoryUpload.
- SDK smoke chỉ dựng GenerateContentConfig/Pydantic schema, tools tắt, HttpRetryOptions(attempts=1); không tạo key/client hay gửi request.
- `git diff --check`: exit 0; không có staged file. Private handoff vẫn ignored.

**Cần TK review khi tích hợp config chung:** code TK từng check với line-length=120/default Ruff, config Long hiện line-length=100 + E/F/I/UP/B/ASYNC nên có E501/UP042/B905/ASYNC240 và format khác. `uv run --frozen --extra qr mypy app` còn 4 lỗi ở 3 file tests Voice (dict thiếu type params, FileUpload chưa khớp UploadLike). Test integration gọi speech_presence(ValidatedFile) còn lệch annotation: HasPathAndType khai thuộc tính writable, ValidatedFile frozen/read-only; runtime test đã chạy nhưng TK nên đổi protocol thành property chỉ đọc. Đây là gap typing/gate, không báo toàn repo lint/type PASS.

Gate hiện tại: `ruff check .` **FAIL: 83 lỗi** (80 E501 và mỗi mã B905/UP042/ASYNC240 một lỗi); `ruff format --check .` **FAIL: 16 files**; `mypy app` **FAIL: 4 lỗi**; `mypy tests/integration` **FAIL: 1 lỗi** ở annotation TK đã nêu. Không có lỗi scoped Ruff/format/source-mypy của phần Long. Các gate chưa pass vẫn cần review trước khi release.

**Còn thiếu:** commit/nhánh source Nghĩa xuất hiện trên remote hoặc bàn giao file để nối thật; implementation repository/migration N-03 và Docker daemon/PostgreSQL test DB trống/save/rollback/FK; HTTP/orchestrator/Fusion L-02; provider error/budget/capability thật; OCR/STT/QR pipeline và API/web. Không mở media hoặc claim Foundation/Integration DONE ở thời điểm này.

**Phản biện:** (1) Có session factory là đã lưu DB? Chưa, test không connect; N-03 còn transaction/migration thật. (2) Vì sao không mỗi module 3 AI calls? Một case dùng chung counter kể cả retry/OCR/STT. (3) Vì sao audio bình thường khi hết quota là UNKNOWN? Thiếu bước semantic cần thiết thì coverage=false, không đủ cơ sở SAFE.
