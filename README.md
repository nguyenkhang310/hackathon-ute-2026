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
│       ├── voice_scam/           # Voice optional thử nghiệm của Nguyên Khang
│       └── job_scam/             # Long + Trung Khang
├── migrations/                   # Trung Nghĩa
├── tests/                        # Integration: Long; security: Trung Khang
├── architecture-integration/     # status.md của nkhang và long
├── security/                     # status.md của trkhang và review bảo mật
└── phish_dect/nghia/             # status.md hiện hành của Nghĩa
frontend/
├── web/                          # Nguyên Khang: web responsive, PWA sau luồng lõi
└── app/                          # Expo/React Native của Nguyên Khang; đọc README riêng
docs/                             # Brief, API, kiến trúc, test plan, quyết định
plan.md                           # Task, dependency, nghiệm thu, prompt giao agent
AGENTS.md                         # Quy tắc chung và quyền sở hữu
```

**Ba luồng đã ghép trong một HTTP backend:** Scam Assistant text/ảnh dùng code Nguyên Khang; Job Scam dùng `JobScamModule.assess()` của Long + Trung Khang và danh mục kênh tuyển dụng; URL/QR dùng Hybrid Phishing của Nghĩa. Nội dung có URL được bổ sung Phishing, giữ mức cảnh báo cao nhất giữa các detector. OCR một lần, budget Gemini chung và metadata được lưu qua một repository PostgreSQL. Tab Tuyển dụng có thể [đọc một bài đăng công khai từ link HTTPS](backend/app/modules/job_scam/README.md#dán-link-bài-tuyển-dụng-trên-web).

Xem [Job Scam CLI](backend/app/modules/job_scam/README.md) và [Scam Assistant](backend/app/modules/scam_assistant/INTEGRATION.md) cho kiểm chứng component riêng. History/community trên web là prototype; ScamGraph đã nối API nhưng chỉ xem URL trong lần nhập hiện tại. Voice optional theo bổ sung ở đầu README; video chưa hỗ trợ. Safe Browsing đã kiểm kết nối live; camera điện thoại thật chưa kiểm chứng.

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
- LLM Gateway, AI Agent Security và video chưa thuộc P0. Telegram private và ScamGraph giới hạn đã triển khai sau P0. Extension Load unpacked là phần mở rộng Phishing đã triển khai, chưa tự chặn website hoặc phát hành lên Chrome Web Store.
- Backend đọc `.env` ở root; frontend có cấu hình riêng tại `frontend/web/`. Chỉ commit `.env.example`.

Tên sản phẩm viết đúng là **ShipCODE SENTINAL**. Không tự đổi cách viết theo tên cũ trong tài liệu nguồn.

## Chạy Phishing local

Python 3.12, uv, Node >=22.12 và PostgreSQL. Copy `.env.example` thành `.env` **chỉ khi chưa có**; giữ credential riêng. `DATABASE_URL` dùng driver `postgresql+asyncpg`; không commit mật khẩu.

Máy mới có Docker Desktop đang chạy: trong `.env`, đặt `POSTGRES_PASSWORD` riêng, giữ `POSTGRES_DB=shipcode_sentinal`, `POSTGRES_USER=shipcode`, `POSTGRES_PORT=5432`, rồi đặt `DATABASE_URL=postgresql+asyncpg://shipcode:MAT_KHAU_CUA_BAN@127.0.0.1:5432/shipcode_sentinal` tương ứng. Dùng mật khẩu URL-safe hoặc percent-encode khi đưa vào DSN. Tại root:

**Kiểm tra trước:** `docker ps -a --filter name=shipcode-sentinal-postgres`. Nếu máy đã
có container đúng của dự án (như máy Nghĩa), dùng `docker start shipcode-sentinal-postgres`
khi cần và `docker ps --filter name=shipcode-sentinal-postgres` để xem trạng thái.
Giữ credential trong `.env` tương ứng database hiện hữu; đổi `POSTGRES_USER/PASSWORD`
không đổi tài khoản trong volume đã có. Chỉ chạy khối Compose dưới đây khi **chưa có**
container. Container được tạo ngoài Compose sẽ không xuất hiện trong `docker compose ps`.

```powershell
docker compose config --quiet
docker compose up -d postgres
docker compose ps
```

Compose tạo volume `shipcode_sentinal_pgdata` và chỉ bind PostgreSQL trên loopback. Pull Git **không tự cài Docker hoặc tạo volume**; agent của team đọc hướng dẫn rồi chạy các lệnh trên sau khi môi trường sẵn sàng. `docker compose stop postgres` dừng và giữ dữ liệu; không dùng `down -v` với dữ liệu cần giữ. Máy Nghĩa đã có container `shipcode-sentinal-postgres` dùng volume này từ trước: giữ container hiện hữu, không chạy Compose tạo trùng tên hoặc xóa để cài lại. Đã kiểm `compose config`; chưa thử fresh-install Compose trên máy khác.

