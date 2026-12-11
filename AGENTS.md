# Hướng dẫn coding agent

## Bối cảnh

Repo đang ở giai đoạn chuẩn bị thư mục cho hackathon web + app. Chưa nhận đề, chưa chọn stack.
Đọc `README.md`, `docs/brief.md` và `docs/api.md` trước khi thực hiện task.

## 1. Backend Architecture & Integration — Nguyên Khang và Long

- **Phạm vi:** `backend/architecture-integration/nkhang/`, `backend/architecture-integration/long/`; cùng phụ trách contract tại `docs/api.md`.
- Thiết kế kiến trúc backend và API contract.
- Phát triển các nghiệp vụ chính.
- Tích hợp module backend của các thành viên vào backend chung.
- Phối hợp Trung Khang về bảo mật và review code.
- Thống nhất entrypoint, giao diện module và cách dùng dữ liệu trước khi các nhóm triển khai.

## 2. Backend & Security — Trung Khang

- **Phạm vi:** `backend/security/trkhang/`; ghi chú bảo mật chung trong `backend/security/`.
- Authentication, Authorization.
- Bảo mật API và dữ liệu.
- Phát triển module nghiệp vụ được giao.
- Kiểm thử các tình huống bảo mật; phối hợp Nguyên Khang + Long để tích hợp.

## 3. Backend Features & Data — Trung Nghĩa

- **Phạm vi:** `backend/features-data/nghia/`.
- Database và nghiệp vụ được phân công.
- Tích hợp dịch vụ bên ngoài hoặc AI khi đề bài cần.
- Hỗ trợ kiểm thử và deployment; phối hợp Nguyên Khang + Long để tích hợp.

## 4. Frontend — chỉ Nguyên Khang

- **Phạm vi:** `frontend/web/` và `frontend/app/`.
- Phát triển giao diện web, mobile app và kết nối API theo contract chung.
- Không tạo thư mục tên thành viên trong frontend.

## Quy tắc chung

- Chưa nhận đề: chỉ cấu hình thư mục/tài liệu theo yêu cầu; không tự dựng app, cài dependency hoặc thêm tooling.
- Khi có đề: ghi MVP và task cụ thể vào `docs/brief.md`, chốt stack rồi mới viết code.
- Các thư mục backend là khu vực phân công trong cùng một backend; không tự tạo server hoặc database riêng cho từng thành viên.
- Web và app dùng chung API/nghiệp vụ backend khi phù hợp.
- Đổi API phải cập nhật `docs/api.md` và thống nhất với Nguyên Khang + Long cùng các bên sử dụng.
- Làm trong phạm vi task; giữ thay đổi của đồng đội. Phối hợp người phụ trách khi cần sửa cấu trúc hoặc phần dùng chung.
- Không đưa secret, token, mật khẩu hoặc dữ liệu người dùng vào repo hay frontend.
- Khi có code, chạy kiểm tra phù hợp; bàn giao cách chạy, kết quả và phần chưa kiểm chứng.
- Không tự commit, push hoặc deploy khi người dùng chưa yêu cầu.
