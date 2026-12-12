# ShipCODE SENTINAL — Status Trung Nghĩa

## N-TG03 — định tuyến câu hỏi việc làm/nước ngoài và phản hồi kiểu tư vấn trên Telegram

Ngày 12/12/2026, baseline `56290dc`. Khắc phục hai lỗi từ phản hồi thực tế của user trên
`@shipcode_sentinel_bot` với câu hỏi rủ sang Campuchia “việc nhẹ lương cao”:

- `app/bots/telegram.py`: bổ sung `_infer_module_hint` không dấu để tin nhắn/caption hỏi về
  tuyển dụng, CTV, đóng phí nhận việc hoặc rủ ra nước ngoài làm việc tự gửi kèm
  `module_hint="job_scam"` tới `/api/v1/analyze` (chạy đồng thời Scam Assistant + Job Scam,
  và Phishing nếu có URL; không bỏ qua module cũ). Tin nhắn thường vẫn giữ payload cũ.
- `format_result` chuyển sang văn phong tư vấn tiếng Việt tự nhiên (`💬 Nhận định về tình
  huống của bạn`, `👉 Lời khuyên dành cho bạn`, `📌 Lưu ý nhỏ`), giữ nguyên `risk_level` do
  server quyết định và cảnh báo `MOCK`/`UNKNOWN`/chứng từ. Lọc bỏ trích dẫn nguyên văn câu
  người dùng và dòng điểm kỹ thuật `Chỉ số rủi ro X/100...` khi đã có tiêu chí cụ thể từ
  `job_details`; chỉ giữ tên miền cổng tra cứu chính thức (`dolab.moha.gov.vn`,
  `dangkykinhdoanh.gov.vn`, ...) không kèm scheme, mọi URL/query/domain lạ và secret vẫn bị
  ẩn. Không nhắc “xác nhận tiền đã vào” khi không phải biên lai/hóa đơn.
- Bằng chứng: từ `backend/`, `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider
  app/bots/test_telegram.py -q` → **25 passed + 47 subtests**, 2,74s, exit 0; `ruff check`
  2 file đạt; `mypy --follow-imports=silent --no-incremental app/bots/telegram.py` đạt.
  Kiểm trực tiếp qua `http://127.0.0.1:8000/api/v1/analyze` (`REAL`) xác nhận câu hỏi
  Campuchia trả `SUSPICIOUS` (`scam_assistant` + `job_scam`) với lời khuyên tư vấn rõ ràng.
  Đã dừng poller cũ và chạy đúng một poller mới nạp code mới.

## N-TG02 — làm rõ nhãn kết quả chưa thể kết luận

Ngày 12/12/2026, baseline `fec42f9`. Telegram đổi tiêu đề UNKNOWN thành **⚪ CẦN
KIỂM TRA THÊM**, thêm “Chưa thể kết luận an toàn hay lừa đảo.” Chỉ đổi cách hiển thị;
không hạ risk hoặc chuyển UNKNOWN thành SAFE. Các lý do và giới hạn từ API vẫn giữ.
Sửa formatter và assertions hiện có, không tạo file hay sửa contract/model/routing.

Từ `backend/`: `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider
app/bots/test_telegram.py -q` → **23 passed +44 subtests**, 3,04s, exit0; transport
offline, không chứng minh reply Telegram thật. Ruff hai file đạt; mypy runtime đạt.
Ảnh phản hồi do user cung cấp cho thấy bot đã trả lời, chưa có kiểm thử live mới sau
đổi nhãn. Cần gửi tin mới sau reload; tin cũ trong chat giữ nguyên.
Đã dừng worker cũ và nạp đúng một poller mới; startup xác nhận demo công khai,
chỉ nhận chat riêng. Không tự gửi tin hoặc chạy getUpdates thứ hai.

Finding độc lập: text Telegram không có job hint chỉ gọi Scam Assistant (và Phishing
nếu có URL), chưa tự chọn Job. Ví dụ “lương cao/chuyển tiền cọc” cần review routing và
coverage rule riêng với Long/Trung Khang; đợt này chưa sửa, không báo đã hết bỏ sót.
Nhãn UNKNOWN thể hiện chưa kết luận, không có nghĩa ít nghi vấn hoặc an toàn.

## N-TG01 — sửa quyền test Telegram và cách trình bày phản hồi

Baseline `eeab345`, ngày 12/12/2026. Nguyên nhân xác minh: root `.env` chỉ có một
private Chat ID, bot cũ bỏ qua chat ngoài allowlist. Token đúng @shipcode_sentinel_bot,
không webhook; backend health HTTP200. User đã duyệt mở demo cho mọi người nhắn riêng.

- `app/bots/telegram.py`: thêm `TELEGRAM_PUBLIC_DEMO` opt-in, mặc định false; chế độ
  demo nhận private chat của người khác. Group/bot/sender giả vẫn bỏ qua. Chế độ team
  trả hướng dẫn và ID của chính người chưa có quyền, không gọi backend/download ảnh.
- `/id` trả ID riêng, không gọi AI. Giới hạn 5 yêu cầu/phút/chat và 20 phân tích/phút
  cho bot, có thông báo chờ; bộ nhớ chat/thông báo có giới hạn256. Không mở rate limit
  bằng cách loại bỏ chat còn hiệu lực. Không cam kết chống DDoS hoặc public production.
- Kết quả tách kết luận, lý do, nên làm, phạm vi bằng dòng trống; Việt hóa enum, nhãn
  MOCK rõ, chứng từ luôn chưa xác minh ảnh/giao dịch. Không echo URL/entity/evidence
  gốc, giữ che secret và tắt preview. Giới hạn UTF-16 không cắt đôi emoji.
- CLI log trạng thái chạy/gửi thành công/lỗi đã che, không in token, Chat ID hay nội
  dung tin nhắn. Docs hướng dẫn `/id`, không chạy discover/poller thứ hai cùng token.
- `.env` local đã bật public demo theo user; không push secret. `.env.example` giữ
  false làm mặc định an toàn. Không sửa HTTP contract, frontend, Voice/Job hoặc DB.

**Bằng chứng mới:** từ `backend/`, `.venv/Scripts/python.exe -B -m pytest -p
no:cacheprovider app/bots/test_telegram.py app/modules/scam_assistant/tests/test_receipt.py
tests/test_http.py -q` → **80 passed +44 subtests**, 6,71s, exit0; Telegram/backend dùng
MockTransport/fake provider, không chứng minh thành viên thật đã nhận tin. Gồm public
private/team-only, spoof/group/bot, rate limit/capacity, ảnh, timeout, privacy và layout.
Ruff2file đạt; mypy `--follow-imports=silent --no-incremental app/bots/telegram.py` đạt.
Còn warning Starlette/httpx deprecation có sẵn, không cài thêm dependency.

**Runtime:** dừng poller cũ, chạy đúng một `.venv/Scripts/python.exe -B -u -m
app.bots.telegram --run`; đã xác nhận startup demo công khai, getMe đúng bot,
getWebhookInfo OK/không webhook/pending0, backend health200. Chưa dùng getUpdates
thứ hai. Đang chờ user/thành viên gửi tin mới để xác minh reply thật sau bản sửa;
không tự ghi PASS end-to-end hay Gatekeeper PASS. Tin bản cũ đã bỏ qua cần gửi lại.

**Tự thử:** mở bot → Start → `/id` → gửi câu tổng hợp yêu cầu OTP → gửi ảnh đã che PII.
Mong đợi kết luận dễ đọc; biên lai có nhắc chưa xác minh tiền vào. Bot phải có Internet,
API cùng chạy và máy không ngủ. Khi đóng demo, đặt PUBLIC_DEMO=false rồi restart bot.

**Giải thích:** Telegram chỉ là client của HTTP API chung, không có model/risk riêng.
“Vì sao team không được trả lời?” — Chưa nằm trong allowlist; hiện có public demo.
“Chat ID lấy từ BotFather?” — Không, `/id` ở chat của chính người đó. “Bot chứng minh
chuyển tiền thật?” — Không; chỉ đánh giá nội dung. Skill repo-file-lifecycle và
hackathon-test-evidence đã đọc/áp dụng, không spawn agent hoặc tạo thêm source file.

---

## Hiện hành — chỉnh UX và thu gọn mở rộng theo phản hồi Nghĩa

Baseline `70e085b`, ngày 12/12/2026. Manager tự kiểm; **không phải Gatekeeper PASS**.
Đợt này giữ core Phishing/Assistant, không sửa Voice/native/Job hoặc database schema.

| Hạng mục | Kết quả và phạm vi |
| --- | --- |
| N-X01 ScamGraph | Khôi phục SVG vòng tròn/panel chi tiết cũ, animation đổi tâm360ms và keyboard/reduced-motion. Mặc định Minh họa ghi rõ dữ liệu giả; URL của bạn gọi API thật, tối đa10 URL, giữ node độc lập, không bịa report/risk/date. Đường nối chỉ cùng registered domain, không chứng minh cùng chủ sở hữu/nhóm lừa đảo. |
| QR camera | Chỉ xuất hiện tại Liên kết & QR → Ảnh QR. Decoder local giữ nguyên, chưa kiểm camera điện thoại thật. |
| Kết quả sạch | SAFE hiển thị “Chưa phát hiện rủi ro” khi rules đầy đủ, mọi URL có model âm hợp lệ, TI NO_MATCH, extraction đủ và không signal. Thiếu nguồn/ML/coverage vẫn UNKNOWN/PARTIAL; persistence failure hạ SAFE. Không bảo đảm website an toàn. |
| N-X02 / N-X03 | REMOVED: OCR brand cue, field/signal/UI visual; Docker worker/root-only redirect và API/flag/UI. Endpoint redirects trả404. OCR, receipt và URL trong ảnh vẫn giữ; ảnh chụp toàn trang/model logo chưa triển khai. |
| OCR overflow | Giữ guard >100 URL: PARTIAL, không mất module khác, không hạ DANGEROUS/hard, không dùng caption làm evidence ảnh. |

