# ShipCODE SENTINAL — Kế hoạch triển khai cho 4 thành viên

**Phiên bản:** 1.0 · **Ngày:** 12/12/2026 · **Phạm vi:** Anti-Scam, Gate 0–4.

Tài liệu này là bản thực thi hiện hành thay cho tên dự án KHIEN SO AI trong brief nguồn. Viết đúng **ShipCODE SENTINAL**. Đã chuẩn bị thư mục, ownership, contract và fixture; **chưa triển khai ứng dụng hay chạy test sản phẩm**.

## 1. Agent bắt đầu thế nào?

1. Đọc `AGENTS.md`, README, toàn bộ file này, `docs/brief.md`, `docs/api.md`, `docs/architecture.md`, `docs/decisions.md` và AGENTS.md trong module.
2. Kiểm tra source/Git thực tế. Đọc status của owner liên quan; đừng suy ra task đã xong chỉ vì có thư mục hoặc mô tả thiết kế.
3. Xác định task ID, acceptance, dependency, file được sửa và cách kiểm tra. Chỉ nhận task của thành viên đang sử dụng agent.
4. Cập nhật `status.md` của chính mình: `TODO → DOING → REVIEW → DONE`, hoặc `BLOCKED/PARTIAL/NOT_TESTED` kèm bằng chứng.
5. Khi dependency chung chưa có, làm phần độc lập như rule, fixture, ma trận test, UI với contract mock. Không tạo schema/provider/database/server khác để né dependency.
6. Khi được giao task triển khai, thực hiện code và kiểm tra đến kết quả có thể bàn giao. Giữ phạm vi đã nhận; không tự làm luôn phần của người khác.

`plan.md` mô tả **việc phải làm**; status cá nhân ghi **việc đã thực hiện**. Tài liệu thiết kế và fixture không chứng minh tính năng đã hoạt động.

## 2. Sản phẩm và mức ưu tiên

Một nơi để người dùng gửi text, URL/QR, ảnh tin nhắn/biên lai/tuyển dụng hoặc audio. Hệ thống chọn một hay nhiều detector, trả mức nguy cơ + bằng chứng + tối đa 3 lý do và 3 hành động tiếng Việt.

| Mức | Phạm vi |
| --- | --- |
| P0 | Bốn detector với input lõi; API chung; routing; Risk Fusion; web responsive; xử lý thiếu dữ liệu; upload/privacy; dữ liệu demo và test liên quan |
| P1 | Củng cố OCR/audio/QR, kiểm thử tích hợp/bảo mật, accessibility, đo metrics, triển khai môi trường demo và phương án dự phòng |
| P2 | PWA có thể cài, cải thiện UX/hiệu năng sau luồng lõi; không cache request/response nhạy cảm |
| Sau Gate 4 | Native app, Telegram/Zalo, extension, video, history riêng tư, ScamGraph, LLM Gateway và AI Agent Security; cần giao việc riêng |

Không biến các mức nguy cơ thành kết luận pháp lý hoặc lời đảm bảo an toàn. Không coi phân tích lời thoại là xác thực giọng nói/deepfake. Không bịa nguồn uy tín, công ty, danh sách blacklist hoặc số liệu.

## 3. Ownership và cấu trúc để làm song song

### 3.1 Một backend, bốn module

Source runtime ở `backend/app/`. Các thư mục phân công có dấu gạch ngang giữ lại để chứa status/bàn giao; không import Python từ đó. Đây là lý do kỹ thuật của việc bổ sung `app/`, không phải tạo hệ thống thứ hai.

```text
backend/app/
├── api/                         # analyze/health routes — Long
├── core/                        # config, logging — Long
├── schemas/                     # request, prepared input, signal, result — Long
├── services/
│   ├── ai_provider/             # Gemini + mock — Nghĩa
│   ├── preprocessing/
│   │   ├── text.py              # extraction URL/entity — Nghĩa, tạo ở N-02
│   │   ├── image.py             # OCR adapter — Nguyên Khang, tạo ở NK-02
│   │   ├── audio.py             # STT adapter — Trung Khang, tạo ở TK-02
│   │   ├── files.py             # validate/lifecycle — Trung Khang, tạo ở TK-01
│   │   └── privacy.py           # masking/redaction — Trung Khang, tạo ở TK-01
│   ├── orchestrator.py          # Long, tạo ở L-02
│   └── risk_fusion.py           # Long, tạo ở L-02
├── database/                    # models/repository — Nghĩa
└── modules/
    ├── phishing/                # Nghĩa
    ├── scam_assistant/          # Nguyên Khang
    ├── voice_scam/              # Trung Khang
    └── job_scam/                # Long
```

