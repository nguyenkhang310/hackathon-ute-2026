# ShipCODE SENTINAL — Kế hoạch triển khai cho 4 thành viên

**Phiên bản:** 1.1 · **Ngày:** 12/12/2026 · **Phạm vi:** Anti-Scam, Gate 0–4.

**Bổ sung sau quyết định dừng Voice:** người dùng giao Nguyên Khang mở lại **NK-V01**:
AASIST-L local trên Mac M1, giới hạn file/âm thanh, API cùng backend, nhận dạng lời nói
qua provider chung khi người dùng đồng ý và phân tích nội dung bằng Scam Assistant.
Nghiệm thu: CPU inference có trọng số/checksum thật, test lỗi/consent/cleanup/hồi quy,
audio API có kết quả riêng và hướng dẫn cho session app. Benchmark tiếng Việt/hiệu chỉnh
ngưỡng là **NK-V02**, dependency quyền truy cập dữ liệu và tập người nói độc lập; chưa được
coi là hoàn tất chỉ nhờ smoke TTS. Session app làm `frontend/app/`, không cùng ghi backend
hoặc file chung với session Voice. Status NK ghi bằng chứng, không dùng plan làm bảng tiến độ.

Tài liệu này là bản thực thi hiện hành thay cho tên dự án KHIEN SO AI trong brief nguồn. Viết đúng **ShipCODE SENTINAL**. Phân công cập nhật ngày 12/12/2026: Long + Trung Khang làm Job Scam, Voice dừng; commit trực tiếp main khi được duyệt. Đã có code/test module; tiến độ và bằng chứng thực tế nằm ở status từng owner, chưa nghiệm thu sản phẩm end-to-end.

## 1. Agent bắt đầu thế nào?

1. Đọc `AGENTS.md`, README, toàn bộ file này, `docs/brief.md`, `docs/api.md`, `docs/architecture.md`, `docs/decisions.md` và AGENTS.md trong module.
2. Kiểm tra source/Git thực tế. Đọc status của owner liên quan; đừng suy ra task đã xong chỉ vì có thư mục hoặc mô tả thiết kế.
3. Xác định task ID, acceptance, dependency, file được sửa và cách kiểm tra. Chỉ nhận task của thành viên đang sử dụng agent.
4. Cập nhật `status.md` của chính mình: `TODO → DOING → REVIEW → DONE`, hoặc `BLOCKED/PARTIAL/NOT_TESTED` kèm bằng chứng.
5. Khi dependency chung chưa có, làm phần độc lập như rule, fixture, ma trận test, UI với contract mock. Không tạo schema/provider/database/server khác để né dependency.
6. Khi được giao task triển khai, thực hiện code và kiểm tra đến kết quả có thể bàn giao. Giữ phạm vi đã nhận; không tự làm luôn phần của người khác.

`plan.md` mô tả **việc phải làm**; status cá nhân ghi **việc đã thực hiện**. Tài liệu thiết kế và fixture không chứng minh tính năng đã hoạt động.

## 2. Sản phẩm và mức ưu tiên

Một nơi để người dùng gửi text, URL/QR hoặc ảnh tin nhắn/biên lai/tuyển dụng. Audio/Voice dừng trong phạm vi hiện tại. Hệ thống chọn một hay nhiều detector, trả mức nguy cơ + bằng chứng + tối đa 3 lý do và 3 hành động tiếng Việt.

| Mức | Phạm vi |
| --- | --- |
| P0 | Ba detector hoạt động với input lõi; API chung; routing; Risk Fusion; web responsive; xử lý thiếu dữ liệu; upload/privacy; dữ liệu demo và test liên quan |
| P1 | Củng cố OCR/QR, kiểm thử tích hợp/bảo mật, accessibility, đo metrics, triển khai môi trường demo và phương án dự phòng |
| P2 | PWA có thể cài, cải thiện UX/hiệu năng sau luồng lõi; không cache request/response nhạy cảm |
| Sau Gate 4 | Native app, Telegram/Zalo, extension, video, history riêng tư, ScamGraph, LLM Gateway và AI Agent Security; cần giao việc riêng |