**Luồng:** URL → validation/rules → local ML → TI → risk có kiểm coverage → persistence →
web/extension hiển thị nhãn backend. Gemini chỉ giải thích evidence. ScamGraph là API riêng
cho input hiện tại, không DNS/HTTP/history. Gỡ các mở rộng có coverage thấp giúp tập trung
URL/QR, Unicode, ML/TI, benchmark và extension. Không thêm dependency, model hoặc file source.

**Bằng chứng sau thay đổi:**

| Kiểm tra | Lệnh/phạm vi và kết quả quan sát |
| --- | --- |
| Focused backend | Trong backend: `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider app/modules/phishing/test_investigations.py tests/integration/test_phishing_http.py tests/integration/test_phishing_visual_contract.py -q` → **90 passed**, 5,01s, exit0. Fake upstream; gồm negative complete, nguồn thiếu, DB fail, không đoán logo, OCR overflow và route404. |
| Backend scoped + PostgreSQL | `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q app/modules/phishing app/modules/job_scam app/modules/scam_assistant app/services/ai_provider/test_provider.py app/database app/bots tests` → **1.777 passed +198 subtests**, 89,23s, exit0. DSN test nạp kín từ .env, bỏ key khỏi process, AI_PROVIDER=mock, ALLOW_EXTERNAL_MEDIA=false, PHISHING_GEMINI_EXPLANATIONS=false; gồm9PostgreSQL thật. Không Voice suite. Số test giảm do gỡ feature/test redirect và brand cue; không skip test lỗi. |
| Ruff / mypy | Ruff8Python files đạt; mypy6runtimefiles `--follow-imports=silent --no-incremental` đạt. Không khẳng định toàn repo type-clean. |
| Web | Trong frontend/web: `npm test -- --run` → **73 passed /4files**; `npm run build` → TypeScript/Vite đạt,170modules. Cảnh báo bundle501,20kB, không chặn build. |
| Extension | Từ root: `node --test frontend/extension/contract.test.mjs` → **8 passed**. Đổi SAFE label; Load unpacked thật chưa chạy lại đợt này. |
| Chrome thật | Private smoke `backend/.venv/Scripts/python.exe -B docs-nghia/investigations_browser_smoke.py`: graph API thật3nodes/1edge, che token, không fake report, keyboard đổi tâm/animation; 1440px/390px không tràn trang, reduced-motion tức thời. QR camera/tab và SAFE/UNKNOWN dùng response giả lập chỉ để kiểm UI, không chứng minh external/model accuracy. Bằng chứng JSON/ảnh ở docs-nghia/evaluation, ignored. |

Một warning Starlette/httpx deprecation có sẵn. Không kiểm lại chất lượng model/external
benchmark hay Gemini live trong đợt này. Backend8000 đã restart, Vite5173 nạp bản mới;
không mở poller Telegram thứ hai hoặc thay container/volume PostgreSQL.

**Tự thử:** reload web → ScamGraph/Minh họa; URL của bạn nhập shop.example.com và
login.example.com có https:// để xem quan hệ. Liên kết không có camera; Ảnh QR mới có.
Thiếu TI/model thật vẫn báo chưa đủ dữ liệu, không đổi nhãn để che lỗi nguồn.

**Phản biện:** “SAFE có bảo đảm không?” — Không, chỉ chưa phát hiện trong phạm vi đã kiểm.
“Cùng domain là cùng kẻ lừa?” — Không. “Đã xác thực logo/ảnh giả chưa?” — Chưa; OCR đọc
chữ/receipt không phải model nhận diện thương hiệu từ ảnh toàn trang. Hướng Phishpedia
đã đọc README để xác định khoảng trống, chưa tải weights/dataset hoặc tích hợp.

Repo-file-lifecycle, frontend-design và hackathon-test-evidence được đọc/thực hiện theo
phần việc; đợt này chạy tuần tự, không spawn agent. Không stage dataset NK hoặc tài liệu
cá nhân ignored. SHA và kết quả push xác minh tại bàn giao cuối.

---

**LỊCH SỬ:** Các checkpoint bên dưới giữ để truy vết; mô tả visual/redirect và nhãn cũ
đã được thay thế bởi mục hiện hành ở trên. Không dùng chúng làm hướng dẫn tính năng mới.

## Kiểm lại findings Gatekeeper — OCR nhiều URL và category

Baseline đã push/xác minh remote là `7325e94`, không còn working tree 19 file của
đợt investigations. Contract graph/redirect/visual đã có từ commit này; Ruff trên
10 file đợt đó đạt ngay trước khi sửa. Báo cáo Gatekeeper được đối chiếu với source
hiện tại: ngưỡng extractor đang là **100 URL**, không phải 32. Findings lỗi xử lý
quá ngưỡng và category được sửa, không tự đổi kết luận Gatekeeper thành PASS.

- `preprocessing/text.py`: thêm helper nội bộ `extract_entities_bounded`, trả tối đa
  100 candidate và cờ đủ URL. Hàm strict `extract_entities` vẫn từ chối quá ngưỡng;
  giữ giới hạn kiểu/10.000 ký tự và privacy như cũ.
- `api/analysis.py`: OCR/QR chuẩn bị input và `_analyze` chịu được quá ngưỡng;
  không cắt bỏ chữ chỉ để giảm URL. `_finish` dùng URL riêng từ OCR, giữ signal của
  module khác, trả PARTIAL nếu thiếu URL, không SAFE giả/không hạ DANGEROUS. Caption
  không được dùng thay cho evidence ảnh. Chỉ một module Phishing thì category PHISHING,
  nhiều hơn một module mới MULTI. JSON text/URL quá ngưỡng vẫn 422.
- Bổ sung vào test_investigations.py và tests/integration/test_phishing_http.py;
  không thêm file/dependency/schema/secret. docs/api cập nhật helper và nhánh lỗi.

**Bằng chứng mới (12/12/2026):**

| Kiểm tra | Kết quả quan sát |
| --- | --- |
| Test hồi quy mới trên analysis.py baseline, chỉ nạp trong process thử | 5 failed /6 passed: 101 URL gây ValueError, một module bị MULTI, upload 100/101 URL kèm caption trả 422; không sửa file baseline. |
| Focused: investigations, redirects, test_phishing_http, test_phishing_visual_contract | **118 passed**, 5,21s, exit0. Gồm OCR 33/100/101 URL, hard OTP ở cuối nội dung, provenance caption, không lộ token và cleanup file tạm. |
| Backend scoped và PostgreSQL | `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q app/modules/phishing app/modules/job_scam app/modules/scam_assistant app/services/ai_provider/test_provider.py app/database app/bots tests` với PHISHING_TEST_DATABASE_URL nạp kín từ .env, keys xóa khỏi process, AI_PROVIDER=mock, ALLOW_EXTERNAL_MEDIA=false: **1.805 passed +198 subtests, 83,27s, exit0**; gồm 9 PostgreSQL thật, không Voice suite. |
| Ruff / mypy | Ruff **12 file đạt**; mypy `--follow-imports=silent --no-incremental` **9 runtime files đạt**, exit0. test_redirects.py đã đạt từ baseline, không sửa lại. |
| Phạm vi kiểm | Fake OCR/ML/TI trong regression, không gọi Gemini/Safe Browsing thật lần này. Không sửa frontend nên giữ bằng chứng 71 web tests/build ở checkpoint trước, không ghi là chạy lại. Một warning deprecation Starlette/httpx có sẵn. |

Backend local đã restart nạp bản sửa; `/api/v1/health` trả HTTP200. Bot và web giữ nguyên.

Trade-off: giới hạn URL để response có kiểm soát; không tuyên bố đã kiểm hết URL.
Phishing vẫn phân tích tối đa 10 URL/case; phần chữ vẫn được xét trong 10.000 ký tự,
nên OTP ở cuối không mất chỉ vì danh sách URL dài. Câu hỏi phản biện: PARTIAL có nghĩa
an toàn không? Không; giữ cảnh báo có bằng chứng và báo phần chưa kiểm. Vì sao không
dùng prepared.urls cho ảnh? Danh sách đó có thể gồm caption, không chứng minh URL hiện
trên ảnh. Vì sao không dùng MULTI luôn? Category phải phản ánh đúng số module đã chạy.

SHA commit/push bản sửa cần đối chiếu handoff cuối. Dataset untracked NK giữ nguyên.

---

## Checkpoint hiện hành — mở rộng Phishing và merge Job mới

Ngày 12/12/2026, baseline `cceb173`, implementation `cd85d37`, merge `c34b8a1`
(chứa Job `5796103` và fixture demo `fb235ff`). Hai conflict tại signature `_finish`
và ResultCard được ghép giữ cả image_ocr/VisualEvidence và posting_method/JobDetails.
Manager tự kiểm, **không phải Gatekeeper PASS**. Không thay Voice/native hoặc data NK.

| Task | Kết quả và giới hạn |
| --- | --- |
| N-X01 Graph | DONE trong scope current input. API/web thật, tối đa 10 URL, PSL offline/private suffix, dedup/mask origins; chỉ nối cùng registered domain, không suy ra cùng owner/nhóm lừa đảo. Không DB/history/cross-user graph. |
| N-X02 Visual | DONE đối chiếu chữ OCR với 3 brand; PARTIAL so với visual phishing đầy đủ. Caption không trở thành bằng chứng ảnh. Brand+credential prompt+URL khác domain thêm signal rule/medium/low/hard=false, không hạ DANGEROUS. Logo/ảnh giả và tính xác thực website UNVERIFIED; chưa model logo. |
| N-X03 Redirect | DONE bản root-only opt-in local. Worker Docker mới mỗi HEAD, image official pin, không secrets/mount/body/JS/cookie; DNS pin và chặn nonpublic mỗi hop. Tối đa 4 hop/30 giây + cleanup khi hủy, semaphore1. Không full path/browser navigation hoặc deployment public. |
| Task cũ Phishing/Assistant/OCR/receipt/Telegram | Giữ phạm vi đã kiểm ở checkpoint trước; receipt vẫn UNVERIFIED. Bot thật đã nhận/reply chữ và ảnh trong chat riêng. DeepVoice thuộc owner và task riêng, chưa nghiệm thu trong đợt này. |

