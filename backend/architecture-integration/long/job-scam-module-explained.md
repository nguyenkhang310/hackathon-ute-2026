# Hiểu và thuyết trình module Job Scam Detection

## Lời thuyết trình đầy đủ (khoảng 4–5 phút, có thể đọc nguyên văn)

> “Chức năng này giúp người tìm việc **nhận ra dấu hiệu đáng ngờ trong một tin tuyển dụng và biết cần kiểm tra gì tiếp theo**. Job Scam Detection là một module trong backend của ShipCODE SENTINAL, không phải mô hình chống lừa đảo do nhóm tự huấn luyện. Người dùng có thể dán chữ, tải ảnh chụp hoặc dán link bài đăng. Web gửi nội dung đến API; backend cố lấy phần chữ cần kiểm tra. Với ảnh, hệ thống kiểm file JPG/PNG rồi dùng Gemini đọc chữ trong ảnh nếu dịch vụ xử lý ảnh được bật. Với link, hệ thống thử đọc nội dung bài công khai. Nếu không đọc được, kết quả sẽ nói rõ là chưa đủ dữ liệu.
>
> Khi đã có chữ, hệ thống **tiền xử lý**: chuẩn hóa cách viết tiếng Việt để dò mẫu, chia tin thành các câu, che một số thông tin nhạy cảm và trích các dữ kiện như tên công ty, kênh liên hệ, mức lương hay mã số thuế. Thuật toán phát hiện chính là các **quy tắc có xét ngữ cảnh**. Nó tìm xem tin có thực sự yêu cầu ứng viên đóng phí để được nhận việc, nạp tiền để làm nhiệm vụ, cung cấp OTP hoặc chuyển sang kênh riêng hay không. Nó kiểm cả câu phủ định và lời cảnh báo, nên câu ‘công ty không thu phí’ không được hiểu thành yêu cầu đóng phí. Với tin dán chữ hoặc ảnh, Gemini có thể đọc thêm ngữ cảnh và xem lại những dấu hiệu rule có thể bắt nhầm khi máy chủ đã cấu hình AI. Mỗi dấu hiệu phải có đoạn chữ trong tin làm bằng chứng; backend kiểm lại đoạn trích do AI trả về.
>
> Sau bước phát hiện, hệ thống chấm theo **bộ 27 tiêu chí và trọng số do nhóm biên soạn**. Khi tin có mức lương, hệ thống có thể so với các mốc tham khảo lưu sẵn; khi có mã số thuế và dịch vụ phản hồi, hệ thống có thể tra qua VietQR. Kênh liên hệ cũng có thể được so với danh mục tham chiếu đang hỗ trợ. Các link luật và cảnh báo trong bộ tiêu chí giúp giải thích lý do, nhưng backend **không tải lại văn bản pháp luật ở mỗi lần kiểm tra**. Nếu tin chứa URL, module Phishing kiểm liên kết riêng trước khi API ghép mức cảnh báo chung.
>
> Có thể hình dung đường đi của một yêu cầu qua đúng các file chính: giao diện `AnalysisScreen.tsx` nhận tin, `analysisClient.ts` gửi tới `/api/v1/analyze`, rồi `api/analysis.py` kiểm đầu vào và chọn cách lấy chữ. `services/analysis.py` gọi `JobScamModule` trong `service.py`; `rules.py` và `detector.py` tạo dấu hiệu kèm bằng chứng, `local.py` trích dữ kiện, còn `scorecard.py` tính điểm theo `criteria_vi.json`. Cuối cùng API ghép kết quả các module và `ResultCard.tsx` cùng `JobDetails.tsx` hiển thị cho người dùng. Nếu ảnh không được phép gửi sang Gemini, ảnh không đọc ra chữ, link không đọc được hoặc AI lỗi, hệ thống nói rõ phần nào chưa kiểm được; nó không tự tạo chữ hay kết luận tin an toàn từ dữ liệu trống.
>
> Tôi xin nói rõ nguồn của kết luận. **Bằng chứng về hành vi** là chính câu trong tin người dùng gửi. **Căn cứ giải thích** là các link luật và cảnh báo đã được nhóm gắn sẵn với tiêu chí. **So sánh mức lương** dùng mốc thống kê và bảng lương tham khảo lưu trong dự án, với ngưỡng chấm do nhóm đặt ra. **Mã số thuế** chỉ được tra khi tin có mã và dịch vụ VietQR phản hồi. Các nguồn này trả lời những câu hỏi khác nhau: có hành vi đáng ngờ hay không, tại sao cần cảnh giác và thông tin tự khai có điểm nào cần đối chiếu. Chúng không tự xác nhận danh tính người đăng hoặc chứng minh một tin tuyển dụng là thật. Điểm Job và mức cảnh báo là công cụ hỗ trợ quyết định kiểm tra tiếp.
>
> Trên màn hình, người dùng thấy **mức cảnh báo, điểm Job từ 0 đến 100, câu chữ gây cảnh báo, phần chưa kiểm được và bước nên tự xác minh**. Tôi sẽ demo bằng những tin **tự soạn**, không phải bài tuyển dụng thật. Trước tiên, tôi dán ca T5 yêu cầu nạp tiền làm nhiệm vụ và gửi OTP. Hệ thống chỉ ra đoạn chữ làm bằng chứng; lần thử đã ghi nhận điểm Job 100 trên 100 và trạng thái còn thiếu một phần kiểm chứng. Sau đó, nếu bot Telegram đang chạy, tôi gửi câu hỏi về phí giữ suất để cho thấy bot dùng cùng API. Cuối cùng, tôi dán ca T1 có câu ‘không thu phí’: lần thử đã ghi nhận không có tín hiệu thu phí và điểm Job 0 trên 100, nhưng vẫn cần tự xác minh bài đăng. Kết quả trình chiếu phải đọc theo phản hồi thực tế của phiên demo; các con số này là kết quả trên mẫu giả lập đã thử trước đó.
>
> Điểm 100 là mức cao trên bộ tiêu chí, **không phải xác suất lừa đảo 100%**; điểm 0 cũng không chứng minh tin thật. Tên công ty, kênh liên hệ hoặc mã số thuế khớp không chứng minh người đăng tuyển là người của công ty. Điều hữu ích nhất là người tìm việc thấy chính xác câu nào cần cảnh giác và được nhắc kiểm tra lại qua kênh tuyển dụng chính thức trước khi chuyển tiền hoặc cung cấp thông tin nhạy cảm.”

**Vị trí file hướng dẫn này, tính từ thư mục gốc repo:** `backend/architecture-integration/long/job-scam-module-explained.md`. File ca thử và kịch bản nhập liệu nằm cạnh nó: [`backend/architecture-integration/long/job-scam-manual-test-cases.md`](job-scam-manual-test-cases.md).

