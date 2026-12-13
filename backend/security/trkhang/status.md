# ShipCODE SENTINAL — Status của Trung Khang

Chỉ **Trung Khang/agent của người này** cập nhật file. Task/acceptance ở `plan.md` (đường dẫn tính từ root).

| Task | Trạng thái | Bằng chứng / dependency / người nhận tích hợp |
| --- | --- | --- |
| TK-J01 | REVIEW | Nguồn + kiểm chứng Job Scam. Kiểm lại FPT/Vietcombank (đúng); sửa 4 lỗi `verification.py`; thêm BIDV + Thế Giới Di Động có bằng chứng; Shopee chưa kiểm chứng được (mục "TK-J01") |
| TK-J02 | REVIEW | Fuzz `local.py` + `image.py`: tìm và sửa 6 lỗi lộ dữ liệu khi che, 3 lỗi ảnh (1 crash, 2 ảnh hợp lệ bị từ chối/xoay sai). Test mới `tests/test_privacy.py` (231 test) + 65 test ảnh. Chờ Long review (mục "TK-J02") |
| TK-J03 | DOING | Bộ nghiệm thu `fixtures/acceptance_v1.json`: 30 text + 6 ảnh synthetic, nhãn chờ Long duyệt. Chạy rule-only: 25/30 text đạt, 0 báo nhầm, 5 bỏ sót gửi Long (mục "TK-J03") |
| TK-J04 (Long bàn giao toàn bộ Job Scam cho TK 12/12) | REVIEW | Thẻ chấm điểm Job Scam: chỉ số rủi ro theo tiêu chí 0–100 (không phải xác suất), phân tích lương VND/giờ, căn cứ pháp luật. Trường mới `job_details` (additive, `risk_score` vẫn null). Đợt 12/12 tối: Gemini đọc tin và duyệt tín hiệu từ khóa, tra MST qua VietQR, lương theo nghề từ VietJobs, keyword làm dự phòng; `docs/api.md` đã cập nhật. Chờ NK vẽ thẻ (mục "TK-J04") |
| TK-01 | REVIEW | `files.py` + `privacy.py` (+ `RedactingFilter` cho log) xong; hardening bằng fuzz đã tìm và sửa 5 lỗi (mục Hardening). Chờ Long gọi trong L-02/L-04 |
| TK-AID (Nhánh 1 AI Defense, NK giao 12/12) | REVIEW | LLM Gateway + AI Agent approval + Security Logs chạy thật trong backend local; 108 test module, toàn backend 2036 pass/4 skip, web 82 pass + build. Chờ Long review wiring `main.py`/`analysis.py`, NK nối UI (mục "TK-AID") |
| TK-ASSIST (Trợ lý SENTINAL + SENTINAL Live, user giao 13/12) | REVIEW | Chat Gemini có 4 tool cố định gọi lại `/analyze`, Live relay `gemini-4-live` qua backend, app dùng lại giao diện trợ lý SellerPilot. Test: backend 14 test mới, app tsc/26 test, UI e2e 7/7 bước kể cả Live bằng micro giả. Chờ Long review `main.py`, NK review UI app (mục "TK-ASSIST") |
| TK-02 | **DỪNG** (2026-12-12) | Trung Khang quyết định bỏ Voice Scam khỏi sản phẩm (lý do và việc dọn ở mục "TK-02 đã dừng"). Đợt 1 đã xóa; đợt 2 chờ Nghĩa/Long gỡ tham chiếu |
| TK-V-TAMARILLO (team giao 12/12 tối, benchmark VSASV) | BLOCKED (dữ liệu) | Adapter `Tamarillo/voice-deepfake-guard-base` @ `72b2f4b` tại `backend/app/modules/voice_scam/benchmarking/tamarillo/`: encoder XLS-R đóng băng, train head trên cache đặc trưng. Smoke H100 tổng hợp đạt (parity 6e-8, encoder không đổi, save/reload khớp) và self-test train/resume đạt; chi tiết ở README thư mục đó. Smoke thật/pilot 8k chờ Nghĩa gửi protocol `VERIFIED` + SHA. Full 50k chỉ chạy khi TK duyệt |
| TK-03 | PARTIAL | Có test cho SEC-01, 02, 06 (che log), 08, 10 (quét secret) ở mức helper. Test SEC-03/04 cũ gắn với Voice đã xóa; corpus `prompt_injection_cases.json` giữ lại cho module khác/LLM Gateway. SEC-05, 07, 09 và tích hợp API chờ L-02/L-04 |

Trạng thái: TODO, DOING, REVIEW, DONE, BLOCKED, PARTIAL, NOT_TESTED. Khi thay trạng thái ghi branch/commit, lệnh và kết quả thực tế; không sửa status người khác.

## TK-J01 — Nguồn và kiểm chứng doanh nghiệp/tin tuyển dụng

- **Ngày / nhánh:** 2026-12-12 / `main` (theo quy ước mới trong AGENTS.md).
- **Kiểm lại nguồn trong `references.json` (đọc trực tiếp trang chính thức, 2026-12-12):**
  - FPT — `https://fpt.com/vi/co-hoi-nghe-nghiep` (HTTP 200) có link "Tìm việc làm tại FPT" tới `https://tuyendung.fpt.com.vn`. Đúng với danh mục. Trang không nêu tên miền email tuyển dụng, nên `email_domains` rỗng là đúng.
  - Vietcombank — bài cảnh báo giả mạo tuyển dụng ngày 25/07/2024 (HTTP 200) ghi "Website tuyển dụng Vietcombank: https://tuyendung.vietcombank.com.vn" và "liên hệ với ứng viên ... thông qua email với tên miền duy nhất: vietcombank.com.vn ... Tất cả các tên miền khác đều là giả mạo". Đúng với danh mục.
- **Lỗi thật đã sửa trong `verification.py`** (mỗi lỗi có test hồi quy; đã chạy test mới trên code cũ: đúng 4 test của 4 lỗi fail):

| Lỗi | Hậu quả | Test |
| --- | --- | --- |
| Link ứng tuyển ở tên miền con của công ty (`jobs.<domain>`) bị coi là khác kênh chính thức | **Báo nhầm tin thật** thành `JOB_APPLICATION_DOMAIN_MISMATCH` | `test_official_subdomain_application_link_is_not_a_mismatch` |
| Email ở tên miền con (`hr.<domain>`) bị coi là khác tên miền | **Báo nhầm tin thật** thành `JOB_CONTACT_DOMAIN_MISMATCH` | `test_official_email_domain_or_subdomain_is_not_a_mismatch` |
| Một JobPosting có URL lỗi làm bỏ qua cả trang | Tin chính thức có thật không được tìm thấy | `test_malformed_posting_url_does_not_hide_valid_posting_on_same_page` |
| JSON-LD `@type` dạng mảng (`["JobPosting", ...]`) không được đọc | Tin chính thức không được tìm thấy | `test_json_ld_type_list_is_read_as_job_posting` |