**Luồng và file:** `investigations.py` giữ graph/brand cues; `redirects.py` điều phối,
`redirect_worker.py` chỉ HEAD pin socket; `api/phishing.py` thêm hai route vào app chung.
`main.py` áp dụng Origin/Host/rate/admission và body32KiB cho routes mới. `_finish`
chỉ đối chiếu extraction.text thật; schema/http và pipeline thêm field optional, DB không đổi.
Web `InvestigationEvidence.tsx` giữ graph/visual/redirect UI tái dùng, `ScamGraph.tsx`
thay prototype cũ bằng API; lib schema validate output trước render. Hai file Python tests
và một web test có trách nhiệm riêng. Không thêm dependency/DB/server/model lớn.
README/API/architecture/decisions/plan cập nhật ở nguồn canonical; GUIDE/HANDOFF private.

**Bằng chứng sau merge c34b8a1:**

| Kiểm tra | Lệnh/phương pháp và kết quả |
| --- | --- |
| Backend scoped + PostgreSQL thật | Từ backend: `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q app/modules/phishing app/modules/job_scam app/modules/scam_assistant app/services/ai_provider/test_provider.py app/database app/bots tests`; DSN nạp kín vào PHISHING_TEST_DATABASE_URL, keys rỗng trong process, mock/media false: **1.793 passed +198 subtests, 110,62s**, exit0, gồm 9 DB thật; 1 Starlette/httpx deprecation. Không gồm Voice suite. |
| Web | `npm test -- --run`: **71 passed /4 files**; `npm run build`: TypeScript/Vite đạt, 170 modules sau merge. |
| Extension | `node --test frontend/extension/contract.test.mjs`: **8 passed**. Không chạy lại Load unpacked thật trong đợt này; đã có bằng chứng checkpoint trước. |
| Ruff/type | Ruff 10 Python files đạt; mypy 6 runtime files `--follow-imports=silent --no-incremental` đạt. Không tuyên bố toàn repo type-clean. |
| HTTP thật | Graph3node/1edge, bỏ query token; không consent DISABLED, có query SKIPPED_SENSITIVE; github HTTP→HTTPS trả301/200 COMPLETE. Không container worker còn chạy sau test. |
| Gemini thật | Ảnh synthetic brand/login/OTP + example.org → HTTP200/REAL/SUSPICIOUS/PARTIAL, extraction_complete=true, visual NEED_REVIEW và logo UNVERIFIED. Chỉ smoke, không accuracy. |
| Chrome thật sau merge/restart | Graph API, 3node/1edge; focus đổi radius19→24, aria-pressed đúng; 1440 và390px không tràn. Reduced motion0,01ms theo CSS chung. Redirect đóng sẵn/nút khóa đến khi consent, bấm trả301/200 thật. Upload ảnh synthetic thật, visual đóng sẵn, mở ra thấy brand/domain và giới hạn. |

Bản local đã bật PHISHING_REDIRECT_ENABLED và pull image pin; `.env.example` giữ false.
Backend8000 đã restart nạp source merge, web5173 hoạt động; không tạo DB mới hoặc thay
volume. Local snapshot dashboard đã refresh. GUIDE có đường dẫn ảnh mẫu để Nghĩa tự thử.

**Khi demo:** thử ScamGraph → mẫu giả lập → Xem quan hệ; URL github → mở Redirect →
đồng ý → kiểm gốc; ảnh `docs-nghia/evaluation/visual-brand-fixture.png` → Tin nhắn & hình ảnh.
Nhớ nói rõ graph là quan hệ kỹ thuật, OCR không xác thực logo, HEAD không chứng minh an toàn.
BotFather cấp token; TELEGRAM_ALLOWED_CHAT_IDS là số chat riêng từ update, local đã lưu đúng;
không đổi ID theo token. Các cấu hình cá nhân/secret/dataset không nằm trong commit.

**Trade-off và phản biện:** graph request-scoped tránh lộ history nhưng không phát hiện mạng
lưới liên case; OCR tái dùng nhanh nhưng chỉ 3 brand và có thể sai/false positive; redirect
root-only giữ riêng tư nhưng bỏ phần lớn link rút gọn/path và HEAD có thể khác trình duyệt.
Docker bridge chỉ isolation process/filesystem kèm validation, chưa firewall/VM hoặc public hardening.

- Vì sao nối cùng domain chưa phải nhóm lừa đảo? PSL chỉ cho thấy quan hệ tên miền; host chung có nhiều tenant.
- Ảnh có logo ngân hàng đã xác nhận thật chưa? Chưa: chỉ chữ OCR, logo_authenticity luôn UNVERIFIED.
- Worker lỗi có làm detector ngừng không? Không: điều tra opt-in tách riêng, ML/rules vẫn local; UI báo trạng thái lỗi.

**Git:** implementation và merge đã push tới `7325e94`; remote main đã được đối chiếu
trùng HEAD ở mốc đó. Dữ liệu untracked `backend/architecture-integration/nkhang/data/` giữ nguyên.

---

## Checkpoint hiện hành — sửa OCR/runtime và kiểm chạy thật

Ngày 12/12/2026 (giờ Việt Nam), baseline `3172bc5`. Manager/Writer báo cáo;
**không phải Gatekeeper PASS**. Nghĩa tiếp quản Assistant theo user giao; không sửa
Job/Voice/app native. Các checkpoint dưới đây là lịch sử.

Implementation `4d3c2fa`; merge `1104676` nhận Job/app mới và giải conflict API bằng
cách giữ cả OCR gap và posting_note. Merge `aabd4b9` nhận tiếp `5aec4ad`/`afd3c65`,
không conflict. Source Job/app/dependency lấy nguyên commit owner, không tự viết lại.

- **N-SA01 DONE trong phạm vi nội dung:** hóa đơn/biên lai có nhận xét rõ, UNKNOWN
  hiện “Chứng từ cần đối chiếu”. Hai cờ tiền/ảnh luôn UNVERIFIED; không xác minh ngân
  hàng, hóa đơn thuế hoặc phát hiện chỉnh sửa pixel.
- **N-SA02 DONE hồi quy OCR:** hiển thị nguyên nhân/hành động khi tắt OCR, thiếu
  provider, timeout, hết budget, ảnh mờ/đọc một phần. Giữ typed error và hard OTP từ
  caption. Reviewer phát hiện catalog OTP che lý do ảnh; đã sửa và có regression
  xác nhận dòng này ngoài details. Không đổi contract/risk policy.
- **Runtime VERIFIED:** dừng backend cũ PID10944 (OCR tắt), khởi động lại để nạp env.
  Gemini configured/OCR enabled đã kiểm thêm bằng các lượt HTTP thật, không chỉ
  health. Env/example cùng tên biến; template giữ mock/media false, local bật thật.
  Bốn key cấu hình; chưa kiểm cạn quota/reset live từng key.
- **Docker VERIFIED hiện hữu:** PostgreSQL17.12 loopback5432, migration
  `0001_analysis_metadata`, 127 case trước smoke. Container tạo ngoài Compose nên
  Compose báo trùng tên; giữ nguyên container/volume/data. README tách máy cũ và
  fresh-install; không xóa/cài lại database. Snapshot chỉ đọc sau smoke: 135 case,
  154 signal, 150 module_execution; dashboard private đã refresh.
- **Telegram VERIFIED live trong chat riêng:** sửa token từ nhầm biến allowlist về TELEGRAM_BOT_TOKEN;
  getMe HTTP200 đúng @shipcode_sentinel_bot. Nonce của Nghĩa xác minh chat riêng,
  lưu allowlist ID số. Text qua backend thật và reply đã giao. Ảnh user gửi qua bot
  trả DANGEROUS/ANALYZED/REAL, nhận diện transfer_receipt và đã gửi reply thành công.
  Không suy ra ảnh giả hoặc xác minh tiền vào từ kết quả này. Token cần thay do giá trị đã xuất hiện ở output chẩn đoán khi nằm
  nhầm trường ID; không lặp giá trị trong tài liệu.

| Kiểm tra mới | Kết quả quan sát | Giới hạn |
| --- | --- | --- |
| Scoped backend sau merge1104676: Phishing/Job/Assistant/provider/database/bot/tests | **1.743 passed +198 subtests**, 84,56s, exit0; gồm 9 PostgreSQL tests thật | Không gồm toàn repo Voice/worker/native; 1 warning Starlette/httpx |
| Sau mergeaabd4b9: posting/HTTP Job/HTTP ảnh/visual contract | **96 passed**, 6,67s, exit0 | Fake external services; 2 warnings Starlette/httpx và optional PySocks, không cài dependency thêm để che warning |
| Scoped backend trước merge mới | 1.734 passed +198 subtests, 82,68s | Bằng chứng trước thay đổi Job của team, không thay thế lượt sau merge |
| Lượt đầu full scope | 1 failed,1.733 passed +198 subtests | Fixture cũ truyền None thay Request; QA cập nhật state giả, giữ assertion; rerun xanh |
| CUSTOM qa-tester | HTTP43 passed,5,17s; visual fixture12 passed,2,45s | Fake provider/offline; không đo OCR accuracy |
| Web/extension | **66 web tests**, TypeScript/Vite build, **8 extension tests** đạt | Điện thoại/Chrome profile của user vẫn cần tự thử |
| Gemini + HTTP + PostgreSQL thật | **4/4 synthetic đạt**: phòng tránh SAFE, receipt ép giao hàng SUSPICIOUS, invoice UNKNOWN, ảnh mờ UNKNOWN | Model gemini-3-flash-preview; không accuracy/SLA |
| Chrome thật + backend Gemini | Hai ảnh receipt/unreadable POST200; thông báo nhìn thấy, desktop1440/mobile390 không tràn | Mobile emulation, chưa camera điện thoại |
| Telegram thật | getMe đúng bot; text và ảnh private đi qua backend REAL, reply gửi thành công | Không lưu ảnh/nội dung/ID chat; chưa kiểm quota cạn hoặc group/public |
| Lint/type/config | Ruff source/tests, API mypy, diff check, compose config exit0 | Phạm vi file thay đổi |

