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

**Ba luồng đã ghép trong một HTTP backend:** Scam Assistant text/ảnh dùng code Nguyên Khang; Job Scam dùng `JobScamModule.assess()` của Long + Trung Khang và danh mục kênh tuyển dụng; URL/QR dùng Hybrid Phishing của Nghĩa. Nội dung có URL được bổ sung Phishing, giữ mức cảnh báo cao nhất giữa các detector. OCR một lần, budget Gemini chung và metadata được lưu qua một repository PostgreSQL. Việc ghép này không bật đọc website tuyển dụng trực tiếp.

Xem [Job Scam CLI](backend/app/modules/job_scam/README.md) và [Scam Assistant](backend/app/modules/scam_assistant/INTEGRATION.md) cho kiểm chứng component riêng. Các trang history/community/graph trên web là prototype. Voice/audio/video không hỗ trợ; Safe Browsing live và camera điện thoại thật chưa kiểm chứng.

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
- Backend đọc `.env` ở root; frontend có cấu hình riêng tại `frontend/web/`. Chỉ commit `.env.example`.

Tên sản phẩm viết đúng là **ShipCODE SENTINAL**. Không tự đổi cách viết theo tên cũ trong tài liệu nguồn.

## Chạy Phishing local

Python 3.12, uv, Node >=22.12 và PostgreSQL đã được người vận hành cấu hình. Từ root, copy `.env.example` thành `.env` nếu chưa có, giữ credential riêng. `DATABASE_URL` dùng driver `postgresql+asyncpg`; không commit mật khẩu. Các lệnh dưới không tạo database hoặc Docker container.

```powershell
cd backend
uv sync --frozen --extra qr
# Đọc DATABASE_URL từ root .env chỉ trong process, không in credential:
.venv/Scripts/python.exe -c "from dotenv import load_dotenv; load_dotenv('../.env'); from alembic.config import main; main(argv=['upgrade', 'head'])"
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Alembic đọc biến môi trường, không tự nạp root `.env`; có thể nạp an toàn bằng python-dotenv trong process rồi gọi Alembic, không đưa secret vào tham số lệnh. HTTP startup tự đọc root `.env`. Trong terminal khác:

```powershell
cd frontend/web
npm ci
npm run dev
```

Mở `http://127.0.0.1:5173/` → **Liên kết & QR**. Thử `https://example.com/` và URL giả lập `https://192.0.2.10/`; website đích không được mở. Model có thể cảnh báo sai hoặc bỏ sót, UNKNOWN không có nghĩa an toàn. Chọn ảnh QR/chụp ảnh rồi **Kiểm tra**; camera video liên tục chưa có, cần kiểm điện thoại thật riêng.

Hai tab còn lại dùng cùng API: **Tin nhắn & hình ảnh** thử lời nhắn giả lập “Hãy gửi mã OTP của bạn ngay để xác minh tài khoản”; **Tuyển dụng** thử yêu cầu “đóng phí giữ chỗ trước khi nhận việc”. Rule vẫn chạy khi Gemini tắt; trạng thái PARTIAL cho biết phần AI/nguồn đối chiếu chưa đầy đủ. Các trang history/community/graph vẫn là prototype, không dùng làm bằng chứng backend đã có các chức năng đó. API docs/OpenAPI đang tắt; dùng web hoặc PowerShell theo contract.

Model/dataset không nằm trong Git. Khi thiếu model, API vẫn trả rule evidence + PARTIAL/ML unavailable. Để tái tạo model tại máy có dataset được cấp phép:

```powershell
cd backend
uv sync --frozen --extra qr --extra training
.venv/Scripts/python.exe -B -m app.modules.phishing.training --dataset phish_dect/data/PhiUSIIL.csv --model ../docs-nghia/models/url-logistic.json --output ../docs-nghia/evaluation
```

