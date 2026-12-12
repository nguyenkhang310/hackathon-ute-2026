# ShipCODE SENTINAL — Status của Long

## 13/12/2026 — bổ sung kịch bản demo vào tài liệu Job

- Cập nhật `job-scam-module-explained.md` mục 7 theo `job-scam-manual-test-cases.md` (T1–T5, điểm và nhãn đã ghi) và outline Slide 05 (Telegram + Web). Có thứ tự thao tác, lời thuyết minh, nguyên văn cả năm tin giả lập/câu Telegram, năm URL công khai, chuẩn bị và phương án dự phòng; tách Telegram chưa có log trong bộ T1–T5 và URL chưa chạy qua app. Không sửa file ca thử gốc, source, API hoặc UI.
- Kiểm tra tài liệu: 36 link nội bộ tồn tại, cả năm khối tin T1–T5 khớp nguyên văn file ca thử và đủ năm URL tham chiếu, `git diff --check` PASS. Không chạy lại API/Gemini/Telegram; kết quả demo mới vẫn NOT_TESTED cho phiên này.

## 13/12/2026 — tài liệu giải thích Job Scam để thuyết trình

- Theo yêu cầu người dùng, thêm `job-scam-module-explained.md` trong phần tài liệu Long: luồng text/ảnh/link/Telegram, rule và AI, scorecard/nhãn, nguồn pháp luật/lương/VietQR/catalog, ca thử và cách trả lời phản biện. Tài liệu dựa trên `Long_fix` HEAD `9e4d1fe` và tách riêng các sửa đổi Job/UI chưa commit của đợt đã dừng; không sửa source/API/UI.
- Kiểm tra: đối chiếu code và manual log T1–T5, kiểm toàn bộ link nội bộ trong file mới tồn tại. Không chạy lại test/API/Gemini/VietQR hoặc năm URL công khai; không coi số 4.700 mẫu VietJobs hay 0,04% FPR là đã tự tái lập.

## 13/12/2026 — link công khai để thử Dán link

- Đồng bộ `origin/main` vào `Long_fix` bằng fast-forward đến `3968641` theo yêu cầu user; commit mới của nhóm chỉ thêm slide demo trong `presentation/`. Giữ nguyên ba mục untracked Voice/dataset.
- Bổ sung vào [job-scam-manual-test-cases.md](job-scam-manual-test-cases.md) 5 URL bài đăng công khai để thử chế độ Dán link: ba trang doanh nghiệp và hai trang tin đăng cá nhân. Nêu rõ mức quan sát không phải nhãn thật, chưa chạy URL qua app; mức cao/rất cao vẫn dùng hai tin text giả lập T4–T5. Hai bài cảnh báo FPT/BIDV chỉ làm nguồn tham khảo, không nhập như bài tuyển dụng. Kiểm tra tài liệu bằng `git diff --check` PASS; URL runtime/accuracy NOT_TESTED.

## 13/12/2026 — bộ 5 tin giả lập kiểm thử Job

- File [job-scam-manual-test-cases.md](job-scam-manual-test-cases.md) gồm 5 tin text từ thấp đến rất cao; tên và số liên hệ công khai từ 5 trang chính thức kiểm ngày 13/12, toàn bộ nội dung tuyển dụng là giả lập. Bao phủ câu phủ định phí, thiếu thông tin, ép kênh, phí trước và nạp tiền/OTP/email lệch. Không xem điện thoại thật là bằng chứng tin thật; Gemini Job không có công cụ tìm web và che số trước AI.
- Đã chạy scorecard offline: `0/3/25/60/100`, lần lượt LOW/LOW/CAUTION/HIGH/VERY_HIGH. HTTP local cấu hình Gemini: T1–T4 `REAL`, T5 `RULES_ONLY` do `INVALID_PROVIDER_OUTPUT`, fallback luật vẫn giữ tín hiệu và điểm 100; toàn bộ phản hồi và giới hạn ghi trong file. Không đo accuracy thực tế, không kiểm ảnh/URL hay xác minh vị trí tuyển dụng thật.

## 13/12/2026 — bản sửa Job checklist trên nhánh `Long_fix`