Lệnh từ backend: `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q app/modules/phishing app/modules/job_scam app/modules/scam_assistant app/services/ai_provider/test_provider.py app/database app/bots tests`.
DB thật cần `PHISHING_TEST_DATABASE_URL` nạp kín từ DATABASE_URL local; suite tắt
external key trong process. Không in DSN, không lấy mock làm bằng chứng DB.

Write-set: API analysis, HTTP/visual tests, web ResultCard/apiResponse tests,
env.example, README, Assistant INTEGRATION và status này. GUIDE/HANDOFF/report vẫn
ignored; dữ liệu untracked của NK giữ nguyên. Không thêm dependency/schema/source
file. Root tích hợp; CUSTOM qa-tester chỉ test, CUSTOM reviewer chỉ đọc. Không spawn
mới/TOML/fallback. Skills đọc thủ công: repo-file-lifecycle, guarded-data,
test-evidence, frontend-design; reviewer threat-check. Auto-trigger NOT VERIFIED.

Nắm để báo cáo: OCR đọc chữ → detector tìm dấu hiệu → server giữ risk → DB lưu
metadata che → UI/bot hiển thị. UNKNOWN không an toàn; ảnh biên lai không chứng minh
tiền vào. Còn camera điện thoại, chất lượng dữ liệu thực và
production/HTTPS cần manual; Voice thuộc owner riêng. Chi tiết chạy tại README và
GUIDE private. Chưa tuyên bố đóng toàn bộ backend hoặc nghiệm thu Voice.

---

## Đợt mới nhất — tiếp quản Assistant/OCR, biên lai và Telegram

Ngày 12/12/2026, giờ Việt Nam. User giao Nghĩa nhận phần Assistant/OCR còn thiếu của Nguyên Khang; Khang chuyển sang DeepVoice. Baseline `6087b32`; implementation `f1483d0`; merge `9607cc4` đã nhận Job mới `09da70b` và bàn giao Voice `96160fb`. Không sửa source Job/Voice của đồng đội. Báo cáo Writer/Manager, **không phải Gatekeeper PASS**.

### 1. Giá trị và phạm vi

| Task đợt tiếp quản | Trạng thái | Hành vi/giới hạn |
| --- | --- | --- |
| N-SA01 — Biên lai/hóa đơn | VERIFIED nội dung/API/web; không phải xác thực ảnh | Nhận marker + ít nhất 2 nhãn; chỉ trả tên nhãn. `settlement` và `image_authenticity` luôn UNVERIFIED. Không trả SAFE cho chứng từ; yêu cầu đối chiếu ngân hàng/đơn vị phát hành. OCR lỗi giữ incomplete. |
| N-SA02 — Rule/nguồn Việt Nam và privacy | VERIFIED component; chưa có benchmark thực tế | Catalog 12 rule/8 nguồn, gồm 4 nguồn Việt Nam + 4 FTC. Sửa phủ định phối hợp hành động; giữ trường hợp đe dọa. Che labelled secret/URL kể cả không scheme, sửa projection/grounding fullwidth và ký tự vô hình. |
| N-SA03 — Telegram | VERIFIED adapter/mock; live NOT TESTED | Private allowlist, text/ảnh, rate limit 5/phút/chat, tuần tự, backend loopback. Không thêm SDK/dependency. Chưa có token bot; không khẳng định chạy thật. |

### 2. File và luồng

- `scam_assistant/receipt.py` nhận diện nhãn chứng từ offline; `rules.py`/`knowledge.json`/`SOURCES.md` giữ rule và nguồn. Không thêm xác minh ngân hàng/forensic ảnh.
- `services/preprocessing/text.py`, `ai_provider/provider.py`, `scam_assistant/{integration,evidence}.py` thống nhất projection trước AI/grounding và che secret/URL; Phishing nhận thêm URL không scheme từ text/OCR bằng PSL offline, không DNS/fetch.
- `api/analysis.py`, `schemas/http.py`, `docs/api.md` thêm optional `receipt_assessment`; không đổi shared ModuleResult/DB schema. Frontend `ResultCard.tsx`/types/response validator dùng card ngắn có animation, chi tiết đóng sẵn; không để client sửa risk.
- `app/bots/telegram.py` là transport gọi API chung; tests riêng `test_telegram.py` và receipt tests có trách nhiệm độc lập. Các test file hiện có được mở rộng tại chỗ. Chỉ 4 file product/test mới, không dựng backend/provider/DB thứ hai.

Text hoặc ảnh → validate/QR local → OCR một lần khi được phép → Assistant cùng Job/Phishing theo routing → schema/quote/phủ định → fusion → receipt guard → public privacy → metadata transaction → web/bot. Gemini lỗi vẫn giữ rule và coverage thiếu; không tự chuyển mock. Nhận diện chứng từ chỉ dựa nội dung vì chưa có nguồn xác nhận tiền vào/ảnh chỉnh sửa.

### 3. Kiểm chứng cuối

Tại `backend/`, `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q app/modules/phishing app/modules/job_scam app/modules/scam_assistant app/services/ai_provider/test_provider.py app/database app/bots tests`. DSN PostgreSQL local được nạp kín từ `.env` vào `PHISHING_TEST_DATABASE_URL`; API keys bị đặt rỗng trong process test, provider mock và external media tắt. Không in DSN/key.

| Layer | Kết quả thực quan sát |
| --- | --- |
| Backend sau merge `9607cc4` | **1.726 passed +198 subtests, 77,44 giây, exit 0**, gồm 9 PostgreSQL tests thật; 1 deprecation warning Starlette/httpx. Không gồm optional Voice suite. |
| Regression Unicode qua actual provider + fake SDK | ASCII/fullwidth/zero-width đều SUCCEEDED, contributor model, 1 call, không URL/secret. File provider: **62 passed +59 subtests**, 13,83 giây. |
| Ruff/type | Ruff 17 file Python đổi đạt; mypy 7 runtime files `--follow-imports=silent --no-incremental` đạt; diff check đạt. Không tuyên bố toàn repo type-clean. |
| Web | `npm test -- --run`: **63 passed**; `npm run build` đạt trong đợt này trước merge backend-only. |
| Chrome thật, sau restart source merge | Ba tab POST 200; receipt UNKNOWN/UNVERIFIED, animation fade-in, details đóng/mở đúng; desktop 1440/mobile 390 không tràn. URL hover/chạm/keyboard/reduced-motion và benchmark đóng sẵn vẫn đạt. Voice chỉ hiện MODEL_ENV_UNAVAILABLE, không chạy model. |
| Gemini thật qua shared HTTP, database tắt | 4/4 ca synthetic đạt kỳ vọng, 5 attempts: lời phòng tránh SAFE/ANALYZED (11.050 ms); xin OTP DANGEROUS/PARTIAL (9.677 ms); ảnh biên lai SUSPICIOUS/ANALYZED, UNVERIFIED (19.280 ms/2 attempts); ảnh mờ UNKNOWN/NEED_REVIEW (3.292 ms). Không phải accuracy/SLA. Live này trước sửa projection Unicode cuối; bản sửa có regression fake-SDK, không lặp live không cần thiết. |
| Rule evaluator hiện tại | 44 mẫu tự tạo: TP20/FP2/FN2/TN20; signal precision/recall 90,91%. Giữ 4 challenge sai, không tune nhãn/test cho đẹp; không phải held-out hoặc accuracy của Gemini/ảnh. |

Lượt backend đầu có 1 failure/1.663 passed: fixture provenance cũ không có `modules_run`, gây KeyError khi thêm receipt guard. Sửa guard chỉ xét module có mặt, giữ validation schema cuối; 61 focused tests và toàn suite sau merge ở trên đã đạt. Reviewer xác nhận lỗi fullwidth trước bản sửa; QA xác minh regression sau sửa. Không xóa assertion/skip test để xanh.

Đồng bộ release: merge `c949e56` nhận app mới `e014bab` của Khang, không conflict. Thay đổi mới chỉ thuộc `frontend/app/`, giữ nguyên backend/web đã kiểm ở trên. Health backend và web vẫn HTTP 200. Máy này chưa có `frontend/app/node_modules`, chưa chạy lại Expo/native; kết quả trong `frontend/app/VERIFICATION.md` là bằng chứng owner, không phải test Manager vừa chạy.

### 4. Cách tự test và phần cần bạn làm

Mở `http://127.0.0.1:5173/#/message`; thử tin xin OTP, lời khuyên không gửi OTP, chứng từ có Số tiền/Mã giao dịch/Ngân hàng, thêm câu thúc giao hàng, ảnh mờ và text có URL không scheme. Nhận diện biên lai không chứng minh tiền vào. Hướng dẫn từng bước/API PowerShell/ảnh synthetic nằm trong GUIDE riêng local; hướng dẫn team tại [Assistant integration](../../app/modules/scam_assistant/INTEGRATION.md).

Telegram: tạo `/newbot` với BotFather, chỉ lưu token vào root `.env`; mở private chat gửi `/start`, từ `backend/` chạy `.venv/Scripts/python.exe -B -m app.bots.telegram --discover-chat`, ghi ID vào `TELEGRAM_ALLOWED_CHAT_IDS`, rồi chạy cùng module với `--run`. Backend phải đang chạy. Không gửi token qua chat/commit. Mặc định CLI chỉ help; `--help` đã chạy exit 0, không gọi Telegram.