Sau khi DB sẵn sàng:

```powershell
cd backend
uv sync --frozen --extra qr
# Đọc DATABASE_URL từ root .env chỉ trong process, không in credential:
.venv/Scripts/python.exe -c "from dotenv import load_dotenv; load_dotenv('../.env', interpolate=False); from alembic.config import main; main(argv=['upgrade', 'head'])"
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Alembic đọc biến môi trường, không tự nạp root `.env`; có thể nạp an toàn bằng python-dotenv trong process rồi gọi Alembic, không đưa secret vào tham số lệnh. HTTP startup tự đọc root `.env`. Trong terminal khác:

Nếu cổng 8000 báo `WinError 10048`, backend cũ vẫn chiếm cổng. Dừng đúng terminal backend
bằng `Ctrl+C`, rồi khởi động lại lệnh uvicorn để nạp `.env` mới. Đừng mở thêm server trên
cùng cổng. `uv sync --extra qr` có thể gỡ thư viện train không được chọn; model Random
Forest JSON vẫn suy luận được, chỉ train lại mới cần `--extra training`.

```powershell
cd frontend/web
npm ci
npm run dev
```

Mở `http://127.0.0.1:5173/` → **Liên kết & QR**. Thử `https://example.com/`, URL giả lập `https://192.0.2.10/`, hoặc `https://pаypal.invalid/` (chữ **а Cyrillic**, không phải a Latin). Website đích không được mở. Gạch chân đỏ/vàng nối bằng số và mũi tên tới giải thích/ví dụ; URL hiển thị đã bỏ thông tin riêng tư. Unicode heuristic không đầy đủ UTS #39, không xác nhận giả mạo thương hiệu. Model có thể cảnh báo sai hoặc bỏ sót; UNKNOWN không có nghĩa an toàn.

Nút cam **Quét QR bằng camera** trên web chọn/chụp ảnh rồi bấm **Kiểm tra**. QR được giải mã **local bằng zxing-cpp/Pillow**, không cần Gemini OCR. Camera video liên tục chưa có; hành vi mở camera phụ thuộc browser/thiết bị và cần kiểm điện thoại thật. [App Expo của Khang](frontend/app/README.md) đã có tab **Ảnh QR** và nút **Chụp mã QR**, gửi cùng API; phần highlight mới trong đợt Nghĩa nằm ở web/extension, chưa đưa sang native app.

Hai tab còn lại dùng cùng API: **Tin nhắn & hình ảnh** thử lời nhắn giả lập “Hãy gửi mã OTP của bạn ngay để xác minh tài khoản”; **Tuyển dụng** thử yêu cầu “đóng phí giữ chỗ trước khi nhận việc”. Rule vẫn chạy khi Gemini tắt; trạng thái PARTIAL cho biết phần AI/nguồn đối chiếu chưa đầy đủ. Các trang history/community/graph vẫn là prototype, không dùng làm bằng chứng backend đã có các chức năng đó. API docs/OpenAPI đang tắt; dùng web hoặc PowerShell theo contract.

Model/dataset không nằm trong Git. Khi thiếu model, API vẫn trả rule evidence + PARTIAL/ML unavailable. Để tái tạo model tại máy có dataset được cấp phép:

```powershell
cd backend
uv sync --frozen --extra qr --extra training
.venv/Scripts/python.exe -B -m app.modules.phishing.training --dataset phish_dect/data/PhiUSIIL.csv --model ../docs-nghia/models/url-random-forest.json --output ../docs-nghia/evaluation --algorithm random-forest
```