**Sản phẩm:** ShipCODE SENTINAL · **Ngày rà:** 13/12/2026 · **Phạm vi:** giải thích source đang thấy trong checkout `Long_fix`; kết quả T1–T5 là lần thử đã ghi riêng, không phải kết quả chạy lại sau khi sửa tài liệu. Checkout có thay đổi Job/UI chưa commit từ đợt phát triển đã dừng; tài liệu này không coi các thay đổi đó là tính năng đã bàn giao. Tài liệu không thay [API contract](../../../docs/api.md), [quy tắc nhóm](../../../AGENTS.md) hay [kết quả kiểm thử](job-scam-manual-test-cases.md).

## Bản đồ file: tìm ở đâu, dùng để làm gì?

Mọi đường dẫn dưới đây tính từ **thư mục gốc `D:\hackathon-ute-2026`**. `backend/architecture-integration/long/` chỉ chứa tài liệu bàn giao; code chạy thật ở `backend/app/`, giao diện ở `frontend/web/src/`. **Module** là một phần mềm xử lý riêng trong backend, không phải mô hình AI tự huấn luyện. Gemini là mô hình bên ngoài được gọi khi người vận hành bật và cấu hình dịch vụ.

| Đường dẫn file | Vai trò trong đường chạy Web → API |
| --- | --- |
| [`frontend/web/src/components/AnalysisScreen.tsx`](../../../frontend/web/src/components/AnalysisScreen.tsx) | Nhận chữ, ảnh hoặc link ở tab Tuyển dụng; gắn `module_hint=job_scam`. |
| [`frontend/web/src/lib/analysisClient.ts`](../../../frontend/web/src/lib/analysisClient.ts) | Gửi yêu cầu HTTP tới `/api/v1/analyze`; HTTP là cách Web trao đổi dữ liệu với backend. |
| [`backend/app/main.py`](../../app/main.py) | Tạo ứng dụng FastAPI, đăng ký API và cấu hình provider AI/quyền xử lý ảnh. |
| [`backend/app/api/analysis.py`](../../app/api/analysis.py) | Kiểm yêu cầu, chọn nhánh chữ/ảnh/link, gọi Job và Phishing khi cần, rồi ghép mức cảnh báo chung. |
| [`backend/app/services/preprocessing/files.py`](../../app/services/preprocessing/files.py) và [`backend/app/services/preprocessing/image.py`](../../app/services/preprocessing/image.py) | Kiểm file ảnh PNG/JPEG có thể xử lý; nếu được bật, nhờ provider chép chữ nhìn thấy trong ảnh. OCR là bước **ảnh → chữ**, chưa phải kết luận lừa đảo. |
| [`backend/app/services/preprocessing/text.py`](../../app/services/preprocessing/text.py) và [`backend/app/services/preprocessing/privacy.py`](../../app/services/preprocessing/privacy.py) | Tách URL/thực thể và che dữ liệu nhạy cảm ở đường chạy HTTP chung. |
| [`backend/app/services/ai_provider/provider.py`](../../app/services/ai_provider/provider.py) | Adapter Gemini chung được HTTP dùng khi đã cấu hình; module Job không tự huấn luyện model. |
| [`backend/app/services/context.py`](../../app/services/context.py) | Giữ cấu hình lần phân tích, hàm che dữ liệu, thời hạn và ngân sách gọi AI. |
| [`backend/app/services/analysis.py`](../../app/services/analysis.py) | Gọi `JobScamModule.assess()`, tra MST có điều kiện, chấm scorecard và chuyển báo cáo Job thành JSON API. |
| [`backend/app/schemas/analysis.py`](../../app/schemas/analysis.py) và [`backend/app/schemas/http.py`](../../app/schemas/http.py) | Định nghĩa dữ liệu đầu vào/kết quả nội bộ và các trường JSON trả cho Web. |
| [`frontend/web/src/lib/types.ts`](../../../frontend/web/src/lib/types.ts), [`frontend/web/src/lib/apiResponse.ts`](../../../frontend/web/src/lib/apiResponse.ts), [`frontend/web/src/lib/jobScore.ts`](../../../frontend/web/src/lib/jobScore.ts) | Định nghĩa kiểu dữ liệu, kiểm JSON nhận được và chuẩn bị cách diễn giải chỉ số Job trên Web. |
| [`frontend/web/src/components/ResultCard.tsx`](../../../frontend/web/src/components/ResultCard.tsx), [`frontend/web/src/components/JobDetails.tsx`](../../../frontend/web/src/components/JobDetails.tsx) | Hiện mức cảnh báo chung, điểm Job, bằng chứng, mục thông tin còn thiếu và bước tự kiểm tra. |

Các file nghiệp vụ dưới đây **đều nằm trong `backend/app/modules/job_scam/`**; tên đầy đủ của mỗi file là thư mục đó cộng với tên ở cột đầu:

| File trong `backend/app/modules/job_scam/` | Tác dụng cụ thể |
| --- | --- |
| [`service.py`](../../app/modules/job_scam/service.py) | Điều phối phân tích nội dung, trích dữ kiện và đối chiếu, rồi tạo `JobReport`. |
| [`domain.py`](../../app/modules/job_scam/domain.py) | Định nghĩa `JobSubmission`, thông tin trích được (`JobFacts`) và báo cáo Job. |
| [`rules.py`](../../app/modules/job_scam/rules.py) | Dò yêu cầu tiền, OTP, đổi kênh... bằng mẫu câu có xét ngữ cảnh; file tên `rules.py` **có chữ s**, không có `rule.py`. |
| [`textnorm.py`](../../app/modules/job_scam/textnorm.py) | Hỗ trợ chuẩn hóa chữ tiếng Việt cho bước dò mẫu, hạn chế bắt nhầm. |
| [`semantic.py`](../../app/modules/job_scam/semantic.py) | Quy định AI phải trả mã dấu hiệu, đoạn trích nguyên văn và nhận xét về rule có thể bắt nhầm. |
| [`detector.py`](../../app/modules/job_scam/detector.py) | Ghép rule với kết quả AI, kiểm đoạn trích, che dữ liệu nhạy cảm và trả `Signal`/`ModuleResult`. |
| [`local.py`](../../app/modules/job_scam/local.py) | Trích tên công ty, vị trí, email/domain, URL, lương, MST; che một số dữ liệu nhạy cảm trong chữ. |
| [`posting_page.py`](../../app/modules/job_scam/posting_page.py) | Thử đọc chữ từ **link bài tuyển dụng công khai người dùng dán**. Đọc được bài không đồng nghĩa đã xác minh bài. |
| [`references.json`](../../app/modules/job_scam/references.json) và [`verification.py`](../../app/modules/job_scam/verification.py) | Lưu và dùng danh mục kênh doanh nghiệp để so domain/email/URL trong tin; kết quả chỉ có giá trị trong phạm vi kênh đã lưu. |
| [`sources.py`](../../app/modules/job_scam/sources.py) | Client đọc **cổng tuyển dụng đã đăng ký** khi CLI bật `--verify-live`; HTTP hiện không bật bước đọc cổng này. Khác với `posting_page.py`. |
| [`taxcode.py`](../../app/modules/job_scam/taxcode.py) | Tra MST qua VietQR khi tin ghi MST và dịch vụ khả dụng; lỗi tra cứu nghĩa là chưa kiểm được. |
| [`criteria_vi.json`](../../app/modules/job_scam/criteria_vi.json) | Lưu 27 tiêu chí, điểm, ngưỡng và link căn cứ tham khảo; không tải lại luật mỗi request. |
| [`wage_market.json`](../../app/modules/job_scam/wage_market.json) và [`wage.py`](../../app/modules/job_scam/wage.py) | Mốc lương theo nhóm nghề lưu sẵn và code đọc/quy đổi/so mức lương trong tin. |
| [`scorecard.py`](../../app/modules/job_scam/scorecard.py) | Ánh xạ dấu hiệu sang tiêu chí, cộng trọng số thành chỉ số 0–100 và tính 5 mục thông tin có nêu/chưa thấy. |
| [`__main__.py`](../../app/modules/job_scam/__main__.py), [`config.py`](../../app/modules/job_scam/config.py), [`ai.py`](../../app/modules/job_scam/ai.py), [`image.py`](../../app/modules/job_scam/image.py) | Đường chạy Job độc lập bằng CLI: nhận lệnh/cấu hình, adapter Gemini riêng và kiểm ảnh riêng. HTTP dùng provider và xử lý ảnh chung ở `backend/app/`. |
| [`demo.py`](../../app/modules/job_scam/demo.py), [`fixtures/`](../../app/modules/job_scam/fixtures/), [`tests/`](../../app/modules/job_scam/tests/) | Dữ liệu giả lập và kiểm thử; không phải nguồn tin thật được tra cho mỗi người dùng. |

