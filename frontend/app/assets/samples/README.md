# Dữ liệu tự soạn để thử giao diện

- `message-otp.png`: ảnh dựng từ chữ “Tài khoản sắp bị khóa. Hãy gửi mã OTP để xác minh ngay.”, không phải tin nhắn/người dùng thật.
- `qr-invalid.png`: QR cho `https://sentinal-sample.invalid/`. `.invalid` dành cho dữ liệu không phải website thật; ứng dụng không tự mở URL.
- `silence.wav`: PCM mono 16-bit, 16 kHz, 2,5 giây toàn mẫu 0; không có giọng người. Dùng để xem nhánh thiếu dữ liệu âm thanh, không dùng làm benchmark/model accuracy.

File mẫu được đóng gói với app. Chọn ví dụ chỉ nạp vào form; vẫn phải bấm Kiểm tra, đồng ý ảnh hoặc bật opt-in audio nếu muốn gửi ra ngoài. Không thay file người dùng bằng kết quả giả lập.
