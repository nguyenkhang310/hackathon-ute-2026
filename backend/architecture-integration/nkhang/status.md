# ShipCODE SENTINAL — Status Nguyên Khang

Cập nhật 12/12/2026. Chỉ Nguyên Khang/agent của người này sửa file. Task catalog ở `plan.md`; [bàn giao chi tiết](../../app/modules/scam_assistant/INTEGRATION.md) là nguồn cách chạy, file, test và giới hạn hiện tại.

## Trạng thái hiện tại

| Task | Trạng thái | Bằng chứng / phần còn lại |
| --- | --- | --- |
| NK-01 | DONE — web foundation | React/TS/Vite, npm lock, logo chính chủ; Arial cho nội dung, giữ wordmark SENTINAL italic/gradient. Frontend riêng đã push main `09045db`. |
| NK-02 | DONE trong phạm vi text/ảnh local | Scam Assistant 12 nhóm rule/model grounded, adapter schema/context thật, Gemini 3.5 Flash-Lite qua provider chung, upload/image cleanup và giới hạn. Không bao gồm Job/Phishing/DB/production. |
| NK-03 | DONE trong phạm vi text/ảnh local | Web → Vite proxy → FastAPI chung → Gemini thật → kết quả có quote/hướng xử lý. Ảnh mờ incomplete; lời nhập kèm có nguồn riêng, không làm ảnh mờ thành hoàn tất. |
| NK-04 | PARTIAL | Đã thử Chrome desktop 1440×1000 và responsive 390×844, mạng lỗi/cancel, 14 trang, ảnh rõ/mờ, typecheck/build/tests. Còn điện thoại vật lý, ghép toàn hệ thống, deployment và diễn tập team. |

Người dùng đã cho phép bổ sung HTTP API và vision tối thiểu vào file chung ngày 12/12 sau pull. Long + TK tiếp tục Job Scam độc lập; không khôi phục Voice. Không viết status/module của đồng đội, không tạo server riêng cho từng người.

## Giao diện đã bàn giao

- `09045db`: toàn bộ frontend có form tin nhắn/ảnh, URL/QR, tuyển dụng; bỏ màn chặn “chờ backend” theo yêu cầu. JSON/multipart có module_hint đúng tab, địa chỉ proxy cấu hình qua env public. API lỗi không tự fallback mock.
- `e5af9ac`: biểu đồ Tổng quan dạng đường xanh/cam/xám, tooltip theo ngày, chọn 7/14/30 ngày, bật/tắt đường, phím mũi tên/Home/End/Escape; không thêm số giả để làm mượt dữ liệu. Đã xem desktop/mobile screenshot, không tràn ngang.
- Dải chỉ số mới sáu ô theo ảnh người dùng: bo tròn/bóng nhẹ, vạch ngăn mảnh, Arial/tabular numbers. Tỷ trọng lấy từ lịch sử; tăng/giảm chỉ tính khi có mẫu kỳ trước, không sinh phần trăm tùy ý.
- Trang history/community/graph/AI Defense còn prototype trong RAM. Các form được mở cho team ghép, không nghĩa API đã hỗ trợ mọi modality. Native/Telegram/video không được bổ sung trong đợt này.

## Kiểm chứng

- Sau khi đồng bộ Job Scam tại `ec78f8b`: `cd backend && .venv/bin/pytest -q` → **1252 passed, 2 skipped, 26 subtests passed**. Hai skip cần optional QR; một warning deprecation Starlette/httpx được giữ nguyên.
- Ruff check phần NK/image/API/provider: PASS. Format check: 34 files. Mypy strict 18 file runtime đã qua; 6 file tích hợp chạy lại sau đổi context cũng qua.
- `cd frontend/web && npm test` → **20 passed**; `npm run build` → PASS, gồm TypeScript. Biểu đồ/stats mới được browser check tooltip/keyboard/legend/period/mobile.
- Live HTTP provider chung SDK 2.34.0, model `gemini-3.5-flash-lite`: tin xin OTP và ảnh OTP DANGEROUS/ANALYZED/REAL, tin phòng tránh OTP không cảnh báo, ảnh mờ NEED_REVIEW/UNKNOWN/REAL. Chrome web text/ảnh/ordinary đã chạy thật. Lượt cuối ảnh mờ + lời nhập OTP DANGEROUS/PARTIAL/REAL; sidebar layout đúng và mobile không tràn.
- Trước prompt v2 có ca tin thường trả ambiguous_context/UNKNOWN. Đã phân biệt thiếu danh tính với thiếu nội dung cần thiết; không ép mọi tin thường thành SAFE. Lịch sử SDK diagnostic trước đợt tích hợp được giữ tại [LIVE_TESTS](../../app/modules/scam_assistant/LIVE_TESTS.md), không trộn làm benchmark HTTP mới.
- Dữ liệu kiểm thử synthetic; không gửi dữ liệu người thật. Key chỉ ở root .env bị Git ignore; không đưa vào frontend hoặc báo cáo. Chưa deploy.

