# ShipCODE SENTINAL — Status của Trung Nghĩa

Cập nhật 12/12/2026. Owner: Trung Nghĩa. Source theo plan.md và docs/api.md; tài liệu cá nhân ở cùng thư mục được ignore, chỉ status.md chia sẻ team. Vị trí này do người dùng xác nhận thay cho backend/features-data/nghia/.

## Trạng thái hiện hành

Đã nhận và merge commit Long **67df1a2** vào **main**, baseline tích hợp **07bf587**. Các nhận định cũ “chưa có Long/schema/context/lock” hết hiệu lực. Người dùng cho phép pull, xử lý conflict, commit và push; không deploy.

| Task | Trạng thái | Đã thực hiện / giới hạn |
| --- | --- | --- |
| N-01 | PARTIAL | Provider dùng AnalysisBudget/AnalysisFailure thật; budget chung tính cả retry/rotation, tối đa 3 calls/case. Có trusted instruction analyze_job và analyze_voice. Pool key/cooldown, strict schema/privacy/tools-off giữ nguyên. 42 test provider offline. Image/audio vẫn UNSUPPORTED_MODALITY; chưa live Gemini với context mới. |
| N-02 | PARTIAL | URL rules + helper trả shared ExtractedEntities; async detector trả ModuleResult thật. 19 test, 15 fixture synthetic. Giới hạn 100 URLs/64 signals: vượt signal trả PARTIAL, không mất toàn bộ module. QR decoder, PSL enrichment, ML/reputation chưa triển khai; không HTTP/DNS/redirect. |
| N-03 | PARTIAL | SQLAlchemyAnalysisRepository(session_factory=...) với async save_analysis(case, signals, executions) -> None; một transaction, flush parent trước children, safe error/cancellation. Migration env asyncpg/NullPool và revision đã render SQL offline. 15 test metadata/fake transaction/offline migration. PostgreSQL insert/rollback/migrate thật NOT TESTED. |
| N-04 | TODO | Chưa triển khai thêm tính năng ngoài Foundation và tích hợp hiện hành. |

## Cách Long dùng phần Nghĩa

- `app.modules.phishing.detector.analyze(prepared, context)` nhận PreparedInput/AnalysisContext thật; bridge module_result_factory của Long đã chạy được. Module không tính risk cuối, không tự lưu DB.
- `app.services.preprocessing.text.extract_entities(text) -> ExtractedEntities`: URL raw chỉ trong RAM, phone/account che toàn bộ số. Return là subtype schema chung, chỉ override repr để ẩn URLs vì base field của Long chưa repr=False; không tạo bộ fields khác. Không serialize helper vào public response/DB/log.
- `GeminiProvider(api_key=config_key, model=config_model, privacy_filter=mask_text)` một instance/process; truyền nguyên comma-list key, không đưa comma-list cho một SDK client. Mỗi case dùng cùng `context.budget`/`ai_budget`; không tạo CallBudget mới ở shared path. Shutdown await provider.aclose(). Dev mặc định mock; fixture mock giới hạn, không dùng cho input thật.
- `SQLAlchemyAnalysisRepository(session_factory=runtime.session_factory)` rồi `await repository.save_analysis(case, signals, executions)`. Input là ORM N-03 đã mask; có thể truyền UUID hoặc để repository sinh/bind case ID. FK khác case và execution trùng bị từ chối; lỗi lưu là AnalysisFailure(PERSISTENCE_UNAVAILABLE).
- Migration `backend/migrations/env.py` dùng DATABASE_URL PostgreSQL asyncpg. Initial revision chưa áp dụng đã đồng bộ NO_SPEECH_DETECTED và signal code tối đa 80 với schema chung. Không sửa revision đã chạy ở môi trường khác; cần báo lại nếu có môi trường từng áp dụng.

## Kiểm chứng thực tế

Môi trường: Python 3.12.6; `uv sync --frozen` theo backend/uv.lock của Long thành công trong backend/.venv. Không sửa pyproject/lockfile.

Từ thư mục backend:

```powershell
.venv/Scripts/python.exe -B -m pytest app/modules tests app/services/ai_provider/test_provider.py app/database/test_repository.py -q -p no:cacheprovider
```

**933 passed, 2 skipped, 67 subtests passed, 29.00s, exit 0.** Hai skip là optional QR chưa cài. Đây là suite offline, không chứng minh API/web/PostgreSQL/Gemini live.

- QA độc lập: unittest N-01/N-02/N-03 **76/76 OK**, 8.087s, exit 0 (phishing19/provider42/repository15).
- Ruff check và format check **9 source/test/env files** thay đổi: exit 0. Scoped mypy models/repository/text/migration env **4 files** thành công; provider mypy thành công riêng. Không tuyên bố strict typing toàn repo.
- Reviewer read-only đã tìm và đóng một lỗi MEDIUM: hơn64 signals gây ValidationError. Kiểm lại 1/64/65/100 URLs và regression; không có HIGH/blocker còn mở trong scope. Đây không phải Gatekeeper PASS.
- Smoke Job Scam + context Long + helper Nghĩa + masker TK thật chạy rule-only, không raw phone/AI calls.
- Secret/merge-marker scan 108 publishable text files: không có credential hiện có trong .env hay marker; security suite có scanner TK. .env/CSV/models/tài liệu cá nhân được ignore. Không stage git add toàn bộ.

## Đồng bộ và việc cần team làm

- Commit Foundation Nghĩa **547def7**; merge TK **d6dde0c**, merge Long **07bf587**. Conflict .gitignore đã giữ cả secret-ignore TK và ignore cá nhân/dataset Nghĩa. Nhóm tích hợp tiếp theo có title `feat(nghia): integrate provider and async persistence with shared contracts`; SHA lấy bằng git log.
- **Long:** pull main; nối startup/config/provider singleton, registry/orchestrator/fusion và repository. Đọc status này, không cần nhận source/key/dataset qua chat. Cập nhật root/docs links cũ tới đường dẫn status mới khi sửa tài liệu chung.
- **TK:** caller canonical `analyze_voice`, Pydantic extra=forbid thay wire dict theo Long. Provider đã đăng ký TASK_INSTRUCTIONS_VI; legacy voice_scam_transcript_analysis vẫn không được nhận. ASR has_speech và media live vẫn chưa có; không dùng semantic has_speech_content thay ASR flag.
- **DB:** driver URL local dự kiến trong .env đã đổi sang asyncpg, giữ credentials chỉ local. Người dùng chỉ cho cấu hình, chưa tạo/chạy database; không migrate online. Cần PostgreSQL thật được team cấp trước nghiệm thu transaction.
- **Model:** không tải/train model hoặc gọi reputation API. Nếu được duyệt tải sau này, vị trí local là D:/hackathon/docs-nghia/models.
- Chưa deploy; chưa có kết luận Gatekeeper độc lập cho lần tích hợp này.