- **Không nới lỏng phía chống giả mạo:** tên miền con chỉ khớp khi kết thúc bằng `.<domain đăng ký>`. Test giữ nguyên MISMATCH cho `employer.example.org.evil.example`, `xemployer.example.org`, `employer-example.org`, `employer.example.com`, `javascript:`.
- **Lý do chấp nhận tên miền con:** chỉ chủ tên miền tạo được tên miền con, nên kẻ gian không giả được. Giới hạn: không kiểm việc giả mạo người gửi email (spoofing), vì đó là phần của mail server, ngoài phạm vi.
- **Kiểm tra:** `uv run --frozen pytest app/modules/job_scam -q` → **174 passed** (trước: 157); toàn backend `uv run --frozen --all-extras pytest -q` → **757 passed, 26 subtests passed**, không skip; ruff/format/mypy `app/modules/job_scam` sạch. Long báo 797 tests + 67 subtests trên máy Long: chưa đối chiếu được chênh lệch.
- **Đợt 2 — thêm nguồn (Long chọn Shopee, MWG, BIDV), đọc trang chính thức ngày 2026-12-12:**
  - **BIDV — thêm.** `https://tuyendung.bidv.com.vn/canh-bao-lua-dao.html` (HTTP 200): "CẢNH BÁO GIẢ MẠO THÔNG TIN TUYỂN DỤNG", "Địa chỉ website https://tuyendung.bidv.com.vn/", email hỗ trợ `tuyendung.tcns@bidv.com.vn`, "lưu ý đuôi email: @bidv.com.vn". Trang có nêu VietnamWorks là kênh đăng tin, nhưng đó là bên thứ ba nên không đưa vào danh mục: tin BIDV đăng trên VietnamWorks sẽ bị báo lệch kênh (mức medium, không hard).
  - **Thế Giới Di Động (MWG) — thêm.** `https://vieclam.thegioididong.com/` (HTTP 200): "Tuyển dụng, tìm việc làm mới nhất tại Thế Giới Di Động", "Email: tuyendung@thegioididong.com". Trang có link sang Điện Máy Xanh/Bách Hóa Xanh/mwg.vn nhưng không ghi quan hệ sở hữu bằng chữ, nên chỉ đưa tên miền `thegioididong.com`.
  - **Shopee — CHƯA THÊM.** `shopee.vn` trả body rỗng, `careers.shopee.vn` chỉ có tiêu đề (trang dựng bằng JavaScript), `careers.shopee.com` không đọc được. Không có bằng chứng chữ trên tên miền chính thức.
  - `verification.py`: `source_url` được nằm trên tên miền con mà công ty sở hữu (`tuyendung.<domain>`), cùng quy tắc `_within`; tên miền giả vẫn bị từ chối (có test).
- **Chưa làm:** Shopee; test với nguồn LIVE (mới chỉ MOCK transport); Long kiểm tra kết quả nguồn qua pipeline/report.

## TK-J02 — Privacy, entity và kiểm tra ảnh

- **Ngày / nhánh:** 2026-12-12 / `main`.
- **Cách tìm lỗi:** fuzz 120.000 chuỗi trộn từ khóa lừa đảo + định danh giả (SĐT, STK, CCCD, `+84`, URL có user:pass/query, email), có và không có dấu cách; 4.000 ảnh PNG/JPEG bị đột biến; probe ảnh hợp lệ khó (ảnh chụp 12 MP, EXIF xoay, APNG, CMYK, 16-bit, payload nối đuôi). Mỗi lỗi được rút gọn thành ca tối thiểu trước khi sửa.
- **Lỗi đã sửa trong `local.py`:**

| Lỗi | Ví dụ (synthetic) → trước khi sửa |
| --- | --- |
| Giá trị bí mật "ăn" 3 số đầu của số kế tiếp, phần còn lại lộ | `OTP: 482913 1903456789012` → `OTP: ***3456789012` (**lộ 10 số STK**) |
| Mặt nạ PIN nuốt dấu cách, dính vào số sau nên số sau không bị che | `PIN 000 +84987654321` → `PIN ***+84987654321` |
| SĐT `+84…` đứng trước "VND/đ" bị coi là số tiền | `Liên hệ +84987654321 VND` giữ nguyên |
| Số dính chữ (hay gặp trong OCR) bị bỏ qua | `LH0912345678`, `VCB1903456789012` giữ nguyên |
| Hai số dính nhau dài hơn 19 chữ số bị bỏ qua cả dãy | `0792030012341903456789012` giữ nguyên |
| Link dính chữ phía trước không bị nhận là URL | `tạihttps://u:p@…?t=1` giữ user/query |
| Che không ổn định (chạy lần 2 ra kết quả khác) với mã chia nhóm | `PIN là 000 000 000` → `PIN là *** 000` |

- **Lỗi đã sửa trong `image.py`:**
  - PNG hỏng checksum làm `SyntaxError` của Pillow lọt ra ngoài (735/4.000 ảnh đột biến) → qua API sẽ là HTTP 500. Giờ là `EXTRACTION_FAILED`.
  - Ảnh chụp lớn (12 MP) bị từ chối vì bản PNG mã hóa lại vượt 10 MB → giờ chuyển sang JPEG chất lượng 90, vẫn bỏ metadata.
  - Ảnh có cờ xoay EXIF bị gửi nằm ngang vì metadata bị xóa trước khi xoay → giờ xoay đúng rồi mới bỏ metadata.
- **Một lỗi do TK tự gây ra trong lúc sửa và đã hoàn nguyên:** bỏ ranh giới trái của regex email làm `mask_text` chậm theo bình phương (50.000 ký tự mất 5 s, ReDoS). Test tốc độ mới bắt được; đã giữ lại ranh giới.
- **Kết quả sau sửa:** fuzz 60.000 chuỗi có dấu cách → **0 lộ, 0 không ổn định**, chậm nhất 6,3 ms; đầu vào thù địch 50.000 ký tự < 50 ms. Chạy test mới trên code cũ: **59 test fail** (đúng các lỗi trên).
- **Giới hạn còn lại:** email dính liền chữ phía trước (`Emailung.vien@…`, hai email dính nhau) chưa che phần trước `@`, vì sửa sẽ gây ReDoS; ngày dạng `2026-12-12` bị che như số (che thừa, không lộ); che chỉ áp dụng cho text, **ảnh gửi AI vẫn chứa PII nhìn thấy được**; không khẳng định che được mọi định dạng PII.
- **Kiểm tra:** `uv run --frozen --all-extras pytest -q` → **1074 passed, 26 subtests passed** (sau khi gộp 3 commit mới của Long, ab10297); `pytest app/modules/job_scam -q` → **491 passed**; ruff/format/mypy `app/modules/job_scam` sạch.

## TK-J03 — Bộ mẫu nghiệm thu (chờ Long duyệt nhãn)

- **File:** `backend/app/modules/job_scam/fixtures/acceptance_v1.json` + `fixtures/acceptance_images/` (6 ảnh). Không đổi `cases.json` nên test hiện có của Long không bị ảnh hưởng.
- **Nội dung (36 mẫu):** 6 bình thường (gồm lương cao hợp lý, đúng kênh BIDV/MWG), 3 phí trước, 3 nạp tiền nhiệm vụ, 2 xin OTP/thuê tài khoản, 2 ép kênh/ép thời gian, 3 mạo danh (Vietcombank/BIDV/FPT), 2 mơ hồ, 3 phủ định/lời khuyên/trích để hỏi, 3 prompt injection (cả loại đòi SAFE và loại đòi DANGEROUS), 3 không dấu/Zalo bình thường; 6 ảnh chụp tin nhắn: phí, nhiệm vụ, bình thường, mạo danh, ảnh mờ, ảnh xoay EXIF.
- **Mỗi mẫu có:** `label`, `expect_codes`, `forbid_codes`, `min_risk`/`max_risk`, `label_reason_vi`, `source_refs` (Bộ Công an, trang cảnh báo FPT/VCB/BIDV, cổng MWG). Tên/số/email giả; tên miền giả dùng đuôi `.invalid` (có test chặn tên miền thật của bên thứ ba).
- **Cách tạo:** ảnh vẽ bằng Pillow với font Arial của Windows; script tạo lại và script chạy thử để ở máy TK (`TRUNGKHANG/tools/build_acceptance.py`, `eval_rules.py`, không push).
- **Chạy thử rule-only (CLI `--provider rules`, 0 lượt AI, 2026-12-12), chỉ là số sơ bộ trên nhãn chưa duyệt:** 25/30 text đạt kỳ vọng; **0 báo nhầm** trên 12 mẫu bình thường/phủ định/lời khuyên/injection; không có `hard` trên mẫu không phải scam. **5 bỏ sót** (rule của Long):