`.env` dev giữ mock/external media false. Muốn OCR thật cần Gemini key/model hợp lệ và ALLOW_EXTERNAL_MEDIA=true rồi restart, chỉ gửi ảnh được phép. Phone camera/Telegram live/deployment vẫn NOT TESTED; chưa có xác thực hóa đơn/biên lai hoặc dữ liệu thực đủ để đo chất lượng. Optional Voice Windows vẫn có blocker `resource`/Unix APIs; không sửa scope Voice trong đợt này.

### 5. DeepVoice, agents và kiến thức

Đã đọc bàn giao Khang `voice_scam/TIN_NHAN_GUI_NGHIA.md`. Nghiên cứu read-only đề xuất VieNeu-TTS v3 Turbo (Apache-2.0 code/weights theo tác giả) cho fixture giọng Việt có consent; F5 Vietnamese làm lựa chọn đối chiếu với license weights phi thương mại. Chưa tải/cài/chạy TTS, chưa sửa Voice. Cần thống nhất writer với Khang, reference giọng được đồng ý và split speaker/generator trước khi đánh giá. AASIST-L pilot bỏ sót 39/44 spoof: giữ authenticity UNKNOWN, không nói đã xác thực giọng Việt.

Agents thật: `/root/model_extension_eval` CUSTOM dev-logic (rules/bot rồi 2 docs), `/root/ocr_route_qa` CUSTOM qa-tester (test-only và chạy), `/root/release_security_review` CUSTOM reviewer (read-only diff và nghiên cứu nguồn). Root ghi API/receipt/privacy/UI và kiểm tích hợp/live/browser. Không spawn thêm agent hoặc sửa TOML; task path là ID runtime có thể đối chiếu, không có numerical ID xác minh. Backend-architect/dev-api không gọi mới: NOT VERIFIED trong đợt này; không có BUILT-IN FALLBACK mới. Skills đọc thủ công: repo-file-lifecycle, hackathon-guarded-data, hackathon-test-evidence, hackathon-threat-check; auto-trigger NOT VERIFIED.

- **OCR có bắt ảnh biên lai giả không?** Chỉ đọc chữ và cảnh báo dấu hiệu nội dung; không chứng minh ảnh bị sửa hoặc giao dịch thật.
- **Có nguồn Việt Nam là đúng mọi trường hợp không?** Không; nguồn giải thích cơ sở cảnh báo, còn ngữ cảnh/FP/FN và 4 challenge sai đã ghi rõ.
- **Vì sao Gemini quote đúng vẫn từng lỗi?** Hai bước privacy chuẩn hóa khác nhau; đã thống nhất canonical projection trước gửi và giữ grounding chặt.

---

Các mục bên dưới là lịch sử các đợt Phishing/UI trước khi tiếp quản Assistant; không dùng số cũ thay bằng chứng đợt mới nhất.

Cập nhật 12/12/2026, múi giờ Việt Nam. Repo `D:/hackathon`, `main`, baseline đợt hiện tại `d47bba7` đã có Job mới của Long và Voice AASIST-L của Nguyên Khang. Đợt này hoàn thiện URL animation, benchmark thu gọn, kiểm OCR dual-routing và mở lại tab Voice. Manager báo SHA sau push và đối chiếu remote; báo cáo này không phải Gatekeeper PASS.

## Nghiệm thu đợt URL animation / model details / Voice UI

- Web Phishing rút gọn: URL gạch chân + animation tách scheme/subdomain/registrable domain/port theo PSL offline, hỗ trợ hover/chạm/focus và reduced motion. Không hiển thị lại path/query/userinfo. Ba dòng bằng chứng ML/rule/TI; benchmark/matrix/21 features nằm trong **Chi tiết mô hình**, đóng mặc định.
- `phishing/evaluation.json` là aggregate công khai, gắn model ID; thiếu report/model khác thì không hiển thị benchmark cũ. Không chứa URL mẫu, dataset hoặc weights. Đây là file sản phẩm mới duy nhất; UI dùng lại component hiện có.
- Ảnh OCR complete/partial có URL → Scam Assistant + Phishing, dùng context/budget chung; ML âm không hạ hard rule OTP. Kiểm privacy/cleanup/error bằng fake OCR/SDK, không nhận là đo OCR accuracy live.
- Mở lại tab Giọng nói WAV/MP3, opt-in Gemini mặc định tắt; giữ backend Voice mới của Nguyên Khang, không phục hồi source TK đã xóa. HTTP thật trên Windows trả NEED_REVIEW/MODEL_ENV_UNAVAILABLE, UI hiển thị đúng. Model Voice chưa chạy: thiếu optional worker/weights và còn Unix API trong local.py; benchmark Voice lỗi import `resource`. Không kết luận giọng thật/giả hoặc chất lượng tiếng Việt.

| Kiểm tra đợt hiện tại | Kết quả quan sát |
| --- | --- |
| Backend scoped: cùng target Phishing/Job/Assistant/provider/database/tests ở bảng lệnh bên dưới; DSN local nạp kín vào PHISHING_TEST_DATABASE_URL, key TI tắt trong process | **1.611 passed +154 subtests, 66,47 giây, exit 0**; có 9 PostgreSQL tests thật; 1 Starlette/httpx deprecation warning. Không gồm optional Voice suite. |
| Focused HTTP/visual contract, gồm 5 OCR dual-route cases mới | **54 passed**, exit 0; OCR/model/TI được mock theo fixture. |
| Web `npm test`; `npm run build` | **61 passed**; TypeScript + Vite build exit 0. |
| Extension `node --test frontend/extension/contract.test.mjs` | **8 passed**, exit 0. |
| Ruff 4 file Python thay đổi; mypy presentation.py/phishing_pipeline.py | Không lỗi, exit 0. |
| Chrome headless HTTP thật | Tin nhắn, Job, URL và Voice HTTP 200; mixed modules giữ evidence, Unicode/Punycode/camera hiển thị. Hover dịch URL -5px + nhãn hiện; Tab/Shift+Tab focus-visible, chạm và reduced motion đạt. Benchmark đóng mặc định, selector đổi matrix. Desktop 1440/mobile 390px không tràn. Voice trả lỗi môi trường, không chạy model. |

`GUIDE.md` riêng tại root đã được `.git/info/exclude` loại khỏi Git; có 21 features, học công nghệ/metrics, checklist test và bài thuyết trình. Rà lifecycle giữ dataset, model RF và LR baseline vì còn consumer/benchmark; không xóa dữ liệu để làm repo gọn. Log/screenshot/dashboard/model và handoff cá nhân vẫn ignored. Chưa test camera/Expo Go trên điện thoại thật, live OCR sau bản mới hoặc external temporal ML. Các số liệu lịch sử bên dưới không thay kết quả đợt hiện tại.

Reviewer custom đọc độc lập final diff: chưa phát hiện blocker mới được xác nhận; chạy riêng assertion trong RAM cho 7 URL boundary và 4 ma trận, exit 0, không network. Không chạy lại thay suite Manager và không phải verdict Gatekeeper. Voice Windows vẫn BLOCKED theo baseline.

Đồng bộ cuối: merge app/recovery `dd7b964` và benchmark Voice `dea1f7d` tại `785f135`, không conflict; giữ nguyên phần team. Sau merge, chạy lại hai file HTTP/visual contract: **54 passed trong 3,48 giây, exit 0**. Phần được gộp không đổi runtime Phishing/web. Pilot Voice của owner tại `backend/app/modules/voice_scam/VSASV_PILOT.md`: raw bắt 5/44 spoof, bỏ sót 39/44; đây là số owner báo trên Mac, Manager chưa đo độc lập. AASIST-L hiện chưa đạt để kết luận giọng Việt thật/giả; giữ UNKNOWN, không triển khai ngưỡng từ pilot.

Sau kiểm thử đã merge thêm tài liệu Job của Long và app Expo của Khang tới `e6e6df3` (merge `e9b248f`); không thay backend/web runtime đã kiểm. `frontend/app/` giữ nguyên từ team, đã đọc luồng QR/ảnh → API chung và thấy nút **Chụp mã QR**. Kết quả test app trong `frontend/app/VERIFICATION.md` do owner báo, Manager chưa cài dependency/chạy native app trên máy này; camera điện thoại thật vẫn NOT TESTED.

## 1. Giá trị và trạng thái task

| Task | Trạng thái đợt này | Bằng chứng và giới hạn |
| --- | --- | --- |
| N-01 — Provider/Gemini | VERIFIED component; explanation live | Giữ pool key/rotation/cooldown, budget/deadline gồm retry. Gemini chỉ chọn câu từ catalog bằng chứng do server tạo, schema enum và membership check chặn câu ngoài catalog; không đổi risk. Live synthetic: 1 attempt, 9862 ms. OCR/Job/Assistant live sau mọi thay đổi hiện tại chưa được kiểm lại. |
| N-02 — URL/rules/QR | VERIFIED component/API/web; camera phone NOT TESTED | Bổ sung heuristic Unicode mixed-script/all-confusable, annotation URL theo bằng chứng và highlight trên web/extension. Nút camera màu cam mở luồng chụp/chọn QR; QR giải mã local, không dùng Gemini OCR. Camera điện thoại vật lý chưa thử. |
| Core 03 — ML | VERIFIED local RF; không phải chứng minh chất lượng production | Random Forest 64 cây thay LR mặc định sau so sánh validation. Artifact JSON an toàn, CPU, không tải Hugging Face/LLM, không dùng Modal. Chi tiết metrics ở mục 4. |
| Core 04 — Threat Intelligence | VERIFIED adapter + live NO_MATCH | Safe Browsing v5 với key mới: URL công khai `https://example.com/` trả HTTP 200, Protobuf được xử lý, kết quả NO_MATCH. Chưa live một URL có MATCH; fixture/mock không thay bằng chứng đó. NO_MATCH không đồng nghĩa an toàn. |
| N-03 — Database | VERIFIED PostgreSQL local + dashboard CLI; Compose chưa chạy | Repository/migration có nền kiểm thử PostgreSQL thật từ đợt trước. CLI dashboard mới READ ONLY chạy thật, snapshot 25 case / 29 signal / 29 execution. Compose PostgreSQL 17.12 và named volume đã cấu hình; chưa tạo/chạy volume bằng Compose trong đợt này. |
| N-04 — Evaluation | VERIFIED exploratory benchmark nội bộ | Cùng split theo registrable domain, chọn threshold validation; đã đo RF/rules/hybrid, matrix, latency, ghi rõ FP/FN và giới hạn. Không phải lockbox độc lập. |
| Extension — mở rộng được chọn | VERIFIED Load unpacked + API local | Chrome 158 đã load extension ID `hpbadgaeokajffelpbjdjihoeogceaig`, thao tác popup gọi API thật HTTP 200. Không phải đã publish Chrome Web Store hoặc tự chặn trang. |
| Visual/Redirect/ScamGraph | DEFERRED | Ưu tiên extension, URL evidence và camera QR. Không fetch URL tùy ý, không gọi screenshot/OCR là visual phishing chuyên dụng. |

