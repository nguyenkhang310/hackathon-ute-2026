# Đối chiếu web → app — 12/12/2026

Yêu cầu hiện hành: có thương hiệu ở góc trái, tổng quan và đầy đủ đích điều hướng/chức năng của web. Chỉ viết `frontend/app/`. API server vẫn của nhóm backend; không dựng server nghiệp vụ, tài khoản hay dịch vụ cộng đồng riêng.

| Đích trên web | Đích trong app | Luồng đã triển khai | Nguồn dữ liệu / giới hạn |
| --- | --- | --- | --- |
| Tổng quan | `/` | Thống kê 7/14/30 ngày, chọn ngày trên biểu đồ, phân bổ nguy cơ, kiểm tra nhanh, gần đây | Mặc định lấy kết quả trong phiên; dữ liệu mẫu chỉ khi chủ động chọn |
| Tin nhắn & hình ảnh | `/message` | Nhập/dán, ảnh/camera, consent, ví dụ text/ảnh, hủy/thử lại | API thật; ảnh chỉ gửi khi đồng ý |
| Liên kết & QR | `/link` | URL/QR, ví dụ, prefill từ Graph, chi tiết domain/URL, stages/ML/TI/evaluation khi API trả | API thật; không tự mở URL/QR và không tự gửi khi prefill |
| Tuyển dụng | `/job` | Text/ảnh, ví dụ, chỉ số tiêu chí, lương/giả định, HIT/CLEAR, nguồn và bước xác minh | API thật; chỉ số tiêu chí không phải xác suất, không hạ nhãn nguy cơ backend |
| Giọng nói | `/voice` | WAV/MP3, mặc định local_only, opt-in Google, transcript đã che, chi tiết âm học | API thật; WAV mẫu là im lặng, không chứng minh chất lượng mô hình/giọng Việt |
| Lịch sử phân tích | `/recent` | Tìm không dấu, lọc module/nguy cơ, mở kết quả, xóa có xác nhận, tắt ghi lịch sử mới | RAM, tối đa 100 kết quả; không API history/auth; chế độ mẫu tách khỏi phiên thật |
| Cảnh báo cộng đồng | `/community`, `/report` | Tìm, lọc loại, nổi bật/mới/của tôi, tạo báo cáo có chi tiết/ẩn danh, hữu ích có hoàn tác, chuyển Graph | Catalog mẫu của web + bản nháp trong RAM; chưa gửi/kiểm duyệt cộng đồng |
| ScamGraph | `/graph` | Chọn nút, xem láng giềng, tìm đối tượng, focus từ cảnh báo, tạo báo cáo, prefill URL | Đồ thị mẫu, không xác minh danh tính hay tra nguồn trực tiếp |
| Người thân tin cậy | `/contacts`, `/contact-edit` | Thêm, che số, xóa có xác nhận, tùy chọn chia sẻ | Mẫu + RAM; chưa gửi lời mời/SMS/cảnh báo tự động; chia sẻ kết quả bằng sheet hệ điều hành |
| LLM Gateway | `/gateway` | Thống kê/lưu lượng mẫu, chính sách có trạng thái và ghi nhật ký, xem request | Bản xem trước; không áp chính sách vào lưu lượng thật |
| AI Agent Security | `/agents` | Tạm dừng/bật tất cả, quyền từng công cụ, approve/reject và nhật ký | Mô phỏng; không chạy agent, chuyển tiền hay gửi email |
| Security Logs | `/logs` | Tìm, lọc severity, CSV theo đúng bộ lọc, chống công thức bảng tính | Nhật ký mẫu + thao tác phiên; web download, native chia sẻ file cache rồi dọn |
| Hướng dẫn | `/guide`, `/article` | Tìm không dấu, sáu chủ đề, nguồn, chuyển sang kiểm tra | Nội dung tĩnh/cùng catalog bằng chứng web; không mở liên kết người dùng tự nhập |
| Hồ sơ & cài đặt | `/settings`, `/profile` | Sửa hồ sơ có validation, sáng/tối/hệ thống, rung, tùy chọn lịch sử và thông báo, xóa có xác nhận | Chỉ theme/rung persist. Hồ sơ/tùy chọn khác trong RAM; 2FA ghi chưa có dịch vụ tài khoản, không tạo trạng thái bảo mật giả |

Thông báo trong phiên có đọc từng mục/đọc tất cả và dẫn đúng đích; không giả push/email. Bốn tab cấp cao là Tổng quan, Kiểm tra, Cộng đồng, Thư viện. Bốn module nằm dưới Kiểm tra, giữ bản nháp riêng kể cả khi pop/push màn hình; logo đưa về Tổng quan. URL `/check?kind=...` cũ vẫn chuyển đúng module, giá trị sai về `/scan`.

`workspace-data.ts` giữ nguyên các seed không phải history từ web tại thời điểm triển khai và ghi rõ nguồn; không import React DOM hay runtime web sang native. `sample-history.ts` là dữ liệu tự soạn riêng với MOCK/UNKNOWN khi chưa đủ dữ liệu, không tạo kết luận SAFE giả. Unit test đối chiếu đủ 14 PageId của web để phát hiện thiếu đích khi web đổi.

## Cần nắm và câu hỏi phản biện

1. **Vì sao có số liệu mẫu nhưng tổng quan mặc định là 0?** Tổng quan mặc định đếm kết quả của phiên thật. Chỉ khi chọn dữ liệu mẫu mới xem bố cục với số liệu; không trộn hai nguồn để tạo thành tích hay lịch sử giả.
2. **Tại sao có nút phê duyệt mà không chuyển tiền?** Đó là luồng mô phỏng tương ứng web, được gắn nhãn ngay trên màn hình. Quyết định chỉ thay đổi hàng chờ và nhật ký trong RAM; chưa có dịch vụ agent/gateway để thực thi.
3. **Làm sao thành sản phẩm đa thiết bị thật?** Cần backend auth/ownership, API history/report/contacts/notifications cùng retention/consent, sau đó nối adapter. Đợt này không đổi contract hoặc nhận ownership backend của session khác; không dùng localStorage thay bảo mật máy chủ.

Kết quả kiểm tra và phần native chưa kiểm chứng: [VERIFICATION.md](VERIFICATION.md).
