# ShipCODE SENTINAL — Status của Trung Nghĩa

Chỉ **Trung Nghĩa/agent của người này** cập nhật file. Task/acceptance ở `plan.md`, phạm vi module tại `backend/app/modules/phishing/AGENTS.md` (đường dẫn tính từ root).

Foundation + Phishing Core đã kích hoạt. Baseline `main` / `6bd246b`, chỉ `.gitignore` có thay đổi sẵn (giữ nguyên). Source khởi đầu rỗng; Python 3.12.6, Pydantic 2.13.4, SQLAlchemy 2.0.49 có trong môi trường máy nhưng chưa có lockfile chung. Không cài dependency hoặc thay shared config.

| Task | Trạng thái | Bằng chứng / dependency / người nhận tích hợp |
| --- | --- | --- |
| N-01 | PARTIAL | 33 test Provider; text/structured Gemini live đã smoke bằng dữ liệu tổng hợp. Pool 4 key/cooldown sẵn sàng standalone; Long cần wiring config/context/privacy. Image/audio vẫn UNSUPPORTED_MODALITY. |
| N-02 | PARTIAL | URL rules/entity/standalone chạy thật: 15 test, 15 fixture tổng hợp. Shared ModuleResult/API và QR BLOCKED; chưa có brand/shortener đã xác minh. |
| N-03 | PARTIAL | Đã có 3 ORM model, repository Protocol và migration tĩnh; 6 test cấu trúc + kiểm 6 DDL khớp model. DATABASE_URL local dự kiến đã cấu hình theo yêu cầu, chưa tạo/chạy DB. Adapter/session/transaction runtime BLOCKED, PostgreSQL NOT_TESTED. |
| N-04 | TODO | Chưa bắt đầu triển khai |

Trạng thái: TODO, DOING, REVIEW, DONE, BLOCKED, PARTIAL, NOT_TESTED. Khi thay trạng thái ghi branch/commit, lệnh và kết quả thực tế; không sửa status người khác.

## Hiện hành — đồng bộ main và bàn giao source — 12/12/2026

- Người dùng đã cho phép pull, xử lý conflict và push. Commit tính năng Nghĩa: **`547def7`**; merge code team từ `origin/main@6fc6b34`: **`d6dde0c`**. Đợt cập nhật này chuẩn bị push lên `main`, không tạo branch riêng.
- Chỉ conflict `.gitignore`: đã giữ cả ignore secret của TK và ignore tài liệu/dataset/model cá nhân của Nghĩa. `.env`, CSV, AGENTS/playbook/HANDOFF cá nhân không có trong commit. Status tại đường dẫn mới là tài liệu bàn giao cho team.
- Sau merge: lệnh unittest N-01/N-02/N-03 **54 tests / 7.482s / OK / exit0**. Quét 83 text files sẽ xuất bản theo regex secret của TK + credential hiện có trong `.env`: không phát hiện; parse 29 Python files hợp lệ; không còn merge marker; `git diff --cached --check` exit0. Đây không phải full pytest/security suite: máy chưa có pytest, không cài thêm.
- Code TK đã pull được, gồm `voice_scam/model_output.py`, files/privacy/audio và security README mục 7. **Chưa có Long `67df1a2`**: fetch lại sau merge vẫn không thấy object hoặc thay đổi mới trên main. Chưa có schema/context/pyproject/uv.lock/core DB của Long ở checkout; phần bind runtime và repository async tiếp tục BLOCKED bởi code chưa được chuyển.
- Đối chiếu thật với TK: `VOICE_MODEL_TASK=voice_scam_transcript_analysis`, `RESPONSE_SCHEMA` là JSON Schema dạng dict có `has_speech_content`; provider hiện chỉ nhận Pydantic schema và chưa whitelist task này. Đây là gap tích hợp đã xác nhận; không giả là Voice AI đã chạy. ASR `has_speech` khác cờ phân tích transcript, vẫn chưa triển khai.
- Tiếp tục sau khi Long chuyển code: bind shared types/context/errors → provider/helper/detector → repository `session_factory` + async transaction/migration env → test lock chung và PostgreSQL được cấp phép. Không tải model hoặc tạo DB trong lượt sync này; dev vẫn `AI_PROVIDER=mock`.
- Long chỉ cần nhận SHA `547def7`, pull main và đọc status này; không cần Nghĩa gửi riêng source/key/dataset. Long cần chuyển commit `67df1a2`, chốt Voice schema với TK và cập nhật root/docs link status cũ sang đường dẫn mới.