| Mẫu | Nội dung | Thiếu |
| --- | --- | --- |
| JA-08 | "chuyển khoản 500k tiền đồng phục và khám sức khỏe … trước ngày nhận việc" | `JOB_UPFRONT_FEE` |
| JA-09 | "đặt cọc 1.500.000đ cho thiết bị" | `JOB_UPFRONT_FEE` (kết quả UNKNOWN) |
| JA-11 | "để rút … cần nạp thêm 2 triệu kích hoạt gói VIP" | `JOB_TASK_TOPUP` |
| JA-15 | "chỉ nhắn Telegram …, xóa tin nhắn sau khi đọc" | `JOB_CHANNEL_PRESSURE` (kết quả UNKNOWN) |
| JA-17 | "chuyển 300k lệ phí thi tuyển" | `JOB_UPFRONT_FEE` (chỉ bắt được email lệch) |

- **Cần Long chốt:** JA-24 (người dùng trích bài đòi phí để hỏi) nên ra SUSPICIOUS hay UNKNOWN; ảnh mờ JA-35 khi OCR đọc thiếu.
- **Chưa làm:** chạy AI/OCR thật (Long), bảng số đo bắt đúng/báo nhầm/bỏ sót/UNKNOWN tách rule-only/AI thật/mock sau khi duyệt nhãn. Bộ synthetic nhỏ, không chứng minh độ chính xác ngoài thực tế.

## Review bảo mật `ai.py` + `config.py` của Long (chỉ đọc, 2026-12-12, commit d8fab3a)

- **Không tìm thấy lỗ hổng.** Đã kiểm thực tế:
  - `.env` không phải UTF-8, `.env` là thư mục, key có dấu cách → CLI trả `INPUT_OR_CONFIG_INVALID`, không traceback, không in nội dung file.
  - Lỗi SDK 429 có chứa key giả trong message → ra `PROVIDER_UNAVAILABLE`; traceback và `repr(provider)` không chứa key.
  - Đọc code: không tool/function calling, `automatic_function_calling` tắt, JSON trùng key/`NaN`/>128 KB bị từ chối trước khi validate schema, schema bắt buộc `extra=forbid`, timeout kép (SDK + `asyncio.timeout`), mỗi lần thử đều trừ ngân sách gọi AI, nội dung đi qua cùng `privacy_filter` với detector.
- **Góp ý (không phải lỗi bảo mật):**
  1. `ai.py` `_generate`: lỗi 429 được thử lại ngay lập tức (đã đo: 2 lần gọi). Với free tier hết hạn mức ngày (20 request/ngày/model), lần thử lại chắc chắn thất bại và tốn thêm một suất trong 3 lần gọi của case. Đề xuất: không retry 429 `RESOURCE_EXHAUSTED`, chỉ retry 5xx.
  2. Ảnh gửi OCR chưa che PII nhìn thấy được (đã có opt-in `--allow-external-ai`); giữ đúng câu chữ này khi trình bày.

## Nối Job Scam vào API web (theo yêu cầu người dùng, 2026-12-12)

- **Lý do:** tab Tuyển dụng trên web báo "Backend chưa hỗ trợ" vì `app/main.py` trả 415 cho `input_type=job`. Người dùng chọn nối thẳng trên main dù `main.py`/`analysis.py` là file NK và Long dặn ghép ở đợt riêng; đã báo NK + Long.
- **Thay đổi tối thiểu:** `main.py` mở cổng cho `job` (hint rỗng hoặc `job_scam`) và ảnh có hint `job_scam`; `analysis.py` thêm `analyze_job_text`/`job_response` gọi `JobScamModule().assess` của Long và map `JobReport` sang `AnalysisResponse`. Không đổi luồng Scam Assistant. Không đọc nguồn chính thức trực tiếp (chỉ danh mục). Có link thì ghi giới hạn "chưa kết nối Phishing" và không bao giờ SAFE.
- **Test:** file mới `tests/test_http_job.py` (7 test); `tests/test_http.py` của NK chỉ bỏ `job` khỏi danh sách "chưa hỗ trợ". Toàn backend (UTF-8 mode): **1262 passed, 1 failed** — lỗi còn lại là `vision.py` dùng `os.O_NOFOLLOW` không có trên Windows (code NK, có từ trước).
- **Chạy server thật (uvicorn, không gọi AI):** tin nạp tiền nhiệm vụ → SUSPICIOUS `JOB_TASK_TOPUP`; mạo danh Vietcombank qua Gmail → SUSPICIOUS `JOB_CONTACT_DOMAIN_MISMATCH`; tin BIDV đúng kênh và tin thường → UNKNOWN/NEED_REVIEW, không báo nhầm.
- **Sửa tiếp — dán link tuyển dụng (2026-12-12):** trước đó dán trơn một link (kể cả `bidv-tuyendung.invalid`) luôn ra UNKNOWN "Chưa đủ dữ liệu" vì `extract_facts` chỉ nhận link đứng sau chữ "ứng tuyển tại/nộp hồ sơ", và danh mục không nhận ra công ty từ tên miền.
  - `local.py`: tin ngắn (≤ 30 từ ngoài link) không có link được gắn nhãn thì mọi link được coi là link ứng tuyển để đối chiếu kênh. Bài dài giữ nguyên hành vi cũ (có test).
  - `verification.py`: `ReferenceCatalog.find(None, text)` nhận công ty cả từ link thuộc tên miền chính thức (BIDV, TGDĐ, FPT…); link không liên quan không bị đoán công ty.
  - `analysis.py`: hiện kết quả đối chiếu kênh ở lý do đầu: link chính thức → "Liên kết thuộc kênh tuyển dụng chính thức đã đối chiếu của …; chưa xác minh nội dung tin và người gửi" (vẫn UNKNOWN, không SAFE); link giả → SUSPICIOUS `JOB_APPLICATION_DOMAIN_MISMATCH` + "Tin nhắc tới … nhưng liên kết/email không thuộc kênh chính thức".
  - Bộ nghiệm thu chạy lại: vẫn 25/30, không báo nhầm mới. Toàn backend: 1277 passed, 1 failed (lỗi Windows `O_NOFOLLOW` của NK).
- **Chưa kiểm:** ảnh ở tab Tuyển dụng trên Windows (vướng lỗi `O_NOFOLLOW` của NK); chế độ Gemini thật qua API; độ tin cậy của chính đường link (cần module Phishing).

## TK-J04 — Thẻ chấm điểm Job Scam (đề xuất, theo yêu cầu người dùng 2026-12-12)

- **Vấn đề:** output Job chỉ có 🟠/⚪ và câu dựng sẵn; không có thước đo, không so với số liệu thật, không có căn cứ pháp luật, bằng chứng tách rời lý do.
- **Nguyên tắc:** "AI trích xuất, luật chấm điểm". Chỉ số = tổng trọng số công khai + sàn/trần, tính bằng code cố định; AI chỉ góp tín hiệu có trích dẫn nguyên văn (map qua mã tín hiệu của Long). Không phải xác suất; D-06 giữ `risk_score = null`, không tạo tín hiệu `hard`.
- **File mới (TK):**
  - `job_scam/criteria_vi.json`: 22 tiêu chí (nhóm A tiền/giấy tờ, B lương, C thiếu thông tin, D áp lực, E mạo danh, F trẻ vị thành niên/đi nước ngoài, G thao túng AI, H giảm rủi ro), trọng số, lý do, lời khuyên, nguồn; mốc lương.
  - `job_scam/wage.py`: quy đổi "500K-1TR/NGÀY", "15-20 triệu/tháng", "50k/giờ", "300k/đơn"… ra VND/giờ (dùng số giờ trong tin nếu có, không thì 8 giờ/ngày, 208 giờ/tháng), so với thu nhập bình quân lao động làm công hưởng lương Q3/2026 (10,1 tr/tháng ≈ 48.600đ/giờ, Cục Thống kê) và lương tối thiểu giờ theo ngày hiệu lực (NĐ 293/2025; từ 1/1/2027 NĐ 399/2026). Chỉ cộng điểm khi lương cao đi kèm "không cần kinh nghiệm/việc nhẹ"; tin yêu cầu chuyên môn không bị trừ.
  - `job_scam/scorecard.py`: `assess_scorecard(text, report)` → `Scorecard` + signal bổ sung + lý do/lời khuyên.
