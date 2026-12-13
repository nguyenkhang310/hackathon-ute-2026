# ShipCODE SENTINAL — Hướng dẫn coding agent

Đọc [README](README.md) để chạy dự án. Trước khi sửa luồng phân tích, đối chiếu [API](docs/api.md), [kiến trúc](docs/architecture.md), [quyết định](docs/decisions.md) và `AGENTS.md` gần file nhất. Đọc source và test hiện hữu để kiểm tra trạng thái thật của tính năng. Viết đúng tên sản phẩm **ShipCODE SENTINAL**.

## Quyền sở hữu

| Thành viên | Phạm vi |
| --- | --- |
| Nguyên Khang | Frontend, Scam Assistant, image/OCR và Voice. Voice worker và huấn luyện có dependency riêng. |
| Long | Job Scam, HTTP API, schema, orchestration/Risk Fusion, dependency và cấu hình backend chung. |
| Trung Khang | AI Defense và bảo mật, nguồn/kiểm chứng và privacy của Job Scam, helper files/privacy/audio, security tests. |
| Trung Nghĩa | Phishing, dữ liệu, migration, AI provider, text preprocessing và Telegram. |

Chi tiết chia file Job Scam nằm trong [AGENTS của module](backend/app/modules/job_scam/AGENTS.md). Một writer mỗi file. Thay đổi API, schema, entrypoint, dependency hoặc cấu hình dùng chung cần phối hợp với người phụ trách và cập nhật contract cùng lượt sửa.

## Phát triển và kiểm chứng

- Source backend nằm trong `backend/app/`. Web, app và các adapter dùng API chung. Giữ tương thích với caller hiện tại và dữ liệu đã có.
- Detector trả căn cứ và kết quả theo schema. Điều phối và mức rủi ro cuối nằm ở luồng phân tích chung. Kiểm tra output AI và giữ bằng chứng có thể đối chiếu.
- Kiểm tra đầu vào, quyền truy cập, kích thước và tần suất. Với upload, URL và webhook, giữ các biện pháp kiểm soát của luồng hiện có. Test bảo mật ở môi trường được cấp phép.
- Secret ở cấu hình môi trường. Giữ raw audio, checkpoint lớn, dữ liệu cá nhân và kết quả nhạy cảm ở ngoài Git. Dùng fixture đã khử thông tin hoặc dữ liệu giả lập cho test.
- Chạy kiểm tra phù hợp với thay đổi. Ghi lệnh, kết quả quan sát được và giới hạn trong bàn giao. Gắn nhãn cho dữ liệu minh họa và phân biệt kết quả mock với dịch vụ thật.

## Git

Khi người dùng duyệt đợt sửa repo, kiểm tra rồi commit và push trực tiếp lên `main` trong cùng đợt, trừ khi người dùng yêu cầu giữ local. Giữ thay đổi của đồng đội, xử lý xung đột theo cả hai phía. Tránh reset, clean và force-push. Xác nhận SHA trên remote trước khi bàn giao. Deploy và tạo tài nguyên mới cần yêu cầu riêng.