## Thông tin bàn giao nhận trước khi pull — 12/12/2026

Phần này cập nhật cấu hình và dependency so với lịch sử N-01R bên dưới; chưa có thay đổi source.

- **Dev:** `.env` đã chuyển rõ ràng sang `AI_PROVIDER=mock`; giữ nguyên key, `GEMINI_MODEL` và `DATABASE_URL`. Không gọi Gemini thêm. Mock hiện chỉ nhận fixture đã biết, không tạo kết quả cho input thật; lỗi Gemini không tự fallback sang Mock.
- **Long:** theo tin nhắn người dùng chuyển, commit `67df1a2` chốt shared schemas/context và **AsyncSession + asyncpg**. Kiểm tra tại máy Nghĩa: `main@6bd246b`; `git cat-file -t 67df1a2` thất bại vì chưa có object. Các file schema/context/core database/pyproject/uv.lock/alembic.ini mới đều chưa có. Đây là bàn giao được thông báo, chưa xác minh bằng code.
- **DB:** contract async là hướng Long vừa gửi; server/hosting/credentials DB vẫn chưa chốt. `DATABASE_URL` dùng `postgresql+psycopg` hiện tại là đề xuất cũ chưa được kích hoạt, cần đổi sang `postgresql+asyncpg` khi đã đối chiếu config thật. Chưa tạo/chạy/connect DB, chưa áp migration.
- **N-01 còn thiếu:** đối chiếu shared budget/context/errors của Long; task `analyze_job` đã trong allowlist nhưng chưa test với Job Scam thật. Yêu cầu mới `voice_scam_transcript_analysis` chưa đăng ký vì instruction/schema của TK chưa có tại checkout. Image/audio vẫn `UNSUPPORTED_MODALITY`; `has_speech` chưa triển khai.
- **N-02 còn thiếu:** helper vẫn trả dataclass nội bộ; detector vẫn cần factory tích hợp. Phải bind `ExtractedEntities` và `ModuleResult` thật từ Long, kiểm soát URL raw chỉ ở RAM và không serialize ra ngoài.
- **N-03 còn thiếu:** repository vẫn Protocol, chưa nhận `session_factory` hoặc có save transaction thật; chưa có `migrations/env.py`. Triển khai theo signature thật sau khi nhận commit, rồi kiểm save/rollback/migration PostgreSQL ở môi trường được cấp phép.
- **TK:** quota/model/reset/silence là kết quả TK báo trên tài khoản của anh ấy, không suy rộng sang mọi project/model. `voice_scam/model_output.py` và security README mục 7 chưa có ở checkout này. Chốt field `has_speech` với Long trước khi đổi shared extraction schema; `false` phải làm `complete=false`, còn `true` không tự chứng minh có tiếng nói thật.
- **Model local:** chưa chọn, chưa tải/train. Nếu được duyệt tải sau này, chỉ dùng `D:\hackathon\docs-nghia\models` (đã được ignore qua `docs-nghia/`).
- **Bàn giao lại:** nhánh thực tế `main`, source Nghĩa chưa commit nên chưa có SHA/PR để gửi. 54 tests OK là bằng chứng lần chạy N-01R trước, không phải test trên `backend/uv.lock` của Long. Chi tiết đối chiếu và tin nhắn để chuyển tiếp ở HANDOFF_REPORT cá nhân.

## Cập nhật N-01R — Gemini key pool và cấu hình local — 12/12/2026