Các file `.py` trên là **đường dẫn dự kiến** để giao writer, chưa được tạo. Mỗi module có `AGENTS.md`, `tests/`, `fixtures/`; owner sẽ thêm detector/rules/prompts theo nhu cầu, tránh nhiều tầng không cần thiết.

### 3.2 File dùng chung: một writer tại một thời điểm

| Phạm vi | Writer | Phối hợp/review |
| --- | --- | --- |
| `backend/app/api/`, `core/`, `schemas/`, `main.py`, shared package `__init__.py` | Long | Nguyên Khang; Trung Khang review security |
| `orchestrator.py`, `risk_fusion.py`, `registry.py`, `context.py` trong services | Long | Bốn module góp yêu cầu qua status của mình |
| `services/ai_provider/`, `database/`, `migrations/`, `preprocessing/text.py` | Nghĩa | Long review interface/schema |
| `preprocessing/image.py`, Scam Assistant, `frontend/` | Nguyên Khang | Nghĩa cung cấp provider; Trung Khang review file/privacy |
| `preprocessing/files.py`, `privacy.py`, `audio.py`, Voice Scam, `backend/tests/security/` | Trung Khang | Long tích hợp middleware/routes |
| `backend/tests/integration/`, backend config/dependency/lockfile, root `.env.example` | Long | Owner yêu cầu dependency kèm lý do, không tự sửa lock chung |
| Frontend dependency/lockfile và `.env.example` trong web | Nguyên Khang | Không tạo package manager/lock thứ hai cho cùng frontend |
| `docs/api.md`, `docs/architecture.md`, `docs/decisions.md`, ví dụ JSON, `plan.md` | Long sau bàn giao | Nguyên Khang review contract; các owner gửi đề xuất qua status |
| `docs/test-plan.md`, `backend/security/README.md` | Trung Khang sau bàn giao | Mỗi owner nộp kết quả module trong status riêng |

Không sửa entrypoint, schema, config hoặc dependency ngoài quyền sở hữu. Shared API/helper phải được trao đổi qua writer; không cross-import nội bộ detector khác. Chỉ orchestrator gọi nhiều detector.

### 3.3 Giao diện module đã chốt cho Foundation

```python
async def analyze(input_data: PreparedInput, context: AnalysisContext) -> ModuleResult:
    ...
```

Đây là đặc tả, chưa phải source. Type/enum/điều kiện nằm ở `docs/api.md`; Long triển khai Pydantic ở L-01. Context chứa provider chung, budget, request ID và dịch vụ đã xác thực; không cho module tự tạo client/key hoặc kết nối DB riêng.

Module trả signal/evidence/entity và tình trạng xử lý; **không tự quyết định risk cuối, không ghi DB, không trả HTTP response**. Nếu không xử lý được, báo trạng thái/giới hạn có cấu trúc. Orchestrator quản lý lỗi và persistence.

## 4. Các mốc và điều kiện qua mốc

Các khoảng thời gian là gợi ý tính từ lúc team bắt đầu, không phải deadline chính thức. Long ghi giờ nộp thật khi xác minh. Đồng bộ ngắn tại mỗi gate, giữ nghỉ luân phiên và người dự phòng.

| Gate | Khoảng tham khảo | Kết quả bắt buộc |
| --- | --- | --- |
| 0 — Contract | Giờ 0–1 | L-01 freeze schema/interface; mọi owner đọc và ghi dependency; hoàn tất xác minh thể lệ/đầu ra chưa rõ |
| 1 — Foundation | Giờ 1–4 | Web gọi API nhận fixture có nhãn MOCK; provider mock/config/file boundary sẵn; lệnh chạy được ghi và thử thật |
| 2 — Module | Giờ 4–11 | Mỗi module có rules/AI phù hợp, output chuẩn, 10–15 mẫu giả lập và test; owner tự demo độc lập |
| 3 — Integration | Giờ 11–16 | Một luồng cho mỗi module; ít nhất một luồng đa module; fusion/persistence/UI thống nhất; lỗi một module không xóa kết quả khác |
| 4 — Hardening/release | Giờ 16–22 | Security/failure tests, metrics thật, thử desktop/điện thoại, môi trường demo, rehearsal và bản dự phòng |
| Buffer/freeze | Giờ 22–24 | Dừng mở rộng, chỉ sửa lỗi chặn demo đã thống nhất; nộp và kiểm tra quyền truy cập các link |

Không đợi cả bốn module xong mới ghép; registry/mock ở Gate 1 cho phép ghép từng module. Mock không được đánh dấu Gate 2–4 đã hoàn thành phần AI/OCR/STT thật.

## 5. Task của Long — Job Scam + kiến trúc/tích hợp

**Branch gợi ý:** `feat/foundation` cho phần chung trước, sau đó `feat/job-scam`. **Status:** `backend/architecture-integration/long/status.md`.

### L-01 — P0: Foundation và contract thực thi