## Bàn giao tiếp

Long tiếp nhận `app/main.py`, `schemas/http.py`, `services/analysis.py` cho routing/global fusion/persistence; đợt này chỉ chạy Scam Assistant. Nghĩa tiếp tục provider/Phishing/data; provider text và vision đang chung client pool, budget tối đa 3 attempts/case. TK tiếp tục review privacy/upload; ảnh trong pixel vẫn có thể chứa PII dù metadata đã bỏ.

Không kết luận đã xác minh danh tính/giao dịch hoặc an toàn tuyệt đối. Global fusion ba module, QR, auth/history server, Telegram, DB và production chưa được nghiệm thu. Cách chạy, trade-off và ba câu phản biện: [INTEGRATION.md](../../app/modules/scam_assistant/INTEGRATION.md).

## NK-04 — Rà layout và cỡ chữ theo phản hồi

- Bỏ max-width 1440px của shell và cap 960/880/760px ở History/Guide/Settings. Mọi tab dùng hết vùng cạnh sidebar; Guide/Settings chia cột trên desktop, về một cột trên mobile. CSS min-width bảo vệ grid, bảng chỉ cuộn trong card.
- Chữ chính 16–18px, chữ phụ 14–15px, số KPI 30px; tăng nhãn/tooltip/trục biểu đồ, giữ Arial và nguyên font/gradient/logo SENTINAL. Nút/icon/input/toggle có vùng bấm tối thiểu 44px, sidebar 48px. Không đổi transport/contract/backend.
- Lịch sử trên mobile: search/select đủ cao và rộng; filter wrap nhìn thấy hết, tiêu đề tin dài xuống dòng, nhãn risk ở hàng riêng. ScamGraph giữ chữ/nút đủ lớn và cuộn trong khung thay vì thu nhỏ toàn SVG; mở sẵn vào tâm sơ đồ. Trade-off: bảng/sơ đồ rộng cần cuộn trên điện thoại.
- Chrome headless: 14 tab × 7 chiều rộng (360/390/768/1024/1280/1440/1920), 98 trường hợp không page error/tràn ngang/root bị bó chiều rộng; rà vùng bấm ở 14 tab không có control đang hiển thị nhỏ hơn 44px. Đã xem screenshot desktop/mobile, phát hiện và sửa search bị flex ép thấp.
- npm run build (gồm TypeScript) và npm test: PASS, 20 test. Browser regression biểu đồ (legend/tooltip/keyboard/period), lỗi mạng/cancel và 14 trang: PASS. Không chạy lại backend vì chỉ sửa presentation; điện thoại vật lý chưa thử.
- Phản biện: Vì sao đặt body 16px chưa đủ? Utility text-[Npx] ghi đè nên phải sửa từng tầng chữ. Vì sao không ẩn overflow toàn trang? Làm vậy che lỗi; dùng min-width:0 và vùng cuộn đúng chỗ. Fill nghĩa gì? Dùng hết chiều rộng nội dung, không kéo giãn chữ hay tự thêm dữ liệu để lấp chiều cao.

## NK-02/03 — Đối chiếu kịch bản và giải thích có nguồn