Người dùng giao mở rộng provider và sửa `.env` local; riêng DB chỉ cấu hình URL dự kiến, **không tạo/chạy database**. Đây là ngoại lệ được giao rõ cho `.env`, không sửa config/manifest/shared contract của Long. Baseline vẫn `main@6bd246b`, không commit/push.

- `.env`: `AI_PROVIDER=gemini`, `GEMINI_MODEL=gemini-3.5-flash-lite`; giữ nguyên 4 key trong một chuỗi comma-separated `GEMINI_API_KEY`. Model stable/structured theo tài liệu Google hiện hành và ListModels của cả 4 key; quota generation của cả 4 chưa được xác minh riêng.
- Provider nhận nguyên chuỗi key; trim/dedup, round-robin, lazy client/key. HTTP429 nghỉ theo Retry-After/RetryInfo, thiếu hint dùng 60 giây; request sau dùng lại key hồi phục. HTTP401/403 vô hiệu đến restart. Hết key ready trả lỗi ngay. Tối đa 2 attempts/request và chung 3 attempts/case; không tự Mock. State chỉ trong process, cần singleton và drain trước shutdown.
- Live phát hiện transport `response_schema` bị HTTP400; đã sửa **vòng 1/1** sang `response_json_schema=model_json_schema()`, giữ strict validation và extra forbid. Regression SDK thật qua HTTPX MockTransport, không network.
- QA cuối **54/54 OK, 6.886s, exit0**; Manager chạy lại **54/54 OK, 6.507s, exit0**: 15 phishing +33 provider +6 DB static. Reviewer kiểm độc lập 15 rotation tests trước fix và 9 checks sau fix, exit0; chưa thấy lỗi mới trong scope.
- Manager live smoke sau fix bằng provider thật, không wrapper: **OK, model gemini-3.5-flash-lite, 1 attempt, 22.563s**, JSON validated; chỉ dữ liệu tổng hợp không URL/PII/source thật. Tổng điều tra gồm 4 generation attempts: 2 lần lỗi HTTP400 trước fix, 1 lần wrapper xác nhận transport, 1 lần provider cuối. Không xem đây là benchmark hay API/media integration.
- `DATABASE_URL` đề xuất `postgresql+psycopg`, localhost:5432, role `shipcode_app`, DB `shipcode_sentinal`, mật khẩu ngẫu nhiên chỉ trong `.env`. Chưa tạo role/DB, chưa cài driver, chưa kết nối/migrate. Long chốt driver/session trước runtime.
- `.env` đã ignore; 2 CSV được local-ignore qua `.git/info/exclude`, không di chuyển/xóa dữ liệu và không sửa `.gitignore` chung. Giữ đường dẫn tài liệu mới người dùng đã duyệt; Long cần sửa link cũ trước publish.
- Đã nhận **báo cáo Gatekeeper do người dùng cung cấp**: PASS standalone của bản 38 tests, toàn task vẫn PARTIAL; FAIL khả năng push bằng `git add .`. Báo cáo đó **không nghiệm thu thay đổi N-01R mới**. Không tự nhận Gatekeeper PASS.

Long cần tích hợp shared schemas/context/API, đọc nguyên chuỗi key từ backend config, inject `mask_text` đã review, dùng chung provider và budget/deadline; TK cung cấp privacy/file boundary. Người dùng chỉ cần xác nhận project/quota trên AI Studio và chuyển gói tích hợp từ Long; chưa cần tạo DB theo lựa chọn hiện tại. Chi tiết setup và Q&A ở `HANDOFF_REPORT.md` local.

## Bàn giao Foundation + Phishing Core — 12/12/2026

Người dùng đã chuyển tài liệu từ `backend/features-data/nghia/` sang `backend/phish_dect/nghia/` trong lượt làm việc và xác nhận dùng đường dẫn mới. Source giữ nguyên trong `backend/app/...`. Hai CSV mới tại `backend/phish_dect/data/` là thay đổi của người dùng, chưa đọc/train trong base. Root/team docs còn trỏ status cũ: Long cập nhật link khi đồng bộ, agent này không sửa shared docs.

