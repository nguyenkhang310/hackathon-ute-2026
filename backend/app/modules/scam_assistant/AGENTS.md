# ShipCODE SENTINAL — AI Scam Assistant

**Owner: Nguyên Khang. Task NK-02; frontend NK-01/03/04.** Kế thừa root và `backend/AGENTS.md`.

## Đọc và phạm vi

Đọc [API](../../../../docs/api.md) và [hướng dẫn tích hợp](INTEGRATION.md). Image/OCR nằm tại `backend/app/services/preprocessing/image.py`.

## Triển khai

- Text/ảnh tin nhắn/biên lai → rules + structured provider chung → ModuleResult. Không key/client Gemini riêng.
- OCR một lần qua adapter chung; dùng lại text cho Job/URL. Không đọc được phải báo thiếu dữ liệu, không bịa chữ hoặc chứng cứ.
- Xử lý giả ngân hàng/cơ quan/người thân, xin OTP/password, giục chuyển tiền; test phủ định và lời cảnh báo phòng tránh.
- Trích entity qua helper chung; URL/tuyển dụng để orchestrator gọi detector tương ứng, không tự import/copy rule Job Scam/Phishing.
- Evidence phải khớp text/OCR đã có và được mask; không khẳng định biên lai là giao dịch thật/giả chỉ từ ảnh.
- Không quyết định risk cuối/ghi DB/đưa HTTP response trong detector. Field/method mới phải thống nhất Long.

## Nghiệm thu

10–15 mẫu giả lập có tin thường, scam, phủ định, prompt injection, ảnh rõ/mờ. Một text và một ảnh được hỗ trợ đi hết API/web; OCR mock phải có nhãn, không đánh DONE OCR thật. Ghi lệnh/thiết bị/giới hạn khi bàn giao.
