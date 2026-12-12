# ShipCODE SENTINAL — Hướng dẫn coding agent

**Ngoại lệ hiện hành do người dùng duyệt 12/12/2026:** mở lại Voice dưới Nguyên Khang,
triển khai AASIST-L local trên Mac M1 và nối HTTP/audio tối thiểu. Chưa nghiệm thu chất
lượng giọng Việt; đọc `backend/app/modules/voice_scam/AGENTS.md`. Hai session cùng repo:
session Voice ghi backend và tài liệu API liên quan; session app ghi `frontend/app/`, không
ghi backend, root config/lock, plan/API chung cùng lúc. Giữ nguyên Job của Long + Trung Khang.
Các mô tả Voice dừng/native giữ chỗ bên dưới là mốc trước yêu cầu mở lại này.

## Bối cảnh

Đã nhận đề **AI Defense & Anti-Scam**. Tên sản phẩm chính xác là **ShipCODE SENTINAL**; không tự sửa thành SENTINEL.
Giai đoạn hiện tại triển khai nhánh **Anti-Scam**, một backend, ba module hoạt động, một kết quả tiếng Việt. Ngày 12/12/2026, người dùng dừng Voice và chuyển Trung Khang cùng Long phát triển Job Scam độc lập; các shim/enum Voice còn lại giữ để tương thích; TK đã gỡ code/test Voice đợt 1 ở bc81960, không khôi phục lại.
Đọc `README.md`, **`plan.md`**, `docs/brief.md`, `docs/api.md`, `docs/architecture.md`, `docs/decisions.md` và AGENTS.md gần file định sửa trước khi làm.
`plan.md` là kế hoạch thực thi hiện hành; tài liệu KHIEN_SO_AI cũ là đầu vào tham khảo local, không phải nguồn phân công/branding hiện tại.
Stack kế hoạch: React + TypeScript + Vite (web responsive/PWA), Python 3.12 + FastAPI/Pydantic, PostgreSQL, một adapter Google GenAI và mock. Dependency/version chỉ cài và khóa ở Foundation, không xem là đã tồn tại.

## 1. Backend Architecture & Integration — Nguyên Khang và Long

- **Nguyên Khang:** sở hữu `backend/app/modules/scam_assistant/` và toàn bộ `frontend/`; nhận task NK-* trong `plan.md`.
- **Long:** đầu mối Job Scam, cùng Trung Khang phát triển `backend/app/modules/job_scam/` theo ownership từng file tại plan mục 3.4. Giữ API/schema/orchestrator/Risk Fusion và cấu hình backend; tích hợp chung để đợt riêng.
- `backend/architecture-integration/nkhang/`, `long/` chứa `status.md` để nhận việc và bàn giao, không chứa source runtime.
- Long là writer tích hợp cho `docs/api.md`, root config, backend dependency/lockfile và shared entrypoint; Nguyên Khang review contract/UX. Hai người không cùng ghi một file.
- Thiết kế kiến trúc backend và API contract.
- Phát triển các nghiệp vụ chính.
- Tích hợp module backend của các thành viên vào backend chung.
- Phối hợp Trung Khang về bảo mật và review code.
- Thống nhất entrypoint, giao diện module và cách dùng dữ liệu trước khi các nhóm triển khai.

## 2. Backend & Security — Trung Khang

- **Module hiện tại:** cùng Long phát triển `backend/app/modules/job_scam/`; nhận TK-J01/TK-J02/TK-J03. Phụ trách nguồn/kiểm chứng tuyển dụng, privacy/entity và kiểm tra ảnh theo ownership plan mục 3.4.
- Voice/ASR dừng trong phạm vi hiện tại; giữ shim/enum còn cần cho tương thích, không khôi phục code/test TK đã gỡ hoặc tự tiếp tục ASR.
- Sở hữu helper `backend/app/services/preprocessing/files.py`, `privacy.py`, `audio.py` và `backend/tests/security/`.
- `backend/security/trkhang/status.md` là bảng tiến độ của Trung Khang; `backend/security/README.md` ghi checklist/review chung.
- Authentication, Authorization.
- Bảo mật API và dữ liệu.
- Phát triển module nghiệp vụ được giao.
- Kiểm thử các tình huống bảo mật; phối hợp Nguyên Khang + Long để tích hợp.

## 3. Backend Features & Data — Trung Nghĩa