- Theo yêu cầu bổ sung căn cứ thuyết phục: `knowledge.json` là bộ tham chiếu có phiên bản, 12 rule/8 mẫu hành vi/8 tài liệu. Mỗi rule có điều kiện, trường hợp chưa đủ kết luận, cơ chế rủi ro, điều chưa xác minh và hành động kiểm tra. Source dùng host HTTPS đã duyệt; source/rule/scenario lạ bị chặn khi load.
- `knowledge.py`, `export_knowledge.py`, `guidance.py`, `integration.py`: kiểm catalog, bỏ lặp cùng code, match tổ hợp từ signal có quote, reasons gắn quote và cơ chế; bổ sung criteria/counterexamples vào schema Gemini dùng chung. Loại placeholder che lỗi khỏi giải thích/citation; giữ cảnh báo gốc và báo thiếu quote khi cần. Không đổi HTTP contract/provider client/hard policy, không đụng module đồng đội.
- Web có card căn cứ: bằng chứng đi cùng lý do, phân biệt rule/model, accordion condition/counterexample/source/version, mẫu tương đồng và copy kèm nguồn. Metadata public sinh từ backend, test chống drift; frontend không phân loại lại text hoặc tự tính risk. Đã giữ kiểu chữ/cỡ chữ và responsive hiện hành.
- Đã đọc source Scam-Shield-AI tại `fb09e19` (Apache-2.0), kiểm metadata hai repo tiếng Việt; quyết định dùng/tham khảo và giới hạn tại SOURCES.md. Không vendor code/dataset/model hoặc lấy score 0–100 từ repo khác. Không coi nguồn tham khảo là dữ liệu blacklist hay xác minh danh tính.
- Test: `cd backend && .venv/bin/pytest -q` → **1299 passed, 2 QR skipped**, 1 warning Starlette/httpx được giữ. Có 20 test mới cho catalog/scenario/source/privacy/opaque quote/parity. Ruff module PASS; mypy strict 4 file liên quan PASS; export_knowledge --check PASS. `cd frontend/web && npm test && npm run build` → **29 test passed**, build/typecheck PASS.
- Chrome + Gemini 3.5 Flash-Lite thật: 4 text synthetic (ngân hàng xin OTP, điều tra/chuyển tiền/bí mật, biên lai ép giao, phòng tránh OTP) + 1 ảnh PNG OTP. Tất cả HTTP 200/REAL/ANALYZED; OTP và ảnh cảnh báo cao, hai mẫu tiền/biên lai SUSPICIOUS theo policy cũ, tin phòng tránh SAFE. Source links/accordion/mẫu tương đồng hiển thị đúng; mobile 390px không tràn, không page error trong lượt text. Không dùng các ca ít này làm accuracy benchmark.
- Hạn chế/giải thích/ba câu phản biện và demo cụ thể: [REFERENCE_GUIDE.md](../../app/modules/scam_assistant/REFERENCE_GUIDE.md). Còn cần review độc lập/người dùng và đánh giá ngoài bộ synthetic; catalog không bao phủ mọi thủ đoạn, không phải truy vấn người/tài khoản/URL trong danh sách lừa đảo.
# NK-V01 — AASIST-L local và audio HTTP, mở lại 12/12/2026

- **DONE ở mức prototype runtime/API; NK-V02 NOT TESTED/BLOCKED dữ liệu/hiệu chỉnh.** User giao
  Nguyên Khang phần Voice; session khác làm frontend/app. Không khôi phục source TK đã xóa.
- AASIST-L upstream MIT pin a04c9863f63d44471dde8a6abcb3b082b07cd1d1; checksum trọng số
  814331d088032bb4c3fa61cc014789eadeed464209dd094ab3a2dd6ffbdce27a. Vendor giữ nguyên
  byte/license/notice; tải trọng số chủ động, không commit model hoặc tải khi inference.
- Worker optional .venv torch 2.11.0/NumPy 2.5.5, lock macOS riêng; không sửa lock backend vì
  Voice. API chung gọi process CPU 2 threads; chỉ một audio job/lần. Timeout/cancel kill cả
  process group trên macOS để thu hồi decoder child, rồi wait/cleanup; 25 boundary tests PASS
  sau bổ sung này, gồm test thu hồi process group và không truyền key vào worker.
- WAV/MP3 10 MiB/60s, decoder không network, gate ngắn/im lặng/clipping, mono 16k/window
  64600, logits và timestamps. Model preference chưa là xác suất hoặc kết luận danh tính.