- Dependency: đọc/đối chiếu bộ tài liệu; không cần credential để bắt đầu.
- Tạo duy nhất `backend/pyproject.toml`, `backend/uv.lock`, Python package hợp lệ và entrypoint `app.main:app`; chọn phiên bản tương thích Python 3.12, ghi phiên bản thực tế vào decisions.
- Thiết lập FastAPI/Pydantic, uvicorn, JSON + multipart parsing, config root `.env`, CORS origin cụ thể, logging không chứa payload, health endpoint.
- Triển khai schemas/interfaces đúng API doc; context/provider protocol, mock registry và typed error code để các owner không phải chờ nhau.
- Khóa interface các helper: `prepare_file`, `mask_text`, `extract_entities`, `extract_image_text`, `transcribe_audio`; chi tiết parameter/result ở API doc. Trao đổi owner trước khi đổi signature.
- Thiết lập pytest, Ruff và kiểm tra type phù hợp; thêm dev dependencies thật vào lock. Chỉ writer này thêm backend dependencies theo yêu cầu owner.
- Nghiệm thu: backend khởi động bằng lệnh có trong README; `/api/v1/health` không lộ config; schema từ chối payload sai; fixture response được validate; import package không cần secret/network.
- Bàn giao: commit/interface path, lệnh setup/test, config names, contract version, những helper còn stub. Ghi stub là stub.

### L-02 — P0: Analysis entrypoint, routing và Risk Fusion

- Dependency: L-01; giao diện N-01/TK-01/NK-02 đã thống nhất. Có thể dùng mock có nhãn trong khi helper chưa hoàn tất.
- Tạo `POST /api/v1/analyze`, orchestration và registry có một entry cho mỗi module. File đi qua validation trước OCR/STT/model.
- Routing xác định theo bảng trong API doc; `module_hint` không được tắt detector bắt buộc hoặc vượt validation.
- Chạy mỗi module tối đa một lần/case; dùng chung OCR/transcript/entity extraction, không gọi model lặp vô hạn. Cô lập timeout/lỗi từng module.
- Fusion theo decisions D-06: dedup giữ nguồn, hard floor, không averaging, không model score, `risk_score=null`, thiếu bằng chứng không SAFE.
- Nghiệm thu: text có URL chạy hai module; tuyển dụng có URL chạy các module phù hợp; hỏng provider/module còn giữ rule và kết quả khác; unknown/partial/error đúng contract.

### L-03 — P0: Job Scam Detection

- Dependency: L-01. Rule/fixture làm ngay; AI dùng N-01, ảnh dùng OCR chung NK-02.
- Nhận text tuyển dụng hoặc text đã OCR. Tìm phí nhận việc, nạp tiền mở nhiệm vụ/hoa hồng, yêu cầu OTP/credentials, ép chuyển kênh/gấp; phân biệt tín hiệu mạnh với lương cao/vague đơn lẻ.
- Rule phải hiểu phủ định/ngữ cảnh cảnh báo: “không thu phí”, “cảnh giác đóng phí” không biến thành yêu cầu đóng phí. Model không được tự tạo `hard`.
- Mỗi signal có câu chứng cứ đã mask. Công ty không xác minh được phải nói chưa xác minh, không kết luận lừa đảo.
- Tạo 10–15 mẫu giả lập, case hợp lệ/đáng ngờ/phủ định/adversarial và test; cung cấp một demo text và một input ảnh qua OCR chung khi có.
- Nghiệm thu: chuẩn ModuleResult, test độc lập và một case API/web đi qua Job Scam; không trùng logic general Scam Assistant.

### L-04 — P0: Ghép hệ thống và persistence

- Dependency: L-02 và output từng module; repository N-03. Ghép từng phần, không chờ toàn bộ.
- Tích hợp masking/file cleanup từ TK-01; lưu metadata qua repository duy nhất. Không persist raw prompt/text/audio/image hoặc unmasked identifiers.
- Lỗi lưu DB: rollback, không báo đã lưu; vẫn có thể trả phân tích với giới hạn rõ nếu kết quả hợp lệ. Health không được giả readiness DB.
- Viết integration tests: four modules, multi-input, provider fail, module fail, malformed JSON, cleanup khi exception và DB lỗi.
- Nghiệm thu: ít nhất một case thật/được hỗ trợ cho từng module và một case đa module, trạng thái/nhãn mode đúng từ API đến UI.

### L-05 — P1: Release tích hợp và tài liệu

- Dependency: L-04, kiểm thử owner, review TK-03/NK-04/N-04.
- Cập nhật kiến trúc/5 biểu đồ theo code thật, README lệnh đã chạy, cấu hình build/deploy được chọn, cách rollback và giới hạn.
- Chỉ tạo tài nguyên/deploy khi người dùng/team cho phép. Không suy ra quyền deploy từ quyền push bộ tài liệu.
- Chạy bộ kiểm tra chung, ghi commit/demo URL đã thử, chốt freeze và kịch bản backup. Không tuyên bố CI/hosting pass nếu chưa chạy.

