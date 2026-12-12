# ShipCODE SENTINAL — Security review

**Phụ trách:** Trung Khang. **Phối hợp review và tích hợp:** Nguyên Khang + Long.

`trkhang/status.md` ghi task/tiến độ của Trung Khang. Code Voice nằm ở `backend/app/modules/voice_scam/`; helper files/privacy/audio ở `backend/app/services/preprocessing/`. Thư mục này chứa ghi chú review an toàn, không source runtime.

- Authentication, authorization và quyền truy cập dữ liệu.
- Bảo mật API, validation, quản lý secret và dữ liệu nhạy cảm.
- Các tình huống kiểm thử bảo mật của nghiệp vụ thực tế.

Ma trận test: [docs/test-plan.md](../../docs/test-plan.md). Task TK-01/02/03: [plan.md](../../plan.md). Nội dung review chỉ ghi khi đã xem/test thực tế:

```text
Task / reviewer / commit / môi trường:
Phạm vi và rủi ro:
Cách kiểm tra có kiểm soát:
Kết quả / bằng chứng đã redact:
File cần sửa / người sở hữu:
Regression test sau sửa:
Phần chưa kiểm chứng:
```

Hiện **chưa có security controls/test runtime nào được nghiệm thu**. Không lưu secret, payload người thật hoặc bản ghi âm gốc ở đây; không quảng bá rate limit như chống DDoS tuyệt đối.
