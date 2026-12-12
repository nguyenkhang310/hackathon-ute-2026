# ShipCODE SENTINAL — Web

Hệ thống hỗ trợ nhận diện và cảnh báo lừa đảo trực tuyến bằng AI.
React 19, TypeScript, Vite 8 và Tailwind CSS 4. Có form tin nhắn/ảnh, URL/QR và tuyển dụng để từng thành viên nối module theo API chung. Adapter HTTP đã có validation response, xử lý lỗi, retry thủ công và Hủy; không lưu nội dung vào localStorage.

## Chạy

Node >=22.12.0 và npm. Một lockfile duy nhất: `package-lock.json`.

```sh
npm ci
npm run dev
npm run typecheck
npm test
npm run build
npm run preview
```

Chạy trong `frontend/web`. Dev server mặc định http://127.0.0.1:5173; proxy `/api` tới http://127.0.0.1:8000. Không đưa Gemini key hay bot token vào frontend.

## Cấu hình và tích hợp

Mặc định gửi `POST /api/v1/analyze` qua proxy đến backend ở cổng 8000. Copy `.env.example` thành `.env.local` nếu cần đổi cấu hình; `VITE_API_PROXY_TARGET` là địa chỉ backend local của bạn. Khởi động lại Vite sau khi đổi env. Backend cần tuân thủ [API v1](../../docs/api.md); không trả riêng `ModuleResult` thay cho `AnalysisResponse`.

- Text/URL/job: JSON; ảnh/QR: multipart một file. Ảnh ở tab tuyển dụng có `module_hint=job_scam`, tab URL/QR có `module_hint=phishing`.
- `src/lib/analysisClient.ts`: transport; `apiResponse.ts`: validate và map contract sang UI. Không tính risk trên frontend, không chuyển sang mock khi API lỗi.
- Muốn xem giao diện offline: đặt `VITE_API_BASE_URL=` trong `.env.local`. Kết quả mẫu được ghi rõ; nội dung tùy ý không bị coi là đã phân tích.
- Voice/video đã gỡ khỏi menu và màn hình phân tích hiện hành; enum và phần đọc lịch sử cũ được giữ để tương thích. API không hỗ trợ audio/video cần trả 415.

## Kiểm tra Phishing trên giao diện

Khởi động backend chung ở cổng 8000, sau đó chạy `npm run dev` và mở mục **Liên kết & QR**. Gửi một URL để kiểm tra luồng HTTP thật. API lỗi sẽ hiện lỗi và nút thử lại; không thay bằng kết quả giả lập. Cấu hình URL backend theo mục phía trên nếu máy dùng cổng khác.

Khi backend trả optional `phishing_details`, kết quả bổ sung ba nguồn bằng chứng:

- **Mô hình ML chạy local:** hiển thị ước lượng phishing, ngưỡng và model ID do backend cung cấp. Nhãn ghi rõ ước lượng chưa hiệu chuẩn; với nhiều URL, đây là giá trị cao nhất. Không gọi giá trị này là độ chắc chắn hoặc điểm rủi ro cuối cùng.
- **Quy tắc kỹ thuật:** số dấu hiệu và trạng thái đầy đủ/một phần/chưa khả dụng. Chi tiết dấu hiệu ở phần bằng chứng của kết quả.
- **Threat Intelligence:** phân biệt có cảnh báo, chưa thấy cảnh báo, lỗi dịch vụ, URL nhạy cảm bị giữ lại và chưa cấu hình key. Chưa tìm thấy trong danh sách không chứng minh URL an toàn. Nguồn cảnh báo không phải nhãn chuẩn dùng để chấm độ chính xác ML.

Trạng thái từng bước và giải thích Gemini (nếu backend cung cấp) nằm ngay bên dưới. Giao diện giữ nguyên `risk_level` từ backend; không cộng điểm hoặc dùng Gemini để sửa kết luận. Backend cũ không có `phishing_details` vẫn hiển thị được kết quả chung.

Để thử QR, chọn **Ảnh QR**, chọn ảnh có sẵn hoặc bấm **Chụp QR bằng camera**, rồi bấm **Kiểm tra**. Camera dùng khả năng chụp ảnh của trình duyệt/điện thoại; đây chưa phải quét video liên tục. Desktop có thể mở hộp chọn tệp thay vì camera. QR được gửi đến backend để giải mã, không tự mở URL trong ảnh. Có thể dùng ảnh QR tạo từ URL dữ liệu đã có để kiểm tra pipeline; ảnh tổng hợp không thay thế kiểm thử camera trên điện thoại thật.

Các trang lịch sử, cộng đồng, đồ thị, danh bạ và dashboard là prototype. Kết quả từ fixture được ghi “Ví dụ có sẵn”; không đặt nhãn bản demo trên thanh đầu trang. Giữ nguyên những trang thiết kế này trong lượt nhập mã.

## Tài nguyên

- `src/assets/shipcode-logo.png`: dùng đúng logo người dùng vừa cung cấp, giữ nguyên bytes.
- Ba ảnh trong `public/samples/` được tạo lại từ nội dung synthetic vì bản tải về chỉ chứa con trỏ LFS: biên lai minh họa, ảnh mờ và QR chứa `https://bank-login.invalid/verify`. Không phải dữ liệu/giao dịch thật; QR không tự mở liên kết.
- Nội dung giao diện dùng Arial/Helvetica từ hệ thống, thống nhất tiêu đề, nhãn và số liệu. Riêng chữ SENTINAL giữ font Barlow Condensed, kiểu nghiêng và hiệu ứng màu nguyên bản; logo ảnh giữ đúng bản người dùng gửi. Font thương hiệu và bộ icon Material Symbols tải từ Google Fonts.

Kiểm chứng lượt tích hợp Phishing ngày 12/12/2026: `npm test` (33 kiểm tra contract/HTTP/module hint/lỗi/cancel/timeout, extension Phishing và render bằng chứng), `npm run build` (gồm typecheck) đều thành công. Test render có kiểm tra nhãn chưa hiệu chuẩn, kết quả ML chưa khả dụng, escape nội dung ngoài và gỡ entry Voice. Manager đã dùng Chrome thật gửi URL → POST 200 → kết quả ML/TI trên giao diện; viewport 1440×1100 và mobile emulation 390×844 không tràn ngang. Sáu ảnh QR đã đi HTTP → PostgreSQL thật; chưa tự động hóa chọn ảnh trong browser hoặc kiểm camera điện thoại thật. History, cộng đồng, đồ thị và dashboard hiện là prototype trong bộ nhớ. Xem root README để chạy backend/model và tạo Safe Browsing key.

Nếu Vite báo `Found another Vite dev process`, server của dự án đã chạy. Mở URL được báo (ưu tiên `http://127.0.0.1:5173`) để sử dụng; không chạy thêm server hoặc dùng `--bypass-lock`. Muốn khởi động lại, dừng server cũ bằng Ctrl+C ở terminal đang chạy nó rồi chạy `npm run dev`.