- Mặc định local_only không gọi provider. external_ai phải có opt-in request và quyền server
  ALLOW_EXTERNAL_MEDIA=true; ASR/handle/PII/budget dùng provider Nghĩa vừa bàn giao. Orchestrator
  nối transcript vào Scam Assistant có quote/rule/source, không detector gọi detector.
- Ghép remote main 580f4f3: giữ canonical api.analysis, Phishing/QR/persistence/provider và web
  của Nghĩa; port Voice vào cùng route, không dùng hai HTTP handler. Không sửa frontend/app.
- API thêm voice_assessment nullable; authenticity UNKNOWN, vietnamese_validated=false. Không
  SAFE cho audio chưa hiệu chỉnh; warning OTP vẫn DANGEROUS/PARTIAL. Chưa persistence Voice,
  chưa Phishing cho URL transcript, chưa video/native end-to-end. Contract tại voice_scam/API.md.
- Kiểm tra sau ghép: từ backend `.venv/bin/pytest -q`: **1398 passed, 1 skipped** (model suite
  optional chạy riêng), 67 subtests, 1 warning Starlette/httpx; `.venv/bin/pytest -q
  app/services/ai_provider/test_provider.py`: **61 passed**, 56 subtests. Optional model env
  `python -m pytest -q app/modules/voice_scam/tests/test_model_local.py`: **6 passed**. Web
  `npm test && npm run build`: **42 passed**, TypeScript/Vite build thành công. Ruff và mypy
  sáu file shared/worker/contracts trực tiếp PASS; vendor không format/lint lại.
- Smoke thật: bản TTS Linh tiếng Việt tự soạn 8.6884s, không clone danh tính. CPU CLI 2.05s
  cold, MPS 8.454s cold, không coi một lượt là benchmark. Canonical HTTP WAV local 2.565s,
  MP3 local 200/SCORED_UNVALIDATED; opt-in Gemini thật 5.806s → DANGEROUS/PARTIAL,
  SA_OTP_REQUEST/SA_AUTHORITY_PRESSURE, acoustic vẫn UNKNOWN. Không lưu audio riêng tư/Git.
- ASR live đã bật lại năng lực media trong .env local (không commit); vẫn cần consent từng
  audio request. Installer SHA-256 chạy thật, lock require-hashes dry-run hợp lệ. Quyền truy
  cập VSASV/SEA-Spoof chưa chấp thuận/tải; chưa EER/FPR/FNR tiếng Việt hoặc fine-tune.
- File/luồng/trade-off/phản biện: voice_scam/README.md; session app chỉ cần API.md, không cài
  model trong điện thoại. Khi ghép thiết bị thật cần xét host/HTTPS/mạng và dạng ghi âm M4A/OGG.

## NK-V02 — VietPrism và công cụ benchmark VSASV, 12/12/2026

- **PARTIAL:** đã đọc đủ paper 5 trang, triển khai/test công cụ và runtime summary; benchmark
  **dữ liệu VSASV thật còn BLOCKED** vì chưa có HF_TOKEN/quyền đọc đã kiểm chứng. User đang
  chấp nhận điều kiện/cấu hình token. Request nguồn không xác thực trả 429; không vượt gate.
- PDF local `backend/2609.30005v1.pdf` (user cung cấp) SHA-256
  868ef341d5e00b3ae487caf6f042fdbe371697a01758318500f745a19985b29d. Xem bảng 4/5 và hình 2/3
  trực quan. RESEARCH_NOTES.md ghi mapping ý tưởng → code, preprint/giới hạn và số liệu chưa rõ.
- Thêm acoustic_summary optional: duration-weighted spoof-minus-bonafide logit, min/max,
  padding và cờ trái chiều. Shared schema kiểm summary khớp segment. Chưa phải probability,
  localization, identity hoặc kết luận giọng thật; API giữ UNKNOWN/vietnamese_validated=false.
- Tool offline trong voice_scam/benchmarking: CSV chặt, SHA file/PCM trùng và leakage nhóm
  speaker/origin/pair, calibration/raw → threshold khóa, EER/AUC/ties/FPR/FNR/confusion matrix,
  coverage/lỗi từng lớp, subgroup/macro/paired và stress telephone/MP3. Không flip score theo
  đáp án test. Không tự deploy threshold hoặc train/fine-tune. JSON+Markdown có provenance.
