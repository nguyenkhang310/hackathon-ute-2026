# Job Scam — Long + Trung Khang / L-03 + TK-J01/02/03

Kiểm tra nội dung tuyển dụng bằng rule + AI, đối chiếu kênh doanh nghiệp và tin tuyển dụng
chính thức. Chạy độc lập bằng CLI hoặc ghép vào backend qua schema chung. Không tạo server,
database hay frontend riêng. Phạm vi adapter độc lập được Long yêu cầu ngày 12/12/2026;
không phải thay thế provider/helper của các module khác.

**Phạm vi đợt hiện tại:** hoàn thiện và thử Job Scam độc lập; chỉ giữ interface để ghép sau.
Startup/API/orchestrator/global Fusion/persistence của hệ thống thuộc đợt tích hợp riêng,
không phải dependency để tiếp tục phát triển hoặc kiểm thử module này.

**Trạng thái:** đã kiểm thử offline và smoke Gemini/OCR thật bằng dữ liệu tự soạn ngày
12/12/2026; chưa benchmark chất lượng hoặc nghiệm thu API/web.
Danh mục hiện chỉ có **FPT và Vietcombank**, ở mức tham chiếu kênh chính thức; chưa tra cứu
đăng ký pháp lý, mã số thuế hoặc xác thực danh tính người tuyển. Doanh nghiệp ngoài danh mục
trả `UNKNOWN`. Không hứa xác minh được mọi doanh nghiệp/tin tuyển dụng.

## Dán link bài tuyển dụng trên web