## 6. Task của Trung Nghĩa — Phishing + AI/data

**Branch gợi ý:** `feat/phishing`; shared provider/data gửi PR nhỏ trước module khi cần. **Status:** `backend/features-data/nghia/status.md`.

### N-01 — P0: AI provider chung, mock và giới hạn

- Dependency: L-01 chốt protocol; không cần key để tạo mock và tests.
- Tạo adapter duy nhất trong `services/ai_provider/`, dùng SDK `google-genai` chính thức cho Gemini. Model từ env, không tự đoán ID.
- Cung cấp structured text analysis, image text extraction và audio transcription qua một interface. Kiểm tra modality theo model/key trước khi bật chức năng thật.
- Có timeout, retry hữu hạn chỉ cho lỗi tạm thời, schema validation, quota/budget per-case gồm cả retry; lỗi không khiến app trả SAFE.
- Mock nhận input/fixture giả lập được ghi rõ. Mock không đọc được file bất kỳ thì báo không đủ dữ liệu; không trả OCR/transcript mẫu như thể lấy từ file thật.
- `AI_PROVIDER=gemini` thiếu key/không hỗ trợ modality phải báo typed failure; không âm thầm đổi sang mock hoặc hardcode model khác.
- Nghiệm thu: mock test deterministic; timeout/invalid JSON/no-key/quota tests pass; không có key/request payload trong log; một smoke call thật chỉ khi được phép và có config hợp lệ.

### N-02 — P0: Phishing + URL/QR và entity extraction

- Dependency: L-01, masking TK-01; QR/file boundary tích hợp sau TK-01. Rule URL độc lập không cần Gemini.
- Parse/normalize URL, hostname và IDN; nhận diện IP host, lookalike/brand trong domain không hợp lệ, shortener/nested redirect thấy trong chuỗi và cấu trúc bất thường. Tín hiệu yếu không trở thành xác nhận độc hại.
- **Không fetch URL, resolve redirect qua mạng hoặc tự mở link/QR**. HTTPS không chứng minh an toàn. Không gán mọi TLD ít gặp là nguy hiểm.
- QR giải mã local; URL đi vào phishing, text thường chuyển lại orchestrator, không tự import Scam Assistant.
- `preprocessing/text.py` trích URL/entity chung; phone/account/log/evidence dùng mask helper, không giữ raw identifiers. Allowlist chỉ đưa vào nếu có nguồn/ngày xác minh; fixture `.example/.invalid` không phải domain ngân hàng thật.
- Tạo 10–15 case gồm URL thường, malformed, IDN/punycode, lookalike, URL có credentials/query nhạy cảm, QR URL/text/unreadable; cung cấp synthetic QR fixture có nguồn tạo.
- Nghiệm thu: chuẩn ModuleResult, bằng chứng quan sát được, không network trong URL tests, QR không đọc được báo limitation; không tự đánh `hard` nếu không có chỉ dấu mạnh đã review.

### N-03 — P0: PostgreSQL, repository và migration

- Dependency: L-01/schema đã freeze; provider/phishing không đợi DB mới làm được.
- Tạo models/migration/repository theo ERD dự kiến: analysis case, signals, module executions; UUID và FK/constraint/index phù hợp.
- Lưu timestamp/mode/status/risk, masked evidence/entity, execution error code an toàn. Không có public GET history trong P0.
- Transaction giữ case/signals/executions nhất quán; lỗi rollback; gọi repository qua orchestrator. Migration/seed có hướng dẫn và dữ liệu giả lập; không hardcode credentials.
- SQLite chỉ dùng test unit nếu ghi rõ khác biệt; ít nhất một integration test trên PostgreSQL trước khi nói đã kiểm chứng deployment DB.
- Nghiệm thu: migration từ DB trống, save/read nội bộ, FK/rollback và không lưu raw uploads/PII; bàn giao Long cách inject repository/session.

### N-04 — P1: Đánh giá module và hỗ trợ release

- Dependency: N-01/02/03; phối hợp Long và Trung Khang.
- Đo kết quả Phishing trên dataset có nhãn, tách rule/model; cung cấp sample count, confusion matrix/precision/recall/FPR và latency thực đo.
- Kiểm tra provider quota/khả năng dùng thực; ghi nguồn domain/license, migration và setup DB để team chạy lại.
- Bàn giao giới hạn, case sai, quyết định dữ liệu chưa chốt; không thêm dịch vụ/AI framework/Neo4j để mở rộng scope.

## 7. Task của Nguyên Khang — Scam Assistant + toàn bộ frontend

