# Hackathon 2026

Bộ thư mục chuẩn bị trước khi nhận đề, chia theo nhóm trách nhiệm. Quy ước cho coding agent nằm trong [AGENTS.md](AGENTS.md).

## Cấu trúc thư mục

```text
.
├── backend/
│   ├── architecture-integration/   # Nguyên Khang + Long
│   │   ├── nkhang/
│   │   └── long/
│   ├── security/                   # Trung Khang
│   │   └── trkhang/
│   └── features-data/              # Trung Nghĩa
│       └── nghia/
├── frontend/                       # Chỉ Nguyên Khang
│   ├── web/
│   └── app/
├── docs/
│   ├── brief.md                    # Đề bài, MVP và task cụ thể
│   └── api.md                      # API contract chung
├── AGENTS.md
├── README.md
└── .gitignore
```

## 1. Backend Architecture & Integration — Nguyên Khang và Long

Thư mục: `backend/architecture-integration/nkhang/` và `backend/architecture-integration/long/`.

- Kiến trúc backend, API contract.
- Các nghiệp vụ chính.
- Tích hợp các module backend.
- Phối hợp bảo mật và review code.

## 2. Backend & Security — Trung Khang

Thư mục: `backend/security/trkhang/`.

- Authentication, Authorization.
- Bảo mật API và dữ liệu.
- Phát triển module nghiệp vụ.
- Kiểm thử các tình huống bảo mật.

## 3. Backend Features & Data — Trung Nghĩa

Thư mục: `backend/features-data/nghia/`.

- Database và nghiệp vụ được phân công.
- Tích hợp dịch vụ bên ngoài hoặc AI nếu cần.
- Hỗ trợ kiểm thử và deployment.

## 4. Frontend — Nguyên Khang

- `frontend/web/`: giao diện website.
- `frontend/app/`: giao diện ứng dụng mobile.
- Kết nối API và hoàn thiện luồng sử dụng trên cả hai nền tảng.

## Khi nhận đề

1. Điền [docs/brief.md](docs/brief.md), chốt MVP và task của từng người.
2. Nguyên Khang + Long chốt stack, entrypoint backend, cách ghép module và [API contract](docs/api.md).
3. Triển khai theo phạm vi trên, tích hợp một luồng chạy thật sớm.

Source hiện để trống; framework, dependency và lệnh chạy sẽ bổ sung sau khi có đề.