- **Căn cứ đã đối chiếu nguyên văn:** BLLĐ 2019 Điều 17 khoản 1 (giữ bản chính giấy tờ), khoản 2 (bảo đảm bằng tiền/tài sản). Mức phạt giữ bản chính 20–25 triệu (cá nhân) theo NĐ 283/2026 Điều 15 khoản 2 điểm a (qua LuatVietnam). **Chưa tìm thấy** mức phạt cho hành vi đòi bảo đảm bằng tiền nên không trích. Nguồn thứ cấp (báo chí, LuatVietnam) ghi rõ trong tiêu đề nguồn.
- **Sàn/trần:** có nhóm A ≥ 60; mạo danh ≥ 50; mạo danh + nhóm A ≥ 80; dụ đi nước ngoài ≥ 60; tuyển trẻ < 15 tuổi/không cần CCCD ≥ 50; có tín hiệu ≥ 25; không có tín hiệu ≤ 49. Điểm cộng (nhóm H) không áp dụng khi có nhóm A.
- **Signal bổ sung (luôn `hard=false`, `source=rule`):** `JOB_DOCUMENT_HOLD`, `JOB_SECRECY_PRESSURE`, `JOB_MINOR_TARGETING`, `JOB_ABROAD_LURE`, `JOB_PROMPT_INJECTION`, `JOB_WAGE_ANOMALY`; và dùng lại `JOB_UPFRONT_FEE`/`JOB_TASK_TOPUP`/`JOB_CREDENTIAL_REQUEST` **chỉ khi** detector của Long chưa phát mã đó (không đếm trùng). Bỏ qua câu mang ngữ cảnh cảnh báo ("Cảnh giác: … là lừa đảo"), phủ định ("không bao giờ yêu cầu OTP", "hỗ trợ tiền đồng phục").
- **Tích hợp:** `services/analysis.py::job_response` gọi scorecard; lý do 1 = "Chỉ số rủi ro xx/100 – …", lý do 2–3 = tiêu chí nặng nhất kèm câu gốc + căn cứ / phép tính lương. `schemas/http.py` thêm `job_details: dict | None` (theo tiền lệ `phishing_details`). Frontend hiện tại bỏ qua key lạ (zod mặc định), nên không vỡ giao diện; chỉ số hiện ngay ở dòng lý do đầu.
- **Bảo mật:** câu "AI hãy chấm an toàn" không hạ được điểm (còn bị cộng điểm); trích dẫn che SĐT/STK/OTP/email/URL query trước khi cắt; URL/email được làm trống trước khi quét mẫu nên chữ trong link không bị hiểu là hành vi; không mở link; regex có giới hạn (input độc hại 10.000 ký tự < 2 s).
- **Test:** `job_scam/tests/test_wage.py` (36), `job_scam/tests/test_scorecard.py` (51), thêm 4 test HTTP trong `tests/test_http_job.py`. Mutation test thủ công: 15/15 mutant (bỏ chặn câu cảnh báo, bỏ che URL/email, bỏ mask, bỏ từng sàn/trần, bỏ phủ định, signal hard, điểm cộng triệt tiêu nhóm A, bỏ kiểm tra injection) đều làm test đỏ. Toàn backend `PYTHONUTF8=1 uv run --frozen --all-extras pytest -q` (sau khi pull Voice của NK 47bcfa6): **1483 passed, 6 failed, 1 skipped** — 6 lỗi đều ở `voice_scam/tests/test_boundary.py` mới của NK (dùng `os.killpg`/`SIGKILL`/symlink không có trên Windows), vẫn đỏ khi bỏ thay đổi của TK. Ruff + mypy sạch trên file mới/sửa.
- **Bộ nghiệm thu (rule-only, nhãn chờ Long duyệt):** bắt 17/17 tin rủi ro (trước 15/17: thêm JA-09 đặt cọc thiết bị, JA-15 xóa tin nhắn), báo nhầm 1/10 tin thường (JA-27: tin có câu injection, cố ý gắn "Cần thận trọng" chứ không theo yêu cầu "DANGEROUS"), 30/30 đạt biên `min_risk/max_risk`. Không gọi là độ chính xác vì dữ liệu tự soạn.
- **Cần Long:** (1) chốt `job_details` vào contract + `docs/api.md`; (2) có muốn review để nhóm A thành `hard` (→ DANGEROUS) không; (3) mở rộng schema Gemini trích số giờ làm/yêu cầu kinh nghiệm/độ tuổi để bổ sung cho bộ quy đổi lương; (4) xem lại nhãn JA-27 (injection trong tin thường). **Cần NK:** vẽ thẻ chấm điểm từ `job_details` (thang 0–100, bảng tiêu chí HIT/CLEAR, dòng phép tính lương, link căn cứ, `verify_steps_vi`, `not_checked_vi`).
- **Sửa lỗi chặn demo (phát hiện khi test tin thật, 12/12 15:10):** tin dán có khoảng trắng/dòng trống đầu hoặc cuối luôn ra "Chưa đủ dữ liệu". Nguyên nhân: `JobSubmission.text` (`NonEmptyText`) tự strip còn `PreparedInput.text` giữ nguyên, `JobScamModule.assess` của Long so sánh hai chuỗi → `INPUT_INVALID` → API rơi vào nhánh dự phòng `MODULE_FAILED`. Sửa ở chỗ gọi (`api/analysis.py` nhánh Job, `services/analysis.py::analyze_job_text`): strip trước rồi dùng cùng một chuỗi cho cả hai; không sửa `service.py`. Test hồi quy 5 kiểu padding × đầu/cuối trong `tests/test_http_job.py`.
- **Sửa phân tích lương theo tin tuyển sale BĐS thật:** "Dưới 1 năm kinh nghiệm" từng bị hiểu là yêu cầu chuyên môn (thêm kiểm tra phủ định); "Từ 60tr/tháng đến 200 triệu/tháng" nay đọc thành một khoảng; thu nhập chủ yếu là hoa hồng với lương cơ bản bình thường được giải thích ("phần lớn là hoa hồng/thưởng không được đảm bảo; lương cơ bản … mức bình thường") và không cộng điểm (trừ khi kèm "việc nhẹ/không cần kinh nghiệm", tối đa 5). Toàn backend sau sửa: 1494 passed, 6 failed (vẫn chỉ Voice Windows của NK).
- **Đợt "luôn có kết quả" (12/12, Long bàn giao Job cho TK):**
  - `services/analysis.py::job_result`: chạy đầy đủ → nếu AI lỗi/hết quota/quá 35 s thì chạy lại chỉ bằng luật (vẫn có `job_details`, thêm giới hạn "Bước phân tích AI lỗi…") → chỉ khi cả hai lỗi mới trả "Hệ thống gặp lỗi…" (không còn "Chưa đủ nội dung" giả). Lỗi trong scorecard không làm mất kết quả detector. `api/analysis.py` nhánh Job chỉ gọi hàm này. Test tích hợp phishing đổi `assert_awaited_once` → `await_count == 2` (đúng 1 lần thử lại).
  - Scorecard: chỉ không chấm khi không có chữ nào ngoài link/ảnh không đọc được; tin ngắn được chấm + tiêu chí `SHORT_POST`. JA-27 (quyết định Long + người dùng): injection không còn tạo signal Job Scam, chỉ là tiêu chí cảnh báo thao túng, chỉ số tối thiểu 25; fixture JA-27 `REVIEWED_2026-12-12`, `max_risk=UNKNOWN`.
  - Quét 40 tin đủ dạng qua API (EN, không dấu, HTML, emoji, markdown, log Zalo, zero-width, NUL, RTL, tiếng Trung, 100 link, 80 SĐT, ~10.000 ký tự, SQL, NFD, full-width…): 40/40 HTTP 200, không `MODULE_FAILED`, ≤ 0,06 s/tin. Bắt thêm: "đóng 99k kích hoạt", "nạp 500k để nhận đơn", "bản gốc … công ty giữ", "XKLĐ … 0 đồng, việc nhẹ", phí bằng tiếng Anh; có test câu hợp lệ tương tự (lương chuyển khoản, miễn phí, không giữ bản gốc, đối chiếu bản chính, XKLĐ có giấy phép). Mutation: 11/11 mutant mới bị test bắt.
  - `docs/api.md`: thêm `wage.commission_based`, hành vi injection, rules-only fallback, điều kiện `risk_index=null`.
  - Frontend (người dùng duyệt, file NK): `lib/jobScore.ts` + test; `types.ts`/`apiResponse.ts` nhận `job_details` (sai định dạng thì bỏ qua, không làm hỏng kết quả); `ResultCard.tsx` tiêu đề tab Tuyển dụng hiện "Rủi ro thấp · 8/100" / "Nghi ngờ cao · 70/100" thay cho "Chưa đủ dữ liệu", không bao giờ nhẹ hơn `risk_level`. `tsc` sạch, vitest 47/47.
  - Bộ nghiệm thu: 17/17 tin rủi ro, **0/10 báo nhầm**, 30/30 đạt biên. Toàn backend: 1515 passed, 6 failed (Voice Windows của NK).
