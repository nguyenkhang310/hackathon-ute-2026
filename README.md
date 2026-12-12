# ShipCODE SENTINAL

Nền tảng tiếng Việt hỗ trợ nhận diện lừa đảo. Giai đoạn đầu làm **Anti-Scam**: bốn module, một backend, một kết quả dễ hiểu.

**Bắt đầu tại [plan.md](plan.md).** Agent đọc thêm [AGENTS.md](AGENTS.md), contract và hướng dẫn trong thư mục module mình phụ trách.

## Phân công

| Thành viên | Module source | Trách nhiệm chung |
| --- | --- | --- |
| Nguyên Khang | `backend/app/modules/scam_assistant/` | Toàn bộ frontend, image/OCR; review kiến trúc/contract cùng Long |
| Long | `backend/app/modules/job_scam/` | Shared API/schema, orchestration, Risk Fusion, cấu hình backend và tích hợp |
| Trung Khang | `backend/app/modules/voice_scam/` | File/audio/privacy helpers và kiểm thử bảo mật |
| Trung Nghĩa | `backend/app/modules/phishing/` | AI provider chung, text/entity helpers, database và migration |

## Cấu trúc

```text
backend/
├── app/                          # Một Python package, một FastAPI backend
│   ├── api/                      # Long: HTTP routes
│   ├── core/                     # Long: config/logging
│   ├── schemas/                  # Long: contract thực thi
│   ├── services/                 # Provider, preprocessing, orchestration/fusion
│   ├── database/                 # Trung Nghĩa
│   └── modules/
│       ├── phishing/             # Trung Nghĩa
│       ├── scam_assistant/       # Nguyên Khang
│       ├── voice_scam/           # Trung Khang
│       └── job_scam/             # Long
├── migrations/                   # Trung Nghĩa
├── tests/                        # Integration: Long; security: Trung Khang
├── architecture-integration/     # status.md của nkhang và long
├── security/                     # status.md của trkhang và review bảo mật
└── features-data/                # status.md của nghia
frontend/
├── web/                          # Nguyên Khang: web responsive, PWA sau luồng lõi
└── app/                          # Giữ chỗ native, chưa triển khai giai đoạn này
docs/                             # Brief, API, kiến trúc, test plan, quyết định
plan.md                           # Task, dependency, nghiệm thu, prompt giao agent
AGENTS.md                         # Quy tắc chung và quyền sở hữu
```

Đã có [lõi Job Scam và hướng dẫn chạy kiểm thử/demo](backend/app/modules/job_scam/README.md), Voice rules/model-output validation, file/privacy helpers TK-01 và schema/context dùng chung. Long đã thêm session factory async, binding file theo case, `backend/pyproject.toml`/`uv.lock` và Alembic root config. [API mục 2](docs/api.md#2-schema-nội-bộ-và-helper-interface) ghi quyết định/binding bàn giao Nghĩa và TK. Chưa có FastAPI endpoint, web hay luồng OCR/provider/PostgreSQL thật được nghiệm thu; source N-01/N-02/N-03 chưa xuất hiện trên remote đã kiểm. Demo Job Scam vẫn dùng fixture/helper giả lập và không gọi AI thật. Foundation đầy đủ tiếp tục theo plan.

## Mỗi người đọc gì trước?

1. `AGENTS.md` → `plan.md` → [brief](docs/brief.md) → [API](docs/api.md).
2. Đọc [kiến trúc](docs/architecture.md), [quyết định](docs/decisions.md), [test plan](docs/test-plan.md).
3. Đọc `AGENTS.md` trong module; cập nhật **status.md của riêng mình** rồi nhận task.

| Thành viên | Bảng tiến độ và bàn giao |
| --- | --- |
| Nguyên Khang | [nkhang/status.md](backend/architecture-integration/nkhang/status.md) |
| Long | [long/status.md](backend/architecture-integration/long/status.md) |
| Trung Khang | [trkhang/status.md](backend/security/trkhang/status.md) |
| Trung Nghĩa | [nghia/status.md](backend/features-data/nghia/status.md) |

## Phạm vi và nguồn sự thật

- **plan.md:** phân công/task/dependency; **status.md từng người:** tiến độ và bằng chứng.
- **docs/api.md:** contract duy nhất; **docs/architecture.md:** thiết kế dự kiến, cập nhật theo code.
- **docs/decisions.md:** quyết định và điểm chưa xác minh; **docs/test-plan.md:** yêu cầu kiểm thử.
- Các ví dụ JSON là **fixture giả lập cho contract/UI**, không phải kết quả hệ thống đã chạy.
- LLM Gateway, AI Agent Security, native app, Telegram, extension, video và ScamGraph chưa thuộc P0.
- Backend dùng `.env` ở root sau khi triển khai; frontend dùng `frontend/web/.env`. Chỉ commit `.env.example`.

Tên sản phẩm viết đúng là **ShipCODE SENTINAL**. Không tự đổi cách viết theo tên cũ trong tài liệu nguồn.