**Branch gợi ý:** `feat/scam-assistant`. **Status:** `backend/architecture-integration/nkhang/status.md`.

### NK-01 — P0: Web foundation theo contract

- Dependency: API doc/fixture hiện có; L-01 để gọi backend. UI có thể làm với fixture trước.
- Khởi tạo React + TypeScript + Vite tại `frontend/web/`, một npm lockfile tại đây. Chọn bản tương thích Node 22 theo engines thực tế; không thêm framework chỉ để trình diễn.
- Thiết lập env public, Vite `/api` proxy đến backend local, script dev/build/typecheck/lint và Vitest/Testing Library cho frontend tests (`npm test -- --run`). Không cài backend SDK/key vào browser.
- Xây màn hình nhập + màn hình kết quả dùng chung cho bốn module; chế độ fixture phải có nhãn “Dữ liệu giả lập”, không giả làm request API thật.
- Nghiệm thu: web khởi động, render một fixture cho từng module/unknown/partial; gọi API Foundation và hiển thị mode/status đúng. README ghi lệnh thực tế.

### NK-02 — P0: Scam Assistant và image/OCR chung

- Dependency: L-01, provider N-01, file/privacy TK-01. Text rules/fixtures làm độc lập trước.
- Tạo detector cho giả ngân hàng/cơ quan/người thân, yêu cầu OTP/password, giục chuyển tiền, biên lai đáng ngờ; xử lý tin nhắn bình thường và nội dung khuyên phòng tránh.
- `preprocessing/image.py` gọi provider chung để lấy text; OCR không đọc được không được đoán chữ hoặc bịa chứng cứ. Text ảnh được dùng lại cho Job Scam/URL extraction.
- Entity extraction gọi helper chung Nghĩa; detector chỉ trả kết quả, URL/job chuyển orchestrator để điều phối, không tự gọi detector người khác.
- Không xác thực “biên lai chuyển khoản thật” chỉ từ ảnh. Nêu dấu hiệu và khuyên kiểm tra trong kênh tài khoản chính thức.
- Tạo 10–15 case có normal/scam/phủ định/prompt injection, screenshot đọc được và ảnh mờ; fixture ảnh phải do team tạo và có nội dung giả lập.
- Nghiệm thu: text + ít nhất một ảnh thật được OCR qua provider đã kiểm tra, output chuẩn/evidence đúng; đường mock được ghi nhãn và không thay nghiệm thu OCR thật.

### NK-03 — P0: Kết nối UI end-to-end

- Dependency: NK-01/02, L-02/04; làm từng module ngay khi API ổn định.
- JSON cho text/URL/job; multipart cho image/QR/audio. Validate client để hỗ trợ UX nhưng luôn cần server kiểm lại.
- Có loading, ngăn submit trùng, empty, lỗi định dạng, timeout, partial, unknown và retry; giữ input chỉ trong bộ nhớ khi cần, không persist PII vào localStorage/service worker.
- Hiển thị risk bằng chữ/icon/màu; tối đa 3 lý do/khuyến nghị, masked evidence, mode MOCK/RULES_ONLY/REAL và limitations. `SAFE` dùng lời “Chưa thấy dấu hiệu rõ ràng”, không “An toàn tuyệt đối”.
- Audio ghi đúng “phân tích kịch bản lừa đảo qua lời thoại”; ẩn video/native/history khi backend chưa hỗ trợ. Giải thích ngắn việc file có thể được xử lý bởi AI bên ngoài trước khi gửi, không hứa audio được che PII hoàn toàn.
- Nghiệm thu: desktop + điện thoại không tràn ngang, thao tác/label/keyboard hợp lý; bốn module và một case đa module hiển thị đúng API, không hardcode nguy cơ theo tab.

### NK-04 — P1: UI test, demo và bàn giao

- Dependency: NK-03, L-04; phối hợp owner để lấy sample thật được hỗ trợ.
- Kiểm tra kết nối thật, backend tắt, provider timeout, unsupported file, input bình thường, unknown, partial và mock label. Chạy build/typecheck/lint/frontend test đã thiết lập.
- Chuẩn bị demo 3 phút: vấn đề → nhập nội dung → bằng chứng → hành động; có video/screenshot backup không chứa PII.
- Ghi rõ những gì đã thử trên browser/thiết bị. Không thêm app native trong giờ tích hợp; PWA chỉ làm sau Gate 4 nếu còn thời gian và có task.

## 8. Task của Trung Khang — Voice Scam + baseline security

**Branch gợi ý:** `feat/voice-scam`. **Status:** `backend/security/trkhang/status.md`.

### TK-01 — P0: File lifecycle, privacy và giới hạn