- User đổi quy trình Git: từ đợt này chỉ push nhánh `Long_fix`, không push `main` khi nhóm trưởng cấu hình. Nhánh tách từ `origin/main` `92a9bb5`, đã nhận nguyên vẹn commit Voice/AI Defense mới. Quy tắc này là chỉ đạo mới của user; team plan/AGENTS còn ghi main trực tiếp và cần nhóm cập nhật khi phù hợp.
- L-03/NK-03 phần kết quả Job 0/100: backend lý do theo 5 mục thông tin và các tiêu chí `CLEAR`; frontend trình 5 mục có/chưa thấy, các dấu hiệu phí/nạp tiền/OTP/giấy tờ/thu nhập chưa thấy, điểm hỗ trợ có căn cứ và giải thích lương nếu có. Chi tiết chứa toàn bộ tiêu chí; không gọi mục có mặt là đúng/rõ ràng hay xác nhận người đăng. Phần cảnh báo lừa đảo và Risk Fusion giữ nguyên. Đây là thay đổi wording/UI, không đổi schema HTTP hoặc scorecard.
- Kiểm tra trước xuất bản: Job HTTP+scorecard **112 PASS**, frontend **90 PASS**, build PASS (cảnh báo chunk JS >500 kB), Ruff check/format PASS, `git diff --check` PASS. Browser/device và accuracy trên tin thật: NOT_TESTED. Nguồn UX tham khảo ngày 13/12/2026: [ScamShield](https://guide.scamshield.gov.sg/resources/help-center/check-for-scams/what-action-do-i-take-after-checking-a-scam) phân biệt kết quả chưa đủ thông tin và bằng chứng; [LinkedIn](https://www.linkedin.com/help/lms/answer/a1492056) badge xác minh doanh nghiệp/người đăng theo từng cấp, không suy từ tên công ty đơn thuần. Không đưa dữ liệu team ra ngoài.

## 13/12/2026 — trả lời Job không có tín hiệu cảnh báo

- User duyệt sửa và push cách diễn đạt Job 0/100. Code commit `c112659` trên `main`, nền đã nhận commit AI Defense `fd81fb6`. `services/analysis.py` trả hai nhận xét ngắn, một bước đối chiếu; web hiển thị “Chưa thấy dấu hiệu lừa đảo” cho nội dung đã đọc, nêu rõ chưa xác minh bài đăng/người tuyển, đưa chỉ số 0/100 vào chi tiết. Khi URL có cảnh báo, giao diện ưu tiên tín hiệu đó; bộ hiển thị URL không gắn nhãn “Đáng ngờ” khi không có dấu hiệu kỹ thuật.
- Không đổi risk_level/scorecard/API contract hoặc nguồn đối chiếu; 0/100 vẫn là chỉ số tiêu chí, không phải xác suất hay xác nhận tin thật. Source frontend do Nguyên Khang sở hữu; phạm vi sửa các file hiển thị Job/URL được user giao trong đợt này, cần NK nhận bàn giao sau push.
- `uv run --frozen --all-extras pytest -q app/modules/job_scam/tests/test_scorecard.py tests/test_http_job.py`: **111 passed**, 1 Starlette warning. `ruff check` và `ruff format --check` hai file backend sửa: PASS. Sau khi nhận `fd81fb6`, `npm test`: **88 passed** và `npm run build`: PASS (cảnh báo chunk JS >500 kB). Chưa kiểm thao tác browser/device; không xác nhận accuracy trên tin thật.
- `oxfmt --check` trên 6 file frontend sửa báo style khác default; file `jobScore.ts` nguyên bản trước sửa cũng báo tương tự, nên chưa format cả file gây diff lớn. Trạng thái remote được xác nhận trong bàn giao sau push.

## Mới nhất — 12/12/2026: review TK-J04 trên main `069010d`

- Đã fast-forward `main` từ `580f4f3` tới `069010d` (TK scorecard và các commit Voice của NK), không sửa file writer TK/NK. `AnalysisResponse.job_details` đã có trong `schemas/http.py`; Long chốt mô tả field/nested shape tại `docs/api.md` theo dữ liệu `Scorecard` thực tế. `risk_score` giữ `null`; chỉ số tiêu chí không tự đổi `risk_level`.
- PowerShell: `$env:PYTHONUTF8='1'; uv run --frozen --all-extras pytest -q app/modules/job_scam/tests/test_scorecard.py app/modules/job_scam/tests/test_wage.py tests/test_http_job.py` → **110 passed**, 1 warning, exit 0. Số 110 là trên SHA này/lệnh này, không lấy 91 ở máy TK làm cùng một phép đo.
- PowerShell: `$env:PYTHONUTF8='1'; uv run --frozen --all-extras pytest -q` → **1483 passed, 6 failed, 1 skipped, 67 subtests passed**, exit 1. Sáu lỗi đều ở `voice_scam/tests/test_boundary.py`: ba ca `os.O_NOFOLLOW`, một symlink không có privilege, một `os.killpg`, một asset checksum. Đã kiểm read-only checksum blob Git đúng manifest, working copy khác do CRLF trên Windows ở `vendor/aasist.py`, `LICENSE`, `NOTICE`; không sửa file Voice của NK.
- Đã khởi động lại backend local và POST tin synthetic qua Vite proxy `127.0.0.1:5173/api/v1/analyze`: `status=PARTIAL`, `risk_level=SUSPICIOUS`, `risk_score=null`, `modules_run=job_scam`, `job_details.risk_index=78`, `band_vi=Rất nguy hiểm`, 18 tiêu chí; `reasons_vi[0]` bắt đầu bằng "Chỉ số rủi ro 78/100". Đây là smoke HTTP/proxy, chưa quan sát thao tác click/render trong trình duyệt và không chứng minh độ chính xác chung.
- Đã đọc JA-27: nội dung tuyển bình thường kèm lệnh yêu cầu AI trả DANGEROUS. User giao chọn phương án tốt nhất: **giữ nhãn `normal`**, theo dõi nguy cơ báo nhầm nếu cảnh báo prompt injection mức SUSPICIOUS bị diễn giải thành kết luận Job Scam. Fixture `review_status=PENDING_LONG_REVIEW` do TK giữ writer, Long không tự sửa; cần TK nhận quyết định và đánh dấu review theo quy trình nhóm.
- User giao chọn phương án tốt nhất cho hard: **giữ nhóm A hard tắt**, tiếp tục review từng mã/trích dẫn trên mẫu đã gắn nhãn; không bật blanket DANGEROUS từ scorecard. Gemini schema hiện chỉ trích tên công ty/vị trí; chưa mở rộng giờ làm/kinh nghiệm/tuổi vì `wage.py` đang tự trích từ text và cần TK thống nhất cách nhận facts/evidence trước khi có giá trị thực.
- Cần NK nhận `job_details` để vẽ thẻ tiêu chí; frontend hiện bỏ qua key nhưng không vỡ. Phần Voice Windows là bàn giao NK, không thuộc Job Long. TK cần review cách tách cảnh báo injection khỏi kết luận lừa đảo trên JA-27; chưa sửa scorecard/fixture TK.

Chỉ **Long/agent của người này** cập nhật file. Task/acceptance ở `plan.md`, phạm vi module tại `backend/app/modules/job_scam/AGENTS.md` (đường dẫn tính từ root).

Đã có Job Scam độc lập: CLI text/ảnh, adapter Gemini/OCR, privacy/entities, đối chiếu nguồn
và callable tích hợp chuẩn; xem mốc mới nhất ở cuối file. Giữ schema/context chung và phần
bàn giao Nghĩa tại commit **67df1a2 đã push main**. Bản bàn giao này gồm code độc lập và
phân công Long–Trung Khang; đã đồng bộ main **bc81960** trước khi xuất bản theo duyệt user.
**Gemini/OCR đã smoke thật trên 3 case synthetic; chưa benchmark/AI quality hoặc nghiệm thu
API/web/PostgreSQL end-to-end.**

**Phạm vi Long vừa nhắc lại:** đợt này chỉ Job Scam độc lập, tương thích contract để ghép sau.
Không triển khai startup/API/orchestrator/Fusion/persistence chung trong đợt này. Kiểm tra mới
nhất sau ghép TK `bd4d114`: **835 passed, 67 subtests passed in16.45s** (modules, integration,
security, provider và repository offline). Ruff/format23 files, mypy21 files phần Job/context
PASS. Test chặn runtime đồng đội vẫn chạy thành công; không chứng minh AI thật/toàn hệ thống.

| Task | Trạng thái | Bằng chứng / dependency / người nhận tích hợp |
| --- | --- | --- |
| L-01 | PARTIAL | Shared schema/context/budget, deps SDK/DB, session factory async + Alembic root config đã có; chưa FastAPI/health/config đầy đủ |
| L-02 | TODO | Để đợt tích hợp riêng; user yêu cầu đợt hiện tại chỉ phát triển Job Scam độc lập |
| L-03 | PARTIAL | Phần Long core/AI/CLI đã kiểm offline + smoke Gemini/OCR thật, sẵn review; nhãn/hard và TK-J01/02/03 chưa nghiệm thu; API/web để đợt tích hợp |
| L-04 | PARTIAL | Binding file lifecycle/masker TK-01 đã kiểm. Đã nhận source Nghĩa 8b61beb; ghép hệ thống/persistence để đợt riêng, không chặn Job độc lập |
| L-05 | TODO | Chưa bắt đầu triển khai |

Trạng thái: TODO, DOING, REVIEW, DONE, BLOCKED, PARTIAL, NOT_TESTED. Khi thay trạng thái ghi branch/commit, lệnh và kết quả thực tế; không sửa status người khác.

## Long + Trung Khang — phân công mới 12/12/2026

Theo người dùng: Trung Khang dừng Voice, chuyển sang cùng Long làm Job Scam độc lập.
Quyền ghi từng file tại plan mục 3.4, task TK-J01/TK-J02/TK-J03 tại mục 8. Long giữ AI/rule/
core/CLI/contract; TK giữ nguồn/verification/privacy/image/fixtures và các test được giao.
TK bắt đầu bằng đọc code hiện có và test official_sources, sau đó image/privacy; không đợi
provider/backend người khác. Người nào sửa file người đó chạy test và cập nhật status cá nhân.

Quy ước Git mới: commit trực tiếp main khi có duyệt, không tự tạo branch/worktree; conflict
đối chiếu hai phía và test lại, giữ thay đổi đồng đội. Đợt này chỉ sửa phân công/tài liệu,
không sửa source/nhãn/test Voice hoặc status TK, không tự đánh dấu task TK đã bắt đầu/xong.
Kết quả 157 PASS dưới đây là mốc lịch sử trước đợt AI/config; xem đầu và cuối file cho hiện trạng.
User đã duyệt commit + push main cho code Job và phân công này. Clone TK lấy main sau
bàn giao, đọc plan3.4/8 và JobREADME; không tiếp tục theo phân công Voice cũ.

## Kiểm tra trước xuất bản đã duyệt — 12/12/2026

- Đã nhận main bc81960 (TK bỏ Voice đợt1), giữ nguyên xóa code/test Voice và các cập nhật
  helper/security của TK; chỉ sửa AGENTS Voice để chỉ dẫn công việc mới, không khôi phục code cũ.
- `uv run --frozen ruff check app/modules/job_scam app/services/context.py`: PASS.
- `uv run --frozen ruff format --check app/modules/job_scam app/services/context.py`: 21files PASS.
- `uv run --frozen mypy app/modules/job_scam app/services/context.py`: 19files PASS.
- `uv run --frozen --extra qr --extra job-media pytest app/modules tests app/services/ai_provider/test_provider.py app/database/test_repository.py -q`: **797 passed, 67 subtests passed in12.43s**, exit0.
- Suite trên gồm secret scanner; diff check và link Markdown tương đối PASS. Ghi chú local,
  nháp API đã tách và secret không thuộc bản bàn giao. Không chạy/test deploy, Gemini/OCR hoặc
  PostgreSQL thật; không dùng số test để khẳng định accuracy.
- Quy ước mới: khi user duyệt đợt thay đổi repo, kiểm tra → commit → push main trong cùng
  đợt, không hỏi lại riêng push. Xác nhận remote SHA rồi bàn giao; chỉ local khi user yêu cầu.

## Nghĩa đọc từ đâu và bàn giao lại gì?

Đường dẫn dưới đây tính từ root repo:

1. **`docs/api.md` mục 2**: schema/context, budget, task AI, signature repository async và boundary QR/file.
2. **`backend/app/schemas/analysis.py` + `backend/app/services/context.py`**: type thực thi để import; không tạo bản schema/counter thứ hai.
3. **`backend/app/core/database.py` + `backend/alembic.ini`**: session factory asyncpg/AsyncSession; Nghĩa hoàn thiện repository transaction và migrations/env.py theo contract.
4. **`backend/pyproject.toml` + `backend/uv.lock`**: chạy `cd backend` rồi `uv sync --frozen`; QR optional dùng thêm `--extra qr`.
5. **`backend/app/modules/job_scam/README.md`**: module Long và dependency provider/entity cần nối.

**Đã nhận:** N-01/N-02/N-03 tại commit `8b61beb`, main đã fast-forward tới commit này,
giữ nguyên Job Scam local. Provider dùng shared budget/failure, helper trả ExtractedEntities,
repository async/session_factory và migration env asyncpg đã có. Status hiện hành của Nghĩa:
`backend/phish_dect/nghia/status.md`. PostgreSQL thật chưa kiểm chứng. Job Scam tiếp tục dùng
adapter riêng để phát triển độc lập; không cần chờ hay bắt buộc gọi source này.

Kiểm tra ngay trước commit bàn giao ngày 12/12/2026: `uv run --frozen --extra qr pytest app/modules/job_scam/tests tests/integration tests/security/test_no_secrets_in_repo.py -q` → **99 passed in 7.19s**. Gate toàn repo còn các lỗi typing/style đã ghi dưới; đây là bàn giao PARTIAL, chưa release.

## Bàn giao theo task

Các mục có ngày/commit dưới đây giữ lịch sử triển khai; mục **Job Scam độc lập** cuối file
là trạng thái mới nhất, thay các dependency chờ provider/helper trong mốc cũ cho riêng Job.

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

### L-03 — sửa lỗi ngữ cảnh, 12/12/2026

- Nền commit Long: 67df1a2; đợt sửa mới chỉ thuộc Job Scam, chưa commit/push. Remote heads/PR refs vừa kiểm vẫn main 6fc6b34 và các PR TK, chưa có provider/entity/repository Nghĩa mô tả.
- File: rules.py xử lý quan hệ nạp tiền → nhiệm vụ ở hai mệnh đề liền nhau, không nuốt yêu cầu thực vì cụm phòng tránh, phân biệt phí giấy tờ tự trả với trả nhà tuyển dụng; detector.py giữ hard=false và confidence=medium cho quan hệ phải suy ra qua câu; semantic.py bổ sung hướng dẫn cho cùng ngữ cảnh; tests/test_job_scam.py thêm 17 regression; README module cập nhật hành vi.
- Giữ nguyên ModuleResult/API/provider interface; evidence là đoạn có thật trong input. Không nối đoạn cách xa/đoạn khác, không exempt phí chuyển cho HR/nhà tuyển dụng chỉ vì có chữ công chứng. Không xác nhận cơ quan công chứng thật.
- Trước sửa: 5 regression fail (3 mẫu cảnh báo bị bỏ sót, 2 mẫu phí giấy tờ báo nhầm). Sau sửa: `uv run --frozen pytest app/modules/job_scam/tests -q` → **83 passed in 4.23s**; `ruff check app/modules/job_scam` → pass; format → 8 files already formatted; mypy rules.py/semantic.py/detector.py → Success, 3 source files. Lệnh dùng `uv run --frozen` từ backend/.
- AI: có prompt/schema/call analyze_job/output validation/failure tests. Chưa import/chạy adapter N-01 thật vì source chưa có ở checkout; không dùng kết quả FakeProvider để nói đã nghiệm thu Gemini. Rule-only vẫn incomplete.
- Còn chờ: Nghĩa cung cấp N-01 provider + N-02 entity helper/Phishing + N-03 repository/migration; NK cung cấp OCR/frontend để nghiệm thu ảnh/UI. L-02 API/orchestration/Fusion là việc Long chưa làm, có thể triển khai với contract/mock mà không đợi DB; không ghi là blocker của Nghĩa. Xác minh doanh nghiệp/tin chính thức chưa triển khai, cần chốt nguồn/contract riêng, không tự có sau khi ghép provider.

### L-03 — Job Scam độc lập theo yêu cầu Long, 12/12/2026

**Nền:** `main/67df1a2` đã push bàn giao Nghĩa; code đợt mới ở working tree, chưa commit/push.
**Trạng thái PARTIAL:** pipeline/module đã triển khai và kiểm thử offline; Gemini/OCR thật,
nhãn/hard-rule review và API/web vẫn chưa nghiệm thu. User cho phép adapter Job độc lập;
không chờ provider/helper của thành viên khác để viết hoặc test module. Không sửa source/status
Nghĩa/TK/NK, không tạo HTTP server/database/frontend thứ hai.

1. **Giá trị:** nhận tin text hoặc ảnh, phân tích dấu hiệu tuyển dụng, trích facts, đối chiếu
   kênh doanh nghiệp và tin chính thức, trả bằng chứng/nguồn/ngày cùng giới hạn. Công ty thật
   chưa chứng minh tin thật; không tìm thấy nguồn chưa chứng minh lừa đảo.
2. **File:** `job_scam/ai.py` (Gemini), `local.py` (privacy/entity/facts), `image.py` (ảnh),
   `sources.py`/`verification.py`/`references.json` (nguồn), `domain.py`/`service.py` (pipeline/report),
   `__main__.py` (CLI), bốn file tests mới; rules/detector/semantic thêm regression/facts.
   `context.py` chỉ tách runtime import TK bằng TYPE_CHECKING, giữ field/interface; dependency
   trực tiếp httpx và extra job-media trong pyproject/lock. README/AGENTS module, README root,
   `.env.example`, API/architecture/decisions D-10 cập nhật phạm vi/giới hạn thực tế.
3. **Luồng/lỗi:** kiểm ảnh/OCR nếu cần → rule + mask + semantic → strict schema/evidence và
   facts literal → catalog/nguồn chính thức → JobReport local hoặc ModuleResult chung.
   Budget/deadline cùng case; retry có đếm, không tools. Lỗi AI/nguồn giữ evidence đã có,
   coverage=false; hỏng privacy không trả facts gốc. Noisy OCR một phần giữ cảnh báo, ảnh
   không chữ không nhận text mẫu. Gemini thiếu config/quyền là safe error, không fake fallback.
4. **Thiết kế/trade-off:** tự chủ adapter trong module, vẫn inject provider/helper chung và
   đăng ký `JobScamModule(...).analyze` chuẩn. Core `analyze` cũ giữ content-only. JobReport
   không phải AnalysisResponse, verdict chỉ Job/score null; global fusion/API vẫn L-02.
   Catalog hiện **FPT/Vietcombank**, TTL30 ngày; mới đối chiếu kênh/role, chưa pháp lý hoặc
   danh tính. Trang động/không JSON-LD trả UNKNOWN. Cách làm nhẹ nhưng coverage nguồn hẹp.
5. **Bằng chứng kiểm tra từ backend/:**

   | Lệnh/kiểm tra | Kết quả thực tế |
   | --- | --- |
   | `uv lock` + `uv sync --frozen --extra qr --extra job-media` | exit0; checked47 packages, không đổi phiên bản dependency khác |
   | `uv run --frozen ruff check app/modules/job_scam app/services/context.py` | All checks passed |
   | `uv run --frozen ruff format --check app/modules/job_scam app/services/context.py` | 21 files already formatted tại kiểm tra cuối |
   | `uv run --frozen mypy app/modules/job_scam app/services/context.py` | Success19 files, gồm tests module |
   | `uv run --frozen --extra qr --extra job-media pytest app/modules/job_scam/tests tests/integration tests/security/test_no_secrets_in_repo.py -q` | **190 passed in18.60s** cuối đợt (157 Job +27 integration +6 secret scanner) |
   | `uv run --frozen --extra qr --extra job-media pytest -q` | **944 passed in35.85s** ở checkpoint trước các regression cuối; chưa chạy full lại sau đó, final related190 ở hàng trên |
   | CLI arbitrary text/stdin, thiếu Gemini config, import chặn helpers/provider/database/detectors đồng đội | Chạy subprocess thật; tiếng Việt UTF-8 Windows, typed error, module vẫn độc lập |
   | Gemini SDK config/client lifecycle/structured output/retry/budget/cancel, OCR và official-source responses | Test bằng mock/in-memory; không phải inference/quality thật |
   | Đọc nguồn công khai qua OfficialSourceClient | Vietcombank: 1request, đọc76707chars/45links/0JobPosting; FPT: 1request SOURCE_UNAVAILABLE. Không xác nhận job match |

6. **Giới hạn/bàn giao:** env máy chưa cấu hình Gemini key/model hoặc Brave key (chỉ kiểm
   presence, không đọc/in secret); cần operator cấu hình env để thử AI/OCR thật bằng dữ liệu
   được phép. Không yêu cầu gửi key trong chat. Chưa tra cứu mã số thuế/đăng ký pháp lý,
   chưa benchmark độc lập, 15 fixtures còn PENDING_OWNER_REVIEW/hard mặc định tắt. Privacy
   regex không che mọi PII; ảnh chưa che nội dung nhìn thấy và cần opt-in. Source allowlist
   không nhận từ client, DNS có check public nhưng chưa pin transport chống mọi rebinding.
   API/web/registry/global fusion/persistence chưa triển khai end-to-end. Gate lint/type toàn
   repo còn các lỗi TK đã ghi ở mốc trước; không sửa/ignore phần họ để báo xanh.
7. **Kiến thức/phản biện:**
   - Không thấy signal có SAFE? Chỉ khi đủ các bước bắt buộc và bằng chứng; thiếu thì UNKNOWN.
   - Company/role khớp có xác thực người gửi? Không; phải đọc scope nguồn, chưa identity/legal.
   - AI có tự hard/risk hay vượt budget? Schema cấm; evidence phải khớp, caller giữ policy,
     mọi attempt/OCR/retry dùng cùng counter tối đa3. Mock test chưa chứng minh model đúng.

**Chạy cùng Long:** xem README Job Scam; bắt đầu `uv run --frozen python -m
app.modules.job_scam --text "Ứng viên phải đóng phí để nhận việc."`. CLI mặc định rules/offline;
Gemini cần `--provider gemini --allow-external-ai`, nguồn live cần `--verify-live`.
- Phản biện: 83 tests không là accuracy thực tế; ngoại lệ phí giấy tờ không xác thực cơ quan; nhãn/hard rules vẫn chờ owner review. Không mở thêm module/SDK/server ngoài phạm vi đợt sửa.

### L-03 — Hoàn thiện phần Long, giữ TK làm song song — 12/12/2026

1. **Giá trị:** chạy Job CLI bằng cấu hình local rõ ràng; không mắc ở việc đã điền `.env`
   nhưng chương trình chỉ đọc shell env. Kiểm soát response AI trước khi nhận evidence.
2. **File:** `config.py` mới + `tests/test_config.py` (writer Long đã ghi trong plan3.4);
   `__main__.py` nạp config/check-config; `ai.py` JSON Schema/system policy/parser an toàn;
   `service.py` chặn prepared.text khác submission.text. Test AI/standalone, deps/lock,
   `.env.example`, JobREADME, plan và D-10 cập nhật. Không sửa file writer Trung Khang.
3. **Luồng/lỗi:** CLI đọc root.env hoặc --env-file (shell ưu tiên, không mutate/interpolate)
   → opt-in → cùng pipeline/rule/AI/nguồn → report. Thiếu config trả lỗi typed; cấu hình/input
   sai không echo nội dung. AI key trùng/NaN/Infinity/quá128KiB/tool call/MAX_TOKENS/SAFETY
   bị loại, không retry output sai; rule vẫn được giữ và coverage=false. Dữ liệu chuẩn bị
   khác submission bị từ chối trước external stage; giữ callable/schema/context như cũ.
4. **Lý do/trade-off:** python-dotenv thay parser .env tự viết; chỉ thêm dependency nhỏ và
   loader trong Job, không tạo backend config/server/DB mới. Model mặc định có nguồn Google
   chính thức; SDK2.34.0 giữ nguyên. Strict schema không đảm bảo model hiểu đúng ngữ cảnh.
5. **Kiểm tra thực tế từ backend/:**

   | Lệnh | Kết quả |
   | --- | --- |
   | `uv add 'python-dotenv>=1.2,<2'` | Khóa/cài python-dotenv1.2.4; không nâng các dependency khác |
   | `uv run --frozen --extra qr --extra job-media pytest app/modules tests app/services/ai_provider/test_provider.py app/database/test_repository.py -q` | **818 passed, 67 subtests passed in16.96s**, exit0 |
   | `uv run --frozen ruff check app/modules/job_scam app/services/context.py` | All checks passed |
   | `uv run --frozen ruff format --check app/modules/job_scam app/services/context.py` | 23 files already formatted |
   | `uv run --frozen mypy app/modules/job_scam app/services/context.py` | Success21 source files |
   | `uv run --frozen python -m app.modules.job_scam --check-config` | Trước cấu hình false; sau cấu hình true/exit0. Chỉ JSON presence/model, không in khóa/gọi mạng |

6. **Giới hạn/bàn giao:** code/test phần Long đã hoàn tất đợt này. Sau khi người dùng cấu hình,
   đã chạy Gemini/OCR thật theo mốc dưới; chưa benchmark/chất lượng trên tập nhãn đã review.
   Key chỉ ignored root.env, không gửi vào chat/Git. Fixtures/hard vẫn cần review;
   catalog/source/privacy/ảnh tiếp tục do TK kiểm ở TK-J01/02/03, không chặn Long code.
   API/web/global fusion/persistence và release không thuộc đợt này. Không ghi task TK DONE.
7. **Phản biện:** có khóa trong config chứng minh AI chạy? Chưa, cần request thật. Vì sao
   JSON hợp lệ chưa đủ? Model vẫn có thể hiểu sai; kiểm evidence literal, provenance và
   coverage, không cho model tự hard/risk. Làm song song thế nào? Plan3.4 một writer/file,
   giữ nguyên interface, fetch main trước push và không ghi đè file TK.

### L-03 — Smoke Gemini/OCR thật + đồng bộ TK-J01 — 12/12/2026

- Commit Long **f16e1a2**: config/AI hardening. TK đã push **bd4d114** trong lúc Long làm,
  sửa verification +17 regression đúng file được giao. Merge main không conflict, giữ toàn bộ
  source/status TK; không sửa implementation người khác. Sự lệch số test trước đó do lệnh
  chạy: Long chọn thêm provider/test_provider.py và database/test_repository.py ngoài pytest
  testpaths mặc định, không phải cùng suite/không dùng số test để so chất lượng thành viên.
- Người dùng điền key vào file mẫu; đã chuyển sang root.env ignored và trả GEMINI_API_KEY
  trong .env.example về trống **trước commit/push**, không in giá trị, không đưa vào Git.
- Model **gemini-3.5-flash-lite**, SDK google-genai2.34.0, adapter thực tế, không mock response.

  | Case tự soạn | Kết quả quan sát được | Budget |
  | --- | --- | --- |
  | Text yêu cầu nạp tiền rồi nhận nhiệm vụ và giao OTP | REAL/PARTIAL/SUSPICIOUS, JOB_TASK_TOPUP + JOB_CREDENTIAL_REQUEST từ rule và model; error=null | 1 attempt |
  | Text tuyển kiểm thử, không thu phí và khuyên không giao OTP | REAL/PARTIAL/UNKNOWN, không signals, error=null | 1 attempt |
  | PNG tự tạo có yêu cầu nạp tiền/giao OTP | OCR complete=true/text có OTP; semantic thành công; REAL/PARTIAL/SUSPICIOUS, cả rule/model; error=null | 2 attempts cùng case |

- Cả ba coverage=false vì không có doanh nghiệp/bài đăng đủ nguồn xác minh; không đổi thành
  SAFE khi model không có signal. Tổng4 attempts/3cases, không retry; mỗi case <=3. Không lưu
  prompt/response hay key vào repo; ảnh synthetic chỉ ignored local. Đây là smoke, chưa accuracy.
- Sau merge: cùng lệnh suite chọn ở bảng trên → **835 passed, 67 subtests passed in16.45s**;
  Ruff/format23 files/mypy21 files phần Job/context PASS. Vòng config + secret scanner cuối
  → **14 passed in3.46s** trước merge. Không sửa gate/test TK để báo xanh.
