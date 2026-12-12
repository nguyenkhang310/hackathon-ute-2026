# Dữ liệu tự tạo của NK-02

`cases.json`: 44 tình huống tiếng Việt do agent tự viết cho task của Nguyên Khang ngày 2026-12-12, không phải tin nhắn thu thập từ người thật. Domain `.example/.invalid` là giả lập. Nhãn `suspicious/ordinary` mô tả kịch bản tác giả dự định, **chưa được cả team review** và không xác nhận hành vi phạm tội.

- `sa01`–`sa20`: nhóm dấu hiệu nhạy cảm và một case prompt injection.
- `sa21`–`sa40`: lời khuyên/phủ định và giao tiếp bình thường.
- `sa41`–`sa44`: ca khó, giữ nguyên trong đánh giá để lộ giới hạn, không loại khỏi mẫu số.
- `expected_codes` chỉ là các mã tối thiểu để regression; ca `challenge=true` không bị ép phải đúng rule trong unit test. Evaluator luôn báo toàn bộ ca lệch nhãn.
- Đây là mẫu dùng khi phát triển, không phải tập đánh giá độc lập/held-out; không sử dụng các tỷ lệ này làm tuyên bố độ chính xác thực tế.

Ảnh tự dựng từ chữ giả lập bằng Pillow, không chụp app/khách hàng thật, không có giao dịch thật:

| File | Nội dung dự định | Test thực sự kiểm gì? |
| --- | --- | --- |
| `images/otp_request.png` | Tin yêu cầu gửi mã OTP | Upload PNG thực → gọi extraction mock → phân tích rule/structured mock → cleanup |
| `images/ordinary.png` | Lời khuyên không gửi OTP và hẹn họp | Upload PNG thực → extraction/text mock → không báo nhầm OTP; đã có diagnostic vision thật, xem LIVE_TESTS.md |
| `images/unreadable.png` | Bản làm mờ từ fixture đầu | Nhánh provider trả không đọc được → không bịa text/không đủ coverage |

Cả ba ảnh kích thước 900×320. Unit test vision mock trả text được gán sẵn, không nhìn pixel để nhận diện. Đã chạy diagnostic vision REAL riêng và đối chiếu text chuẩn hóa (giữ dấu, bỏ khác biệt hoa/thường/khoảng trắng) với nội dung tự dựng: xem [LIVE_TESTS.md](../LIVE_TESTS.md). Ba ảnh không đại diện ảnh người dùng; cần bổ sung ảnh crop/nhiễu/biên lai và review trên tập độc lập trước tuyên bố độ chính xác.

## Kết quả rule đã đo trong phiên triển khai

Lệnh: `PYTHONPATH=backend python -m app.modules.scam_assistant.evaluate`.

Trên 44 mẫu: 20 suspicious có rule hit, 2 suspicious không hit, 2 ordinary có hit, 20 ordinary không hit. Precision/recall theo **rule signal** đều 0.9091, false-positive rate 0.0909. Đây không phải risk fusion, không gọi “no hit” là SAFE và không đo accuracy Gemini/ảnh.

Bốn ca sai: `sa41` xin mã nói vòng vo; `sa42` điều tra bằng từ đồng nghĩa/phân tán; `sa43` xin tiền gấp hợp lệ; `sa44` cài remote support hợp lệ. Ngữ cảnh và AI có thể giúp, nhưng cần kiểm thử thật để chứng minh. Lệnh evaluator tính lại kết quả từ code hiện tại; bảng này chỉ là snapshot ngày triển khai.
