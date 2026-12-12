# ShipCODE SENTINAL

Nền tảng tiếng Việt hỗ trợ nhận diện lừa đảo. Giai đoạn đầu làm **Anti-Scam**: ba module hoạt động, một backend, một kết quả dễ hiểu.

**Đợt bổ sung được duyệt:** Nguyên Khang mở lại [Voice local thử nghiệm](backend/app/modules/voice_scam/README.md)
bằng AASIST-L và audio API. Điểm model chưa hiệu chỉnh bằng dữ liệu Việt, không phải xác thực
giọng nói/danh tính. [Contract cho session app](backend/app/modules/voice_scam/API.md).
Session app triển khai riêng trong `frontend/app/`; mô tả Voice dừng/native giữ chỗ bên dưới là lịch sử.

**Bắt đầu tại [plan.md](plan.md).** Agent đọc thêm [AGENTS.md](AGENTS.md), contract và hướng dẫn trong thư mục module mình phụ trách.

## Phân công

| Thành viên | Module source | Trách nhiệm chung |
| --- | --- | --- |
| Nguyên Khang | `backend/app/modules/scam_assistant/` | Toàn bộ frontend, image/OCR; review kiến trúc/contract cùng Long |
| Long | `backend/app/modules/job_scam/` | Shared API/schema, orchestration, Risk Fusion, cấu hình backend và tích hợp |
| Trung Khang | `backend/app/modules/job_scam/` cùng Long | Nguồn/kiểm chứng tuyển dụng, privacy/entities, kiểm ảnh và test; chia file theo plan mục 3.4 |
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
│       ├── voice_scam/           # Dừng; giữ code lịch sử
│       └── job_scam/             # Long + Trung Khang
├── migrations/                   # Trung Nghĩa
├── tests/                        # Integration: Long; security: Trung Khang
├── architecture-integration/     # status.md của nkhang và long
├── security/                     # status.md của trkhang và review bảo mật
└── phish_dect/nghia/             # status.md hiện hành của Nghĩa
frontend/
├── web/                          # Nguyên Khang: web responsive, PWA sau luồng lõi
└── app/                          # Giữ chỗ native, chưa triển khai giai đoạn này
docs/                             # Brief, API, kiến trúc, test plan, quyết định
plan.md                           # Task, dependency, nghiệm thu, prompt giao agent
AGENTS.md                         # Quy tắc chung và quyền sở hữu
```

Đã có [Job Scam độc lập và hướng dẫn CLI](backend/app/modules/job_scam/README.md): rule, adapter Gemini/OCR, privacy/entities và đối chiếu kênh doanh nghiệp/tin chính thức có provenance. CLI đọc root `.env` và có `--check-config` không lộ khóa. Gemini/OCR đã smoke thật trên 3 case tự soạn ngày 12/12/2026; chưa benchmark chất lượng. Danh mục hiện hỗ trợ FPT/Vietcombank ở mức nguồn tham chiếu, chưa xác minh pháp lý/danh tính. Demo fixture cũ vẫn MOCK. File/privacy helpers TK-01, schema/context, session factory async, binding file theo case và lockfile đã có. [API mục 2](docs/api.md#2-schema-nội-bộ-và-helper-interface) ghi binding bàn giao Nghĩa/TK. Đã có FastAPI local + web cho **Scam Assistant text/ảnh**, thử với Gemini 3.5 Flash-Lite thật; xem [cách chạy và bàn giao](backend/app/modules/scam_assistant/INTEGRATION.md). Job/Phishing chưa ghép vào HTTP, PostgreSQL end-to-end chưa nghiệm thu; Foundation đầy đủ tiếp tục theo plan.

**Long + Trung Khang bắt đầu tại [plan mục 3.4 và 8](plan.md):** file writer, task mới và prompt bàn giao đã chốt. Job Scam tiếp tục độc lập, Voice dừng trong đợt hiện tại. Đợt được duyệt thì kiểm tra, commit và push trực tiếp main, không tạo nhánh riêng; bàn giao commit đã xác nhận trên GitHub.

## Mỗi người đọc gì trước?

1. `AGENTS.md` → `plan.md` → [brief](docs/brief.md) → [API](docs/api.md).
2. Đọc [kiến trúc](docs/architecture.md), [quyết định](docs/decisions.md), [test plan](docs/test-plan.md).
3. Đọc `AGENTS.md` trong module; cập nhật **status.md của riêng mình** rồi nhận task.

| Thành viên | Bảng tiến độ và bàn giao |
| --- | --- |
| Nguyên Khang | [nkhang/status.md](backend/architecture-integration/nkhang/status.md) |
| Long | [long/status.md](backend/architecture-integration/long/status.md) |
| Trung Khang | [trkhang/status.md](backend/security/trkhang/status.md) |
| Trung Nghĩa | [nghia/status.md](backend/phish_dect/nghia/status.md) |

## Phạm vi và nguồn sự thật

- **plan.md:** phân công/task/dependency; **status.md từng người:** tiến độ và bằng chứng.
- **docs/api.md:** contract duy nhất; **docs/architecture.md:** thiết kế dự kiến, cập nhật theo code.
- **docs/decisions.md:** quyết định và điểm chưa xác minh; **docs/test-plan.md:** yêu cầu kiểm thử.
- Các ví dụ JSON là **fixture giả lập cho contract/UI**, không phải kết quả hệ thống đã chạy.
- LLM Gateway, AI Agent Security, native app, Telegram, extension, video và ScamGraph chưa thuộc P0.
- Backend dùng `.env` ở root sau khi triển khai; frontend dùng `frontend/web/.env`. Chỉ commit `.env.example`.

Tên sản phẩm viết đúng là **ShipCODE SENTINAL**. Không tự đổi cách viết theo tên cũ trong tài liệu nguồn.