Không biến các mức nguy cơ thành kết luận pháp lý hoặc lời đảm bảo an toàn. Không coi phân tích lời thoại là xác thực giọng nói/deepfake. Không bịa nguồn uy tín, công ty, danh sách blacklist hoặc số liệu.

## 3. Ownership và cấu trúc để làm song song

### 3.1 Một backend, ba module hoạt động và Voice giữ lịch sử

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
    ├── voice_scam/              # Dừng; giữ code lịch sử
    └── job_scam/                # Long + Trung Khang, chia file ở mục 3.4
```

Các file `.py` trên là **đường dẫn dự kiến** để giao writer, chưa được tạo. Mỗi module có `AGENTS.md`, `tests/`, `fixtures/`; owner sẽ thêm detector/rules/prompts theo nhu cầu, tránh nhiều tầng không cần thiết.

### 3.2 File dùng chung: một writer tại một thời điểm

| Phạm vi | Writer | Phối hợp/review |
| --- | --- | --- |
| `backend/app/api/`, `core/`, `schemas/`, `main.py`, shared package `__init__.py` | Long | Nguyên Khang; Trung Khang review security |
| `orchestrator.py`, `risk_fusion.py`, `registry.py`, `context.py` trong services | Long | Các owner góp yêu cầu qua status của mình |
| `services/ai_provider/`, `database/`, `migrations/`, `preprocessing/text.py` | Nghĩa | Long review interface/schema |
| `preprocessing/image.py`, Scam Assistant, `frontend/` | Nguyên Khang | Nghĩa cung cấp provider; Trung Khang review file/privacy |
| `preprocessing/files.py`, `privacy.py`, `backend/tests/security/` | Trung Khang | Giữ helper/security hiện có; Voice/audio.py dừng mở rộng |
| `modules/job_scam/` | Long + Trung Khang theo mục 3.4 | Một writer/file; module độc lập |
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

### 3.4 Long + Trung Khang cùng phát triển Job Scam độc lập

Quyết định người dùng ngày 12/12/2026: Trung Khang dừng Voice và hỗ trợ Long. Module Job tự chủ AI/OCR/privacy/entity/nguồn, giữ `PreparedInput`/`AnalysisContext`/`ModuleResult` để ghép sau; không chờ backend chung hoặc source thành viên khác. Không triển khai startup/API/global Fusion/persistence trong đợt này.

**Quyền ghi hiện hành trong `backend/app/modules/job_scam/`:**

| Writer duy nhất | File được sửa | Vai trò |
| --- | --- | --- |
| Long | `ai.py`, `semantic.py`, `rules.py`, `detector.py` | Gemini/semantic, rule ngữ cảnh, validate evidence |
| Long | `service.py`, `domain.py`, `config.py`, `__main__.py`, `__init__.py`, `demo.py` | Pipeline, contract nội bộ, config CLI cục bộ, báo cáo Job |
| Long | `tests/test_ai_adapter.py`, `tests/test_job_scam.py`, `tests/test_standalone.py`, `tests/test_config.py` | AI/core/contract/config/CLI và tương thích |
| Trung Khang | `sources.py`, `verification.py`, `references.json`, `tests/test_official_sources.py` | Nguồn chính thức, company/job checks và ngày/phạm vi bằng chứng |
| Trung Khang | `local.py`, `image.py`, `tests/test_image.py`; file mới `tests/test_privacy.py` | Privacy/entities/facts, kiểm ảnh, regression dữ liệu nhạy cảm |
| Trung Khang | `fixtures/cases.json`; file JSON mới trong `fixtures/` phục vụ verification/privacy | Mẫu synthetic có nguồn/cách tạo/nhãn cần review; không PII thật |
| Long | `README.md`, `AGENTS.md` của Job; shared schemas/context, backend deps/lock, tài liệu chung | Một đầu mối cập nhật interface/dependency và bàn giao |

Long cập nhật `backend/architecture-integration/long/status.md`; Trung Khang cập nhật `backend/security/trkhang/status.md`. Không đổi status người kia. Nếu cần file ngoài bảng, ghi rõ file và chuyển writer trước; không chỉ chia theo thư mục vì hai người cùng module.

**Giao diện giữ ổn định khi làm song song:** `extract_facts`, `mask_text`, `extract_entities` trong local.py; `read_image_bytes` trong image.py; `OfficialSourceClient` trong sources.py; `ReferenceCatalog`/`verify` trong verification.py; các model JobFacts/VerificationCheck/JobReport tại domain.py do Long giữ. Đọc signature/source thực tế, không tự tạo bản schema hoặc đổi chữ ký ở hai phía. Thay đổi cần Long cập nhật caller/tests cùng lúc; task độc lập khác tiếp tục được.

**Thứ tự bắt đầu:** Trung Khang nhận TK-J01 trước, rồi TK-J02; Long tiếp tục AI/CLI/rule và chuẩn bị smoke text/ảnh synthetic. Cả hai review TK-J03 sau khi mỗi phần có bằng chứng. Cấu hình AI thật còn cần key/model local; công việc offline/nguồn công khai không bị chặn bởi key. Nhãn/hard rule cần người phụ trách review, agent không tự đánh dấu đã được người dùng duyệt.

**Đồng bộ main:** trước khi sửa, kiểm status/diff và file đang được người kia giữ. Chỉ fetch/pull khi được phép; working tree có thay đổi thì bảo toàn trước, không tự stash/reset/clean. Khi được duyệt commit/push, đồng bộ remote main, merge phù hợp, đọc từng conflict, chạy test liên quan, rồi commit trực tiếp main. Gặp conflict nghiệp vụ có hai ý nghĩa không tương thích thì trình hai phương án, không chọn bỏ một phía chỉ để hết marker.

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

Khi đến đợt tích hợp, không đợi cả ba module xong mới ghép; registry/mock ở Gate 1 cho phép ghép từng module. Mock không được đánh dấu Gate 2–4 đã hoàn thành phần AI/OCR/STT thật.

## 5. Task của Long — Job Scam + kiến trúc/tích hợp

**Nhánh làm việc:** `main` trực tiếp; commit/push khi được duyệt. **Status:** `backend/architecture-integration/long/status.md`.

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

**Nhánh làm việc:** `main` trực tiếp khi được duyệt commit; shared provider/data bàn giao theo task nhỏ. **Status:** `backend/phish_dect/nghia/status.md`.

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

**Nhánh làm việc:** main trực tiếp khi được duyệt commit. **Status:** `backend/architecture-integration/nkhang/status.md`.

### NK-01 — P0: Web foundation theo contract

- Dependency: API doc/fixture hiện có; L-01 để gọi backend. UI có thể làm với fixture trước.
- Khởi tạo React + TypeScript + Vite tại `frontend/web/`, một npm lockfile tại đây. Chọn bản tương thích Node 22 theo engines thực tế; không thêm framework chỉ để trình diễn.
- Thiết lập env public, Vite `/api` proxy đến backend local, script dev/build/typecheck/lint và Vitest/Testing Library cho frontend tests (`npm test -- --run`). Không cài backend SDK/key vào browser.
- Xây màn hình nhập + màn hình kết quả dùng chung cho ba module đang hoạt động; chế độ fixture phải có nhãn “Dữ liệu giả lập”, không giả làm request API thật.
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
- JSON cho text/URL/job; multipart cho image/QR. Audio/Voice dừng, không hiển thị như tính năng đang hỗ trợ. Validate client để hỗ trợ UX nhưng luôn cần server kiểm lại.
- Có loading, ngăn submit trùng, empty, lỗi định dạng, timeout, partial, unknown và retry; giữ input chỉ trong bộ nhớ khi cần, không persist PII vào localStorage/service worker.
- Hiển thị risk bằng chữ/icon/màu; tối đa 3 lý do/khuyến nghị, masked evidence, mode MOCK/RULES_ONLY/REAL và limitations. `SAFE` dùng lời “Chưa thấy dấu hiệu rõ ràng”, không “An toàn tuyệt đối”.
- Ẩn Voice/audio và video/native/history trong phạm vi hiện tại. Giải thích ngắn việc ảnh có thể được xử lý bởi AI bên ngoài trước khi gửi, không hứa ảnh đã che PII hoàn toàn.
- Nghiệm thu: desktop + điện thoại không tràn ngang, thao tác/label/keyboard hợp lý; ba module đang hoạt động và một case đa module hiển thị đúng API, không hardcode nguy cơ theo tab.

### NK-04 — P1: UI test, demo và bàn giao

- Dependency: NK-03, L-04; phối hợp owner để lấy sample thật được hỗ trợ.
- Kiểm tra kết nối thật, backend tắt, provider timeout, unsupported file, input bình thường, unknown, partial và mock label. Chạy build/typecheck/lint/frontend test đã thiết lập.
- Chuẩn bị demo 3 phút: vấn đề → nhập nội dung → bằng chứng → hành động; có video/screenshot backup không chứa PII.
- Ghi rõ những gì đã thử trên browser/thiết bị. Không thêm app native trong giờ tích hợp; PWA chỉ làm sau Gate 4 nếu còn thời gian và có task.

## 8. Task của Trung Khang — cùng Long phát triển Job Scam

**Nhánh làm việc:** main trực tiếp khi được duyệt commit. **Status:** `backend/security/trkhang/status.md`. Quyền ghi file tại mục 3.4; không sửa file Long đang giữ, shared entrypoint/schema/lock hoặc status người khác.

### TK-J01 — P0: Nguồn và kiểm chứng doanh nghiệp/tin tuyển dụng

- Dependency: đọc code verification/source hiện có và contract nội bộ; không đợi provider/backend của thành viên khác.
- Review nguồn FPT/Vietcombank, bổ sung nguồn chính thức có link/ngày/phạm vi nếu kiểm chứng được; không tự gán danh sách doanh nghiệp giả mạo hoặc dùng snippet làm bằng chứng.
- Nâng khả năng đọc/đối chiếu trong request budget/allowlist hiện có; không fetch URL người dùng, không crawl hàng loạt. Nguồn không đọc được/không có tin khớp → UNKNOWN, không kết luận scam.
- Nghiệm thu: regression company/role/domain/salary/date/nguồn lỗi; nguồn có provenance thật hoặc ghi MOCK trong test. Chưa có registry pháp lý phải ghi chưa xác minh, không gọi company match là chứng nhận tin thật.

### TK-J02 — P0: Privacy, entity và kiểm tra ảnh độc lập

- Dependency: giữ signature local.py/image.py và domain.py của Long; dùng data synthetic, không cần Gemini key để kiểm local.
- Rà OTP/password/email/phone/account/URL path/query, Unicode và idempotence; giữ ngữ cảnh rule/lương. Thêm regression cho lỗi quan sát được vào file test mình sở hữu; không đổi assertion của Long cho xanh.
- Rà PNG/JPEG, bytes/MIME, size/pixels, metadata, ảnh hỏng và nhiều khung hình. Không tự thêm OCR provider hoặc audio; ảnh gửi AI chưa che PII nhìn thấy, phải giữ opt-in/giới hạn.
- Nghiệm thu: test privacy/image/nguồn của mình pass, không lộ synthetic secret trong report/error; báo giới hạn thực tế. Không claim đã khử mọi PII hoặc đã thử OCR thật khi chỉ kiểm decoder.

### TK-J03 — P1: Review dữ liệu và nghiệm thu cùng Long

- Dependency: output core/AI của Long và output nguồn/privacy của TK; chưa có key vẫn review fixture/rule/schema offline.
- Trung Khang chuẩn bị mẫu synthetic thường/đáng ngờ/phủ định/ảnh và kỳ vọng có lý do; Long review nhãn/rule và giữ quyền bật hard. Không tự chuyển PENDING_OWNER_REVIEW thành đã được user duyệt.
- Review coverage/UNKNOWN/typed failures/prompt injection, smoke CLI text/ảnh và tương thích callable; dùng cùng budget case, không xóa evidence hợp lệ khi provider lỗi.
- Nghiệm thu: hai người giải thích được input → các bước → evidence/nguồn → report và lỗi; ghi lệnh/kết quả/model/ngày không secret. Gemini/OCR thật còn NOT_TESTED cho tới khi chạy thật.

**Task cũ:** TK-01 file/privacy và TK-03 security đã có kết quả lịch sử tại status TK; bảo toàn code/test và nghĩa vụ bảo mật liên quan Job. TK-02 Voice/ASR dừng, không còn tiêu chí nghiệm thu P0. TK đã gỡ code/test Voice đợt 1 tại bc81960; không khôi phục. Các shim/enum còn lại giữ tương thích, không tự đổi schema trong đợt Job này.

## 9. Quy tắc tích hợp không được bỏ qua

1. Chỉ `POST /api/v1/analyze` trả kết luận tích hợp; module không mở endpoint/server riêng. `GET /api/v1/health` chỉ báo API sống, chưa mặc định là DB/provider ready.
2. `PreparedInput` và `ModuleResult` theo API doc; thêm field/status cần Long cập nhật contract trước, Nguyên Khang kiểm caller.
3. LLM là nguồn tín hiệu, không là bộ phán quyết cuối. `hard` chỉ do rule đã review tạo; source `model` luôn `hard=false`.
4. Backend chung dùng adapter Nghĩa; Job Scam độc lập dùng adapter nội bộ theo D-10 hoặc inject adapter tương thích khi ghép sau. OCR một lần, ASR một lần, URL extraction một lần trong mỗi case và chia sẻ kết quả cần thiết; budget chung gồm retry.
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
uv run pytest app/modules/job_scam/tests  # Long + Trung Khang; Voice đã dừng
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

- Theo yêu cầu người dùng: một đợt thay đổi repo được duyệt thì kiểm tra, commit và push trực tiếp `main` trong cùng đợt, không hỏi lại riêng push. Không tạo branch/worktree riêng; user yêu cầu chỉ local/không push thì theo giới hạn đó. Không đẩy code chưa kiểm chứng như thể đã DONE. Sau push đối chiếu remote SHA và báo commit/link đã có trên GitHub.
- Shared foundation cần được review/ghép sớm trước khi các phần phụ thuộc dùng nó. Sau đó owner lấy thay đổi `main` bằng cách phù hợp quy ước team; không force-push/reset phần của đồng đội.
- Giữ một writer/file. Owner phát hiện cần sửa ngoài scope ghi yêu cầu trong status của mình và báo writer tương ứng; đừng cùng sửa file API/schema/lock/status người khác.
- Mỗi task bàn giao: ID, commit/branch, đường dẫn, interface, config/dependency mới, lệnh và output quan sát được, giới hạn, người nhận tích hợp.
- Status chỉ DONE khi acceptance đạt; nếu mới mock hoặc chưa thử provider/device, ghi PARTIAL/NOT_TESTED đúng phần. Team có thể dùng mock để tiếp tục ghép nhưng không thay nhãn nghiệm thu thật.
- Quyền duyệt một đợt thay đổi bao gồm commit + push main cho đúng phạm vi đó; deploy vẫn theo yêu cầu riêng. Không tạo tài nguyên trả phí, publish dịch vụ hoặc gửi dữ liệu team cho bên ngoài chỉ vì plan có nhắc tới.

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
Tôi là Vũ Hoàng Long. Đọc AGENTS.md, plan mục 3.4/5/8/11, docs/API/decisions,
README và AGENTS Job Scam. Đợt hiện tại tôi cùng Trung Khang làm Job Scam độc lập.
Tôi giữ AI/rule/core/service/domain/CLI và các test Long tại bảng writer mục 3.4.
TK giữ source/verification/privacy/image/fixtures và test tương ứng. Mỗi file một writer.
Không làm startup/API/global Fusion/persistence lúc này; không đợi provider/DB thành viên khác.
Giữ contract chung để ghép sau, budget/mode/privacy/UNKNOWN đúng bằng chứng.
Đợt đã được duyệt: kiểm tra rồi commit + push main luôn, không hỏi lại push. Không tạo branch.
Ghi status Long, giữ source đồng đội; xác nhận remote commit trước khi báo đã lên repo.
```