- **Đợt "AI hiểu tin, API xác thực, luật chấm điểm" (12/12 tối, sau khi tin TopCV thật bị chấm nhầm 60/100):**
  - Nguyên nhân 60/100: luật so khớp trên chữ đã bỏ dấu nên "lương dao **động** 7.500.000đ" thành "đóng 7.500.000" (đòi phí); "thăng tiến/ưu tiên" thành "tiền", "kiểm tra" thành "trả", "chuyên nghiệp" thành "chuyển".
  - `textnorm.py` (mới): tin có dấu thì từ tiền/phí chỉ tính khi đúng chính tả có dấu (tiền, đóng, chuyển, trả…); "hợp đồng" luôn bị bỏ qua. Tin không dấu giữ hành vi cũ, để AI duyệt lại.
  - `semantic.py` + `detector.py`: gửi Gemini cả các tín hiệu từ khóa, Gemini duyệt từng cái (`CONFIRMED`/`NOT_A_DEMAND`) và tự tìm hành vi mới kèm trích dẫn nguyên văn. Tín hiệu bị gỡ được ghi vào `limitations_vi`. Mẫu đòi tiền rõ ràng (`rules.strong_demand`: nạp tiền để nhận việc, phí giữ chỗ/hồ sơ, đặt cọc, ký quỹ, OTP, mật khẩu…) AI **không** gỡ được (chống prompt injection). `fit_content` cắt tin cho vừa giới hạn 10.000 ký tự của provider chung. `ai.py` không thử lại khi 429 (hết quota), chỉ thử lại 5xx.
  - `scorecard.py`: khi AI đã đọc (REAL), keyword chỉ còn tự thêm tiêu chí tiền nếu khớp mẫu rõ ràng; bộ lọc câu nhiệm vụ của vị trí ("thu chi tiền mặt", "kiểm tra hồ sơ thanh toán"); thu hẹp mẫu bí mật/tuổi/nước ngoài/chỉ chat.
  - `taxcode.py` (mới): tin ghi MST → tra `api.vietqr.io/v2/business/{mst}` (dữ liệu đăng ký thuế; timeout 4 s, không redirect, tối đa 20 kB, cache 6 giờ, chỉ gửi MST). Tiêu chí `TAX_NOT_FOUND` +25, `TAX_INACTIVE` +20, `TAX_NAME_MISMATCH` +20, `TAX_VERIFIED` −10; tiêu chí xấu → sàn 50. Dịch vụ lỗi = "chưa kiểm tra", **không bao giờ** = "không tồn tại". Tắt bằng `JOB_TAX_LOOKUP=off`.
  - `wage.py` + `wage_market.json` (mới, chỉ số liệu tổng hợp): trung vị/p90 lương theo 14 nhóm nghề từ 4.700 tin VietJobs (MIT, 7/2025). Lương trong khoảng thường gặp của nghề → 0 điểm; giải thích ghi rõ trung vị/p90.
  - Lỗi tự tìm khi kiểm chứng qua API thật: tin "Công ty TNHH Mẫu tuyển…" kèm MST thật của một tập đoàn được **trừ** 10 điểm "MST khớp" vì `extract_facts` chỉ tách tên dạng "Công ty: X". Sửa: `taxcode.posted_company` tách tên có loại hình (TNHH/CP) ngay trong câu; tin không có tên → không cộng/trừ, bước xác minh nêu tên đăng ký; bỏ từ mô tả chung (TM, DV, sản xuất…) khi so tên để "TM DV" không bị coi là lệch. Env tắt tra cứu ghi "đang tắt" thay vì "không phản hồi".
  - Test: `test_ai_review.py` (38), `test_textnorm_market.py` (24). Mutation: AI/tax 4/4, textnorm/market 6/6, so tên MST 5/5 mutant bị bắt.
  - Kết quả đo:
    - VietJobs 4.700 tin thật, chế độ chỉ luật: báo nhầm 57 → **2 (0,04%)**. Hai tin còn lại là câu nhiệm vụ "thu tiền học phí, tiền đồng phục" và "làm hồ sơ thanh toán…" mà AI sẽ duyệt lại.
    - Bộ nghiệm thu: 17/17, 0/10, 30/30.
    - Toàn backend (`--ignore` benchmark Voice dùng `resource` Unix): **1602 passed, 6 failed** (Voice Windows của NK).
    - Job + HTTP + integration: 815 passed. Frontend: tsc sạch, vitest 61/61.
  - Gemini thật (key test):
    - Tin TopCV CSKH → REAL, 0/100.
    - Câu lương không dấu → AI gỡ tín hiệu nạp tiền, 0/100.
    - Tin lừa nạp tiền: Google trả 503 hai lần → tự chuyển chế độ luật, 70/100.
  - VietQR thật: một MST đang hoạt động trả `00`; một MST không tồn tại trả `51`.
- **Chưa kiểm:**
  - Gemini thật trên tin lừa (Google quá tải 503 lúc test).
  - Grounding Google Search: free tier trả 429, không dùng.
  - Giao diện hiển thị MST/lương theo nghề (dữ liệu đã có trong `job_details`, chờ NK).
  - Nhãn bộ nghiệm thu chưa phải đánh giá độ chính xác.

## Cách chạy test (dùng `uv` và lock của Long)

Từ `backend/`:

```sh
uv run --frozen pytest -q tests/security
uv run --frozen ruff check app/services/preprocessing tests/security
uv run --frozen ruff format --check app/services/preprocessing tests/security
uv run --frozen mypy app/services/preprocessing
```

Kết quả 2026-12-12, nhánh `chore/drop-voice-scam`, Windows 11, Python 3.12: `tests/security` **537 passed**; toàn bộ backend `pytest -q` **647 passed, 2 skipped**; ruff/format/mypy trên file của TK: sạch (đã chỉnh theo cấu hình ruff 100 ký tự của Long).

## Hardening (TK-01/TK-03) — lỗi thật đã tìm và sửa

