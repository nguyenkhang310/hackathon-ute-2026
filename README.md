# ShipCODE SENTINAL

**Giải Ba · Hackathon HCM-UTE 2026**

ShipCODE SENTINAL hỗ trợ người dùng kiểm tra tin nhắn và ảnh, liên kết và mã QR, tin tuyển dụng và bản ghi âm trước khi quyết định có nên tin hoặc làm theo. Web, app và bot Telegram dùng chung API phân tích. Nhánh AI Defense có cổng kiểm tra LLM, phê duyệt đề xuất của agent và nhật ký sự kiện.

[Xem slide thuyết trình](https://sentinal-shipcode.vercel.app/#slides/1) · [Hướng dẫn chạy demo](docs/DEMO_GUIDE.md)

## Chạy local

Cần Python 3.12, uv và Node.js 22.13 trở lên. Nếu chưa có `.env` ở root, sao chép từ [.env.example](.env.example). Có thể thử luật phân tích ngay với thiết lập mẫu. Tính năng Gemini cần key ở backend. Đọc [hướng dẫn Voice](backend/app/modules/voice_scam/README.md) để cấu hình model giọng nói.

Từ thư mục gốc hoặc `frontend/app`, mở cả bộ bằng một lệnh:

```sh
npm run demo
```

| Dịch vụ | Địa chỉ mặc định |
| --- | --- |
| API | `http://127.0.0.1:8000/api/v1/health` |
| Web | `http://127.0.0.1:5173/` |
| App Expo trên trình duyệt | `http://127.0.0.1:8081/` |
| Slide thuyết trình | `http://127.0.0.1:5180/` |

Lần đầu lệnh sẽ cài dependency còn thiếu. Khi có cấu hình tương ứng, lệnh khởi động PostgreSQL local theo Compose và bot Telegram theo quyền chat đã đặt. Với bot dùng chung, dừng poller cũ trước. Chạy `npm run demo -- --phone` để chọn Expo Go qua Wi-Fi/LAN. Thêm `--no-telegram` hoặc `--no-db` để bỏ qua dịch vụ tương ứng trong lần chạy này. Nhấn **Ctrl+C** để đóng các tiến trình demo. PostgreSQL tiếp tục chạy để giữ kết nối và dữ liệu.

### Chạy từng phần

**Terminal 1 · API FastAPI**

```sh
cd backend
uv sync --frozen --extra qr
uv run --frozen --extra qr uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Xem trạng thái tại `http://127.0.0.1:8000/api/v1/health`.

**Terminal 2 · Giao diện web**

```sh
cd frontend/web
npm ci
npm run dev
```

Mở địa chỉ Vite in ra, mặc định `http://127.0.0.1:5173/`. Thử mục **Tin nhắn & hình ảnh** với câu giả lập “Hãy gửi mã OTP ngay để xác minh tài khoản”.

**PostgreSQL tùy chọn.** Nếu cần lưu metadata, đặt `POSTGRES_PASSWORD` và `DATABASE_URL` tương ứng trong `.env`, theo mẫu `postgresql+asyncpg://shipcode:MAT_KHAU@127.0.0.1:5432/shipcode_sentinal`. Giữ nguyên thông tin kết nối của container và volume đã có. Khi cài mới, chạy `docker compose up -d postgres` từ root rồi chạy migration trong `backend/`:

```sh
uv run --frozen python -c "from dotenv import load_dotenv; from alembic.config import main; load_dotenv('../.env', interpolate=False); main(argv=['upgrade', 'head'])"
```

## Cấu trúc

| Thư mục | Nội dung |
| --- | --- |
| `backend/app/` | API, detector, tích hợp dịch vụ, lưu trữ và bot Telegram |
| `backend/tests/` | Kiểm thử tích hợp và bảo mật |
| [frontend/web/](frontend/web/README.md) | Web React, TypeScript và Vite |
| [frontend/app/](frontend/app/README.md) | App Expo, Trợ lý SENTINAL và SENTINAL Live |
| [frontend/extension/](frontend/extension/README.md) | Chrome extension kiểm tra liên kết |
| [presentation/](presentation/README.md) | Slide web, chế độ người thuyết trình và bản in |
| `docs/` | [API](docs/api.md), [kiến trúc](docs/architecture.md), [quyết định kỹ thuật](docs/decisions.md) và [kiểm thử](docs/test-plan.md) |

## Tài liệu theo tính năng

- [Tin nhắn và ảnh](backend/app/modules/scam_assistant/README.md) · [Tích hợp OCR](backend/app/modules/scam_assistant/INTEGRATION.md)
- [Liên kết và mã QR](frontend/web/README.md#kiểm-tra-phishing-trên-giao-diện) · [Đánh giá Phishing](docs/decisions.md#phụ-lục-d-11--kết-quả-thử-nghiệm-phishing)
- [Tin tuyển dụng](backend/app/modules/job_scam/README.md) · [Luồng demo và căn cứ cảnh báo](backend/architecture-integration/long/job-scam-module-explained.md)
- [Giọng nói](backend/app/modules/voice_scam/README.md) · [Benchmark VSASV](backend/app/modules/voice_scam/BENCHMARK.md)
- [AI Defense](backend/app/modules/ai_defense/README.md) · [Threat model](backend/security/README.md)
- [Hướng dẫn đóng góp](AGENTS.md)

Kết quả là cảnh báo dựa trên căn cứ hệ thống đọc được. Khi thiếu dữ liệu, nguồn tra cứu hoặc model, xem trạng thái từng bước và giới hạn đi kèm kết quả.
