# ShipCODE SENTINAL — Product brief

Trạng thái: **đã chốt kế hoạch triển khai; chưa có code ứng dụng**.

## Bài toán và người dùng

Đề Hackathon HCM-UTE 2026 là **AI Defense & Anti-Scam**. Team chọn nhánh Anti-Scam trước: giúp người dùng nhận diện dấu hiệu lừa đảo trước khi bấm link, gửi thông tin cá nhân hoặc chuyển tiền.

Ưu tiên gia đình/cha mẹ/người lớn tuổi và sinh viên tìm việc. Giao diện tiếng Việt, chữ dễ đọc, cảnh báo dựa trên bằng chứng và hướng xử lý cụ thể.

## Phạm vi được chọn

Ba nhóm chức năng người dùng: (1) gửi nội dung đa định dạng; (2) nhận mức nguy cơ, bằng chứng và hành động; (3) sử dụng luồng đó trên desktop/điện thoại qua web responsive. Bốn module nội bộ là **Phishing — Nghĩa; Scam Assistant — Nguyên Khang; Voice Scam — Trung Khang; Job Scam — Long**.

Input P0: text, URL, ảnh PNG/JPEG, QR, audio WAV/MP3 và nội dung tuyển dụng. Định dạng chỉ bật sau khi owner kiểm tra đường xử lý thực tế. QR không đọc được phải báo rõ; audio chưa có provider thật phải thể hiện thiếu dữ liệu hoặc demo giả lập.

Một submission có thể chạy nhiều module, dùng chung API và Risk Fusion. Kết quả có tối đa 3 lý do, 3 khuyến nghị, bằng chứng đã che dữ liệu và ghi rõ giới hạn.

## Không thuộc P0

Native app, bot Telegram/Zalo, extension, video, ScamGraph/history công khai, mô hình deepfake sinh trắc học, LLM Gateway dashboard và AI Agent Security. Chỉ xem xét sau Gate 4 và phân công riêng. Không thêm login cho trang phân tích công khai nếu chưa có nhu cầu; tính năng riêng tư tương lai bắt buộc có auth/ownership phù hợp.

## Công nghệ và nghiệm thu

Kế hoạch dùng React/TypeScript/Vite, FastAPI/Pydantic trên Python 3.12, PostgreSQL, Google GenAI SDK qua adapter chung và mock rõ nhãn. Xem [quyết định](decisions.md); chưa cài hoặc khóa phiên bản.

Nghiệm thu bằng một luồng chạy thật cho từng module, ít nhất một input chạy đa module, fallback không trả an toàn giả, kiểm thử dữ liệu thường/đáng ngờ và demo trên desktop/điện thoại. Mock chỉ nghiệm thu Foundation, không nghiệm thu AI/OCR/STT thật.

## Thông tin còn phải xác minh

- Deadline, hình thức nộp, chính sách dùng API AI bên ngoài: chưa có xác nhận trong repo.
- Gemini model/key, modality/quota, nguồn domain/reputation, hosting: chưa xác minh.
- PDF đề thi chỉ nêu chủ đề và hướng tham khảo, không có trọng số chấm điểm; bốn module là lựa chọn của team.
- PDF/plan tên cũ giữ local làm tài liệu nguồn. Bộ tài liệu bàn giao hiện tại đủ để agent bắt đầu; không yêu cầu thành viên có bản nguồn local.

Task và trình tự: [plan.md](../plan.md). Phân công kỹ thuật và ownership: [AGENTS.md](../AGENTS.md).