## 2. File và trách nhiệm

- `app/modules/phishing/{rules,features,ml,training,threats,qr,presentation}.py`: URL/PSL offline, Unicode heuristic, features hostname, model JSON, benchmark, TI và annotation. Model/dataset không nằm trong Git.
- `app/services/phishing_pipeline.py`: rules + local ML + TI → risk policy → explanation tùy chọn. `app/services/ai_provider/`: provider chung, pool/budget/schema, không tự chuyển mock khi Gemini lỗi.
- `app/api/analysis.py`, `app/main.py`: adapter HTTP/Origin và entrypoint dùng chung được Manager tích hợp theo task; không dựng backend riêng. Shared contract do Long tiếp tục review trước release.
- `app/database/{models,repository,dashboard}.py`, `migrations/`: metadata-only, transaction và dashboard riêng. `compose.yaml`: PostgreSQL local, cổng loopback và volume `shipcode_sentinal_pgdata`; cần Docker Engine và cấu hình riêng từng máy, Git pull không tự chạy dịch vụ.
- `frontend/web/src/components/{AnalysisForm,PhishingDetails,UrlFindings}.tsx`: nút camera/ảnh và bằng chứng URL. `frontend/extension/`: Manifest V3, popup và test, không cần npm/dependency riêng.

Đường dẫn backend ở trên tính từ `backend/`. Tài liệu cá nhân và `HANDOFF_REPORT.md` được ignore; `status.md` là bản bàn giao chia sẻ. Không commit `.env`, CSV, model, dashboard HTML hoặc credential.

## 3. Luồng input → output và lỗi

URL/QR → validation và QR decoder local nếu cần → rules/Unicode + features/RF + TI theo privacy policy → fusion quyết định risk → Gemini chọn cách diễn đạt từ catalog server → metadata đã che lưu một transaction → web/extension hiển thị annotation, bằng chứng và khuyến nghị. Không mở website đích, không tự điều hướng/resolve URL nghi ngờ.

TI chỉ gửi URL được policy cho phép; URL có path/query/credentials hoặc IP được giữ local. Gemini không nhận raw URL/secret để giải thích, không được tự tạo kết quả blacklist hoặc thay risk. Model, TI, Gemini không khả dụng được thể hiện thành limitation/stage status, không giả SAFE. Core local vẫn hoạt động khi external API lỗi. Xác suất model chưa hiệu chuẩn; `risk_score` vẫn null.

Unicode hiện phát hiện một số mixed-script/lookalike/punycode, chưa đầy đủ UTS #39 và chưa chứng minh giả mạo thương hiệu. Màu/gạch chân đi cùng nhãn và giải thích, không chỉ dùng màu để báo nguy cơ.

## 4. Quyết định ML và Evaluation

Nguồn UCI PhiUSIIL 2024, CC BY 4.0, creators Arvind Prasad và Shalini Chandra. Nhãn gốc `1=legitimate`, `0=phishing`; runtime đảo thành `1=phishing`. CSV SHA-256 `a236549cd369cd80bd478ff8e1779cbf44c58d5c3f79f7a51a1adbed7d06d1c6`. Chỉ dùng URL/label; không dùng feature HTML/precomputed. LegitPhish chưa đủ provenance nên không dùng.

Giữ 234.663/235.795 URL sau loại invalid, dedup/conflicting label; train 167.072, validation 33.634, test 33.957. Không overlap registrable domain; test có 29.770 domain chưa gặp trong train/validation. Threshold RF **0,36** chọn bằng F1 validation; F1 validation RF **74,55%**, LR **70,84%**. Không dùng test để chọn threshold.

| Phương pháp | Precision | Recall | F1 | FPR | p95 CPU ấm |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rule medium+ OR hai low | 100,00% | 0,78% | 1,55% | 0,00% | 0,098 ms |
| RF hostname-only | 81,65% | 67,95% | 74,17% | 10,15% | 2,314 ms |
| Hybrid RF OR rule | 81,65% | 67,95% | 74,17% | 10,15% | 2,292 ms |

RF/Hybrid matrix `[[TN,FP],[FN,TP]] = [[18334,2070],[4344,9209]]`; Rule `[[20404,0],[13447,106]]`. LR baseline cùng split: P 81,53%, R 62,55%, F1 70,79%, matrix `[[18484,1920],[5076,8477]]`. RF tăng recall/F1 nhưng FP tăng từ 1.920 lên 2.070; giữ nguyên cả ca lỗi để báo cáo.

RF train 31,70 giây CPU 2 threads; toàn CLI 113,65 giây. JSON `docs-nghia/models/url-random-forest.json` 4.087.470 bytes, ID `url-forest-5ee35dac41990f02`. Cold load + inference 1,35 giây, RSS snapshot Windows tăng 39,3 MiB; chưa phải peak RAM benchmark. Inference stdlib, không cần sklearn tại runtime; JSON có giới hạn cây/node/depth/kích thước, không pickle/joblib/trust_remote_code.

Latency lấy 1.000 mẫu local ấm, không HTTP/network/UI; khác biệt nhỏ ML/Hybrid là biến thiên đo, không phải Hybrid nhanh hơn có ý nghĩa. Hybrid này chưa gồm TI/Gemini và chưa cải thiện phân loại so RF. Test đã tái dùng sau audit v1, kết quả exploratory, không lockbox/temporal/live benchmark nguồn độc lập. Không dùng F1 v1 khoảng 99,48% vì acquisition bias. Host-only bỏ qua path/query, có thể bỏ sót malicious path trên domain lành. Sáu QR URL fixture: RF đúng 2/3 legitimate và 2/3 phishing; không chọn lại mẫu cho đẹp, không suy accuracy từ sáu mẫu.

HF URLBERT candidate `CrabInHoney/urlbert-tiny-v4-phishing-classifier`, revision `fd962a5cd04e20ceed46aa8a6e31a2b40d4c8916`, mới đọc metadata/card/config từ đợt nghiên cứu; chưa tải/chạy hoặc đo A/B. Không tuyên bố RF thắng pretrained. CPU train đủ nhanh nên không thêm GPU/Modal/dependency mô hình lớn.

## 5. Test và bằng chứng thực tế

Kết quả đợt này do writer/Manager chạy, không tự nhận kiểm tra độc lập khi chỉ tổng hợp:

| Layer | Lệnh/bằng chứng | Kết quả quan sát |
| --- | --- | --- |
| ML unit | Tại `backend`: `.venv/Scripts/python.exe -B -m unittest app.modules.phishing.test_ml -v` | 20 tests OK, exit 0; artifact lỗi, float32 split, no-network, contribution |
| ML lint/type | `.venv/Scripts/python.exe -B -m ruff check app/modules/phishing/ml.py app/modules/phishing/training.py app/modules/phishing/test_ml.py`; lệnh mypy cùng 3 file | exit 0; không lỗi |
| Model parity | Training CLI đối chiếu runtime với sklearn 1.000 mẫu; frozen-rule reevaluation JSON batch với runtime | sklearn error ≤1e-12 được assert và exit 0; batch parity 4,44e-16, hai loại evidence riêng |
| Rules/presentation | Manager chạy focused Unicode/annotation tests | 14 passed; không thay benchmark bằng các mẫu synthetic này |
| Dashboard | `python -B -m unittest app.database.test_dashboard -v`, Ruff/mypy; `python -B -m app.database.dashboard` | 5 tests OK sau sửa trình bày số đếm/UUID/thời gian; lint/type exit 0; CLI DB thật exit 0, HTML riêng 7 bảng, đã mở và chụp Chrome. Snapshot 25/29/29 là mốc ban đầu, số hiện tại thay đổi sau smoke. |
| Web | Tại `frontend/web`: `npm test -- --run`; `npm run build` | Manager ghi nhận 51 tests và build thành công |
| Extension | Tại root: `node --test frontend/extension/contract.test.mjs` | 8/8 pass; reviewer chạy độc lập cũng 8/8; Chrome 158 Load unpacked và POST API 200 do Manager xác minh |
| External live | Manager gọi Safe Browsing `example.com` và Gemini evidence synthetic | TI HTTP 200/NO_MATCH/Protobuf; Gemini 1 attempt/9862 ms, catalog hợp lệ, risk giữ nguyên |
| Backend phạm vi tích hợp, sau `069010d` | Tại `backend`: `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q app/modules/phishing app/modules/job_scam app/modules/scam_assistant app/services/ai_provider/test_provider.py app/database tests`; nạp DSN local kín vào `PHISHING_TEST_DATABASE_URL`, xóa key TI trong process test | **1.568 passed +154 subtests, 75,07 giây, exit 0**, gồm 9 tests PostgreSQL thật; 1 deprecation warning Starlette/httpx. |
| Hồi quy sau merge Job/Voice mới | Tại `backend`: `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q app/modules/job_scam/tests/test_wage.py tests/test_http_job.py tests/integration/test_phishing_http.py tests/integration/test_phishing_visual_contract.py` | **114 passed, 4,58 giây, exit 0** tại `9c2a318`; 1 deprecation warning. Ruff cho 5 file thay đổi và mypy `--follow-imports=silent` cho 3 runtime files Job/API đạt. Chrome ba tab POST 200, gạch chân Unicode/camera hiện đúng, không tràn desktop/mobile trước merge Voice-only cuối. |
| Toàn repo, baseline `47bcfa6` | Cùng môi trường DB, mở rộng target `app/modules` để gồm Voice optional | **6 failed, 1.496 passed, 1 skipped +154 subtests, 74,21 giây**. Sáu lỗi Voice trên Windows: `os.O_NOFOLLOW`, process-group Unix và checksum asset với CRLF; diff thư mục Voice rỗng. Không sửa/skip test đồng đội để làm xanh. Chưa chạy lại toàn repo sau `069010d`; suite phạm vi ở dòng trên đã bao gồm code Job mới. |
| Mypy runtime phạm vi đã sửa | Tại `backend`: `.venv/Scripts/python.exe -B -m mypy --follow-imports=silent app/main.py app/api/analysis.py app/schemas/http.py app/services/phishing_pipeline.py app/modules/phishing/presentation.py app/modules/phishing/threats.py app/modules/phishing/ml.py app/modules/phishing/training.py app/database/dashboard.py` | Success, 9 source files, exit 0. Không phải toàn backend type-clean; khi theo import Voice có 2 lỗi Windows `killpg`/`SIGKILL`. Ruff phạm vi sửa và migration đạt; `git diff --check` đạt. |
| Migration và Docker config | Alembic `current`, `check` trên PostgreSQL local; tại root `docker compose config --quiet` | `0001_analysis_metadata (head)`; `No new upgrade operations detected`; Compose config exit 0. Giữ container/volume đang có; chưa thử fresh Compose launch. |