- HF tool dùng token local chỉ đọc source VSASV, pin revision, download cap và checksum/
  receipt; không tự chấp nhận điều kiện, không tải cả corpus, không gửi auth sang CDN khác host.
  Chưa dựng importer đoán schema/label/speaker trước khi đọc source có quyền.
- Kiểm thực chạy sau đồng bộ Job 01ac0b6: full backend **1529 passed, 1 optional-suite skip**,
  67 subtests và warning
  Starlette/httpx; provider riêng **61 passed**, 56 subtests. Sau bổ sung subgroup/pair tests,
  suite benchmark riêng **29 passed**. Optional model/codec **8 passed**. Ruff PASS; mypy
  --strict --follow-imports=silent 7 file summary/contracts/benchmark PASS. Controlled-score
  fixtures kiểm công cụ, không được báo là accuracy Việt. Chưa có EER/FPR/FNR trên VSASV.
- Smoke thật CPU TTS Linh 8.6884s có summary margin 13.3321; worker → schema → canonical
  HTTP PASS, authenticity UNKNOWN. Thử sample này không chứng minh chống voice clone Việt.
- Bàn giao session app tại API.md, cách chạy/quyền và protocol ở BENCHMARK.md. Không sửa
  frontend/app, dependency chung, Job/Phishing hoặc PDF user. Dataset/report/model không push.

## NK-V02 — Pilot VSASV chạy thật, cập nhật sau cấp token 12/12/2026

- **DONE công cụ + pilot; NOT ACCEPTED chất lượng detector tiếng Việt.** Blocker quyền ở mốc
  trên đã được giải quyết: token root .env đọc được file bảo vệ HTTP 206, revision nguồn
  92de668616780ed4f3d7f58a82262f82b56b4557. Không in/commit token; .env mode 0600.
- Importer mới `voice_scam/benchmarking/import_vsasv.py` đọc schema thực tế: `label` là speaker,
  `utt_type` là bonafide/voice_conversion/adversarial_attack; audio array float64 → WAV float32.
  Optional Arrow/httpx/dotenv có requirements/hashed macOS lock riêng, không đổi lock chung.
  Không denoise, normalize, int16 clip hoặc chọn mẫu theo model score.
- Chốt trước scoring 8 shard theo dung lượng/schema, hash speaker split và thứ tự ID;
  giới hạn số mẫu/người và utterance 2–15s. 171 mẫu, 26 IDs: calibration 48 thật/31 spoof,
  evaluation 48 thật/44 spoof, mỗi split 13 IDs độc lập. Đây là custom train split,
  chưa có recording/transcript-pair/dialect/generator đúng nguồn; không gọi official test.
- Sau khi user lo ổ đĩa: trần dữ liệu 256 MiB, giữ 57.8 MB, peak 195.2 MB, toàn bộ shard tạm
  đã xóa; tổng mạng tuần tự 987.3 MB. Optional venv riêng khoảng 583 MiB, trọng số <1 MB,
  không nằm trong trần dữ liệu. Không cần corpus 215 GB giải mã hoặc 69 GB nén trên máy.
- Chấm calibration/raw 79 mẫu và held-out 92 mẫu × raw/MP3_64k/telephone, coverage 100%,
  không lỗi chấm. Threshold 8.317415048134773 chỉ từ calibration (2/48 false alarm), khóa
  mọi điều kiện. Raw bỏ sót 39/44, false alarm 3/48, EER 61.36%, AUC .4001; MP3 bỏ sót
  41/44, false alarm 2/48; telephone bỏ sót 37/44, false alarm 20/48. Đã audit chiều lớp
  upstream, không đảo dấu theo đáp án test. Adversarial_attack là taxonomy nguồn, không
  chứng minh mọi mẫu spoof đều là tổng hợp. Runtime vẫn UNKNOWN/vietnamese_validated=false.
- Warm scoring p50 .343s/p95 1.023s, load 1.308s, peak process RSS 965.6 MiB; chưa gồm
  decode/load trong warm latency và không phải HTTP SLA. Máy dev còn chạy API/app khác.
- Công khai aggregate tại `voice_scam/VSASV_PILOT.md` + results JSON có hash private report,
  dataset/model/protocol và điều kiện dùng. Audio/row IDs/full score/report/PDF vẫn local.
  BENCHMARK/README/RESEARCH_NOTES/AGENTS cập nhật đúng trạng thái. Không đổi API runtime.
