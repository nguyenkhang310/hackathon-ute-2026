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

- Text/URL/job: JSON; ảnh/QR/audio: multipart một file. Ảnh ở tab tuyển dụng có `module_hint=job_scam`, tab URL/QR có `module_hint=phishing`.
- `src/lib/analysisClient.ts`: transport; `apiResponse.ts`: validate và map contract sang UI. Không tính risk trên frontend, không chuyển sang mock khi API lỗi.
- Muốn xem giao diện offline: đặt `VITE_API_BASE_URL=` trong `.env.local`. Kết quả mẫu được ghi rõ; nội dung tùy ý không bị coi là đã phân tích.
- Các form được mở để team tích hợp độc lập. Điều đó không xác nhận mọi modality đã có backend. Voice/video hiện dừng theo kế hoạch; API chưa hỗ trợ cần trả 415. Không đưa key Gemini hay bot token vào env frontend.

Các trang lịch sử, cộng đồng, đồ thị, danh bạ và dashboard là prototype. Kết quả từ fixture được ghi “Ví dụ có sẵn”; không đặt nhãn bản demo trên thanh đầu trang. Giữ nguyên những trang thiết kế này trong lượt nhập mã.

## Tài nguyên

- `src/assets/shipcode-logo.png`: dùng đúng logo người dùng vừa cung cấp, giữ nguyên bytes.
- Ba ảnh trong `public/samples/` được tạo lại từ nội dung synthetic vì bản tải về chỉ chứa con trỏ LFS: biên lai minh họa, ảnh mờ và QR chứa `https://bank-login.invalid/verify`. Không phải dữ liệu/giao dịch thật; QR không tự mở liên kết.
- Nội dung giao diện dùng Arial/Helvetica từ hệ thống, thống nhất tiêu đề, nhãn và số liệu. Riêng chữ SENTINAL giữ font Barlow Condensed, kiểu nghiêng và hiệu ứng màu nguyên bản; logo ảnh giữ đúng bản người dùng gửi. Font thương hiệu và bộ icon Material Symbols tải từ Google Fonts.

Đã chạy `npm test` (20 kiểm tra contract/HTTP/module hint/lỗi/cancel/timeout), `npm run build` (gồm typecheck), Chrome desktop và responsive 390px. Phần backend chỉ được xem là tích hợp khi có kiểm thử thực tế riêng. History, cộng đồng, đồ thị và dashboard hiện là prototype trong bộ nhớ.

Nếu Vite báo `Found another Vite dev process`, server của dự án đã chạy. Mở URL được báo (ưu tiên `http://127.0.0.1:5173`) để sử dụng; không chạy thêm server hoặc dùng `--bypass-lock`. Muốn khởi động lại, dừng server cũ bằng Ctrl+C ở terminal đang chạy nó rồi chạy `npm run dev`.
