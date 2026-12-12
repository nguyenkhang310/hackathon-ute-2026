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

Không lưu secret, payload người thật hoặc bản ghi âm gốc ở đây; không quảng bá rate limit như chống DDoS tuyệt đối.

## Review đã thực hiện

```text
Task / reviewer / commit / môi trường: TK-01 (+ phần TK-02/TK-03) / Trung Khang / nhánh feat/voice-scam / Windows 11, Python 3.12.10, venv test ngoài repo
Phạm vi và rủi ro: upload file (size, MIME giả, đuôi giả, pixel bomb, file hỏng, traversal filename, file bị antivirus khóa, cleanup), che PII trong text, transcript chứa câu ra lệnh AI, audio im lặng
Cách kiểm tra có kiểm soát: unit test cục bộ với dữ liệu tự tạo/giả lập (backend/tests/security, backend/app/modules/voice_scam/tests); không mạng, không hệ thống ngoài
Kết quả / bằng chứng đã redact: 108 passed; chi tiết lệnh và output trong trkhang/status.md
File cần sửa / người sở hữu: tích hợp call site prepare_file/mask_text/cleanup_stale_files ở L-02/L-04 (Long); has_speech trong provider ASR (Nghĩa, N-01)
Regression test sau sửa: OSError khi antivirus chặn file → test_file_blocked_by_os_or_antivirus_is_a_controlled_error
Phần chưa kiểm chứng: API/CORS/rate limit/log redaction/fusion (SEC-03..05, 07, 09, 10) chưa có runtime; chưa test trên hosting thật
```

Chỉ các kiểm soát trong bảng trên có bằng chứng test. Các control còn lại vẫn là mục tiêu thiết kế.