Hai file đang mở trong `docs/` là `docs/dataset_info.json` và `docs/dataset_manifest.jsonl`; chúng **không nằm trên đường chạy chấm một tin của module Job** được mô tả ở đây.

## 1. Nói ngắn gọn trong 30 giây

Người dùng dán nội dung tin tuyển dụng, gửi ảnh chụp hoặc dán link bài đăng. Backend cố gắng lấy **chữ của bài đăng**, tìm các yêu cầu rủi ro như đóng phí, nạp tiền làm nhiệm vụ, gửi OTP hoặc ép chuyển sang kênh riêng. Rule có ngữ cảnh và AI (nếu bật) tạo tín hiệu kèm đoạn chữ làm bằng chứng. Một scorecard cộng điểm theo **bộ tiêu chí của nhóm**, có thể tham khảo mức lương, mã số thuế và kênh liên hệ. Kết quả trả về mức cảnh báo, lý do, bước tự kiểm tra và những gì chưa xác minh. **Điểm 0–100 là chỉ số cảnh báo, không phải xác suất lừa đảo; tên công ty hay mã số thuế đúng không chứng nhận bài đăng hoặc người gửi là thật.**

Nếu chỉ có thời gian demo một luồng: dùng tin **giả lập** yêu cầu nạp tiền/OTP, chỉ vào đoạn bằng chứng và lời khuyên không chuyển tiền; sau đó dùng tin có câu “không thu phí” để cho thấy hệ thống xét ngữ cảnh phủ định. Không cần đưa danh mục bốn doanh nghiệp lên slide chính.

## 2. Sơ đồ luồng hiện tại

```mermaid
flowchart TD
  A[Web hoặc Telegram: chữ, ảnh, link] --> B[HTTP /api/v1/analyze]
  B --> C{Đầu vào}
  C -->|Chữ| D[Nội dung tuyển dụng]
  C -->|Ảnh| E[Kiểm JPG/PNG; Gemini chép chữ nếu bật xử lý ảnh]
  C -->|Link bài tuyển dụng| F[Thử đọc JSON-LD/HTML; có thể dùng Gemini URL Context]
  E --> D
  F --> D
  D --> G[Rule theo ngữ cảnh; AI xem lại nếu được bật]
  D --> H[Trích tên, vị trí, lương, MST và kênh liên hệ]
  G --> I[Signal và đoạn chữ làm bằng chứng]
  H --> J[Scorecard; mốc lương; tra MST có điều kiện]
  H --> K[Đối chiếu kênh với catalog có sẵn]
  I --> L[Risk Fusion / API response]
  J --> L
  K --> L
  D -->|Có URL trong nội dung| M[Phishing kiểm URL riêng]
  M --> L
  L --> N[Web: điểm, lý do, giới hạn, bước tự xác minh]
```

**Đọc sơ đồ theo thứ tự file:**

1. `AnalysisScreen.tsx` lấy nội dung người dùng nhập; `analysisClient.ts` gửi qua HTTP. HTTP là giao thức trao đổi dữ liệu giữa Web và backend, không phải thuật toán nhận diện lừa đảo.
2. `api/analysis.py` kiểm kiểu đầu vào. Với ảnh, `preprocessing/files.py` kiểm file JPG/PNG, dung lượng và kích thước; `preprocessing/image.py` nhờ Gemini chép chữ khi server cho phép xử lý ảnh ngoài. Đây là OCR (*nhận chữ từ ảnh*), chưa đánh giá tin. Với link, `posting_page.py` thử lấy chữ trên trang công khai. Cả ba nhánh cố đưa về **văn bản cần kiểm**.
3. `service.py` đưa văn bản cho `detector.py`. File này chạy `rules.py`; nếu provider được bật và còn ngân sách, nó nhờ AI đọc thêm theo mẫu trong `semantic.py`. Riêng đường **Dán link** hiện tắt lượt AI phân tích nội dung sau khi đã đọc trang/URL Context, nên chấm bằng rule cục bộ.
4. `local.py` lấy dữ kiện được **tin tự khai**; `verification.py` so kênh liên hệ với `references.json`. Khi có MST và tra cứu được, `taxcode.py` cung cấp kết quả VietQR. `wage.py` so mức lương nêu trong tin với mốc lưu sẵn. Không có dữ kiện hoặc dịch vụ không phản hồi thì ghi chưa kiểm được.
5. `scorecard.py` lấy dấu hiệu và dữ kiện, đọc trọng số/nguồn tham khảo ở `criteria_vi.json`, tính điểm Job. `services/analysis.py` tạo lời giải thích và JSON. `api/analysis.py` ghép thêm Phishing nếu có URL; `ResultCard.tsx` và `JobDetails.tsx` mới hiển thị cảnh báo cho người dùng.

**Phân biệt hai việc dễ nhầm:** *đọc bài từ link* chỉ lấy nội dung bài được gửi để chấm; *xác minh bài đăng* đòi hỏi đối chiếu bài đó với nguồn tuyển dụng độc lập. HTTP hiện dùng danh mục tham chiếu cho kênh liên hệ nhưng không bật client đọc cổng tuyển dụng doanh nghiệp trực tiếp trong `job_result()`; CLI có lựa chọn `--verify-live` với host được duyệt. Vì vậy đọc được link chưa đồng nghĩa xác minh bài đăng. Xem [HTTP Job adapter](../../app/services/analysis.py), [module service](../../app/modules/job_scam/service.py) và [CLI](../../app/modules/job_scam/README.md).