- **Module chính:** `backend/app/modules/phishing/`; nhận task N-*.
- Sở hữu `backend/app/services/ai_provider/`, `backend/app/database/`, `backend/migrations/` và `backend/app/services/preprocessing/text.py`.
- `backend/phish_dect/nghia/status.md` là bảng tiến độ của Trung Nghĩa.
- Database và nghiệp vụ được phân công.
- Tích hợp dịch vụ bên ngoài hoặc AI khi đề bài cần.
- Hỗ trợ kiểm thử và deployment; phối hợp Nguyên Khang + Long để tích hợp.

## 4. Frontend — chỉ Nguyên Khang

- **Phạm vi:** `frontend/web/` và `frontend/app/`.
- P0/P1 làm web responsive và kết nối API; PWA chỉ bổ sung sau luồng lõi, không cache nội dung nhạy cảm. Native app để sau Gate 4; `frontend/app/` hiện là chỗ giữ cho tương lai.
- Sở hữu image/OCR adapter `backend/app/services/preprocessing/image.py` và Scam Assistant; dùng provider chung do Nghĩa cung cấp.
- Không tạo thư mục tên thành viên trong frontend.

## Quy tắc chung

- Lượt chuẩn bị kế hoạch chỉ tạo cấu trúc/tài liệu/fixture contract. Chỉ bắt đầu code khi người phụ trách giao task triển khai; không tự dựng toàn bộ app vì đọc tài liệu tham khảo.
- Khi nhận task triển khai, làm đến kết quả có thể kiểm tra trong phạm vi task. Thiếu dependency chung thì báo owner, tiếp tục rule/fixture/test thiết kế độc lập, không tạo contract khác.
- Source runtime nằm trong `backend/app/`; thư mục phân công có dấu gạch ngang chỉ dùng tài liệu. Không tạo server hoặc database riêng cho từng người.
- Mỗi người chỉ cập nhật `status.md` của mình; `plan.md` là catalog task, không phải bảng tiến độ nhiều người cùng sửa.
- Web và app dùng chung API/nghiệp vụ backend khi phù hợp.
- Đổi API phải cập nhật `docs/api.md` và thống nhất với Nguyên Khang + Long cùng các bên sử dụng.
- Làm trong phạm vi task; giữ thay đổi của đồng đội. Phối hợp người phụ trách khi cần sửa cấu trúc hoặc phần dùng chung.
- Không đưa secret, token, mật khẩu hoặc dữ liệu người dùng vào repo hay frontend.
- Khi có code, chạy kiểm tra phù hợp; bàn giao cách chạy, kết quả và phần chưa kiểm chứng.
- Chỉ triển khai trong phạm vi người dùng đã duyệt. Theo quy ước mới: khi một đợt thay đổi repo được duyệt, hoàn tất kiểm tra rồi commit **và push lên main trong cùng đợt**, không hỏi lại riêng bước push; trừ khi user chỉ định giữ local/không push. Deploy hoặc tạo tài nguyên/dịch vụ mới vẫn cần quyền riêng.
- Commit trực tiếp trên `main`, không tự tạo branch/worktree riêng. Đồng bộ và xử lý conflict bằng cách đối chiếu hai phía, giữ công việc đồng đội; không force-push/reset để bỏ thay đổi. Sau push kiểm remote main chứa commit và báo SHA/link; không báo đã có trên GitHub khi mới commit local.

## Nguyên tắc phát triển sản phẩm trong 24 giờ

- Mục tiêu hiện tại: web dùng được trên desktop/điện thoại, API và ba module đang hoạt động chạy thật, dễ sử dụng và đủ ổn định để demo. Không suy diễn tiêu chí chấm hay cam kết đạt giải.
- Agile tinh gọn, phát triển tăng trưởng và lặp: Phân tích đề → Thiết kế → Foundation → MVP → Kiểm thử/củng cố bảo mật → Nâng cao → Release/demo. Kiểm thử và bảo mật là hoạt động xuyên suốt, không đợi đến cuối.
- Foundation phải có cấu trúc, stack, cách chạy, contract, kết nối các thành phần, dữ liệu thử, cấu hình và xử lý lỗi cơ bản; sớm chứng minh một luồng web/app → API → dữ liệu khi phù hợp.
- MVP có ba nhóm chức năng người dùng: gửi nội dung đa định dạng; nhận đánh giá/bằng chứng/hướng xử lý; kiểm tra kết quả trên điện thoại qua giao diện responsive. Ba detector đang hoạt động là module bên trong; Voice/audio để ngoài phạm vi hiện tại. History/ScamGraph/Telegram/native/Gateway/Agent ngoài P0; giữ thời gian tích hợp, nghỉ luân phiên, kiểm thử và diễn tập.
- Chọn công nghệ theo yêu cầu đề, khả năng team và khả năng triển khai trong thời gian thi. Tái sử dụng thành phần có sẵn được phép. Không ép AI/RAG, microservices, thư viện, cloud hay công nghệ phức tạp nếu không có giá trị rõ ràng.
- Tuân thủ thể lệ về AI, mã chuẩn bị trước, nguồn dữ liệu và nộp bài; điều chưa xác minh phải đánh dấu. Không tiết lộ ý tưởng nội bộ, mã nguồn, token, dữ liệu hoặc tài liệu cuộc thi cho bên ngoài khi chưa được phép.

