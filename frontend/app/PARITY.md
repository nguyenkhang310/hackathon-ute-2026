# Phạm vi app SENTINAL

App dùng chung API kiểm tra Tin nhắn & ảnh, Liên kết & QR, Tuyển dụng và Giọng nói với web. Lịch sử trong app thuộc phiên hiện tại. Cẩm nang là nội dung hướng dẫn có thể tra cứu và dùng ngay.

Theo phản hồi mới, app khôi phục phong cách Tổng quan, các khối bo góc và thanh bốn mục, đồng thời nhóm lại thao tác và ổn định ô nhập. Thanh dưới gồm Tổng quan, Kiểm tra, Lịch sử và Thư viện. Số liệu Tổng quan lấy từ kết quả đã nhận trong phiên. Các trang mô phỏng Cộng đồng, ScamGraph, người thân, thông báo, hồ sơ, Gateway, Agents và Security Logs vẫn được gỡ theo yêu cầu bỏ bản xem trước. Xem luồng điều hướng và cách chạy trong [README](README.md).

**Cập nhật 13/12 (TK):** Gateway, Agents và Security Logs nay chạy thật trên backend, nên app có lại
khối **AI Defense** ở Tổng quan → `/defense/gateway`, `/defense/agents`, `/defense/logs` (stack iOS gốc),
cùng API `/api/v1/ai-defense/*` với web: duyệt trên điện thoại thì web thấy ngay cùng mã liên kết.
Màn Kết quả có thẻ "Trợ lý an toàn đề xuất N thao tác". Bảng màu hai hệ token đồng bộ với web
(navy `#01072E`, cam `#F77A0B`, nền `#F8F9FA`). Lịch sử kết quả vẫn theo phiên của từng thiết bị
(backend chưa có API lịch sử chung). E2E: `backend/security/trkhang/ui-tests/app-mobile.e2e.mjs`.