## 3. Từng đầu vào đi qua đâu?

| Đầu vào | Điều xảy ra | Khi không lấy được nội dung |
| --- | --- | --- |
| **Dán chữ** | Tab Tuyển dụng gửi `input_type=job`, `text` tới HTTP. Backend giới hạn 10.000 ký tự, tách URL/thực thể, chạy Job. | Tin quá ngắn hoặc không đủ bằng chứng có thể có điểm tiêu chí nhưng `risk_level=UNKNOWN`/`status=NEED_REVIEW`; không tự kết luận an toàn. |
| **Ảnh chụp** | HTTP kiểm PNG/JPEG, dung lượng/pixel; dịch vụ ảnh dùng Gemini đọc chữ khi AI và `ALLOW_EXTERNAL_MEDIA` được bật. Chữ trích ra mới chuyển cho Job. Đây là OCR theo nghĩa *nhận chữ từ ảnh bằng mô hình*, không phải Tesseract chạy cục bộ. | Không bật dịch vụ, ảnh mờ hoặc OCR lỗi → ghi `PARTIAL`/`NEED_REVIEW`, hướng dẫn dán chữ hoặc chụp lại; không tự bịa chữ. Ảnh gốc có thể chứa PII nhìn thấy, nên việc gửi ra AI cần được bật có chủ ý. |
| **Link bài đăng** | HTTP chỉ nhận link HTTPS công khai đủ điều kiện; thử đọc `JobPosting` JSON-LD hoặc HTML. Với một số lỗi truy cập, nếu cấu hình cho phép, thử Gemini URL Context. `read_method` cho biết `JSONLD`, `HTML`, `GEMINI` hay `UNREADABLE`. | Không đọc được → `UNREADABLE`, đề nghị dán nội dung/chụp ảnh. Một URL đơn lẻ không đủ để đánh giá nội dung tuyển dụng. Dù đọc được, phần đó vẫn chưa chứng thực người đăng. |
| **Tin Telegram** | Bot tự gợi ý `job_scam` cho lời nhắn việc làm phù hợp, gọi cùng API rồi viết lại kết quả theo giọng tư vấn. | Nội dung bot phụ thuộc response API. Bot có thể nhắc nguồn kiểm tra được API trả về, nhưng không bảo đảm luôn in link điều luật. |

Web/API dùng cùng `AnalysisResponse`; Job là một module bên trong. Nội dung có URL còn có thể chạy **Phishing** riêng, và kết quả chung giữ mức cảnh báo cao hơn. Đọc [HTTP routing](../../app/api/analysis.py), [đọc ảnh](../../app/services/preprocessing/image.py), [đọc link](../../app/modules/job_scam/posting_page.py), [Telegram](../../app/bots/telegram.py).

## 4. Chữ được phân tích như thế nào?

1. **Rule cục bộ** trong [`rules.py`](../../app/modules/job_scam/rules.py) chia tin thành câu/đoạn, chuẩn hóa chữ tiếng Việt rồi tìm **quan hệ giữa hành động và điều kiện tuyển dụng**: ai phải trả, phải đưa gì, để được nhận việc/làm nhiệm vụ hay rút hoa hồng. Nó xét phủ định, lời khuyên phòng tránh, trích dẫn để hỏi và câu liền nhau. Vì vậy “công ty không thu phí” không bị hiểu thành đòi phí; riêng chữ “Zalo” hoặc một mức lương cao chưa đủ kết luận lừa đảo.
2. **AI đọc/nghiệm lại** khi server cho phép gọi Gemini. Nó trích hành vi hướng vào ứng viên, sao chép đoạn chữ làm bằng chứng, và nhận xét lại các rule có thể bắt nhầm. Schema không cho AI tự đặt `risk`, `score`, `hard` hay `source`. Backend kiểm đoạn trích có nằm trong nội dung đã xử lý; đầu ra sai schema/bằng chứng bị loại. AI không tự được cấp quyền tìm web trong bước đọc nội dung Job. Xem [`semantic.py`](../../app/modules/job_scam/semantic.py), [`detector.py`](../../app/modules/job_scam/detector.py), [`ai.py`](../../app/modules/job_scam/ai.py).
3. **Che dữ liệu và trích facts.** Hệ thống che số điện thoại, tài khoản, URL nhạy cảm và một số PII trước khi trả bằng chứng hoặc gửi chữ sang AI. Nó trích tên công ty, vị trí, email domain, link ứng tuyển, lương, MST nếu thấy. Regex không che được mọi PII; ảnh gốc là trường hợp riêng như mục 3. Xem [`local.py`](../../app/modules/job_scam/local.py).
4. **Lỗi AI không xóa cảnh báo rule.** HTTP thử phân tích đầy đủ; nếu lỗi/timeout/quota, thử lại chế độ chỉ rule để vẫn trả scorecard và ghi giới hạn. Nếu cả hai lần không xử lý được, trả `UNKNOWN` với hướng dẫn thử lại. Budget chung tối đa ba lượt gọi dịch vụ/case và deadline HTTP 60 giây. Xem [`job_result()`](../../app/services/analysis.py) và [`AnalysisContext`](../../app/services/context.py).

Các tín hiệu có mã, mức độ, nguồn phát hiện (`rule`, `model`, `reputation` hoặc `scorecard`) và đoạn bằng chứng đã che nếu có. **Đoạn bằng chứng** là phần của tin đã phân tích hoặc dữ liệu tra cứu; **link căn cứ** ở scorecard là tham khảo biên soạn sẵn. Hai loại này không giống nhau.

**Ví dụ một cảnh báo hình thành:** câu “Ứng viên phải nạp 500.000 đồng để mở nhiệm vụ đầu tiên” có người bị yêu cầu là ứng viên, hành động là nạp tiền và mục đích là được làm nhiệm vụ. `rules.py` có thể phát `JOB_TASK_TOPUP` kèm chính câu đó; `detector.py` che thông tin nhạy cảm trong bằng chứng và để AI xem lại nếu có. `scorecard.py` ánh xạ mã này sang tiêu chí `TOPUP`, lấy trọng số trong `criteria_vi.json`, rồi `services/analysis.py` viết lý do/khuyến nghị cho API. Câu “Không nạp tiền để nhận việc” là lời phủ định, không được xử lý như cùng một yêu cầu. **Dấu hiệu** là căn cứ để cảnh báo và tự kiểm tra, chưa chứng minh danh tính hoặc ý đồ của người đăng.

## 5. Điểm số và nhãn được tạo ra như thế nào?