## Quy trình mỗi task và phối hợp

1. Đọc đề, brief, API contract, tài liệu thiết kế/kế hoạch liên quan và các AGENTS.md áp dụng. Đọc code thực tế trước khi sửa; không dùng suy đoán thay cho source.
2. Xác định mục tiêu, tiêu chí nghiệm thu, dependency, file được phép sửa, phần không làm và cách test. Nếu chưa có stack/contract được chốt hoặc có xung đột ownership thì báo blocker và phối hợp người phụ trách; tiếp tục việc độc lập nếu có.
3. Triển khai nhỏ, code đơn giản, dễ hiểu, ưu tiên tận dụng module chung; đặt tên rõ ràng, hạn chế trùng lặp và abstraction không cần thiết. Không tự thay đổi shared entrypoint, database chung, schema, dependency hay contract của đồng đội.
4. Kiểm thử ngay: ca đúng, sai, biên, quyền truy cập, lỗi tích hợp và hồi quy có liên quan. Đọc lại diff, chạy lint/typecheck/build/test phù hợp với stack.
5. Bàn giao kết quả và cập nhật trạng thái task/tài liệu thực tế; không ghi PASS nếu chưa chạy hoặc không có bằng chứng. Nêu phần cần đồng đội tích hợp.
6. Đồng bộ ngắn tại các mốc Foundation, MVP và trước release để cả bốn thành viên hiểu sản phẩm.

- Một task có mã, một người chịu trách nhiệm, dependency và tiêu chí nghiệm thu rõ; phân loại P0 (lõi), P1 (củng cố), P2 (nâng cao). Agent chỉ là công cụ, thành viên chịu trách nhiệm cuối cùng.
- Khi làm song song, phân chia quyền sở hữu tới file; mỗi file chỉ có một writer tại một thời điểm. Không reset, clean, xóa file hoặc ghi đè thay đổi chưa commit của người khác. Nhánh/worktree và commit/push/deploy theo yêu cầu người dùng và quy ước team.
- Không biến tài liệu thành thủ tục nặng: brief ghi quyết định sản phẩm, API ghi contract, tài liệu thiết kế ghi quyết định kỹ thuật, task board ghi trạng thái. Tránh sao chép các nguồn này sang nhiều file.
- Nếu cần dùng agent/skill, chỉ sử dụng công cụ đã được xác minh và trong phạm vi được phép; không cấp quyền rộng hơn mức cần thiết. Không để agent tự thêm tính năng hoặc thay đổi đề bài.

## Thiết kế và tài liệu phục vụ phản biện

- Khi nhận đề, chốt actor, user journey, use case, quy tắc nghiệp vụ, các trạng thái và luồng lỗi; thiết kế API, dữ liệu, quyền truy cập và giao diện trước các vùng phụ thuộc nhau.
- Duy trì nguồn sự thật cho kiến trúc, API, schema, task và các giả định. Ghi rõ thiết kế dự kiến hay đã triển khai; cập nhật khi code thay đổi.
- Chuẩn bị 5 biểu đồ trọng tâm ở dạng dễ chỉnh sửa (Mermaid/PlantUML hoặc tương đương): Use Case tổng quát (actor/tính năng), Sequence (luồng chính và nhánh lỗi), Collaboration/Communication (đối tượng và thông điệp đánh số), ERD (entity/PK/FK/quan hệ/cardinality hoặc mô hình dữ liệu tương ứng), System Architecture (web/app/API/auth/data/dịch vụ, trust boundary và triển khai). Thêm Activity Diagram nếu hữu ích.
- Không vẽ sơ đồ giả chức năng chưa có hoặc khẳng định thiết kế đã chạy. Dùng biểu đồ có thể giải thích trong demo; giữ bản nguồn, đối chiếu với contract/code.
- Chứng minh giá trị bằng luồng demo và dữ liệu thử phù hợp; ghi nguồn/sự cho phép của dữ liệu; phân biệt dữ liệu giả lập với dữ liệu thật. Không làm số liệu hiệu năng/độ chính xác/tác động xã hội không có bằng chứng.

