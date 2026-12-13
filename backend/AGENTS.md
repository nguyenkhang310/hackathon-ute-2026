# ShipCODE SENTINAL — Backend

Kế thừa [AGENTS ở root](../AGENTS.md). Đọc [API](../docs/api.md), [quyết định kỹ thuật](../docs/decisions.md) và hướng dẫn trong module trước khi sửa.

- Entry point chung là `app.main:app`. Package detector tuân thủ contract dùng chung. Tránh import giữa các detector hoặc tự tạo server/DB riêng.
- Long phụ trách schema/API/orchestration, fusion và dependency chung. Trung Nghĩa phụ trách provider/dữ liệu/migration và text. Trung Khang phụ trách files/privacy/audio và test bảo mật. Nguyên Khang phụ trách image/OCR.
- Job Scam chia quyền ghi theo [AGENTS của module](app/modules/job_scam/AGENTS.md). Voice dùng [worker và dependency riêng](app/modules/voice_scam/README.md).
- Kiểm tra schema và đối chiếu bằng chứng từ AI. Việc đánh giá mức rủi ro cuối thuộc luồng phân tích chung.