### Trung Khang

```text
Tôi là Trung Khang, đã dừng Voice và chuyển sang cùng Long phát triển Job Scam độc lập.
Đọc root/backend AGENTS, plan mục 3.4/8/11, Job Scam AGENTS/README và source thực tế.
Nhận TK-J01 trước, TK-J02 tiếp theo, TK-J03 review cùng Long. Chỉ ghi files của TK tại
bảng ownership mục 3.4: sources/verification/references/local/image, fixtures và test được giao.
Không sửa AI/rule/core/service/domain/CLI/test của Long, shared schema/context/deps/lock;
cần đổi interface thì bàn giao writer cho Long. Không tiếp tục Voice/ASR hoặc xóa code cũ.
Không chờ runtime thành viên khác, giữ analyze(PreparedInput,AnalysisContext)->ModuleResult.
Không bịa nguồn/nhãn/accuracy; UNKNOWN khi thiếu bằng chứng, model/reputation không hard.
Đợt đã được duyệt: kiểm tra rồi commit + push main luôn, không hỏi lại push; không tạo branch.
Kiểm diff, xác nhận remote commit, giữ code
đồng đội khi conflict, chạy test đúng scope. Chỉ cập nhật backend/security/trkhang/status.md.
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
- [ ] N-02, NK-02, L-03 và TK-J01/TK-J02 có output chuẩn, unit tests và ví dụ bình thường/đáng ngờ; Voice/TK-02 đã dừng.
- [ ] L-02/04 routing đa module, hard floor, unknown/partial và persistence đúng.
- [ ] NK-03/04 desktop/điện thoại, input từng modality và demo thật đã thử.
- [ ] TK-J03 nghiệm thu Job và security/failure tests liên quan; N-04 metrics có sample count/coverage và giới hạn.
- [ ] L-05 tài liệu/5 biểu đồ khớp code, lệnh build/test/deploy đã kiểm tra, có backup và đúng hình thức nộp.
- [ ] Team chấp nhận Gate 4 trước mọi công việc Branch 1/native/ScamGraph.

**Đợt hiện tại:** Long tiếp tục L-03 core/AI/CLI; Trung Khang TK-J01 rồi TK-J02, review TK-J03 cùng Long. Nghĩa và Nguyên Khang tiếp tục task riêng; Job không đợi runtime của họ. Các phần không phụ thuộc chạy song song, không đồng thời ghi file chung.

## Bổ sung được Nghĩa giao sau P0 — N-X01 đến N-X03

User yêu cầu làm mở rộng và push trong lúc nghiên cứu DeepVoice. Không giao thêm Voice/native hoặc Job độc lập. Thực hiện tuần tự, một writer/file; không spawn thêm agent trong đợt này. Kết quả thực tế ở status Nghĩa, không tự nhận Gatekeeper PASS.

| ID / owner | Mục tiêu và dependency | Write-set | Các bước và nghiệm thu |
| --- | --- | --- | --- |
| N-X01 / Nghĩa | Graph từ input thật; cần URL validator/PSL/UI/API đã có | phishing/investigations.py, api/phishing.py, main.py, phishing_pipeline.py; web ScamGraph/InvestigationEvidence + lib schema/types | Parse/dedup/mask → nối cùng registered domain → API/web; test private suffix, không DNS/history, không leak query; UI có keyboard/animation/mobile; không kết luận cùng nhóm lừa đảo. |
| N-X02 / Nghĩa | Đối chiếu brand/domain từ OCR; cần extractor/provider và /analyze | investigations.py, api/analysis.py, schemas/http.py; ResultCard/InvestigationEvidence và lib schema; test_investigations.py | Giữ chữ OCR riêng caption → đối chiếu 3 brand → signal review → details đóng sẵn; kiểm không hạ hard risk, chữ thiếu/ảnh mờ; Gemini synthetic thật. Scope chỉ OCR text, full logo model NOT IMPLEMENTED. |
| N-X03 / Nghĩa | Redirect root opt-in; cần Docker local, API/UI foundation | phishing/redirects.py, redirect_worker.py, test_redirects.py; api/phishing.py/main.py/.env.example và web RedirectCheck | Pin image → worker HEAD không secrets/body/JS → privacy/DNS pin mỗi hop → timeout/concurrency/cleanup → HTTP/browser benign; mặc định tắt, không đồng ý không mở mạng; không thay risk. Full path/browser redirects ngoài scope. |

Dùng repo-file-lifecycle/guarded-data/threat-check/test-evidence và frontend-design theo phần việc. Không cài dependency ứng dụng hoặc đưa datasets/artifacts/ghi chú riêng vào Git. Merge giữ các thay đổi Job từ owner rồi chạy regression trước push main.