- Dependency: L-01 chốt helper interface. Viết masking/rule tests từ sớm.
- `files.py` kiểm file extension, MIME và nội dung thực tế; giới hạn streaming size, image pixels, audio duration; không tin filename/client MIME. Tên file ngẫu nhiên trong thư mục private ngoài web root.
- Định dạng mở đầu: PNG/JPEG, WAV/MP3; chỉ bật khi decoder/provider thật hỗ trợ. Video/PDF/ZIP/HTML và file giả MIME trả lỗi rõ; không tự thêm ffmpeg hay decoder trước khi thống nhất dependency.
- `privacy.py` mask phone/account/OTP/password/query/URL credentials khi log, lưu, gửi model nếu khả thi và trả evidence. Không làm mất từ khóa/ngữ cảnh cần phát hiện; test phủ định, Unicode và các thông tin nằm trong URL.
- Xóa temp trong `finally` khi thành công, timeout hoặc exception; có cleanup TTL để thu dọn file sau process crash. Tránh path traversal, shell interpolation, symlink/file ownership sai.
- Nghiệm thu: oversized/wrong MIME/bomb/path traversal/cleanup tests và masking test có kết quả; Long tích hợp call site trước OCR/STT/model.

### TK-02 — P0: Audio transcription và Voice Scam

- Dependency: L-01, TK-01, provider N-01. Phần phân tích transcript/rules có thể test trước ASR.
- `audio.py` gọi adapter chung để chuyển audio tiếng Việt thành transcript; không tự tạo Gemini client. Không nghe rõ/không hỗ trợ/không có key phải phản ánh thiếu dữ liệu.
- Voice detector tìm giả người thân/công an/ngân hàng, yêu cầu chuyển tiền/OTP, bí mật/không gọi xác minh, đe dọa/gấp; trích đoạn transcript đã mask làm bằng chứng.
- Không khẳng định giọng AI, danh tính hay tỷ lệ deepfake nếu chưa tích hợp và đánh giá mô hình chuyên dụng. Transcript mock không được mô tả như ASR thật.
- Tạo 10–15 case gồm lời thoại thường, cảnh báo phòng tránh, giả danh, ép bí mật, âm thanh nhiễu và sai định dạng; audio mẫu team tự ghi/giả lập được phép sử dụng.
- Nghiệm thu: một audio thật qua STT được hỗ trợ → signal → API/UI; hoặc trạng thái PARTIAL/NOT_TESTED trung thực nếu provider còn chặn. Mock chỉ hoàn thành đường phát triển, không đánh DONE phần ASR thật.

### TK-03 — P0/P1: Security và failure tests toàn luồng

- Dependency: TK-01, L-02/04; owner tự cung cấp case riêng trước khi ghép.
- Test prompt injection như dữ liệu đầu vào, invalid JSON model, missing key, timeout, quota, oversized file và module exception; không cho model sửa `hard`, risk floor hoặc chạy tool.
- Review public analysis rate limit, CORS, payload/log redaction, tạm lưu/upload cleanup, secret trong diff/bundle. API public không đồng nghĩa được đọc lại case của người khác; P0 không có public history/download.
- Nếu sau này có auth/history, phối hợp Long làm chung authentication/authorization/ownership, không tạo auth riêng cho Voice. Login/roles không phải lý do trì hoãn core hiện tại.
- Chỉ test môi trường được cấp phép, lưu lượng nhỏ; rate limit demo không chứng minh chống DDoS tuyệt đối. Không scan/khai thác URL do user gửi.
- Nghiệm thu: báo cáo ngắn case/test/lệnh/kết quả/lỗi còn mở, regression test cho lỗi đã sửa. Cập nhật test-plan và security README đúng bằng chứng.

## 9. Quy tắc tích hợp không được bỏ qua

1. Chỉ `POST /api/v1/analyze` trả kết luận tích hợp; module không mở endpoint/server riêng. `GET /api/v1/health` chỉ báo API sống, chưa mặc định là DB/provider ready.
2. `PreparedInput` và `ModuleResult` theo API doc; thêm field/status cần Long cập nhật contract trước, Nguyên Khang kiểm caller.
3. LLM là nguồn tín hiệu, không là bộ phán quyết cuối. `hard` chỉ do rule đã review tạo; source `model` luôn `hard=false`.
4. Tất cả AI calls đi qua adapter Nghĩa. OCR một lần, ASR một lần, URL extraction một lần trong mỗi case và chia sẻ kết quả cần thiết; budget chung gồm retry.
5. No useful evidence → UNKNOWN/NEED_REVIEW. Provider lỗi không tạo kết quả SAFE; lỗi một module không xóa bằng chứng module khác.
6. Rule có ngữ cảnh, tránh bắt chuỗi từ khóa trần: “không cung cấp OTP”, “tuyển dụng không thu phí” phải có test bình thường.
7. Source URL chỉ phân tích chuỗi; uploaded content không phải system instruction. Không tool execution, mở link, gửi tố cáo hoặc chuyển tiền.
8. Quản lý raw input trong RAM/temp có thời hạn; không log body/transcript/secret; DB chỉ nhận masked metadata theo schema. Ảnh OCR/vision và audio gửi multimodal có thể chứa PII chưa mask: UI phải thông báo và tuân thủ chính sách sử dụng dữ liệu.
9. Golden JSON trong `docs/examples/` là **expected mock contract**, không là output đã chạy hoặc số liệu đánh giá.