**Core 03 chọn Random Forest tự train CPU**, 64 cây/21 feature hostname; không tải pretrained Hugging Face hoặc dùng GPU/Modal. Fit khoảng 31,70 giây, cả train/evaluate khoảng 113,65 giây tại máy Nghĩa. Runtime JSON khoảng 3,90 MiB, không pickle/remote code và không cần sklearn cho inference; model ID `url-forest-5ee35dac41990f02`, threshold 0,36. Candidate [URLBERT](https://huggingface.co/CrabInHoney/urlbert-tiny-v4-phishing-classifier/tree/fd962a5cd04e20ceed46aa8a6e31a2b40d4c8916) mới kiểm card/config/metadata, chưa tải weights/chạy A/B; chưa đủ xác minh split dataset. Chọn RF vì pipeline có thể kiểm chứng và tích hợp nhanh, không tuyên bố tốt hơn pretrained.

Nguồn [UCI PhiUSIIL, 2024](https://archive.ics.uci.edu/dataset/967/phiusiil+phishing+url+dataset), CC BY 4.0; label gốc 1=legitimate, 0=phishing. SHA-256 CSV: `a236549cd369cd80bd478ff8e1779cbf44c58d5c3f79f7a51a1adbed7d06d1c6`. Chia theo registrable domain, không overlap; threshold chọn validation. Test nội bộ 33.957 URL/29.770 domain chưa gặp:

| Phương pháp | Precision | Recall | F1 | p95 CPU ấm |
| --- | ---: | ---: | ---: | ---: |
| Rule (medium+ hoặc hai low) | 100,00% | 0,78% | 1,55% | 0,098 ms |
| ML Random Forest | 81,65% | 67,95% | 74,17% | 2,314 ms |
| Hybrid ML OR rule | 81,65% | 67,95% | 74,17% | 2,292 ms |

ML/Hybrid confusion matrix: `[[TN=18334, FP=2070], [FN=4344, TP=9209]]`, FPR 10,15%. LR baseline F1 70,79%, FP 1.920; RF tăng recall nhưng cũng tăng false positive. Các ngân hàng Việt Nam được sanity-check không còn vượt threshold trong mẫu thử nhỏ; không phải bảo đảm mọi domain ngân hàng. Latency lấy 1.000 mẫu, không gồm HTTP/network/UI; chênh lệch Hybrid/ML nhỏ là biến thiên đo. Hybrid chưa gồm TI/Gemini và chưa cải thiện metrics so ML. Test đã dùng lại sau audit v1, là **exploratory**, chưa phải lockbox/nguồn độc lập hoặc temporal/live validation. Model không nhìn path và chưa hiệu chuẩn. Xem D-11 và [status Nghĩa](backend/phish_dect/nghia/status.md).

## Xem database, Evaluation và extension

Dashboard riêng tạo snapshot chỉ đọc của ba bảng metadata, phân bố mức cảnh báo, 50 case gần nhất, metrics và confusion matrix. Tại `backend/`:

```powershell
.venv/Scripts/python.exe -B -m app.database.dashboard
Start-Process ../docs-nghia/evaluation/dashboard.html
```

Chạy lại CLI để refresh. File nằm trong thư mục ignored, không publish hoặc push; không có raw input/ảnh/prompt/key. Không phải public history API hoặc trang quản trị có auth.

PostgreSQL là database server trong Docker, không phải file `.sqlite` để mở trực tiếp.
Xem bảng bằng DBeaver, pgAdmin hoặc extension PostgreSQL của VS Code: kết nối host
`127.0.0.1`, port `5432` (hoặc `POSTGRES_PORT`), database `shipcode_sentinal`, username và
password từ `.env`. Chọn schema `public` → Tables → `analysis_case`, `signal`,
`module_execution` → View Data. Với máy Nghĩa hiện tại, user là `shipcode_app`.
Chỉ kết nối local; không chia sẻ DSN chứa mật khẩu. Ví dụ truy vấn chỉ đọc:

```sql
SELECT id, risk_level, created_at
FROM analysis_case
ORDER BY created_at DESC
LIMIT 20;
```

Extension thật theo [hướng dẫn Load unpacked](frontend/extension/README.md): chọn `frontend/extension`, copy ID vào `CHROME_EXTENSION_ID` trong root `.env`, restart backend rồi **Kiểm tra link**. Chỉ gửi theo thao tác người dùng, không tự chặn truy cập và chưa có Chrome Web Store/production backend.

## Bật Safe Browsing và Gemini

1. Đăng nhập [Google Cloud Console](https://console.cloud.google.com/), chọn/tạo project được phép dùng; vào **APIs & Services → Library**, tìm **Safe Browsing API** và bật. Xem [hướng dẫn chính thức](https://developers.google.com/safe-browsing/v4/get-started) và [v5 urls.search](https://developers.google.com/safe-browsing/reference/rest/v5/urls/search).
2. **Credentials → Create credentials → API key**. Đặt API restriction chỉ Safe Browsing; nếu server có IP ổn định thì thêm IP restriction phù hợp. Không dùng HTTP referrer key của frontend cho backend. Kiểm tra quota hiện hành trên project.
3. Ghi key vào `SAFE_BROWSING_API_KEY` trong root `.env`, khởi động lại backend. Không dán key vào chat hoặc frontend. Chưa có key thì UI hiển thị **Chưa cấu hình dịch vụ tra cứu**. Đã kiểm adapter live ngày 12/12: `https://example.com/` → HTTP 200/NO_MATCH, khoảng 796 ms. Google v5 trả Protobuf; adapter xử lý cả Protobuf có giới hạn và JSON. Đây là bằng chứng kết nối, không chứng minh hiệu quả phát hiện.
4. Adapter chỉ gửi root/`www` công khai, bỏ URL có path/query/fragment/credentials/port/IP/subdomain khác. Phạm vi bảo thủ này giảm coverage. Cache theo Google cacheDuration; NO_MATCH không chứng minh an toàn. Safe Browsing dành cho phi thương mại; nhu cầu thương mại xem [Web Risk](https://cloud.google.com/web-risk/docs), chưa có adapter Web Risk.
5. Dev mặc định `AI_PROVIDER=mock`, `PHISHING_GEMINI_EXPLANATIONS=false`: rule/ML thật vẫn chạy local. Muốn giải thích thật, đặt `AI_PROVIDER=gemini`, `GEMINI_MODEL=gemini-3-flash-preview` (đã chạy tại tài khoản Nghĩa), key hoặc pool key qua `GEMINI_API_KEYS` phân cách dấu phẩy, và `PHISHING_GEMINI_EXPLANATIONS=true`; restart. Key lỗi/quota có rotation/cooldown nhưng vẫn giới hạn budget chung, không đảm bảo quota vô hạn. Gemini hiện chọn câu trong catalog tạo từ evidence backend, schema enum và server membership check loại lời bịa blacklist; không đổi risk. Đã kiểm live 1 attempt/9,862 giây; chưa kiểm cạn quota/reset thật trên toàn pool. OCR ảnh cần opt-in server riêng `ALLOW_EXTERNAL_MEDIA=true`, mặc định tắt vì ảnh có thể chứa PII.

Kiểm chứng ngày 12/12/2026: Chrome thật gửi POST 200 từ cả ba tab; Unicode/Punycode, gạch chân, giải thích và camera cam hiển thị trên desktop/mobile emulation, không tràn ngang. Chrome 158 đã Load unpacked extension và gọi backend 200; 8 Node contract tests đạt. Sáu QR round-trip/HTTP/DB đã kiểm; RF phân loại đúng 2/3 legitimate và 2/3 phishing trong nhóm nhỏ này, không dùng làm bằng chứng accuracy. Kết quả backend/frontend cuối và lỗi Voice Windows của team tại [status Nghĩa](backend/phish_dect/nghia/status.md). Camera điện thoại thật, deployment/HTTPS và external benchmark chưa kiểm. Đợt mở rộng bên dưới bổ sung đối chiếu chữ OCR và redirect URL gốc giới hạn; chưa có model logo hoặc browser redirect đầy đủ. Không tự nhận Gatekeeper PASS.

## Phishing mở rộng — thử trên web local

- Mở `http://127.0.0.1:5173/#/graph`, bấm **Điền mẫu giả lập → Xem quan hệ**. Dữ liệu đi API thật; đường nối chỉ chứng minh cùng tên miền đăng ký, không chứng minh cùng chủ sở hữu/nhóm lừa đảo. Không đọc lịch sử người khác.
- Tab **Tin nhắn & hình ảnh**: ảnh chụp có chữ Vietcombank/BIDV/MoMo và URL sẽ có mục **Đối chiếu ảnh** đóng sẵn. OCR chỉ đọc chữ; chưa có model so logo, phát hiện chỉnh sửa ảnh hay xác thực ngân hàng.
- Tab **Liên kết & QR**: kết quả có mục **Kiểm tra chuyển hướng** đóng sẵn. Phải đồng ý gửi HEAD và server bật worker. Chỉ kiểm URL gốc, không path/query/fragment/subdomain riêng; vì vậy không mô tả đây là kiểm toàn bộ link rút gọn.

Bật worker trên máy dev có Docker Desktop: pull đúng image đã pin một lần (API không tự pull), thêm `PHISHING_REDIRECT_ENABLED=true` vào `.env`, rồi restart backend:

```powershell
docker pull python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
```

Mỗi hop dùng container tạm, không mount repo/socket/volume/secret, user không root, read-only/cap-drop/no-new-privileges; tối đa 4 hop, ngân sách kiểm tra 30 giây và tối đa 3 giây dọn worker khi bị hủy; một investigation đồng thời. Đích phải resolve hoàn toàn thành IP public và socket nối IP đã kiểm. Docker bridge không phải VM hay firewall chặn egress tuyệt đối; endpoint hiện chỉ phục vụ dev loopback, không tự mở ra Internet. Không đổi cấu hình hay volume PostgreSQL. [Contract/giới hạn](docs/api.md#phishing-investigations--mở-rộng-sau-p0).