Full suite cũ tại `580f4f3` có 1.458 passed +132 subtests và 9 PostgreSQL integration thật; đây chỉ là baseline lịch sử. Bằng chứng component/live/dashboard/benchmark riêng tại `docs-nghia/evaluation/`. Reviewer custom read-only không xác nhận blocker release trong phạm vi đã đọc; lưu ý response TI hiện bị giới hạn sau khi HTTP client đã buffer body, cần stream giới hạn nếu củng cố thêm. Review không thay Gatekeeper, không chứng minh an toàn tuyệt đối.

**Lỗi baseline mới từ Voice `90b0d58` trên Windows:** chạy `pytest -p no:cacheprovider -q app/modules/voice_scam/tests/test_benchmark.py tests/integration/test_phishing_http.py tests/integration/test_phishing_visual_contract.py` dừng ngay collection với `ModuleNotFoundError: No module named 'resource'` trong `voice_scam/benchmarking/evaluate.py`. Không cài dependency giả hoặc sửa file owner. Sau đó tách suite Job/Phishing như dòng 114 tests ở trên để kiểm riêng phần liên quan. Voice tree khớp nguyên bản `origin/main`; toàn repo hiện chưa xanh trên Windows.

Suite 1.568 tests chạy trước sửa trình bày dashboard cuối; sau đó đã chạy lại 5 tests dashboard cùng Ruff/mypy, tạo lại snapshot và xem Chrome. Sau restart backend đã kiểm lại cả ba tab web và popup extension: HTTP 200, không lỗi JS/tràn giao diện; không gửi URL synthetic ra ngoài. Source Core/UI được chia commit `5adc4e7`, `be64373`; Manager đối chiếu remote sau push, không coi commit local là đã publish.

## 6. Cách tự kiểm, giới hạn và bàn giao

1. Chạy backend/web theo README root; thử URL bình thường, URL IP synthetic và Unicode lookalike; xem highlight/evidence/status, không bấm mở URL nghi ngờ. Kết quả model có thể sai, UNKNOWN/NO_MATCH không đồng nghĩa an toàn.
2. Chrome → `chrome://extensions` → Developer mode → Load unpacked → chọn `frontend/extension`; khởi động API loopback. ID có thể đổi theo đường dẫn/máy; dùng đúng ID Origin server đã cấu hình. Bản này chủ động bấm kiểm tra, không chặn trang, không Store/production HTTPS.
3. Tại `backend`, chạy `.venv/Scripts/python.exe -B -m app.database.dashboard`, mở `docs-nghia/evaluation/dashboard.html` từ root. Đây là snapshot riêng READ ONLY, cần chạy lại để cập nhật; không publish HTML. Bảng metrics/matrix đọc benchmark RF hiện tại.
4. Model máy khác: train/nhận artifact trong team, cấu hình `PHISHING_MODEL_PATH=docs-nghia/models/url-random-forest.json`; không có model → ML unavailable/PARTIAL. Tái train bằng `--algorithm random-forest`; không gửi key/model/CSV ra ngoài team.
5. Compose không tự cài Docker hoặc chạy khi pull. Mỗi máy cần Docker Engine và `.env` riêng; named volume được tạo khi người vận hành chạy Compose. Chưa kiểm chứng Compose launch/volume/rollback hoặc production.

Còn NOT TESTED: phone camera thật, Safe Browsing live MATCH qua adapter, external/temporal ML, Chrome Store/HTTPS/proxy và production vận hành, Gemini OCR/Job/Assistant sau mọi thay đổi mới, nghiệm thu toàn sản phẩm. Voice optional của Nguyên Khang có sáu lỗi suite Windows đã ghi ở trên, cần chuyển owner xử lý; chưa nghiệm thu chất lượng Voice. Long review shared routing/fusion/budget/DB; Nguyên Khang kiểm UX/phone camera và nhận thay đổi frontend trước release. Không dùng prototype history/community/graph làm bằng chứng backend đã có.

## 7. Kiến thức và phản biện

- **Đang dùng model nào, có cần GPU?** RF 64 cây tự train bằng sklearn CPU, khoảng 32 giây fit. Chưa tải trọng số HF; JSON runtime khoảng 3,90 MiB. GPU/Modal chưa có giá trị với bài toán hiện tại.
- **TI và Gemini có quyết định model đúng hay URL chắc chắn an toàn không?** Không. Dataset label dùng benchmark, TI bổ sung nguồn cảnh báo đã biết, Gemini chọn diễn đạt từ catalog server; backend giữ quyền quyết định risk. NO_MATCH/ML negative không phải bảo đảm an toàn.
- **Quét QR và chữ giống nhau xử lý ra sao?** QR giải mã local lấy URL rồi dùng cùng pipeline, không cần Gemini OCR. Unicode có heuristic hữu hạn mixed-script/confusable; chưa bắt mọi kiểu giả chữ hay xác nhận brand impersonation.

Skills thực đọc thủ công theo task: `repo-file-lifecycle`, `frontend-design`, `hackathon-guarded-data`, `hackathon-test-evidence`, `hackathon-threat-check`; nội dung được áp dụng theo write-set. Auto-trigger NOT VERIFIED. Danh sách agent thực tế và phân biệt CUSTOM/BUILT-IN ở HANDOFF cá nhân; không chỉnh TOML/skill runtime trong đợt này.

## Bàn giao DeepVoice UI — 13/12/2026, nhánh long_fix

Theo yêu cầu mới của Nghĩa: hoàn thiện màn upload DeepVoice trước, giữ pipeline Modal
detached đang chạy; **chỉ push long_fix, không push main**. Đã merge origin/long_fix
bằng f327a6f và giữ thay đổi Job của Long. Đợt này không sửa backend runtime/dependency.

- Write-set UI: `AnalysisScreen.tsx`, `AnalysisForm.tsx`, `ResultCard.tsx`,
  `VoiceDetails.tsx`, `index.css`, `apiResponse.test.ts` trong `frontend/web/src/`.
  Tái sử dụng audio preview và client API; thêm dropzone, waveform animation, loading/Hủy,
  Gemini consent tắt mặc định và bỏ consent khi đổi/xóa tệp. Âm thanh và nội dung lời nói
  tách riêng; điểm thô/ngưỡng nằm trong chi tiết thu gọn, không trình bày thành xác suất.
- Tài liệu runtime và demo: `backend/app/modules/voice_scam/README.md`.
  Hướng dẫn cá nhân ở `GUIDE.md` được ignore. Giữ nguyên thay đổi chưa commit của
  `docs/PRESENTATION_OUTLINE.md` và dữ liệu riêng của nkhang.
- `npm test -- --run`: **94 tests / 5 files passed**. `npm run build`: TypeScript + Vite
  thành công; còn cảnh báo bundle trên 500 kB. Không chạy lại toàn backend do không sửa
  backend runtime. Không nhận số backend cũ làm bằng chứng mới.
- Browser Chromium thật qua API loopback: bonafide_01 và voice_conversion_01 trả
  HTTP 200 / REAL / Ishiki Compact / SCORED_PILOT, lần lượt BONAFIDE_LIKE và SPOOF_LIKE,
  khoảng 3 giây mỗi lượt. Đã kiểm loading/Hủy hiện đúng, file sai bị chặn, mặc định không
  external AI, consent reset, chi tiết đóng sẵn, mobile 390 × 844 không tràn, không lỗi JS.
  Ca opt-in chặn network có chủ đích; **Gemini ASR live NOT_TESTED trong đợt UI**.
- Sáu audio có nhãn và SHA-256 đã kiểm ở `docs-nghia/voice-data/demo/`, không commit.
  Lấy theo sample ID trong pilot evaluation development, không lọc theo điểm; dùng
  demo tích hợp, không coi là accuracy độc lập hoặc final test. Máy mới không có audio
  chỉ nhờ pull source. Bản local vẫn dùng head pilot H100, không giả nhận checkpoint full.
  Bốn file còn lại đã qua HTTP thật, đều 200/REAL/SCORED_PILOT; model báo nhầm
  `bonafide_02.wav` thành SPOOF_LIKE, giữ nguyên mẫu/kết quả để giải thích false positive.