## Bảo mật và độ tin cậy

- Xem xét rủi ro theo nghiệp vụ và OWASP API Security/cheat sheets: xác thực, phân quyền theo vai trò và theo từng tài nguyên (không tin user ID/role do client tự khai), validation phía server, giới hạn kích thước/tần suất, SQL parameterized hoặc ORM dùng an toàn, kiểm soát upload/URL/webhook nếu có.
- Áp dụng quản lý secret bằng cấu hình môi trường, không log dữ liệu nhạy cảm; chỉ cho phép origin/permission cần thiết; HTTPS khi triển khai phù hợp; xử lý lỗi không tiết lộ nội bộ. Không tự tạo cơ chế auth thay thế phần chung.
- Dữ liệu cần constraint và quan hệ nhất quán; cân nhắc transaction, chống trùng, idempotency, concurrency và migration khi nghiệp vụ yêu cầu. Không dùng dữ liệu cá nhân thật để test nếu không được phép.
- Khi tích hợp API/AI bên ngoài: timeout, giới hạn chi phí, kiểm tra kết quả, xử lý lỗi/fallback nếu phù hợp; không gửi dữ liệu nhạy cảm không cần thiết; coi đầu ra AI là dữ liệu không đáng tin, không cho phép bỏ qua quyền truy cập.
- Kiểm thử bảo mật chỉ với môi trường/team được cấp phép: ca chưa đăng nhập, sai role/owner, dữ liệu sai, truy vấn an toàn, giới hạn đăng nhập/request, secret và dependency. Test nhỏ có kiểm soát, không tấn công hệ thống ngoài phạm vi, không tạo lưu lượng DoS/DDoS. Nmap là công cụ khảo sát, không phải lỗ hổng; rate limit không chứng minh chống DDoS hoàn toàn.
- Ghi rủi ro, kiểm soát, test thực tế và giới hạn. Không khẳng định an toàn tuyệt đối hay không còn lỗ hổng.

## Definition of Done và “Làm tới đâu, hiểu tới đó”

Một task hoàn thành khi tiêu chí nghiệm thu đã đạt, tích hợp phù hợp với contract, có kiểm thử thực tế hoặc ghi rõ phần chưa xác minh, tài liệu liên quan được cập nhật, không có lỗi nghiêm trọng còn mở và người phụ trách có thể giải thích. Phân biệt DONE, BLOCKED, PARTIAL, NOT TESTED. Không bỏ qua lỗi, xóa assertion hay sửa test chỉ để có màu xanh.

Sau mỗi task, agent báo cáo ngắn gọn bằng tiếng Việt:
1. Task giải quyết vấn đề gì và giá trị của nó?
2. File tạo/sửa, vai trò từng file?
3. Luồng nghiệp vụ và dữ liệu từ input đến output; lỗi được xử lý ra sao?
4. Tại sao chọn giải pháp này, có trade-off gì?
5. Test nào đã chạy, lệnh và kết quả quan sát được?
6. Hạn chế, lỗi, phần chưa test, dependency và việc cần bàn giao?
7. Kiến thức cần nắm và 2–3 câu hỏi phản biện kèm cách trả lời đúng thực tế?

Không giải thích từng dòng trừ khi người dùng yêu cầu; ưu tiên hiểu toàn hệ thống, không chỉ task của mình.

## Release và trình bày

- Tách mốc tích hợp và code freeze trước deadline. Ưu tiên xử lý lỗi chặn demo; sau freeze chỉ sửa lỗi quan trọng được thống nhất.
- Chuẩn bị lệnh chạy, cấu hình mẫu không secret, dữ liệu demo reset an toàn, hướng dẫn triển khai và rollback phù hợp; kiểm tra bản chạy thực tế web/app, đường dẫn demo, mạng và dịch vụ.
- Có demo chính và demo dự phòng (video/screenshot/local nếu phù hợp). Ghi trung thực cái đã chạy, cái còn hạn chế; không dùng mock như bằng chứng tích hợp thật.
- Trình bày: vấn đề → người dùng → giải pháp → demo → kiến trúc/luồng dữ liệu → bảo mật & kết quả test → giá trị, hạn chế và hướng phát triển. Mỗi thành viên nắm toàn bộ câu chuyện và có thể trả lời câu hỏi kỹ thuật liên quan.
