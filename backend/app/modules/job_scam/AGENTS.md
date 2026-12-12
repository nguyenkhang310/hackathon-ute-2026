# ShipCODE SENTINAL — Job Scam Detection

**Owner: Long. Task L-03; tích hợp L-01/02/04/05.** Kế thừa root và `backend/AGENTS.md`.

## Đọc và phạm vi

Đọc toàn bộ plan và docs API/architecture/decisions/test-plan. Source module ở đây; image/OCR dùng shared helper của Nguyên Khang, provider dùng Nghĩa. Status: `backend/architecture-integration/long/status.md` từ repo root.

## Triển khai

- Text tuyển dụng hoặc OCR sẵn → rule/AI phù hợp → ModuleResult chuẩn. Không tự tạo OCR/provider/database riêng.
- Tìm đóng phí nhận việc, nạp tiền mở nhiệm vụ, xin OTP/credentials, ép gấp/đổi kênh. Lương cao/mô tả vague là yếu, không tự xác nhận công ty lừa đảo.
- Hard rule cần evidence và ngữ cảnh yêu cầu thực; “không thu phí”, lời cảnh báo hoặc trích dẫn để hỏi phải có test, không bắt từ khóa trần.
- Không copy general Scam Assistant. URL chuyển orchestrator gọi Phishing; không cross-import nội bộ detector.
- Giới hạn role detector: không ghi DB/HTTP hoặc tự set risk cuối; phần tích hợp do các file orchestration/fusion riêng quản lý.

## Nghiệm thu

10–15 mẫu giả lập có bình thường, phí trước, top-up, vague, phủ định và prompt injection; output/evidence chuẩn. Một luồng API/UI và ảnh qua OCR chung nếu đã hỗ trợ. Cập nhật status Long, nêu dependency/giới hạn và kết quả đã chạy.