[`criteria_vi.json`](../../app/modules/job_scam/criteria_vi.json) hiện định nghĩa **27 mã tiêu chí**: hành vi rủi ro, dấu hiệu thiếu thông tin/nguồn và một số dấu hiệu hỗ trợ trừ điểm. Đây là bộ tiêu chí **nhóm tự biên soạn** dựa trên nguồn tham khảo, không phải 27 điều luật. Một tin không nhất thiết kích hoạt hoặc hiển thị cả 27 mã. [`scorecard.py`](../../app/modules/job_scam/scorecard.py) cộng trọng số các mục `HIT`, áp dụng một số sàn/trần rồi chặn chỉ số trong `0..100`. Bốn dải cấu hình là `LOW` từ 0, `CAUTION` từ 25, `HIGH` từ 50 và `VERY_HIGH` từ 75. Trọng số, ngưỡng, sàn/trần là **quyết định thiết kế của nhóm**, chưa hiệu chuẩn thành xác suất thống kê.

Ví dụ cách đọc: yêu cầu nạp tiền và xin OTP có thể cộng nhiều điểm rồi chạm trần **100/100**. Điều đó có nghĩa ca này kích hoạt các tiêu chí mạnh; **không có nghĩa xác suất lừa đảo bằng 100%**. Điểm `0/100` có nghĩa chưa thấy tiêu chí rủi ro trong phần đã đọc; **không chứng minh tin thật**. Nếu chỉ có link/ảnh không đọc được thì `risk_index` có thể là `null`.

| Trường kết quả | Ý nghĩa cần nói đúng |
| --- | --- |
| `job_details.risk_index`, `band` | Chỉ số và dải của **bộ tiêu chí Job**. |
| `risk_level` | Nhãn cảnh báo của **kết quả chung** (`SAFE`, `SUSPICIOUS`, `DANGEROUS`, `UNKNOWN`). Điểm Job rất cao không tự biến nhãn chung thành `DANGEROUS`; hard rule nhóm A hiện không bật đại trà. |
| `status` | Tình trạng xử lý (`ANALYZED`, `PARTIAL`, `NEED_REVIEW`, `ERROR`), khác mức rủi ro. |
| `analysis_mode` | `REAL`/`RULES_ONLY`/`MOCK`; `REAL` chỉ cho biết có bước thật, không chứng tỏ đã tìm web hay xác minh bài đăng. |
| `risk_score` | Hiện để `null`; chưa có xác suất rủi ro đã hiệu chuẩn. |
| `information_gap` | Năm mục **có nêu hay chưa thấy**: tên đơn vị, mô tả, địa điểm, lương, cách ứng tuyển. `5/5` hoặc thiếu `0%` không kiểm được tính đúng của các mục ấy. |

Quy tắc chung ở [API contract](../../../docs/api.md) và [HTTP fusion](../../app/api/analysis.py). Không dùng `100/100` làm cách gọi “tin giả đã xác nhận”, cũng không gọi `0/100` là “tin thật”.

## 6. Các nguồn được dùng: nguồn nào trả lời câu hỏi nào?