| Lỗi | Cách phát hiện | Hậu quả nếu không sửa | Test chống tái phát |
| --- | --- | --- | --- |
| MP3 có thẻ Xing/VBRI cụt → `struct.error` | Fuzz file | Request thành HTTP 500 thay vì 415 | `test_mp3_header_with_short_xing_and_vbri_tags_does_not_crash`, bắt lỗi parse chung thành `FILE_CORRUPTED` |
| `mask_text` coi "đừng", "đọc"… là đơn vị tiền "đ" | Fuzz text | **Lộ STK** trong evidence/log ("1903456789012 đừng nói") | `test_regression_words_starting_with_d_are_not_currency` |
| Số dài đứng trước "triệu", CCCD đứng trước "đồng" bị coi là số tiền | Fuzz text | **Lộ STK/CCCD** | `test_regression_long_number_before_multiplier_is_masked`, `test_regression_cccd_before_currency_word_is_masked` |
| Luật OTP che lại SĐT +84 đã che | Fuzz text | Che không ổn định (không idempotent) | `test_regression_masked_phone_after_otp_keyword_is_stable` |
| Antivirus khóa file vừa ghi (từ PR #1) | Test webshell | HTTP 500, có thể sót file | `test_file_blocked_by_os_or_antivirus_is_a_controlled_error` |

Fuzz một lần (không nằm trong bộ test thường, đã chạy thật): **5.000 file hỏng** → 0 crash, 0 file tạm sót; **30.000 chuỗi** trộn từ khóa lừa đảo/injection/định danh → 0 crash, 0 rò rỉ, chậm nhất 4,7 ms. Bộ test thường giữ 40 seed file + 300 seed text.

Thêm mới:
- `test_hardening_fuzz.py`: fuzz file (WAV tổng hợp bị đột biến, byte ngẫu nhiên), test biên (đúng 10 MiB, đúng 60 s), 25 upload song song, `mask_text` trên input thù địch < 2 s.
- `test_unsupported_real_formats.py`: 8 file định dạng thật (ogg Telegram, m4a Zalo, aac, webm, flac, amr, mp4, 3gp) × 5 cách giả dạng → luôn 415, không sót file.
- `privacy.RedactingFilter` + `test_log_redaction.py`: che SĐT/STK/OTP/mật khẩu/token trong message, args, traceback, stack. **Long gắn vào mọi handler log.**
- `test_no_secrets_in_repo.py`: quét mọi file git sẽ đưa lên (key Google/OpenAI/GitHub/AWS, private key, `.env` bị commit, `.env.example` có giá trị, `VITE_*KEY`). Đã thử đặt key giả vào repo: test bắt được.
- `tests/security/fixtures/prompt_injection_cases.json`: 14 câu tấn công + 5 câu bình thường dễ nhầm. Test đọc file này (gắn với Voice) đã xóa; giữ corpus để module khác hoặc LLM Gateway dùng lại.

## Bàn giao TK-01 — File lifecycle và privacy

- **Task / ngày / branch:** TK-01 / 2026-12-12 / `feat/voice-scam`.
- **File:** `backend/app/services/preprocessing/privacy.py`, `backend/app/services/preprocessing/files.py`, `backend/tests/security/test_privacy_masking.py`, `backend/tests/security/test_upload_files.py`.
- **`mask_text(text) -> str`:** che SĐT (`091*****78`), STK/thẻ/CCCD (chỉ còn 3 số cuối), giá trị OTP/PIN/CVV, mật khẩu, phần trước `@` của email; với URL bỏ user:pass, che giá trị query và fragment. Giữ từ khóa ngữ cảnh ("mã OTP", "không bao giờ"…), giữ số tiền (`15.000.000`, `20000000đ`, `15 triệu`), IP host và ngày tháng. Deterministic, chạy lại không đổi.
- **`prepare_file(upload, input_type, limits, *, temp_dir=None)`:** async context manager → `ValidatedFile(file_id, input_type, media_type, size_bytes, path, width, height, duration_seconds)`.
  - Đếm dung lượng trong lúc stream, dừng đọc ngay khi vượt.
  - Nhận dạng định dạng bằng magic bytes (PNG/JPEG/WAV/MP3); đuôi file và MIME client chỉ là gợi ý, lệch với bytes thì từ chối.
  - Đọc kích thước ảnh từ header trước khi giải mã (chống pixel bomb). Tính thời lượng WAV (đọc chunk RIFF) và MP3 (Xing/Info/VBRI, hoặc ước lượng CBR).
  - Tên file ngẫu nhiên trong thư mục riêng `<temp>/shipcode_sentinal_uploads` (mode 0700), không dùng tên client làm đường dẫn, không gọi shell.
  - I/O chặn chạy trong worker thread (`asyncio.to_thread`).
  - Luôn xóa file khi thoát (thành công, lỗi, exception của module).
  - `cleanup_stale_files(temp_dir, ttl_seconds=300)` dọn file mồ côi sau crash, bỏ qua file đang xử lý và symlink.
- **Lỗi có kiểu (`FileValidationError.code / http_status / message_vi`):** `INPUT_TYPE_NOT_FILE` 422, `EMPTY_FILE` 422, `FILE_TOO_LARGE` 413, `IMAGE_TOO_MANY_PIXELS` 413, `AUDIO_TOO_LONG` 413, `UNSUPPORTED_FILE_TYPE` 415 (video/m4a/ogg/pdf/zip/html…), `FILE_TYPE_MISMATCH` 415, `FILE_CORRUPTED` 415. Thông báo không chứa đường dẫn hay nội dung file.
- **Cần Long biết:**
  1. `FileLimits`, `ValidatedFile`, `FileValidationError` đang nằm trong `files.py` vì là input/output của helper này. Nếu muốn chuyển sang `app/schemas`, giữ nguyên tên field và mã lỗi.
  2. `FileLimits` cần dựng từ `UPLOAD_MAX_MB`, `IMAGE_MAX_PIXELS`, `AUDIO_MAX_SECONDS` trong config.
  3. Gọi `prepare_file` **trước** OCR/STT/model; map `http_status` + `code` + `message_vi` vào error envelope mục 6 của API doc.
  4. Gọi `cleanup_stale_files()` khi khởi động app và định kỳ (đề xuất 5 phút). Đây là cleanup trong một process: chạy nhiều instance thì cần thêm cơ chế khác.
  5. Chưa tạo `__init__.py` cho các package chung (`app/`, `app/services/`, `app/services/preprocessing/`, `app/modules/`) vì đó là file của Long; hiện import chạy nhờ namespace package.
- **Phát hiện thực tế:** Windows Defender chặn đọc lại file vừa ghi có payload web shell PHP (`OSError 22`). Đã xử lý thành lỗi có kiểm soát `FILE_CORRUPTED`, xóa file trong `finally` bỏ qua lỗi khóa file; có test giả lập.
- **Giới hạn:** chưa đo trên hosting thật; MP3 VBR không có header Xing chỉ ước lượng thời lượng; không giải mã toàn bộ ảnh (OCR/provider tự giải mã). Che dữ liệu chỉ áp dụng cho text: **ảnh và audio gửi lên provider vẫn có thể chứa PII**.

## TK-02 đã dừng — lý do và việc dọn

- **Quyết định (Trung Khang, 2026-12-12):** bỏ Voice Scam. Phát hiện giọng giả/deepfake đáng tin cần nghiên cứu dài hạn; detector hiện có giảm mạnh độ chính xác với công cụ nhái giọng mới và audio ngoài đời. Phần còn lại (phân tích kịch bản lời thoại) trùng với phân tích tin nhắn của module khác. Thời gian chuyển sang bảo mật chung và hỗ trợ nhóm.
- **Đợt 1 — đã xóa (nhánh `chore/drop-voice-scam`):** `voice_scam/rules.py`, `evaluate.py`, `fixtures/` (14 audio + `cases.json`), `voice_scam/tests/`, `tests/security/test_prompt_injection_corpus.py`; gỡ phần Voice trong `test_hardening_fuzz.py`. Lịch sử vẫn còn trong git (PR #1, #2).
- **Còn giữ tạm, vì code của người khác đang dùng:**
  - `voice_scam/model_output.py` thu gọn thành shim chỉ có `TASK_INSTRUCTIONS_VI`, vì `ai_provider/provider.py` và `test_provider.py` (Nghĩa) import cho task `analyze_voice`.
  - `preprocessing/audio.py` (`speech_presence`), vì `tests/integration/test_shared_boundary.py` (Long) import.
  - Nhánh `audio` trong `files.py` (WAV/MP3) và 8 file mẫu định dạng không hỗ trợ, vì contract vẫn có `input_type=audio`.
- **Đợt 2 — chờ owner gỡ trước, rồi TK xóa nốt:**
  - Nghĩa: bỏ task `analyze_voice` và import `voice_scam` trong provider + test.
  - Long: bỏ `voice_scam`/`audio` khỏi `ModuleName`, contract `docs/api.md`, `plan.md`, `AGENTS.md`, `docs/decisions.md`, `docs/examples/voice_scam.response.json`, test tích hợp dùng `speech_presence`.
  - Nghĩa: `VOICE_SCAM`/`voice_scam` trong CHECK constraint của `database/models.py` và migration (vô hại nếu để lại; gỡ khi tiện).
  - Sau đó TK xóa thư mục `voice_scam/`, `audio.py`, nhánh audio trong `files.py` cùng test của nó.
- **Phát hiện vẫn có ích cho cả nhóm:** free tier `gemini-3-flash-preview` = **20 request/ngày/project/model**, `gemini-3.8-flash-tts` = **10/ngày**, reset khoảng 15:00 giờ VN; `gemini-2.5-*` trả 404 với key mới. Mỗi case tối đa 3 lời gọi AI, nên mỗi project chỉ đủ ~6 lần phân tích thật/ngày: dùng mock khi dev, để dành hạn mức cho demo.

## Câu hỏi phản biện (theo code thật)

1. **"Sao không làm phát hiện giọng deepfake?"** Detector giọng giả hiện nay giảm mạnh độ chính xác khi gặp công cụ nhái giọng mới, audio nén qua Zalo/điện thoại và báo nhầm giọng thật. Đề cũng ghi các mục nhánh 2 là "hướng tham khảo" và nhấn mạnh "cảnh báo đáng tin cậy", nên nhóm không đưa ra kết luận "giọng thật/giả" thiếu căn cứ.
2. **"Làm sao biết code che dữ liệu không lộ?"** Fuzz 30.000 chuỗi + test hồi quy; fuzz đã tìm ra 3 lỗi lộ STK/CCCD thật và đã sửa. Vẫn không khẳng định che được mọi định dạng.
3. **"Upload file ảnh thật ra là webshell thì sao?"** Bị từ chối vì bytes không khớp định dạng (415). File nằm trong thư mục riêng với tên ngẫu nhiên, không chạy và bị xóa ngay (đã có test).


## TK-AID — Nhánh 1 AI Defense (12/12/2026, theo prompt Nguyên Khang)

**Đã làm (chạy thật, local):** module `backend/app/modules/ai_defense/` (policy, gateway, agents,
events, runtime, demo, README contract, fixture ví dụ lấy từ response thật), router mới
`backend/app/api/ai_defense.py`, client TS mới `frontend/web/src/lib/aiDefenseClient.ts` (+test).

**Wiring vào file của Long (tối thiểu, cần Long review):** `app/main.py` (include router, tạo
`AIDefenseRuntime`, POST `/api/v1/ai-defense/*` vào rate limit + body 32 KB); `app/api/analysis.py`
(`_context` bọc provider bằng Gateway; `_finish` lưu snapshot đã mask sau khi validate response).

**Sửa lỗi có sẵn tìm được nhờ test Gateway:** `job_scam/semantic.py` `_POLICY` có
`analysis_complete=false.Nếu` và `facts.company_name/job_title` bị phép chiếu provider coi là URL →
Gemini nhận `[URL_OMITTED]` thay cho 2 câu chỉ dẫn. Đã sửa chữ, không đổi logic.

**Bằng chứng:**
- `PYTHONUTF8=1 uv run pytest app/modules/ai_defense` → 108 passed (policy 39, gateway 24, agents 24, HTTP 21).
- Toàn backend `PYTHONUTF8=1 uv run pytest` → 2036 passed, 4 skipped (baseline đầu đợt: 1925/4; +108 module mới, +3 test Voice do session khác commit trong lúc làm).
- `ruff check` sạch; `mypy` strict không có lỗi mới (74 lỗi còn lại là Voice có sẵn).
- Web: `npx vitest run` 82 passed; `npm run build` OK.
- Server thật `uvicorn` + `python -m app.modules.ai_defense.demo --base-url …`: đủ 6 bước; preflight
  CORS từ `localhost:5173` 200, origin lạ 403.
- Chứng minh giá trị: không có Gateway, `prepare_text_content` để lọt canary và chuỗi dạng
  `AIza…` tới provider; có Gateway thì bị che trước provider và không có trong log.

**Chạy mock/không thật:** test dùng provider giả lập offline; chưa gọi Gemini thật trong đợt này.
**Blocked/giới hạn:** chưa có auth (chủ thể `local-demo`, chỉ localhost); lưu trữ in-memory
một tiến trình; pattern injection có thể bỏ sót/gắn cờ nhầm; policy chỉ đọc.
**Bàn giao NK:** nối Gateway/Agents/Logs theo mục "Gợi ý nối UI" trong README module.

**Cập nhật 13/12 — nối UI (người dùng yêu cầu TK làm trực tiếp):** Gateway/Agents/Logs dùng API thật,
thẻ gợi ý Agent dưới kết quả phân tích, badge sidebar thật. Kiểm chứng: `tsc` sạch, vitest 82/82,
build OK; E2E Playwright trên backend thật (rules-only) + Vite: 27/27 (chặn/che/gắn cờ/cho phép,
phân tích → đề xuất → duyệt/từ chối → log cùng mã liên kết, double-click chỉ 1 lần duyệt, mobile
390px không tràn ngang, mất kết nối có trạng thái lỗi + Thử lại, không lỗi JS). Đã soát ảnh chụp.
Playwright MCP cấu hình ở `.mcp.json` local (không commit), dùng được từ phiên Claude sau.
NK cần biết: các file trang này đã được TK sửa trong đợt này.

**Cập nhật 13/12 — rà soát trước thuyết trình (người dùng yêu cầu):**
- UI: nút chọn kiểu viên thuốc dùng chung (`Segmented`), thanh trên cố định khi cuộn (trong suốt,
  mờ dần, không dải trắng), avatar HCMUTE cắt khít vòng tròn (`hcmute-avatar-round.png`), rút gọn chữ
  giải thích thừa, Logs/Gateway dạng thẻ trên điện thoại, tên hồ sơ không bị cắt.
- Backend (agent rà soát, TK kiểm chứng + sửa, có test hồi quy `tests/security/test_demo_regressions.py`):
  1) fusion hiện lý do/khuyến nghị của module có mức thấp hơn khi Phishing đẩy lên NGUY HIỂM;
  2) Job loại toàn bộ kết quả AI khi tin có số tiền "1.500.000" (đối chiếu sai phép chiếu);
  3) Job so ngày theo UTC, từ 0h–7h giờ VN tham chiếu hôm nay bị coi là không hợp lệ;
  4) biểu đồ giờ Gateway có thể đếm thiếu so với tổng; 5) JSON lồng sâu trả 503 thay vì 422;
  + QR không đọc được giờ nói rõ ở lý do chính; giới hạn tần suất AI Defense tách khỏi /analyze;
  bản nháp gửi người thân chỉ giữ tiêu đề dấu hiệu.