Nguồn [UCI PhiUSIIL, 2024](https://archive.ics.uci.edu/dataset/967/phiusiil+phishing+url+dataset), CC BY 4.0; label gốc 1=legitimate, 0=phishing. SHA-256 CSV: `a236549cd369cd80bd478ff8e1779cbf44c58d5c3f79f7a51a1adbed7d06d1c6`. Chia theo registrable domain, không overlap; threshold chọn validation. Test nội bộ 33.957 URL/29.770 domain chưa gặp, v2 hostname-only:

| Phương pháp | Precision | Recall | F1 | p95 CPU ấm |
| --- | ---: | ---: | ---: | ---: |
| Rule (medium+ hoặc hai low) | 100,00% | 0,78% | 1,55% | 0,117 ms |
| ML Logistic Regression | 81,53% | 62,55% | 70,79% | 1,171 ms |
| Hybrid ML OR rule | 81,53% | 62,55% | 70,79% | 1,220 ms |

ML/Hybrid confusion matrix: `[[TN=18484, FP=1920], [FN=5076, TP=8477]]`. Latency lấy 1.000 mẫu, không gồm HTTP/network/UI. Hybrid ở đây chưa gồm TI/Gemini, không cho thấy cải thiện hơn ML. Một dataset cũ, test đã dùng lại sau audit v1, không phải benchmark nguồn độc lập/lockbox chưa mở; chưa temporal/live validation. Model không nhìn path và chưa hiệu chuẩn, không dùng số đo này để cam kết hiệu quả thực tế. Xem D-11 và [status Nghĩa](backend/phish_dect/nghia/status.md).

## Bật Safe Browsing và Gemini

1. Đăng nhập [Google Cloud Console](https://console.cloud.google.com/), chọn/tạo project được phép dùng; vào **APIs & Services → Library**, tìm **Safe Browsing API** và bật. Xem [hướng dẫn chính thức](https://developers.google.com/safe-browsing/v4/get-started) và [v5 urls.search](https://developers.google.com/safe-browsing/reference/rest/v5/urls/search).
2. **Credentials → Create credentials → API key**. Đặt API restriction chỉ Safe Browsing; nếu server có IP ổn định thì thêm IP restriction phù hợp. Không dùng HTTP referrer key của frontend cho backend. Kiểm tra quota hiện hành trên project.
3. Ghi key vào `SAFE_BROWSING_API_KEY` trong root `.env`, khởi động lại backend. Không dán key vào chat hoặc frontend. Chưa có key thì UI hiển thị **Chưa cấu hình dịch vụ tra cứu**. Adapter hiện chưa có bằng chứng Google live.
4. Adapter chỉ gửi root/`www` công khai, bỏ URL có path/query/fragment/credentials/port/IP/subdomain khác. Phạm vi bảo thủ này giảm coverage. Cache theo Google cacheDuration; NO_MATCH không chứng minh an toàn. Safe Browsing dành cho phi thương mại; nhu cầu thương mại xem [Web Risk](https://cloud.google.com/web-risk/docs), chưa có adapter Web Risk.
5. Dev mặc định `AI_PROVIDER=mock`, `PHISHING_GEMINI_EXPLANATIONS=false`: rule/ML thật vẫn chạy local. Muốn giải thích thật, đặt `AI_PROVIDER=gemini`, `GEMINI_MODEL` đã xác minh trên tài khoản, key hoặc pool key qua `GEMINI_API_KEYS` phân cách dấu phẩy, và `PHISHING_GEMINI_EXPLANATIONS=true`; restart. Key lỗi/quota có rotation/cooldown nhưng vẫn giới hạn budget chung, không đảm bảo quota vô hạn. Gemini chỉ nhận evidence đã kiểm soát, không đổi risk. OCR ảnh cần opt-in server riêng `ALLOW_EXTERNAL_MEDIA=true`, mặc định tắt vì ảnh có thể chứa PII.

Kiểm chứng ngày 12/12/2026 sau merge code team đến `3b76723`: full backend **1.458 passed +132 subtests** (69,43 s), gồm 9 integration PostgreSQL thật; frontend **42 tests + build** thành công. Chrome thật đã gửi POST 200 từ cả ba tab; URL hiển thị ML/rule/TI, viewport desktop/mobile không tràn ngang. Sáu QR test round-trip/HTTP/DB thành công, nhưng ML bỏ sót 2/3 mẫu phishing trong nhóm sáu này. Đây là bằng chứng theo phạm vi, không phải Gatekeeper PASS; phone camera, Safe Browsing live, Visual Phishing và Redirect Analysis chưa kiểm/triển khai. Bằng chứng Gemini live và giới hạn tại [status Nghĩa](backend/phish_dect/nghia/status.md).