- Kiểm tra sau đồng bộ Job/Phishing/app: full backend `.venv/bin/pytest -q` **1574 passed,
  1 optional-suite skip, 81 subtests**, warning Starlette/httpx còn giữ. Optional env model
  suite **8 passed**; benchmark suite **38 passed**. Ruff module PASS, mypy strict 7 file
  protocol/contracts và importer theo optional env PASS. Không lấy test code làm accuracy.
- Bàn giao: xem VSASV_PILOT.md để giải thích kết quả và 3 câu phản biện; API.md không đổi.
  Cần checkpoint phù hợp miền Việt/fine-tune có quyền và evaluation mới khóa trước khi chọn
  model. Không dùng held-out đã xem làm kiểm định độc lập sau vòng chọn model tiếp theo.
  Nhánh ASR/cảnh báo nội dung vẫn riêng, chưa chứng minh nhận diện deepfake. Session app giữ
  ownership frontend/app; không stage/sửa file session đó hoặc Job/Phishing trong đợt này.

## Job — Chế độ nhập, nguồn đọc và kết quả web (12/12/2026)

- Web tách dán nội dung/ảnh và dán link. HTTP nhận `input_type=job` với đúng một trong
  `text` hoặc `url`. HTML/JobPosting trước, Gemini 3.5 Flash-Lite URL Context tối đa một lần
  cho link công khai đủ điều kiện. Kết quả phân biệt nguồn đọc và cảnh báo theo rule.
- `information_gap` chấm 5 mục, mỗi mục chưa thấy cộng 20%. Giao diện hiện riêng điểm
  cảnh báo, đoạn trích, nguồn đối chiếu và khối kiểm tra URL. Khi chưa đọc được bài,
  nút Dán nội dung đưa về ô nhập chữ.
- Chrome + HTTP thật: Việc Làm Tốt trả 403 khi đọc trực tiếp, lượt thử Gemini thành công
  đọc đúng URL, thiếu 0%, điểm 0/100, nhà tuyển dụng vẫn cần xác minh. Có một lượt
  fallback chưa đọc được trước khi chỉnh prompt. TechJobs đọc HTML, thiếu 20%. Ở 390 px,
  ca dán thiếu/đủ/đủ nhưng thu phí hiện 100%/0%/0% thiếu; ca thu phí lên 60/100 và
  mở được nguồn Điều 17. Ca Facebook hiện chưa đọc được, 100% thiếu và chuyển được sang dán chữ.
- Backend 1773 test qua, 147 subtest qua, bỏ qua 1 suite model Voice tùy chọn. Ruff/mypy
  trong phạm vi thay đổi qua. Web 66 test qua và build thành công.
- Đọc URL có giới hạn và có thể thay đổi theo quyền truy cập, model hoặc hạn mức.
  Chưa có benchmark độ chính xác trên tập tin tuyển dụng tiếng Việt đã gán nhãn.

## Web — Giao diện cam và sidebar kính mờ (12/12/2026)

- DONE trong web. Đổi accent sang cam #F77A0B, chữ Sentinal dùng Arial Black đậm nghiêng
  theo mẫu người dùng. Sidebar nổi dùng CSS backdrop-filter, vùng chọn chuyển vị trí
  theo tab, nút thu gọn nằm ngoài logo. Đo trục giữa logo/icon/sidebar khi thu gọn đều
  58,03 px. Ghim Hướng dẫn/Cài đặt ở cuối, menu điện thoại vẫn có đủ mục.
- Thanh đầu trong suốt, lời chào theo Asia/Ho_Chi_Minh cập nhật mỗi 30 giây và khi quay
  lại tab. Tiêu đề trang chuyển xuống nội dung. Profile mặc định là Astra.ShipCODE.
- AnalysisForm tự tính chiều cao theo chữ và chiều rộng, từ 88 px đến tối đa 440 px rồi
  cuộn trong ô. Xóa nội dung thì thu nhỏ. UrlPreview chia màu giao thức, hostname, cổng,
  đường dẫn, query và fragment ngay khi nhập, ẩn giá trị query/fragment trong phần minh họa.