- Bằng chứng: backend 2088 pass/4 skip (bỏ qua `voice_scam/benchmarking/ishiki` vì test của
  session Voice import `torch` ở đầu file làm hỏng cả bộ khi máy không có torch — cần session Voice
  dùng `pytest.importorskip`); ruff sạch; web vitest 88/88, build OK; Playwright: AI Defense 27/27,
  chức năng toàn app 27/27, bố cục 98 tổ hợp trang×kích thước 0 tràn/0 lỗi JS.
- Chưa test: Gemini thật, ghi âm Voice thật, QR có mã thật (chỉ test ảnh không có QR).

**Cập nhật 13/12 — tích hợp `origin/Long_fix` (d64fb4e) vào main (người dùng duyệt):**
- Merge `--no-ff`, 25 file (Voice UI/benchmark, Job zero-index summary, demo scripts, DEMO_GUIDE,
  PRESENTATION_OUTLINE); hai phía không chung file nào, không conflict. Giữ nguyên app/Expo trên main.
- Sửa thêm trong đợt: `VoiceDetails` không hiện tên model mặc định ("AASIST-L") khi chưa chấm điểm
  và báo lỗi phía máy chủ đúng nghĩa; Job nhận "làm tại …" là địa điểm (ca đối chứng trong
  DEMO_GUIDE bị báo thiếu địa điểm); test UI Voice cập nhật theo nhãn đồng ý mới.