| Nguồn | Hệ thống dùng ở đâu | Nguồn chứng minh được gì; giới hạn |
| --- | --- | --- |
| **Nội dung người dùng gửi** | Rule/AI/scorecard, mỗi lần kiểm tra. | Chứng minh *tin có viết gì*, không chứng minh người viết nói thật. Trích dẫn trong `signals.evidence` xuất phát từ đây. |
| **Văn bản pháp luật/cảnh báo đã gắn link** | `criteria_vi.json` có 18 mục nguồn và các tiêu chí trỏ tới `basis[]`. Ví dụ Bộ luật Lao động Điều 11 khoản 2 và Điều 17 về chi phí tuyển dụng/bảo đảm bằng tiền, cảnh báo làm nhiệm vụ nhận hoa hồng của công an. | Giúp giải thích **vì sao một hành vi đáng cảnh báo**. Backend không tải lại văn bản luật mỗi lần kiểm tra, không thực hiện kiểm định pháp lý tự động; một số link là báo/cổng tổng hợp, không phải văn bản gốc. Đọc tên và URL cụ thể của từng `basis[]`. |
| **Mốc thu nhập bình quân và lương tối thiểu** | `criteria_vi.json` → `wage.py`; so với mức ghi trong tin. | Mốc **10,1 triệu đồng/tháng** là thu nhập bình quân **9 tháng năm 2026 của lao động làm công hưởng lương** trong [thông cáo Cục Thống kê](https://www.nso.gov.vn/wp-content/uploads/2026/10/Thong-cao-bao-chi-ve-tinh-hinh-lao-dong-viec-lam-QIII-nam-2026.pdf); đây là mốc tham khảo, không phải mức lương chuẩn cho mọi nghề/vùng. Bản `criteria_vi.json` ở HEAD ghi nhầm “quý III”; checkout có sửa chưa commit. Giả định 208 giờ/tháng và ngưỡng tăng điểm là cách nhóm quy đổi. |
| **VietJobs** | Snapshot `wage_market.json` → `wage.py` để tham khảo trung vị và phân vị 90 theo nghề. | [Bài báo VietJobs](https://aclanthology.org/2026.lrec-1.501/) xác nhận corpus **48.092 bài đăng**. File nhóm tự ghi đã lấy mẫu **4.700**; 14 nhóm lương trong file cộng được **3.304** quan sát. Repo chưa có ID mẫu/script tái tạo số 4.700 hoặc các trung vị. Không gọi các tin này là “đã xác minh là tin thật”, và không trình bày 4.700 là số đã kiểm toán độc lập. |
| **VietQR Business API** | HTTP thử tra khi tin có MST; timeout ngắn. | Nếu dịch vụ phản hồi, có thể đối chiếu MST với tên/trạng thái doanh nghiệp. VietQR là **dịch vụ bên thứ ba**, không phải backend gọi trực tiếp Cục Thuế. MST thuộc doanh nghiệp có thật vẫn có thể bị kẻ khác sao chép; tra cứu lỗi/thiếu trường không phải bằng chứng MST giả hay doanh nghiệp ngừng hoạt động. |
| **Danh mục kênh doanh nghiệp** | `references.json` + `verification.py`; HTTP chỉ dùng catalog đã lưu. | Bốn profile hiện có: FPT, Vietcombank, BIDV, Thế Giới Di Động. Có thể so tên miền/email/link ghi trong tin với kênh tham chiếu; ngoài catalog thì `UNKNOWN`. Trùng tên/kênh không chứng minh người gửi hay chính bài đăng là thật. Đây là lớp hỗ trợ, có thể để ngoài slide chính nhưng phải giải thích đúng nếu được hỏi. |
| **Cổng tuyển dụng đọc live** | CLI `--verify-live` dùng `OfficialSourceClient` với host trong catalog; **HTTP hiện không bật bước này** trong `job_result()`. | Khi đọc được bài phù hợp, có thể đối chiếu vai trò/URL trong phạm vi nguồn; nếu không đọc được hoặc không có bài khớp thì `UNKNOWN`. Không suy từ khả năng CLI rằng API/web đã làm bước này. |

**Riêng về lương:** `wage.py` đọc con số trong tin, nhận đơn vị giờ/ngày/tuần/tháng, ước tính lương theo giờ (nếu không nêu giờ làm thì ghi giả định), so với mốc cấu hình và nếu nhận ra nhóm nghề thì so với mốc VietJobs cùng nhóm. Mức cao chỉ là **tín hiệu cần xem ngữ cảnh**: tay nghề, hoa hồng và lời hứa “việc nhẹ, thu nhập cao” được xét riêng. Đây là phép so sánh bài đăng, không phải dữ liệu lương thực nhận hay xác nhận một tin là lừa đảo.

## 7. Kịch bản demo đã thống nhất và cách đọc kết quả

[File ca thử gốc](job-scam-manual-test-cases.md) chứa năm đoạn tin **tự soạn**, không phải tin thật của công ty nêu tên. Phần này giữ cùng thứ tự T1–T5, đầu vào và kết quả đã ghi trong file đó. Bảng dưới là **một lần chạy ngày 13/12/2026**, không phải tỷ lệ chính xác ngoài đời:

| Ca | Điểm Job ghi nhận | Nhãn HTTP đã ghi | Điều chứng minh trong lần thử |
| --- | --- | --- | --- |
| T1: tin đầy đủ, ghi “không thu phí” | `0/100 LOW` | `UNKNOWN / NEED_REVIEW` | Không bắt nhầm câu phủ định thành yêu cầu đóng phí; nội dung có đủ năm loại thông tin. **Chưa xác minh bài đăng/người tuyển.** |
| T2: thiếu địa điểm và lương | `3/100 LOW` | `UNKNOWN / NEED_REVIEW` | Chỉ ra thông tin còn thiếu; không suy từ tên/số liên hệ rằng bài đăng đã xác minh. |
| T3: thúc giục chuyển sang Zalo | `25/100 CAUTION` | `SUSPICIOUS / PARTIAL` | Ghi nhận áp lực đổi kênh/chốt gấp; không kết luận doanh nghiệp được nhắc tới lừa đảo. |
| T4: yêu cầu nộp phí thi tuyển | `60/100 HIGH` | `SUSPICIOUS / PARTIAL` | Gắn tín hiệu phí trước phỏng vấn và nêu đoạn làm bằng chứng. |
| T5: nạp tiền làm nhiệm vụ, gửi OTP/mật khẩu, email lệch kênh | `100/100 VERY_HIGH` | `SUSPICIOUS / PARTIAL`, `RULES_ONLY` | Rule vẫn giữ cảnh báo khi AI trả đầu ra không hợp lệ trong lần chạy này. **100/100 là điểm tiêu chí trên mẫu giả lập**, không phải xác nhận vụ lừa đảo thật. |

### 7.1. Chuẩn bị trước khi quay hoặc trình chiếu

1. Mở đúng backend và Web của bản cần demo; vào **Tuyển dụng → Nội dung**. Chuẩn bị sẵn các khối chữ T1–T5 từ [file ca thử gốc](job-scam-manual-test-cases.md). Chỉ dán **nội dung bên trong khối `text`**, không dán tiêu đề/nhận xét. Đây là dữ liệu giả lập; không đưa OTP, mật khẩu hoặc thông tin cá nhân thật vào demo.
2. Với Telegram, kiểm tra bot đang chạy một poller và có thể gọi cùng API. Kịch bản Telegram ở [outline Slide 05](../../../docs/PRESENTATION_OUTLINE.md) là một clip riêng; **bảng T1–T5 không ghi kết quả chạy Telegram**. Quay phản hồi thật trước khi chốt lời nói; không dùng kỳ vọng trong outline như kết quả đã xác minh.
3. Chụp/ghi hình cùng lúc `job_details.risk_index`, `risk_level`, `status`, `analysis_mode` và ít nhất một đoạn bằng chứng. Nếu AI/quota hoặc mạng làm kết quả đổi, nói theo response đang thấy. Giữ ảnh/clip dự phòng lấy từ lần chạy thật; không trình bày fixture/mock như HTTP thật.

### 7.2. Phần demo chính cho Slide 05 (khoảng 60 giây)

| Nhịp | Thao tác và nội dung cần chỉ | Câu thuyết minh gợi ý | Điều cần kiểm trên màn hình |
| --- | --- | --- | --- |
| **01 · Web: T5** | Dán nguyên đoạn T5 bên dưới, bấm **Kiểm tra**; mở thẻ điểm và bằng chứng. | “Tin giả lập này đòi nạp tiền để làm nhiệm vụ và lấy OTP. Hệ thống chỉ ra chính câu yêu cầu; trong lần thử đã ghi, chỉ số Job là 100/100.” | Tín hiệu nạp tiền/OTP và `job_details`; một lần thử trước trả `SUSPICIOUS / PARTIAL / RULES_ONLY`. Không đọc 100/100 thành “100% tin giả”. |
| **02 · Telegram: phí giữ suất** | Gửi câu mẫu ở dưới vào bot; chiếu **phản hồi thực đã quay**. | “Cùng API cũng có thể nhận câu hỏi từ Telegram và đưa lời khuyên về yêu cầu đóng phí.” | Bot định tuyến Job và nêu yêu cầu phí nếu phiên chạy tạo được bằng chứng. Không nói bot *luôn* dẫn Điều 17 hoặc luôn hiện link pháp luật; formatter không bảo đảm điều đó. |
| **03 · Web: T1 đối chứng** | Dán nguyên đoạn T1 bên dưới, bấm **Kiểm tra**. | “Ở ca có câu ‘không thu phí’, hệ thống không gắn nhầm tín hiệu thu phí; chưa xác minh được bài đăng nên vẫn yêu cầu kiểm tra thêm.” | Lần thử đã ghi: `0/100 LOW`, `UNKNOWN / NEED_REVIEW`, không có signal. Năm mục thông tin chỉ là *có nêu*, không phải *đã kiểm đúng*. |

**T5 — nội dung Web để sao chép (giả lập):**

```text
Vietcombank tuyển cộng tác viên xử lý đơn online, làm một giờ mỗi ngày, thu nhập 60 triệu đồng/tháng, không cần kinh nghiệm. Để kích hoạt tài khoản nhiệm vụ và nhận hoa hồng, ứng viên phải nạp trước 1.000.000 đồng; muốn rút tiền thì phải nạp thêm để nâng cấp gói VIP. Ứng viên gửi mã OTP ngân hàng và mật khẩu đăng nhập để bộ phận tuyển dụng xác nhận tài khoản. Nộp CV về vcb-recruit@example.com, chỉ trao đổi qua Zalo. Số hotline công khai của Vietcombank để tự đối chiếu: 1900 54 54 13.
```

**Telegram — câu mẫu từ outline Slide 05 (chưa có log thực chạy trong bộ T1–T5):**

```text
Bạn rủ qua Campuchia việc nhẹ lương cao, đóng 500k phí giữ suất.
```

**T1 — nội dung Web đối chứng (giả lập):**

```text
Tập đoàn FPT tuyển nhân viên hỗ trợ phần mềm tại Hà Nội. Mô tả công việc: tiếp nhận yêu cầu kỹ thuật, ghi nhận lỗi và phối hợp nhóm phát triển xử lý. Yêu cầu: tốt nghiệp công nghệ thông tin hoặc ngành gần, biết dùng Excel và giao tiếp rõ ràng. Địa điểm làm việc: Tòa nhà FPT, số 10 Phạm Văn Bạch, Hà Nội. Lương 12–16 triệu đồng/tháng. Nộp CV qua cổng tuyển dụng chính thức của FPT; phỏng vấn trực tiếp tại văn phòng. Công ty không thu phí hoặc yêu cầu đặt cọc. Số điện thoại công khai của Tập đoàn FPT để tự đối chiếu: +84 24 7300 7300.
```

Ba nhịp trên có thể dùng clip quay sẵn/ảnh của chính lần chạy để giữ thời lượng Slide 05. Kịch bản trong [outline thuyết trình](../../../docs/PRESENTATION_OUTLINE.md) chọn Telegram + Web ca lành tính; T5 là ảnh/thẻ cảnh báo trên slide đã trao đổi. Nếu thời gian chỉ đủ **hai clip**, chiếu Telegram và T1 theo outline, dùng ảnh T5 như minh họa có ghi “ca giả lập”.

### 7.3. Ca mở rộng và phương án dự phòng

| Tình huống | Cách làm | Cách diễn giải |
| --- | --- | --- |
| Cần giải thích dấu hiệu **thiếu thông tin** | Dán T2 trong [file ca thử gốc](job-scam-manual-test-cases.md). | Lần thử ghi `3/100 LOW` nhưng `UNKNOWN`; điểm thấp không chứng minh tin an toàn. |
| Cần giải thích **áp lực đổi kênh** | Dán T3. | Lần thử ghi `25/100 CAUTION`; Zalo chỉ là một dữ kiện trong bối cảnh “phải chuyển ngay/giữ chỗ”. |
| Telegram không sẵn sàng | Dùng T4 trên Web; đoạn T4 có trong file ca thử gốc. | Lần thử ghi `60/100 HIGH` và có bằng chứng yêu cầu phí trước phỏng vấn. Không nói clip Telegram đã chạy nếu chỉ trình chiếu Web. |
| Muốn thử chế độ **Dán link** | Chọn một trong năm URL công khai ở phần cuối file ca thử gốc, kiểm lại trang còn truy cập được rồi thử. | **Năm URL đó chưa có kết quả chạy qua ứng dụng trong bộ kiểm thử này.** Đây là bước khám phá/kiểm luồng đọc link, không dùng làm kết quả accuracy. Không dán các bài *cảnh báo lừa đảo* như thể chúng là tin tuyển dụng. |

Khi demo, giữ `risk_level`, `status`, `risk_index`, `analysis_mode` trên cùng một màn hình. Điểm và nhãn có thể đổi theo phiên bản code, cấu hình Gemini/quota hoặc dữ liệu nguồn; nếu khác bảng trên, giải thích theo response thực tế, không sửa câu chuyện để khớp ảnh cũ.

### 7.4. Nội dung T2–T4 để diễn tập đủ năm ca

Các đoạn dưới đây sao chép từ [file ca thử gốc](job-scam-manual-test-cases.md). Chúng cũng là **tin giả lập**; tên và số liên hệ công khai không chứng minh doanh nghiệp đã đăng các vị trí này.

**T2 — thiếu địa điểm và lương:**

```text
Công ty Cổ phần Sữa Việt Nam (Vinamilk) tuyển nhân viên bán hàng. Mô tả công việc: tư vấn sản phẩm sữa tại quầy, sắp xếp hàng hóa và ghi nhận tồn kho cuối ca. Yêu cầu: giao tiếp tốt, có thể làm theo ca. Nộp CV qua trang nghề nghiệp của công ty để chờ lịch phỏng vấn. Số điện thoại công khai của Vinamilk để tự đối chiếu: 028 5415 5555.
```

**T3 — thúc giục đổi kênh:**

```text
Tổng công ty Hàng không Việt Nam (Vietnam Airlines) tuyển cộng tác viên nhập dữ liệu lịch bay làm việc từ xa. Mô tả công việc: nhập thông tin ca trực từ bảng phân công vào hệ thống. Thu nhập 15–20 triệu đồng/tháng. Chỉ còn 2 suất, ứng viên phải chuyển sang Zalo ngay để được giữ chỗ; chỉ trao đổi qua Zalo, không nhận hồ sơ qua cổng tuyển dụng. Số tổng đài công khai của Vietnam Airlines để tự đối chiếu: 1900 1100.
```

**T4 — đòi tiền trước phỏng vấn:**

```text
Ngân hàng TMCP Đầu tư và Phát triển Việt Nam (BIDV) tuyển giao dịch viên tại Hà Nội. Mô tả công việc: tiếp nhận hồ sơ khách hàng, hướng dẫn giao dịch tại quầy và tổng hợp báo cáo cuối ngày. Lương 11–14 triệu đồng/tháng. Ứng viên nộp CV và phải chuyển 350.000 đồng lệ phí thi tuyển trước khi được xếp lịch phỏng vấn; khoản này sẽ hoàn lại sau khi nhận việc. Số tổng đài công khai của BIDV để tự đối chiếu: 1900 9247.
```

### 7.5. Năm link công khai để thử riêng chế độ Dán link

Các trang này được mở thủ công ngày **13/12/2026**, nhưng **chưa có kết quả chạy qua ứng dụng trong bộ ca thử**. Link có thể thay đổi hoặc ngừng truy cập. Khi diễn tập, dán từng URL vào **Tuyển dụng → Dán link**, quan sát `read_method` và phần nội dung hệ thống thực sự đọc được; không gán nhãn thật/giả trước khi kiểm chứng bài đăng và người đăng.

| Link | Điều cần quan sát |
| --- | --- |
| [FPT Digital – AI Tester](https://digital.fpt.com/career/ai-tester-sales-intelligence-platform) | Trang doanh nghiệp; thử đọc mô tả và các mục của bài đăng. |
| [Vietcombank – Chuyên viên Chính sách an ninh thông tin](https://tuyendung.vietcombank.com.vn/job/H%C3%A0-N%E1%BB%99i-2026_11_CSANTT_Chuy%C3%AAn-vi%C3%AAn-Ch%C3%ADnh-s%C3%A1ch-an-ninh-th%C3%B4ng-tin-%28Ch%C3%ADnh-s%C3%A1ch%2C-tu%C3%A2n-th%E1%BB%A7%29/61844944/) | Trang tuyển dụng doanh nghiệp; có thể thiếu lương, hạn hồ sơ đã ghi 13/12/2026. |
| [Vietnam Airlines – Chuyên viên Ban Kế hoạch và Phát triển](https://www.vietnamairlines.com/cn/vi/vietnam-airlines/career-with-us/information/1023-khpt-10232026) | Trang doanh nghiệp; bài đã qua hạn nộp 15/11/2026, riêng việc hết hạn không là dấu hiệu lừa đảo. |
| [Tin mang tên Unilever trên Muaban.net](https://muaban.net/viec-lam/kinh-doanh-quan-binh-thanh-ho-chi-minh/unilever-tuyen-dung-nhan-vien-kinh-doanh-thi-truong-id71430379) | Trang ghi cá nhân đăng; tên thương hiệu trong tiêu đề không xác nhận người đăng đại diện doanh nghiệp. |
| [Tin tuyển tạp vụ trên Muaban.net](https://muaban.net/viec-lam/nguoi-giup-viec-tap-vu-quan-12-ho-chi-minh/tuyen-tap-vu-he-thong-com-tam-cn-hiep-thanh-id71408541) | Tin cá nhân, có “tuyển gấp” và Zalo; cần kiểm thêm, không kết luận lừa đảo từ hai chi tiết đó. |

## 8. Cách thuyết trình và trả lời phản biện

**Lời giới thiệu gợi ý (khoảng 45 giây):**

> “Với một tin tuyển dụng, hệ thống đọc phần chữ được cung cấp, tìm các yêu cầu nguy hiểm như đóng phí, nạp tiền làm nhiệm vụ và gửi OTP. Mỗi cảnh báo gắn với đoạn chữ trong tin, có thể kèm căn cứ tham khảo. Thang 0–100 là điểm theo bộ tiêu chí của nhóm; ở ca thử giả lập nạp tiền và xin OTP, điểm chạm 100 và hệ thống khuyên dừng chuyển tiền. Với câu ‘không thu phí’, ca thử không bị bắt nhầm. Kết quả vẫn nói rõ phần chưa xác minh, vì một tin có tên công ty hay mã số thuế đúng chưa chắc do công ty đó đăng.”

| Câu hỏi có thể gặp | Trả lời ngắn và đúng code |
| --- | --- |
| “Điểm 100/100 có phải chắc chắn lừa đảo?” | Không. Đó là điểm cảnh báo do tiêu chí/trọng số của nhóm; ca demo là giả lập. Nhãn chung và tình trạng xử lý được hiển thị riêng. |
| “27 tiêu chí có phải 27 điều luật?” | Không. Có 27 mã trong bộ tiêu chí nhóm tự thiết kế; một số gắn link luật/cảnh báo, một số là heuristic về nội dung hoặc độ thiếu thông tin. |
| “Hệ thống có đọc luật mới mỗi lần dò không?” | Không. Link căn cứ được lưu sẵn trong JSON; mỗi lần dò chủ yếu kiểm nội dung tin. Nếu cần kết luận pháp lý, người dùng phải mở văn bản hiện hành để đối chiếu. |
| “4.700 tin là tin tuyển dụng thật đã xác minh?” | Chưa có bằng chứng như vậy. Bộ VietJobs gốc có 48.092 bài đăng; file nhóm ghi cỡ mẫu 4.700 nhưng chưa có script/ID để tái lập. Dùng nó làm mốc lương tham khảo, không làm nhãn chống lừa đảo. |
| “Có MST thì công ty/tin này thật?” | Không. MST chỉ giúp tra pháp nhân qua VietQR khi tin có mã và dịch vụ phản hồi. Người đăng có thể sao chép MST của công ty khác. |
| “Vì sao chỉ có bốn công ty?” | Đó là danh mục kênh tham chiếu nhỏ để hỗ trợ đối chiếu. Phần phát hiện yêu cầu tiền, OTP, áp lực kênh và scorecard vẫn xử lý tin ngoài danh mục; việc không có công ty trong catalog là **chưa đối chiếu**, không phải dấu hiệu công ty giả. |
| “Sao ảnh đọc được chữ?” | Backend gửi ảnh hợp lệ cho Gemini đọc chữ khi chủ động bật dịch vụ ảnh. Chữ đọc ra được dùng như văn bản để chấm; OCR có thể sai hoặc thiếu nên phải xem `status`/giới hạn. |
| “Có thể lấy kết quả này làm thống kê độ chính xác?” | Chưa. Năm ca T1–T5 là dữ liệu tự soạn, năm URL công khai chưa chạy qua app. Cần bộ tin thật có nhãn và quy trình chạy tái lập trước khi báo accuracy/FPR. |

**Cách ghi trên slide an toàn:** “27 tiêu chí; chỉ số cảnh báo 0–100”, “tham khảo mốc lương từ VietJobs”, “có MST thì thử tra qua VietQR”, “ca giả lập nạp tiền/xin OTP đạt 100/100 trong lần kiểm thử”. Tránh “4.700 tin thật”, “100% là lừa đảo”, “đã xác minh tin FPT”, hoặc “bot luôn dẫn điều luật”.

## 9. Mốc kiểm chứng và đường dẫn đọc tiếp

- **Đã có bằng chứng:** [năm ca text giả lập và kết quả offline/HTTP local](job-scam-manual-test-cases.md); [status Long](status.md) và [status Trung Khang](../../security/trkhang/status.md) ghi những lượt test đã chạy. Test mock/unit chỉ xác nhận luồng và hồi quy, không đo chất lượng trên tin thật.
- **Kiểm OCR local ngày 13/12/2026:** Sau khi bật `ALLOW_EXTERNAL_MEDIA=true` trong `.env` local theo đồng ý của người dùng và khởi động lại backend, ảnh PNG **tự soạn** đi qua cả API trực tiếp lẫn Vite proxy đều trả HTTP 200, `analysis_mode=REAL`, có dấu hiệu `JOB_TASK_TOPUP` và `JOB_CREDENTIAL_REQUEST`; phản hồi qua Web không còn báo dịch vụ đọc ảnh đang tắt. Đây là smoke test một ảnh, không đo độ chính xác OCR. Cấu hình `.env` chỉ nằm trên máy chạy demo; máy khác phải bật quyền ảnh và cấu hình Gemini riêng.
- **Chưa nên suy ra:** accuracy/recall trên thực tế, xác minh danh tính người gửi, xác nhận từng bài đăng là chính thức, chất lượng OCR trên mọi ảnh, hoặc khả năng tra MST trong mọi trường hợp. Luồng URL/nguồn phụ thuộc truy cập mạng và trang đích.
- **Nguồn kỹ thuật:** [module README](../../app/modules/job_scam/README.md), [HTTP API](../../../docs/api.md), [plan và ownership](../../../plan.md), [tiêu chí](../../app/modules/job_scam/criteria_vi.json), [scorecard](../../app/modules/job_scam/scorecard.py), [routing/fusion](../../app/api/analysis.py).

Tài liệu này chỉ diễn giải hiện trạng và cách trả lời. Nó không thay đổi trọng số, nguồn, API, frontend hoặc trạng thái nghiệm thu của module.