- ResultCard/JobDetails/ScamExplanation/UrlFindings dùng dòng, bằng chứng và đường phân cách.
  Thông tin kỹ thuật và nguồn mở theo nhu cầu. Thông báo trạng thái chưa đọc/thiếu dữ liệu,
  nguồn tham chiếu và hướng xử lý vẫn có tại các mục liên quan.
- Đã ghép cập nhật Phishing/ScamGraph của Nghĩa, giữ camera ở chế độ QR theo bản mới.
  Web 79 test qua, typecheck/build qua. Sau merge, 102 test Job HTTP/Phishing HTTP qua.
  Chrome đã thử 14 tab ở 390/768/1024/1440 px, không tràn ngang và không có pageerror.
  Test trình duyệt chuyển 10:59:50 sang 11:00:21 giờ Việt Nam khi browser ở múi giờ Mỹ,
  lời chào đổi từ sáng sang trưa. Job fixture ở cổng 8012 vẫn hiện 60/100 và nguồn Điều 17.
- Giới hạn kiểm tra ở Chrome desktop với viewport mobile. Chưa kiểm trực tiếp Safari/iOS.
  Build còn cảnh báo JS chunk 502,15 kB (gzip 149,14 kB). Hiệu ứng kính của web dùng CSS.
- Cập nhật typography theo yêu cầu tiếp theo. Lời chào 20 px trên điện thoại, 26 px tablet
  và 28 px desktop. Astra.ShipCODE có font-weight 700. Build/typecheck qua, Chrome kiểm
  390/768/1024/1440 px không tràn ngang. Cảnh báo bundle 502 kB còn tồn tại.
- Thêm chuyển động Dock cho sidebar thu gọn. Icon gần chuột phóng tối đa 1,5 lần,
  icon lân cận tăng nhẹ theo khoảng cách trong 90 px rồi đàn hồi về khi rời chuột.
  Dùng requestAnimationFrame, giữ hitbox ổn định. Chrome đã kiểm tỷ lệ icon chính lớn
  hơn hai bên, chuyển tab được và trở về kích thước ban đầu khi rời chuột.
- Nền cam có hai mảng gradient trôi theo vòng 36/46 giây, chỉ animate transform.
  Đã kiểm chuyển động trên 390/1440 px, không tràn ngang. Cả Dock và nền tôn trọng
  prefers-reduced-motion. 79 test web qua trước thêm nền CSS; typecheck/build cuối qua,
  cảnh báo chunk hiện 503,32 kB (gzip 149,56 kB).
- Theo phản hồi nền còn quá nhẹ, tăng chu kỳ trôi thành 16/23 giây, quãng di chuyển
  đến 400 px theo chiều ngang, tăng độ rõ của gradient cam và scale nhẹ theo vòng.
  Kiểm ảnh Chrome cách nhau 2 giây, vùng nền lộ cạnh rail đã thay đổi màu ở toàn bộ
  vùng 24 × 550 px. Chế độ giảm chuyển động vẫn tắt hiệu ứng. Build/typecheck qua,
  JS bundle vẫn có cảnh báo 503 kB. Đồng bộ thêm cập nhật Telegram trước khi push.
- Theo yêu cầu phủ toàn web, nền hiện dùng hai lớp gradient cam/xanh lớn bằng 170%
  viewport, các vùng màu nằm ở nhiều vị trí và trôi theo vòng 18/24 giây. Card và nền
  biểu đồ Tổng quan có độ trong để màu nền hiện nhẹ qua nội dung. Đã kiểm ảnh cách
  nhau 2 giây, cả vùng trái/giữa/phải đều đổi màu; Chrome 390/1440 px không tràn ngang,
  nền không chặn thao tác và giảm chuyển động vẫn tắt animation. Build/typecheck qua.
- Theo yêu cầu bong bóng nảy mép, thay nền gradient trôi bằng AnimatedBackground.
  Sáu bong bóng cam/xanh chạy requestAnimationFrame, 22–36 px/giây trên desktop và
  hệ số 0,7 trên điện thoại. Giới hạn theo đường kính, đảo vận tốc khi chạm từng mép,
  cập nhật kích thước/giới hạn khi resize. Dừng khi tab ẩn hoặc giảm chuyển động.