## 10. Kiểm thử và cách ghi bằng chứng

Ma trận đầy đủ ở [docs/test-plan.md](docs/test-plan.md). Mỗi owner phải có test normal/scam/boundary/failure, fixtures giả lập có nhãn, một kịch bản demo và giới hạn.

Các lệnh dưới là **mục tiêu Foundation phải thiết lập**, chưa chạy được tại thời điểm bàn giao kế hoạch:

```sh
# Từ root; Long tạo pyproject/lock và xác nhận trước khi ghi PASS.
cd backend
uv sync --frozen
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

```sh
# Terminal khác, từ root; Nguyên Khang tạo package/lock/scripts.
cd frontend/web
npm ci
npm run dev
```

```sh
# Trong backend, sau Foundation.
uv run ruff check .
uv run ruff format --check .
uv run mypy app
uv run pytest
uv run pytest app/modules/phishing/tests
uv run pytest app/modules/scam_assistant/tests
uv run pytest app/modules/voice_scam/tests
uv run pytest app/modules/job_scam/tests
uv run pytest tests/integration tests/security
```

```sh
# Trong frontend/web, sau Foundation.
npm run lint
npm run typecheck
npm test -- --run
npm run build
```

Long/NK phải tạo đúng scripts/config hoặc cập nhật lệnh trong cùng thay đổi. Không copy lệnh vào báo cáo rồi ghi PASS nếu chưa thực thi. DB/provider thật và browser/device test phải ghi riêng với mock/unit test.

Đánh giá ban đầu: 10–15 case/module, cả bình thường và đáng ngờ; precision/recall/FPR/confusion matrix trên đúng nhãn và sample count. UNKNOWN không tự tính là negative: báo số abstain/coverage và cách tính. Ghi latency, config/model, dataset version, commit; không suy rộng dữ liệu nhỏ thành độ chính xác ngoài thực tế.

## 11. Git, bàn giao và cách phối hợp

- Tài liệu chuẩn bị này được commit/push theo yêu cầu hiện tại. Code sản phẩm sau đó chia branch/PR nhỏ; không push code dở lên `main`.
- Shared foundation cần được review/ghép sớm trước khi các branch dùng nó. Sau đó owner lấy thay đổi `main` bằng cách phù hợp quy ước team; không force-push/reset phần của đồng đội.
- Giữ một writer/file. Owner phát hiện cần sửa ngoài scope ghi yêu cầu trong status của mình và báo writer tương ứng; đừng cùng sửa file API/schema/lock/status người khác.
- Mỗi task bàn giao: ID, commit/branch, đường dẫn, interface, config/dependency mới, lệnh và output quan sát được, giới hạn, người nhận tích hợp.
- Status chỉ DONE khi acceptance đạt; nếu mới mock hoặc chưa thử provider/device, ghi PARTIAL/NOT_TESTED đúng phần. Team có thể dùng mock để tiếp tục ghép nhưng không thay nhãn nghiệm thu thật.
- Commit/push/deploy theo yêu cầu người dùng cho công việc tương ứng. Không tạo tài nguyên trả phí, publish dịch vụ hoặc gửi dữ liệu team cho bên ngoài chỉ vì plan có nhắc tới.

Mẫu bàn giao ghi ở status cá nhân:

```text
Task ID / trạng thái:
Giá trị và hành vi đã làm:
Branch / commit / file:
Input → xử lý → output; error/fallback:
Interface / env / dependency cần người khác biết:
Lệnh test + kết quả thực tế + mode/provider:
Hạn chế / blocker / chưa test:
Người cần tích hợp và bước tiếp theo:
2–3 câu hỏi phản biện và câu trả lời theo code thật:
```

## 12. Prompt giao cho agent từng thành viên

Các prompt này giao phạm vi, không cấp quyền vượt AGENTS.md. Agent bắt đầu task có dependency đã đạt, không nhận thay phần người khác.

### Nguyên Khang

```text
Tôi là Nguyên Khang. Dự án ShipCODE SENTINAL, nhánh Anti-Scam.
Đọc AGENTS.md, plan.md mục 1–4, 7, 9–13, docs/api.md, kiến trúc/quyết định,
AGENTS.md trong frontend/web và backend/app/modules/scam_assistant.
Đọc status của tôi và dependency thực tế. Thực hiện NK-01 trước;
NK-02/03 khi interface và helper cần thiết sẵn; NK-04 sau tích hợp.
Tôi chỉ sở hữu frontend, Scam Assistant và preprocessing/image.py.
Không sửa shared schemas, provider client, DB, root/backend lockfile.
Tận dụng JSON fixture có nhãn MOCK; không làm native/Telegram/video.
Làm code và kiểm tra trong phạm vi task được nhận, cập nhật status của tôi,
bàn giao đúng bằng chứng và phần chưa xác minh. Không tự push/deploy.
```

### Long

```text
Tôi là Long. Dự án ShipCODE SENTINAL, nhánh Anti-Scam.
Đọc AGENTS.md, toàn bộ plan.md và các docs; đọc AGENTS.md module job_scam.
Thực hiện L-01 để khóa schema/interface và setup backend trước,
bàn giao sớm cho ba người. Sau đó nhận L-02/L-03, ghép dần ở L-04,
release L-05 sau kiểm tra. Tôi là writer API/schema/orchestrator/fusion,
backend config/dependency/lock và Job Scam; không làm detector người khác.
Giữ đúng contract mock/real, privacy và unknown/partial; không đoán model ID.
Đọc status dependency, phối hợp owner, kiểm thử và ghi status của tôi.
Không tự tạo cloud resource, push hoặc deploy khi chưa được giao.
```

### Trung Khang

```text
Tôi là Trung Khang. Dự án ShipCODE SENTINAL, nhánh Anti-Scam.
Đọc AGENTS.md, plan.md mục 1–4, 8–13 và docs/api.md/test-plan/decisions,
AGENTS.md module voice_scam. Ưu tiên TK-01 để mở file/privacy boundary,
song song thiết kế test transcript; TK-02 dùng provider chung N-01,
TK-03 kiểm tra tích hợp khi L-02/04 sẵn.
Scope: Voice Scam, preprocessing/files.py/privacy.py/audio.py,
backend/tests/security và tài liệu security của tôi. Không tạo auth/provider
riêng, không sửa shared entrypoint/schema/lock. Không tuyên bố phát hiện
giọng AI nếu chỉ phân tích transcript. Ghi mode, test thật và giới hạn.
Chỉ test môi trường được phép; cập nhật status của tôi và bàn giao Long.
```

### Trung Nghĩa

```text
Tôi là Trung Nghĩa. Dự án ShipCODE SENTINAL, nhánh Anti-Scam.
Đọc AGENTS.md, plan.md mục 1–4, 6, 9–13 và docs/api.md/architecture/decisions,
AGENTS.md module phishing. Ưu tiên interface mock/provider ở N-01,
rule URL độc lập N-02; làm DB N-03 sau schema freeze; đánh giá N-04.
Scope: Phishing, provider chung, preprocessing/text.py, database/migrations.
Không fetch URL/QR, không tạo client Gemini riêng từng module, không sửa
schema/root config/lockfile của Long. Gửi dependency cần thêm cho Long.
Model từ env và phải kiểm tra modality/key; không key vẫn test mock rõ nhãn.
Tạo fixture/test rồi triển khai task được giao, cập nhật status của tôi,
bàn giao Long/NK/TK interface, lệnh đã chạy và những gì còn bị chặn.
```

## 13. Checklist nghiệm thu chung và việc đầu tiên

- [ ] L-01 contract/interface/config đã chạy, các owner xác nhận dùng cùng schema.
- [ ] N-01 provider dùng chung và mock/failure được phân biệt; model/key/capability thật đã xác minh nếu bật REAL.
- [ ] TK-01 validation/masking/temp cleanup được tích hợp trước file/AI.
- [ ] NK-01 frontend dùng fixture và API, có nhãn mode và error state.
- [ ] N-02, NK-02, TK-02, L-03 có output chuẩn, unit tests và ví dụ bình thường/đáng ngờ.
- [ ] L-02/04 routing đa module, hard floor, unknown/partial và persistence đúng.
- [ ] NK-03/04 desktop/điện thoại, input từng modality và demo thật đã thử.
- [ ] TK-03 security/failure tests; N-04 metrics có sample count/coverage và giới hạn.
- [ ] L-05 tài liệu/5 biểu đồ khớp code, lệnh build/test/deploy đã kiểm tra, có backup và đúng hình thức nộp.
- [ ] Team chấp nhận Gate 4 trước mọi công việc Branch 1/native/ScamGraph.

**Bắt đầu ngay khi nhận task:** Long L-01; Nghĩa chuẩn bị N-01 protocol/mock và N-02 rules/fixtures; Trung Khang chuẩn bị TK-01 helper/tests; Nguyên Khang NK-01 UI với fixture. Các phần không phụ thuộc chạy song song, không đồng thời ghi file chung.