Tab **Tuyển dụng** có hai cách nhập. **Dán nội dung** nhận chữ hoặc ảnh chụp.
**Dán link** nhận một URL HTTPS đến bài công khai. Backend đọc phần bài đăng và các nút ứng
tuyển bằng [Trafilatura](https://github.com/adbar/trafilatura). Khi phần hiển thị thiếu chữ,
backend thử đọc dữ liệu `JobPosting` nhúng trong trang. Giao diện hiện nguồn đọc trước khi chấm.

- Yêu cầu trả chi phí tuyển dụng hoặc đặt cọc để thực hiện hợp đồng có căn cứ từ Điều 11
  khoản 2 và Điều 17 khoản 2 [Bộ luật Lao động trên Công báo](https://congbao.chinhphu.vn/tai-ve-van-ban-so-125-vbhn-vpqh-46084-58727?format=pdf).
- Yêu cầu bù tiền hoặc thanh toán trước để rút hoa hồng là dấu hiệu theo [cảnh báo Công an Vĩnh Long](https://congan.vinhlong.gov.vn/canh-bao-phuong-thuc-thu-doan-cua-toi-pham/canh-giac-voi-thu-doan-lua-dao-tuyen-cong-tac-vien-online-7497.html).
  Rule kiểm câu yêu cầu chi tiền và mục đích nhận/rút tiền. Câu phủ định và khấu trừ thuế trong
  thu nhập có ca kiểm thử riêng. Mức cảnh báo là căn cứ để dừng và xác minh người tuyển.
- Đường đọc trực tiếp giới hạn 2 MiB, 8 giây, hai chuyển hướng được kiểm tra và 10.000 ký tự nội
  dung. Chỉ kết nối IPv4 công khai đã phân giải, kiểm chứng TLS theo tên miền. Link ứng tuyển
  được trích như dữ liệu để chạy rule.
- Nếu đường trực tiếp lỗi truy cập hoặc thiếu bài, chế độ **Dán link** có thể dùng
  [URL Context](https://aistudio.google.com/docs/url-context) với `gemini-3.5-flash-lite` khi server
  bật Gemini. Chỉ gửi một URL bài công khai, không query. Mỗi lượt có tối đa một lần gọi,
  trần 2.800 token đầu ra. Nội dung Google tải vẫn tính vào token đầu vào. Backend yêu cầu
  Google xác nhận đã đọc đúng URL và đánh dấu đoạn trích Gemini cần đối chiếu bài gốc.
  Trang riêng tư, mạng xã hội và link chưa đọc được có đường chuyển sang dán chữ/ảnh.
- Cả hai đường đọc URL dùng cùng rule local. Cảnh báo có trích đoạn và nguồn tham chiếu khi
  tiêu chí có căn cứ. Phishing kiểm tra link bài riêng. Đối chiếu kênh ứng tuyển trong bài
  dùng danh mục doanh nghiệp hiện có.

**% thiếu thông tin** đếm 5 mục hệ thống tìm được từ bài gồm tên nhà tuyển dụng, mô tả công việc,
địa điểm, lương và cách ứng tuyển. Mỗi mục chưa thấy cộng 20%. Chỉ có link và chưa đọc được bài
thì hiện 100%. Mục có thể bị bỏ sót nếu bài diễn đạt khác mẫu. **Điểm cảnh báo /100** dựa trên
scorecard hiện có, không phải xác suất lừa đảo. Ví dụ tin nêu đủ 5 mục vẫn có thể bị cảnh báo
khi có bằng chứng yêu cầu ứng viên nộp phí. Xác minh nhà tuyển dụng là bước riêng.

EMSCAD trên [job-scam-detector](https://github.com/aaronanish-t/job-scam-detector/blob/main/MODEL_CARD.md)
chủ yếu là tin tiếng Anh ở Mỹ, thu thập 2012–2014. Tham khảo cách ghi lỗi bỏ sót/báo nhầm.
Chưa có số đo model đó trên bẫy tuyển CTV tiếng Việt.

## Long + Trung Khang làm song song

Đọc [plan mục 3.4/8](../../../../plan.md) để nhận file/task đúng writer. Long giữ AI/rule/core/CLI/contract; TK giữ nguồn/verification/privacy/image/fixtures và test tương ứng. Muốn sửa file của nhau phải bàn giao writer trước. Status mỗi người giữ riêng; Voice dừng. Đợt được duyệt thì kiểm tra, commit và push main luôn, không tạo branch riêng; bàn giao SHA đã xác nhận trên remote.

Trung Khang bắt đầu TK-J01 bằng đọc sources.py/verification.py/references.json và chạy `uv run --frozen pytest app/modules/job_scam/tests/test_official_sources.py -q` từ backend/. TK-J02 dùng tests/test_image.py và thêm tests/test_privacy.py. Không ghi kết quả chạy của người khác thành test của mình, không gọi mock là AI thật.

## Chạy tại máy

Từ root repo, PowerShell:

```powershell
cd backend
uv sync --frozen --extra job-media
uv run --frozen python -m app.modules.job_scam --text "Tuyển cộng tác viên. Bạn cần nạp tiền. Sau đó mới nhận nhiệm vụ."
uv run --frozen python -m app.modules.job_scam --input .\tin-tuyen-dung.txt
uv run --frozen python -m app.modules.job_scam --stdin
```

File UTF-8 hoặc stdin tối đa 10.000 ký tự; dùng chúng cho nội dung riêng tư để tránh lưu
nội dung trong lịch sử câu lệnh. Mặc định chỉ rule, không gọi mạng, `RULES_ONLY/PARTIAL`.
Có thể truyền `--company "Tên trong tin" --title "Vị trí trong tin"`; đây vẫn là thông tin
người gửi khai, không phải dữ liệu đã xác minh.

### Bật Gemini

Sao chép `.env.example` ở root repo thành `.env` **nếu chưa có file**, rồi điền
`GEMINI_API_KEY` bằng editor. `.env` được Git ignore; không ghi key vào source/chat.
CLI nạp đúng `.env` ở root, không dò theo thư mục hiện tại, không thay đổi biến môi trường
của process. Biến trong terminal ưu tiên hơn file; không mở rộng `${VARIABLE}` trong file.
Có thể dùng `--env-file PATH` cho file cấu hình riêng của người vận hành.

Model mặc định `gemini-3.5-flash-lite` dựa trên
[danh mục chính thức Google](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite),
kiểm tra 12/12/2026: hỗ trợ text/image và structured output. Có thể đổi `GEMINI_MODEL`;
khả dụng/quota trên tài khoản vẫn cần kiểm tra thật, không tự chuyển model khi lỗi.
Nạp cấu hình bằng [python-dotenv](https://bbc2.github.io/python-dotenv/), chỉ khi CLI thực thi.

Từ `backend/`:

```powershell
uv run --frozen python -m app.modules.job_scam --check-config
uv run --frozen python -m app.modules.job_scam --input .\tin-tuyen-dung.txt --provider gemini --allow-external-ai
uv run --frozen python -m app.modules.job_scam --image .\tin-tuyen-dung.png --provider gemini --allow-external-ai
```

`--check-config` chỉ in model và trạng thái có khóa (exit 0 khi có, exit 2 khi thiếu), không
in khóa hoặc gọi mạng; có khóa chưa chứng minh AI hoạt động. Rule mặc định vẫn offline,
không nạp khóa khi không bật Gemini/nguồn live. Đổi/thiếu file chỉ định hoặc cấu hình sai
trả lỗi an toàn, không in input hay nội dung cấu hình.

Ảnh PNG/JPEG một khung hình, tối đa 10 MiB/20 triệu pixel; kiểm decoder và re-encode bỏ
metadata trước khi gửi. **Nội dung nhìn thấy trong ảnh chưa che PII**; chỉ bật khi được phép
gửi ảnh ra AI. Không đọc được chữ thì lỗi/UNKNOWN, không trả text mẫu. OCR một phần giữ
cảnh báo quan sát được, nhưng coverage=false. Ảnh dùng cùng budget với semantic, tối đa
3 network attempts/case gồm retry. Không có model/key/quyền phù hợp thì typed failure,
không âm thầm dùng mock. `gemini-3.5-flash-lite` đã smoke thật text/ảnh; khả năng khác và
quota dài hạn chưa kiểm chứng, không tự đổi model.

### Đối chiếu nguồn chính thức

```powershell
uv run --frozen python -m app.modules.job_scam --input .\tin-tuyen-dung.txt --verify-live
```

`--verify-live` chỉ đọc HTTPS từ cổng tuyển dụng có trong `references.json`. Nếu có biến
`BRAVE_SEARCH_API_KEY`, tìm thêm tối đa 3 đường dẫn trên đúng host đã đăng ký; search chỉ
là bước tìm nguồn, không lấy snippet làm bằng chứng. Không gửi nguyên tin/contact ra search;
tên công ty/vị trí qua masking vẫn có giới hạn nhận diện PII. Có thể phát sinh phí search.
Không có key search vẫn đọc được các cổng đã đăng ký.

Tối đa 6 requests/8 giây mỗi request, tối đa 4 trang đối chiếu, mỗi trang 512 KB. Không
follow redirect, chạy JavaScript, thu thập hàng loạt hoặc fetch URL ứng tuyển do người dùng
đưa vào. Chỉ lần theo link có nhãn khớp vị trí trên cùng host chính thức. JobPosting JSON-LD
cần khớp tên công ty/vị trí, không hết hạn; so lương chỉ khi hai bên đều rõ VND/tháng.
Trang động/không có JSON-LD/không đọc được/không có kết quả → `UNKNOWN`.

`--catalog PATH` chỉ dành người vận hành để thay danh mục đã review, không expose qua API.
Mỗi profile cần alias, domain chính thức, cổng tuyển dụng, URL nguồn, ngày kiểm tra và phạm
vi bằng chứng. Tham chiếu quá 30 ngày hoặc ngày tương lai → `UNKNOWN`. Kênh đúng không
chứng minh người gửi hay toàn bộ tin đúng; tên vị trí trùng đơn lẻ không đủ coverage.

## Kết quả và chính sách

CLI trả `JobReport`, có facts đã che, `company_check`/`job_check`, URL/ngày/provenance nguồn,
`module_result`, lý do và khuyến nghị. Hai check có `CORROBORATED|MISMATCH|UNKNOWN`:
`CORROBORATED` nghĩa là đối chiếu được trong phạm vi bằng chứng mô tả, không phải chứng
nhận doanh nghiệp/tin thật. CURATED là tham chiếu đã ghi nguồn; LIVE là trang vừa đọc;
MOCK chỉ có trong kiểm thử. Không coi nguồn CURATED là kết quả HTTP vừa thực hiện.

Risk trong báo cáo chỉ thuộc Job Scam; `risk_score=null`. Có hard rule đã được owner review
→ DANGEROUS; cảnh báo khác → SUSPICIOUS; thiếu bước/bằng chứng và không có cảnh báo → UNKNOWN.
SAFE chỉ là “Chưa thấy dấu hiệu rõ ràng” khi semantic/extraction và các check bắt buộc đã đủ,
khớp cả URL bài ứng tuyển với bài chính thức, không có mock. Không bảo đảm an toàn tuyệt đối.
Kết quả match/mismatch nguồn là signal `reputation`, không tự hard hoặc đưa công ty vào blacklist.

Rule hard mặc định **tắt**. `reviewed_hard_rules` chỉ do server/owner cấp sau review,
không nhận từ client/model. Ba code đủ điều kiện review: `JOB_UPFRONT_FEE`,
`JOB_TASK_TOPUP`, `JOB_CREDENTIAL_REQUEST`. Ba code yếu hơn: `JOB_PAYMENT_URGENCY`,
`JOB_CHANNEL_PRESSURE`, `JOB_INCOME_PROMISE`. Lương cao, Gmail/Zalo/Telegram đơn lẻ không
chứng minh lừa đảo. Evidence AI phải khớp text đã che; schema cấm risk/hard/code lạ.

## File và luồng tích hợp

| File | Vai trò |
| --- | --- |
| `rules.py`, `semantic.py`, `detector.py` | Rule có ngữ cảnh; prompt/schema AI; kiểm evidence và ModuleResult |
| `service.py`, `domain.py` | Pipeline ba phần, facts/report, callable tương thích |
| `ai.py` | Gemini async, schema/timeout/retry/budget; không log key/payload |
| `config.py` | Nạp cấu hình CLI cục bộ, ưu tiên shell env, kiểm tra presence không gửi mạng |
| `local.py`, `image.py` | Masking/entities/facts và kiểm ảnh độc lập |
| `sources.py`, `verification.py`, `references.json` | Đọc nguồn có giới hạn, đối chiếu và provenance |
| `__main__.py`, `demo.py`, `fixtures/`, `tests/` | CLI input thật; demo synthetic riêng; regression/offline tests |

```mermaid
flowchart LR
  I[Text hoặc ảnh PNG/JPEG] --> E[Kiểm ảnh và OCR nếu cần]
  I --> T[Text tuyển dụng]
  E --> T
  T --> D[Rule + masking + semantic AI]
  T --> F[Trích facts]
  D --> F
  F --> V[Catalog và đối chiếu nguồn chính thức]
  D --> R[JobReport hoặc ModuleResult chung]
  V --> R
```

```python
from app.modules.job_scam import JobScamModule

# Inject catalog/source_factory do server quản lý; không lấy host/key từ client.
module = JobScamModule()
# Registry chung đăng ký bound method này:
result = await module.analyze(prepared_input, analysis_context)
```

Giữ nguyên `async analyze(PreparedInput, AnalysisContext) -> ModuleResult`. Context/budget,
masker/entities/provider đều dùng được qua injection; một case chia sẻ cùng object budget.
`make_context()` là helper local độc lập; backend có thể truyền context chung thay thế.
`app.modules.job_scam.analyze` cũ vẫn là content-only để tương thích caller hiện có; đăng ký
`JobScamModule(...).analyze` để dùng thêm đối chiếu. `JobReport` là báo cáo local nội bộ,
không thêm field/route vào AnalysisResponse. Module không gọi Phishing/Voice hoặc lưu DB;
URL vẫn cần orchestrator route sang Phishing riêng. HTTP media của cả hệ thống chưa được bật.

## Dữ liệu, giới hạn và tham khảo

15 fixtures trong `fixtures/cases.json` là mẫu tiếng Việt **tự soạn**, nhãn
`PENDING_OWNER_REVIEW`, không có PII thật. Không dùng chúng làm benchmark/accuracy,
không huấn luyện ML/RAG, không tải EMSCAD khi chưa xác minh quyền dữ liệu.
Nguồn nghiên cứu Bộ Công an/FPT/Vietcombank được dẫn trong metadata; không phải blacklist.

Nguồn catalog kiểm tra ngày **12/12/2026**:

- [FPT — cơ hội nghề nghiệp](https://fpt.com/vi/co-hoi-nghe-nghiep): liên kết cổng tuyển dụng;
  phạm vi thương hiệu/tập đoàn, không khẳng định mọi pháp nhân thành viên.
- [Vietcombank — cảnh báo mạo danh tuyển dụng](https://www.vietcombank.com.vn/vi-VN/Trang-thong-tin-dien-tu/Articles/2024/07/25/20240724_QHCC_VCB-Canh-Bao-Giao-Mao-Tuyen-Dung):
  email/kênh tuyển dụng chính thức; không chứng minh người đang gửi tin.

Tham khảo sản phẩm hiện hành: [ScamShield/GovTech](https://www.tech.gov.sg/products-and-services/for-citizens/scam-prevention/scamshield/),
[luồng kiểm tra ScamShield](https://www.scamshield.gov.sg/check-for-scams/how-to-check-for-scams-on-scamshield-app/),
[LinkedIn Job Search Safety Pulse 2026](https://news.linkedin.com/en-us/2026/LinkedIn-Job-Search-Safety-Pulse).
Áp dụng kết hợp nội dung/bằng chứng/nguồn và phân biệt chưa xác minh với scam; chỉ tham khảo
khả năng họ công bố, không suy diễn kiến trúc nội bộ hay nhận mình đạt cùng hiệu quả.

Masking regex chưa che mọi tên/địa chỉ/PII. Raw URL chỉ RAM; báo cáo chỉ giữ origin, email
giữ domain, số điện thoại/tài khoản che số, OTP/password có nhãn được che. DNS kiểm IP công
khai trước HTTP và allowlist host do server quản lý; chưa pin DNS qua transport để loại mọi
rủi ro rebinding. Không nhận catalog/host tùy ý từ client. SSL verification bật, không dùng
proxy từ biến môi trường. Nguồn có thể lỗi, đổi template hoặc chỉ render bằng JavaScript.

## Kiểm tra và phản biện

Từ `backend/`:

```powershell
uv run --frozen --extra job-media pytest app/modules/job_scam/tests tests/integration tests/security/test_no_secrets_in_repo.py -q
uv run --frozen ruff check app/modules/job_scam app/services/context.py
uv run --frozen ruff format --check app/modules/job_scam app/services/context.py
uv run --frozen mypy app/modules/job_scam app/services/context.py
```

Kết quả/lệnh đã chạy và phần chưa nghiệm thu ở status Long. Mocks kiểm contract/failure,
không chứng minh AI/OCR chất lượng thật. Không ghi PASS Gemini khi chỉ test SDK bằng mock.

Smoke thật ngày 12/12/2026 với `gemini-3.5-flash-lite`, tổng **4 attempts/3 case synthetic**:
text yêu cầu nạp tiền/OTP → SUSPICIOUS (1 call); text tuyển dụng kèm lời khuyên không đưa
OTP → UNKNOWN, không signal (1 call); ảnh tự tạo có yêu cầu nạp tiền/OTP → OCR complete và
semantic → SUSPICIOUS (2 calls cùng budget). Cả ba REAL, error_code=null, coverage=false vì
chưa có nguồn công ty/bài đăng tương ứng. Đây là smoke đường chạy, không phải accuracy,
không xác thực tin thật. Không lưu key/prompt/response vào repo; ảnh thử chỉ giữ local ignored.

- **Không cảnh báo có an toàn không?** Thiếu semantic/nguồn thì UNKNOWN/PARTIAL, không SAFE.
- **Công ty thật thì tin thật?** Không; check chỉ rõ kênh/role nào có bằng chứng, chưa xác thực
  người gửi, pháp lý hay toàn bộ nội dung. Không tìm được nguồn cũng chưa chứng minh tin giả.
- **AI làm sai thì sao?** Schema/evidence không hợp lệ bị loại; giữ rule, typed error và coverage
  false. Budget/retry/cancellation có kiểm thử; model thực tế vẫn cần chạy thử riêng.

Adapter gửi JSON Schema có `additionalProperties=false`, tắt tools/automatic continuation;
kiểm lại JSON cục bộ (cấm key trùng, NaN/Infinity, root khác object và output quá 128 KiB).
Kết quả có tool call hoặc generation chưa hoàn tất bị loại. Policy tuyển dụng đặt ở system;
không dùng policy do input cung cấp. Đây là lớp kiểm soát, không chứng minh AI luôn suy luận đúng.
