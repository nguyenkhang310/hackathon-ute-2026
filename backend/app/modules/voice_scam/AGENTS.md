# ShipCODE SENTINAL — Voice Scam

Kế thừa [AGENTS ở root](../../../../AGENTS.md). Đọc [Voice README](README.md), [API](API.md) và [benchmark](BENCHMARK.md).

- Nguyên Khang phụ trách tích hợp Voice. Giữ dependency của worker và từng adapter huấn luyện riêng khỏi lock backend.
- Chuẩn hóa và kiểm file trước khi chạy model. Gửi audio qua provider ngoài theo cấu hình và consent của request. Giữ giới hạn file/duration và dọn file tạm.
- Phân biệt cảnh báo từ transcript với kết quả model phát hiện giả giọng. Khi audio thiếu dữ liệu hoặc pipeline gặp lỗi, trả trạng thái tương ứng.
- Mọi thay đổi model, ngưỡng và preprocessing cần đối chiếu cùng manifest/split, đánh giá theo protocol và giữ bằng chứng về phạm vi kiểm chứng.