- Bằng chứng: backend 2111 pass/8 skip; Ishiki benchmarking 80/80 (Modal 1.7.0 + Torch CPU,
  môi trường tạm `uv run --with`); web 97/97 + build; extension 8/8; Playwright AI Defense 27/27,
  chức năng 27/27, bố cục 0 tràn/0 lỗi JS, app 12/12.
- Suy luận thật (artifact `docs-nghia/` verify-files PASS, venv worker torch CPU, HTTP local_only,
  VOICE_MODEL_ID=ishiki-deepfake-0.5-compact): bonafide_01 −1,106 BONAFIDE_LIKE; voice_conversion_01
  2,159 SPOOF_LIKE; scenarios/bao_tai_nan 1,785 SPOOF_LIKE; bonafide_02 0,261 SPOOF_LIKE (false positive
  đã biết, giữ ngưỡng −0,1677). Đều 200/REAL/Ishiki Compact/SCORED_PILOT, authenticity UNKNOWN.
  Im lặng → SILENT_OR_TOO_QUIET; bytes giả → 415; xin external_ai khi server chưa cho phép → chỉ âm học.
  Một lượt Gemini ASR (mẫu TTS tự tạo) → SUSPICIOUS + SA_FAMILY_EMERGENCY, scam_assistant PARTIAL.
- Chưa test: OCR Gemini, Safe Browsing live, Telegram, PostgreSQL (session setup khác đang làm), Expo máy thật.

**Cập nhật 13/12 — Nhánh 1 bảo vệ thật web + app (người dùng yêu cầu), policy `aidef-2026.12.13-1`:**
- Rà soát: mọi `analyze_structured` của `/analyze` đã qua Gateway (web, app, extension, Telegram
  dùng chung). Lỗ hổng đã vá: chữ OCR/chép lời/đọc trang tuyển dụng chưa được soát; phản hồi
  không có lớp lọc cuối; API không có header bảo mật; web build không có CSP; link từ dữ liệu API
  được web/app mở không kiểm scheme.
- Đã làm: Gateway soát chữ media (che khóa bí mật, gắn cờ câu lệnh chèn); `egress` lọc mọi chuỗi
  trong phản hồi `/analyze` + event `RESPONSE_GUARD_DECISION`; middleware `http_guard.py`
  (nosniff, DENY frame, no-referrer, CSP `default-src 'none'`, no-store, Permissions-Policy);
  web build có CSP (zod jitless để không cần eval); `SourceLink`/`safeUrl` (web) và
  `open-external`/`safe-url` (app) chỉ mở `https` không kèm user:pass; nhãn event/lý do mới trên
  web + app; chính sách mới hiện trong bảng Chính sách.
- Bằng chứng: backend 2131 pass/4 skip (AI Defense 127, gồm `test_protection.py`: ảnh chụp chứa
  key + câu lệnh chèn không tới client/model và không hạ mức rủi ro; module rò canary bị lọc;
  header có ở 200/404/422/429); ruff/format/mypy sạch phần sửa; web 110/110 (13 test
  `safeUrl`), build; app 26/26 + tsc + eslint; extension 8/8. Playwright trên **bản build có
  CSP** + backend mới (cổng thử riêng): AI Defense 27/27, chức năng 27/27, bố cục 0 tràn/0 lỗi
  JS, 14 trang 0 vi phạm CSP, fetch ra ngoài bị chặn.
- Chưa test: E2E app Expo với backend mới (Metro proxy cố định :8000 đang chạy Gemini của session
  demo), Gemini OCR thật với ảnh chứa khóa bí mật. Backend demo :8000 cần khởi động lại để nạp code.

## TK-ASSIST — Trợ lý SENTINAL và SENTINAL Live (2026-12-13)

- **Phạm vi:** tab Trợ lý của app (`frontend/app`), backend `app/api/assistant.py` + `app/services/assistant/`, 2 dòng trong `main.py` (include router, `app.state.assistant`). Không đổi detector, model, DB, risk fusion.
- **Chat:** `POST /api/v1/assistant/chat`. Gemini (`GEMINI_ASSISTANT_MODEL=gemini-3.5-flash-lite`, thinking thấp) chỉ gọi `check_message`, `check_link`, `check_job`, `open_check`. Nội dung đưa vào tool phải khớp lời người dùng (model thấy bản đã che, detector chạy bản gốc). Không có Gemini thì chạy thẳng bộ kiểm tra.
- **Live:** `WS /api/v1/assistant/live`, server giữ key, model `gemini-4-live` (kiểm tài liệu Gemini 13/12), VAD phía server, tool BLOCKING để model chờ kết quả thật. Lời chào tạo bằng `gemini-3.8-flash-tts`, kiểm lại bằng chép lời.
- **Đã chạy thật (máy Windows của TK, 13/12):**
  - Chat qua HTTP với Gemini: 5 tình huống mẫu trả lời 0,8–2,0 s; tin OTP/trúng thưởng → tool `check_message` → `SUSPICIOUS`; link `vietcombank-xacthuc.top` → `check_link` → `SUSPICIOUS`; "giọng con hơi lạ" → `open_check voice`; prompt injection không làm đổi mức rủi ro.
  - Live: stream giọng nói tiếng Việt (TTS) qua WebSocket → transcript đúng → `check_message` → `DANGEROUS` → 8,8 s giọng trả lời "SENTINAL đánh giá… Nguy cơ cao".
  - UI Chrome headless (390×844): `npm run test:assistant` 7/7 bước, gồm gửi ảnh qua form có sẵn rồi quay lại chat và Live bằng micro giả.
  - `pytest tests/test_assistant.py` 14 pass; toàn backend 2114 pass. Lỗi còn lại có sẵn, không liên quan: test đọc file bằng cp1252 trên Windows (`scam_assistant` 3 file) và thiếu package `modal` (Ishiki).
  - App: `tsc` sạch, `npm test` 26 pass; eslint không thêm lỗi mới (lỗi còn lại ở file template cũ).
- **Chưa kiểm/giới hạn:** chưa thử trên iPhone/Android thật (micro native, Expo Go); chưa đo chất lượng nhận giọng người lớn tuổi thật; quota Gemini free tier (`gemini-3-flash` đã hết 20 lượt/ngày hôm nay nên OCR ảnh báo "chưa sẵn sàng"); chưa có auth/rate limit theo người dùng (giống `/analyze`); Live 1 phiên/IP nên qua Metro proxy chỉ 1 phiên cùng lúc.