Đã spawn 5 vai trò thật: backend-architect dùng BUILT-IN FALLBACK; dev-logic/dev-api/reviewer/qa-tester là CUSTOM AGENT, thực nhận marker `assigned-repository-v2`. Chỉ tối đa 3 subagent hoạt động cùng Manager. Skills được đọc thủ công; auto-trigger NOT VERIFIED.

```powershell
# cwd D:\hackathon; Python 3.12.6
$env:PYTHONPATH='D:\hackathon\backend'
python -B -m unittest app.modules.phishing.test_phishing app.services.ai_provider.test_provider app.database.test_repository -v
```

Kết quả cuối Manager: **38 tests / 2.288s / OK / exit 0**. QA độc lập: 38 tests / 2.358s / exit 0. Phân biệt: rules local thật; SDK Provider fake; DB compile PostgreSQL dialect, không kết nối DB. Syntax 10 file Python hợp lệ, migration 6 statement khớp ORM; `git diff --check` exit 0. Ruff/pytest/mypy chưa có trong runtime chung, chưa chạy lint/typecheck theo lockfile.

Reviewer tìm 2 MEDIUM (authority IPv6 có suffix, JSON overflow thành inf), đã sửa trong **1/2 vòng**, thêm 5 regression test và reviewer kiểm lại đóng cả hai. Không có verdict Antigravity/Gatekeeper.

### Interface cho Long / Nguyên Khang / Trung Khang

- Import detector: `app.modules.phishing.detector.analyze`. Long cấp `context.module_result_factory` là constructor/adapter của **ModuleResult thật** nhận keyword fields. Thiếu binding raise `SharedSchemaUnavailable`; chưa chứng minh shared-schema integration. `analyze_standalone(prepared)` trả dict để chạy rules độc lập, không tính final risk.
- `app.services.preprocessing.text.extract_entities(text)` trả helper-only dataclass: URL raw RAM + phone/account che toàn bộ số. Chưa bind shared `ExtractedEntities`; không serialize dataclass raw ra response/DB. TK phối hợp privacy helper.
- Tạo **một** `GeminiProvider(api_key=config_key, model=config_GEMINI_MODEL, privacy_filter=approved_mask_text)` tại startup, close lúc shutdown. Context cho mỗi case dùng chung một `CallBudget(3)`, `deadline_monotonic`, `external_ai_allowed`. Schema response phải Pydantic `extra='forbid'`; method trả validated dict. Task: explain_evidence/analyze_scam/analyze_job/analyze_voice.
- Model/key/quota/modalities chưa xác minh. File methods hiện UNSUPPORTED_MODALITY. Không tự chuyển Gemini lỗi thành Mock; Mock chỉ fixture `explain_evidence` / `fixture:phishing-explanation-v1`. Consumer phải kiểm evidence AI khớp input backend.
- N-03: `app.database.models.Base`, AnalysisCase/Signal/ModuleExecution; `app.database.repository.AnalysisRepository` chỉ Protocol, chưa adapter save. Long chốt async session hoặc sync qua threadpool trước implementation transaction. Migration `backend/migrations/versions/0001_analysis_metadata.py` chưa áp dụng; downgrade xóa bảng chỉ khi operator chủ động cho phép.
- Dependency đề nghị Long khóa: `pydantic` (đã kiểm 2.13.4), `google-genai` (2.34.0), `SQLAlchemy` (2.0.49); thêm Alembic và **một** driver phù hợp session được chốt. Không có manifest/dependency nào bị agent sửa/cài.

Chi tiết 7 mục/task, manifest, ví dụ thực chạy và Q&A ở `HANDOFF_REPORT.md` local cùng thư mục. Playbook/AGENTS/report cá nhân được local-ignore bằng `.git/info/exclude`; status vẫn hiển thị cho team. Không commit/push/deploy.
