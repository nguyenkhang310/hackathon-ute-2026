# ShipCODE SENTINAL — Expected contract fixtures

Các JSON ở đây là **kết quả kỳ vọng giả lập cho UI/contract**, không phải kết quả detector đã chạy, nguồn threat intelligence hay số liệu đánh giá. Màn hình preview fixture luôn có banner “Dữ liệu giả lập”, kể cả payload đang mô phỏng mode RULES_ONLY trong tình huống provider lỗi.

| File | Input minh họa | Trạng thái cần trình diễn |
| --- | --- | --- |
| [phishing.response.json](phishing.response.json) | `https://bank-login.invalid/verify` — domain giả lập | SUSPICIOUS, không khẳng định malicious |
| [scam_assistant.response.json](scam_assistant.response.json) | “Gửi mã OTP để tránh khóa tài khoản.” | Strong rule → DANGEROUS trong fixture |
| [voice_scam.response.json](voice_scam.response.json) | Transcript giả lập “Đừng gọi cho ai, chuyển tiền ngay giúp tôi.” | SUSPICIOUS, không xác minh giọng/danh tính |
| [job_scam.response.json](job_scam.response.json) | “Chuyển khoản phí kích hoạt trước khi nhận việc.” | Hard floor theo yêu cầu phí nhận việc |
| [unknown.response.json](unknown.response.json) | Provider không khả dụng, chưa đủ evidence | NEED_REVIEW/UNKNOWN, RULES_ONLY, không SAFE |
| [partial.response.json](partial.response.json) | Job có evidence mạnh nhưng Phishing lỗi | PARTIAL vẫn giữ DANGEROUS, không mất bằng chứng |
| [ordinary.response.json](ordinary.response.json) | Nội dung thường, mọi bước cần thiết hoàn tất trong fixture | SAFE có giới hạn, nhãn MOCK rõ |

Owner module phải tự tạo input/image/QR/audio fixtures có nhãn trong thư mục module và chạy detector để so sánh; JSON ở đây không thay bước đó. Strong rule/evidence là mục tiêu cần implement/review, không phải control đã được chứng minh.

Long là writer bộ contract dùng chung. Nếu đổi field/enum, cập nhật toàn bộ fixture và API doc trong cùng thay đổi. Đọc [API contract](../api.md) và [Risk Fusion](../decisions.md) trước khi diễn giải các mức.