- Modal: batch H100 32, checkpoint/Volume commit mỗi 1.024 dòng đã có trong a5cf709;
  giữ controller `ap-kpDFzGKwBfcsT7J4X72las`. Lúc 02:14 giờ VN, ba worker còn
  PREPARE_DATA, tổng 48.374/65.000 đầu vào (50k gốc + 15k stress), chưa có full_report.
  Nhãn controller PARALLEL_CPU_AND_H100 không phải bằng chứng GPU đã được cấp.
- Skills đọc thủ công và áp dụng: `ui-ux-pro-max`, `frontend-design`,
  `repo-file-lifecycle`, `modal-run-lifecycle`. Không spawn thêm agent trong đợt này.

Demo: mở `http://127.0.0.1:5173/#/voice`, chọn WAV/MP3 2–60 giây, nghe lại rồi kiểm tra;
mở chi tiết để xem score/ngưỡng. Detector tìm dấu hiệu tổng hợp, không cần giọng mẫu
đăng ký và không xác thực danh tính. Muốn tạo clone của thành viên cần bản ghi do chính
người đó cung cấp/đồng ý; đợt này chưa tạo clone hoặc cài thêm TTS.

### Cập nhật giao diện DeepVoice và outline — 13/12/2026

- Rút gọn màn Voice: bỏ phụ đề, badge Thử nghiệm, footer cũ; dùng “giả giọng”.
  Kết quả chính nằm trong một thẻ; mục **Chi tiết kết quả** đóng sẵn, chỉ giữ model,
  phạm vi, điểm/ngưỡng và giới hạn cần hiểu. Không đổ log CPU/thời gian xử lý lên UI.
- Checkbox ghi rõ **Gửi bản ghi tới Gemini để phân tích nội dung**, tắt mặc định.
  Không hiện khuyến nghị nội dung hoặc khối transcript trống khi chỉ kiểm âm thanh.
  Nếu đã yêu cầu ASR nhưng không nhận được lời nói, báo ngắn gọn và giữ kết quả âm học.
- `docs/PRESENTATION_OUTLINE.md`: giữ các chỉnh sửa outline đang có, bổ sung kịch bản
  video quay màn hình theo UI mới; benchmark Ishiki vẫn là pilot (F1 85,40%,
  AUC 0,9319, VC recall 99,29%, FPR 14,50%). Không tự thêm kết quả full 50k.
- Kiểm chứng mới: `npm test -- --run` **96/96**, `npm run build` exit 0
  (còn cảnh báo bundle >500 kB); `git diff --check` đạt. Chromium upload thật hai mẫu
  `bonafide_01.wav` và `voice_conversion_01.wav` đều HTTP 200/REAL/SCORED_PILOT,
  lần lượt BONAFIDE_LIKE và SPOOF_LIKE. Kiểm mở/đóng chi tiết, không khuyến nghị mặc định,
  màn 390 px không tràn; ca bonafide không có lỗi JavaScript. Gemini ASR live chưa test lại.
- Skills đọc thủ công: `frontend-design`, `ui-ux-pro-max` (tra UX progressive disclosure),
  `repo-file-lifecycle`. Chỉ sửa file hiện có, không thêm dependency hoặc chạy lại training.
  Push đợt này vào remote **Long_fix**, không main; không stage audio/model/dữ liệu nkhang.

### Bàn giao demo portable cho máy Trung Khang — 13/12/2026

- Source mới: `backend/demo_bundle.py` (stdlib; build ZIP theo allowlist, manifest
  SHA-256 từng file, kiểm hash deployment/audio, verify ZIP và file đã giải nén).
  Không đọc `.env`, không gói profile/cache/DB, không copy venv hoặc node_modules.
  `.env.example` phải để trống key/mật khẩu trước khi dùng làm mẫu đóng gói.
- `docs/DEMO_GUIDE.md`: cài Windows, cấu hình riêng, đường dẫn artifact, kịch bản demo
  các chức năng trong PRESENTATION_OUTLINE, extension Load unpacked, Telegram một
  poller, PostgreSQL mới và prompt merge vào cấu trúc repo của Khang. README Voice
  trỏ đến guide chung, cập nhật nhãn UI và số test đã chạy; không tạo guide trùng.
- ZIP riêng ở `docs-nghia/demo-handoff/shipcode-demo-artifacts.zip`, khoảng 332 MB
  (decimal), gồm 26 payload file + manifest. Hash cuối trong `.zip.sha256`, metadata
  trong `bundle_manifest.json`. Backbone Compact + **head pilot đã học và threshold**,
  model URL RF, 6 audio có provenance/CC-BY-NC-4.0, fixture tự tạo và benchmark.
  Không có dataset huấn luyện 8k/50k, AASIST weights, secret hoặc DB người dùng.
- Snapshot source Git riêng `shipcode-demo-source.zip` cho phép chạy trong thư mục
  mới nếu merge chưa kịp; không chứa `.git`, dependency cài sẵn hay artifact private.
  Dùng source từ commit đã bàn giao, không giải nén đè cấu trúc repo mới của Khang.
- Kiểm chứng thực tế từ `backend/`:
  `.venv/Scripts/python.exe -B -m pytest app/modules/voice_scam/tests tests/test_http.py tests/test_http_job.py -q`
  → **374 passed, 5 skipped**, 75,24 giây. Hai skip thiếu quyền tạo symlink Windows;
  ba skip thiếu NumPy/training trong backend venv. Không coi test skip là PASS.
- Worker riêng xác minh Torch **2.11.0+cpu**, NumPy **2.5.5**, safetensors **0.8.0**.
  Giải nén sang `docs-nghia/demo-handoff/portable-check/`, kiểm đủ hash, đặt lại ba
  đường dẫn Ishiki tới bản giải nén và gửi 6 audio qua TestClient HTTP thật, không mock
  acoustic/decoder: đều **200/REAL/Ishiki Compact/SCORED_PILOT**; 3 VC đều SPOOF_LIKE,
  bonafide_01/03 BONAFIDE_LIKE, bonafide_02 false positive giữ nguyên. `local_only`, không
  provider external; silence trả SILENT_OR_TOO_QUIET, bytes giả WAV bị từ chối.
  Report riêng: `docs-nghia/demo-handoff/portable-smoke-results.json`.
- ZIP kiểm đúng hash/size/inventory; negative checks từ chối traversal, duplicate entry,
  digest sai và entry dư. `ruff check demo_bundle.py` đạt. Frontend `npm test -- --run`
  **96/96**, `npm run build` đạt (cảnh báo bundle >500 kB); extension `node --test
  frontend/extension/contract.test.mjs` **8/8**. AI Defense demo in-process chạy thật
  với dữ liệu tổng hợp: BLOCK/REDACT/FLAG, approve/reject/replay/409 và log đúng luồng.
- **NOT TESTED trong đợt này:** máy Khang thực tế, GPU/full50k checkpoint mới, live
  Gemini OCR/ASR/Safe Browsing, Telegram poller, DB mới và Expo điện thoại vật lý.
  Không dừng Modal/job hoặc dịch vụ demo đang hoạt động để đóng gói.
- Skills đọc thủ công: `repo-file-lifecycle`, `hackathon-test-evidence`. Không spawn
  agent mới. Chỉ commit source/docs, push remote **Long_fix**, giữ main nguyên vẹn.


### Voice demo scenarios + frontend clarity — 13/12/2026

- Bỏ thông báo lần chạy đầu lặp lại; ghi điểm thô/ngưỡng điểm, không đổi threshold
  Ishiki pilot -0.16770941019058228. Không diễn giải score thành xác suất.
- Sửa UI dùng modules_run/scam_assistant để nhận kết quả nội dung kể cả API không
  trả transcript; giữ thông báo ASR lỗi khi thực sự không có kết quả nội dung.
- `backend/demo_voice.py` tạo 6 kịch bản giả định bằng Gemini TTS Kore, không clone
  danh tính; resume theo hash. Audio/manifest/kết quả API nằm ignored dưới
  `docs-nghia/voice-data/scenarios/`, thêm vào artifact bundle (34 payload file).
- Test thực chạy: frontend 97/97, build đạt (cảnh báo chunk >500 kB); Ishiki local
  26/26. Sáu WAV gọi HTTP local đều 200/SCORED_PILOT/SPOOF_LIKE. Hai lượt external:
  tai nạn SUSPICIOUS/SA_FAMILY_EMERGENCY; mượn tiền UNKNOWN, không hứa cảnh báo.
- Mọi file đều TTS, kể cả control nội dung bình thường; không dùng làm benchmark.
  Máy Khang chưa kiểm thử. Không sửa pipeline training của session khác.


### Push bổ sung + gói voice riêng — 13/12/2026

- User yêu cầu push toàn bộ thay đổi còn lại lên Long_fix. Gồm ba file pipeline
  Ishiki đang có: prefetch đọc audio có giới hạn, recovery chia phần timeout thành
  ba subpart, giữ hai feature cache đã hoàn thành và kiểm hash manifest trước merge.
- Test pipeline thực chạy: 63/63. Backend venv thiếu Modal SDK; dùng Python backend
  cộng site-packages Python 3.12 hệ thống có Modal, không cài dependency hoặc chạy GPU.
  Lượt đầu với backend venv riêng thất bại 28 test vì thiếu modal (35 test đạt).
- ZIP riêng `docs-nghia/demo-handoff/shipcode-voice-scenarios.zip`: 6 WAV + manifest
  + smoke_results + README, kiểm hash audio và CRC ZIP. Không chứa model hoặc secret.
- Không khởi động/hủy job Modal trong đợt đóng gói. Test này không chứng minh remote
  recovery đã chạy end-to-end. Giữ audio/weights/ZIP trong ignore, source push Long_fix.