- Chrome kiểm bằng đồng hồ điều khiển 60 giây mô phỏng, ghi nhận nảy đủ trái/phải/
  trên/dưới, vị trí luôn trong viewport. Resize 1440 → 390 px không tràn. Kiểm riêng
  thời gian thật cho chuyển động liên tục, dừng và chạy lại theo media preference.
  79 test web qua và build/typecheck qua, bundle hiện 505,12 kB (gzip 150,29 kB).
- Người dùng làm rõ chỉ cần một mảng màu loang. Bản hiện hành dùng đúng một ambient-glow,
  radial-gradient mờ 45 px, không border/shadow tạo vòng. Giữ chuyển động liên tục và
  phản xạ bốn mép; tốc độ 42/30 px mỗi giây, hệ số 0,7 trên mobile. Kích thước theo
  viewport, tối đa 900 px. Chrome đã kiểm đúng 1 phần tử, nảy đủ bốn mép, resize mobile,
  dừng/chạy lại theo giảm chuyển động. 79 test web và build/typecheck qua.
- Theo yêu cầu tiếp theo, nền hiện có hai mảng loang, xuất phát trái dưới và phải trên.
  Vận tốc desktop lần lượt (112,-72) và (-98,82) px/giây, mobile hệ số 0,7. Chrome đo
  sau 1 giây dịch ngang 109/96 px, mỗi mảng đều nảy đủ bốn mép trong 35 giây mô phỏng.
  Đổi viewport sang 390 px vẫn giữ trong khung. Build/typecheck qua, giữ blur mềm
  và không có viền. Cảnh báo chunk hiện 504,94 kB (gzip 150,23 kB).


## App — chuyển bố cục SellerPilot, avatar HCMUTE (12/12/2026)

- Người dùng chốt giữ ngôn ngữ/bố cục của mẫu, đổi nhãn SENTINAL. Đã ghép layout, typography, biểu đồ, dock và chat từ mẫu; dùng robot SENTINAL ở dock, HCMUTE cho avatar app/web. Glass tái sử dụng lớp hiện có.
- Chat text → API phân tích chung; form/consent/kết quả giữ API hiện có. Số liệu từ lịch sử phiên. Không sửa backend runtime, API hoặc plan chung.
- App typecheck/export ba nền tảng và 25 unit test PASS; web build/79 test PASS; Chrome 32 kiểm tra giao diện mới PASS. Còn 10 lỗi lint và 14 warning ở source chuyển từ mẫu; chi tiết và giới hạn native/dependency ghi frontend/app/VERIFICATION.md.


## App — QR khi chạy lại phone (12/12/2026)

- Sửa `scripts/start-phone.mjs`: khi nhận đúng manifest của server đang chạy, in lại QR bằng renderer Expo CLI đã khóa thay vì chỉ báo đã chạy. Không khởi động server thứ hai.
- Kiểm bằng `npm run phone` trong PTY: exit 0, QR xuất hiện; PID 99249/cổng 8081 không đổi. Manifest iOS HTTP 200, bundle development iOS HTTP 200; ESLint riêng script PASS. Chưa tự quét trên điện thoại.

## App — chỉnh khung kiểm tra mobile (12/12/2026)

- `components/check-sheet.tsx` tách khung khỏi dashboard, dùng modal có nền sáng/tối đồng bộ, đóng theo nền/nút và chờ iOS đóng xong trước khi hiện kết quả. Chiều cao theo nội dung, vùng nhập cuộn riêng và nút gửi nằm ở chân khung.
- `screens/check.tsx` gom Dán/Thêm ảnh/Chụp ảnh dưới ô nhập, giữ bộ đếm, đồng ý ảnh/audio, kiểm dữ liệu và lỗi trong cùng khung. Bản nháp giữ khi đóng hoặc lỗi và xóa khi có kết quả thành công.
- Typecheck, ESLint file sửa, 25 unit test, export iOS/Android/web, `test:template` 32 ca và `test:states` 22 ca đều qua. Chrome kiểm bốn loại form ở 320/390/430/768 px, nền sáng/tối, CTA khi chiều cao còn 330 px, đóng/mở bản nháp và thử lại từ HTTP 503 đến kết quả fixture. Metro trả bundle iOS HTTP 200. Chưa kiểm bàn phím, camera và chuyển modal trên iPhone thật.
