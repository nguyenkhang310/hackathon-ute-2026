# ShipCODE SENTINAL — Kiến trúc và phần đã triển khai

**Trạng thái:** HTTP local đã ghép Scam Assistant, Job Scam và Hybrid Phishing, dùng context/budget/provider và repository PostgreSQL chung. **Writer tích hợp:** Long; đợt ghép này Nghĩa thực hiện theo yêu cầu người dùng. Nguyên Khang review UX, Trung Khang review trust boundary. Bằng chứng và phần chưa kiểm ở status từng người; sơ đồ không thay kết quả test.

**Luồng Phishing đã chạy local ngày 12/12/2026:** web Khang → HTTP `app.main` → URL validation hoặc QR decode local → rules + ML hostname → TI adapter → policy Hybrid D-11 → masked repository → PostgreSQL → UI hiển thị bằng chứng. Text/ảnh đi Scam Assistant; tuyển dụng đi `JobScamModule.assess()` giữ catalog nguồn của Long + Trung Khang. Nội dung có URL được thêm Phishing. TI live/camera điện thoại chưa kiểm; việc ghép HTTP không chứng minh chất lượng model hoặc toàn bộ chức năng tuyển dụng đã được nghiệm thu.

```mermaid
flowchart LR
  WEB[Web URL hoặc ảnh QR] --> HTTP[FastAPI validation và admission]
  HTTP --> LOCAL[QR local / URL validation]
  LOCAL --> RULE[Rules offline]
  LOCAL --> ML[ML hostname JSON local]
  LOCAL --> TI[TI privacy filter]
  TI -->|Chỉ root công khai nếu có key| GSB[Google Safe Browsing v5]
  RULE --> FUSION[Policy Phishing D-11]
  ML --> FUSION
  TI --> FUSION
  FUSION --> DB[(PostgreSQL metadata đã mask)]
  FUSION --> UI[Risk và bằng chứng trên web]
  FUSION -->|Evidence code/message/source; tùy chọn| GEM[Gemini giải thích]
  GEM --> UI
```

Gemini chỉ giải thích evidence Phishing và không đổi risk Phishing. Các URL đích không được fetch ở luồng HTTP; Safe Browsing là API chính thức cố định, không phải HTTP tới website đáng ngờ. ML/rules tiếp tục khi API ngoài lỗi; persistence lỗi hiện limitation, không giả đã lưu và hạ SAFE thành UNKNOWN.

## 1. Ranh giới và luồng dữ liệu

Một FastAPI backend có router, preprocessing, ba detector hoạt động, provider adapter và fusion. Các detector độc lập; không gọi nội bộ nhau, không tự kết nối DB hoặc tạo SDK client. Orchestrator chịu trách nhiệm chọn module, context/budget, lỗi từng module, tổng hợp và persistence.

HTTP → validate → preprocessing một lần → routing xác định → module(s) → fusion → response validation/masking → transaction lưu metadata tối thiểu → kết quả. Temp cleanup ở mọi nhánh. Lỗi DB không làm giả tuyên bố đã lưu; lỗi một detector không xóa output detector khác.

Nguồn contract/interface: [api.md](api.md). Quy tắc risk/security/giới hạn: [decisions.md](decisions.md). Source runtime ở `backend/app`, task/status theo [plan.md](../plan.md).

Binding ngày 12/12/2026: `app/api/analysis.py` là HTTP lifecycle/routing/fusion chính; `app/services/analysis.py` cung cấp response adapter của team. Shared schemas/context, session factory lazy tại `app/core/database.py`, và `app/services/media.py` ghép file handle theo case với helper TK-01. Repository nhận `async_sessionmaker[AsyncSession]`, mở session/transaction **sau fusion**, không chia sẻ session qua detector hay các task. Các detector chạy tuần tự trong deadline chung, giữ risk cao nhất và trạng thái riêng. Job lỗi không xóa cảnh báo Phishing/Assistant; thiếu bằng chứng trả UNKNOWN/NEED_REVIEW, kết quả hữu ích nhưng thiếu coverage trả PARTIAL.

## Luồng local đã chạy — Scam Assistant

Nguyên Khang đã thử component bằng Gemini thật + Chrome trước khi ghép. Bản ghép dùng cùng integration/response adapter; OCR mặc định tắt, cần `ALLOW_EXTERNAL_MEDIA=true` và quyền gửi ảnh ra Gemini. Sau merge đã smoke Gemini explanation Phishing bằng evidence synthetic; OCR/Job/Assistant live trên bản ghép chưa kiểm. Không lấy fake SDK tests thay cho bằng chứng API ngoài thật.

```mermaid
flowchart LR
  W[Web React] -->|Vite proxy /api| H[FastAPI local: validate, body limit, rate limit]
  H --> T[Text đã chuẩn bị]
  H --> F[TK upload validation + handle theo case]
  F --> V[Vision trên provider chung: strip metadata, chép chữ]
  V --> T
  T --> S[Scam Assistant: rules + text AI + quote validation]
  S --> R[Fusion chung: thêm Job theo hint và Phishing khi có URL]
  R --> DB[(Repository metadata)]
  R --> W
  F --> C[Temp cleanup sau xử lý/lỗi]
```

Text/ảnh dùng cùng AnalysisContext/budget, không thêm SDK client trong module. Ảnh kèm lời nhập luôn giữ Scam Assistant; chỉ QR URL giải mã thật và không có lời nhập mới đi Phishing thuần. Job chạy với input_type=job hoặc job hint; chưa tự suy tuyển dụng từ text thiếu hint. Voice/audio/video trả 415. Bàn giao component trước merge tại [bàn giao NK](../backend/app/modules/scam_assistant/INTEGRATION.md); contract hiện tại tại [api.md](api.md).

## 2. System Architecture — luồng local hiện tại

```mermaid
flowchart LR
  U[Người dùng] --> W[Web responsive]
  subgraph Untrusted[Client và nội dung không tin cậy]
    W
    F[Text / URL / ảnh / QR]
  end
  W -->|HTTPS khi deploy| API
  F --> API
  subgraph Backend[Một FastAPI backend - trust boundary server]
    API[Validate HTTP / file / rate limit] --> P[Preprocessing và masking]
    P --> O[Orchestrator / deadline / budget]
    O --> M[Ba detector hoạt động]
    M --> RF[Risk Fusion xác định]
    RF --> RV[Response validation / masking]
    O --> PR[Provider adapter chung]
    P --> T[Temp private + cleanup]
    RV --> REPO[Repository / transaction]
  end
  PR -->|Dữ liệu tối thiểu; boundary bên ngoài| AI[Gemini hoặc mock local]
  AI -->|Output không tin cậy; validate schema| PR
  REPO --> DB[(PostgreSQL metadata đã mask)]
  RV --> W
```

Mock nằm local, Gemini là bên ngoài; diagram gộp để thể hiện adapter lựa chọn theo config. Không có service/tool agent tự hành. URL chỉ được parse trong RAM, không có mũi tên server fetch site người dùng gửi.

## 3. Use Case tổng quát — phạm vi hiện tại

Mermaid flowchart biểu diễn actor/use case; không coi đây là cú pháp UML use case native.

```mermaid
flowchart LR
  A[Người dùng phổ thông] --> U1([Kiểm tra tin nhắn / ảnh])
  A --> U2([Kiểm tra URL / QR])
  A --> U3([Kiểm tra tuyển dụng])
  U1 --> R([Xem nguy cơ / bằng chứng / hướng xử lý])
  U2 --> R
  U3 --> R
  R --> L([Nhận biết giới hạn / thiếu dữ liệu])
  T[Thành viên team] --> D([Chạy dữ liệu demo và test có nhãn])
```

Voice/audio dừng theo người dùng 12/12/2026; Job do Long + Trung Khang theo plan mục 3.4. Không đưa login/history/video/tố cáo tự động vào sơ đồ P0 khi chưa có tính năng.

## 4. Sequence — text có job hint và URL

```mermaid
sequenceDiagram
  actor User as Người dùng
  participant Web
  participant API
  participant O as Orchestrator
  participant S as Scam Assistant
  participant J as Job Scam
  participant P as Phishing
  participant R as Risk Fusion
  participant DB as Repository
  User->>Web: Gửi text có URL và job hint
  Web->>API: POST /api/v1/analyze (text, module_hint=job_scam)
  API->>O: Input đã validate
  O->>O: Extract/mask và chọn module một lần
  Note over O,P: Tuần tự, cùng context/deadline/budget
  O->>S: analyze_shared(prepared, context)
  S-->>O: ModuleResult
  O->>J: assess(submission, context, prepared)
  J-->>O: JobReport hoặc lỗi
  O->>P: analyze_phishing(prepared, context)
  P-->>O: Risk/evidence Phishing, không fetch URL
  O->>R: Kết quả và trạng thái từng module
  alt Có một module lỗi
    R-->>O: PARTIAL, giữ bằng chứng và hard floor
  else Không có evidence đủ để kết luận
    R-->>O: UNKNOWN / NEED_REVIEW
  else Hoàn tất
    R-->>O: Risk và lý do đã tổng hợp
  end
  O->>DB: Lưu masked metadata trong transaction
  DB-->>O: Thành công hoặc lỗi an toàn
  O-->>API: AnalysisResponse và limitation nếu lưu lỗi
  API-->>Web: JSON đã validate/mask
  Web-->>User: Nguy cơ, bằng chứng, hành động, mode/giới hạn
```

Các nhánh file thêm validation, QR local hoặc OCR opt-in trước routing, temp cleanup trong finally. ASR đã dừng. Nếu timeout hoặc toàn bộ xử lý lỗi phải phản hồi đúng API doc, không trả SAFE.

## 5. Collaboration / Communication — luồng local hiện tại

Thông điệp được đánh số để giải thích các đối tượng cộng tác; không phải service tách riêng.

```mermaid
flowchart LR
  W[Web] -->|1. submit input| A[API]
  A -->|2. validate và normalize| O[Orchestrator]
  O -->|3. preprocess qua context| H[Helpers + Provider]
  H -->|4. text / entity / extraction status| O
  O -->|5. gọi module theo input/hint/URL| M[Assistant / Job / Phishing]
  M -->|6. signals + evidence + status| O
  O -->|7. merge / hard floor / uncertainty| R[Risk Fusion]
  R -->|8. common result| O
  O -->|9. masked metadata| D[Repository]
  O -->|10. result / limitations| A
  A -->|11. JSON| W
```

## 6. ERD metadata — đã migration và kiểm PostgreSQL local

```mermaid
erDiagram
  ANALYSIS_CASE ||--o{ SIGNAL : contains
  ANALYSIS_CASE ||--o{ MODULE_EXECUTION : records
  ANALYSIS_CASE {
    uuid id PK
    timestamptz created_at
    string input_type
    string status
    string category
    string risk_level
    float risk_score "nullable, P0 null"
    string analysis_mode
    jsonb entities_masked
  }
  SIGNAL {
    uuid id PK
    uuid case_id FK
    string module
    string code
    string severity
    boolean hard
    string source
    string confidence
    string message_vi
    string evidence_masked
    jsonb contributors
  }
  MODULE_EXECUTION {
    uuid id PK
    uuid case_id FK
    string module
    string status
    string safe_error_code "nullable"
  }
```

Một case có 0..n signal, 0..n execution (tối đa một row/module/case nhờ unique constraint). Constraint enum/FK/index và transaction đã có trong models/repository/migration `0001_analysis_metadata`, với integration PostgreSQL local. Không raw phone/account/audio/image/prompt, chưa có graph/công khai history.

## 7. Điểm mở rộng sau Gate 4

Provider abstraction có thể trở thành một phần LLM Gateway sau này; hiện chưa có Gateway dashboard hay AI Agent. Endpoint/client khác dùng cùng orchestration khi được giao. Mọi thay đổi private history/auth/agent tools cần thiết kế trust boundary và quyền riêng, không suy ra đã có từ sơ đồ này.

## 8. Job Scam — CLI component và HTTP đã ghép

Theo D-10, module Long có CLI riêng để chạy text/ảnh; đây là lệnh local gọi cùng package,
không có server/database thứ hai. `service.JobScamModule` ghép content detector, facts và
đối chiếu nguồn, giữ bound method analyze nhận/trả schema chung. Context dùng provider/helper
inject hoặc adapter local; budget AI vẫn cùng object của case. SourceFactory chỉ nhận danh
mục host do server review và deadline, có request budget riêng cho đọc nguồn.

```mermaid
flowchart LR
  C[CLI local / caller nội bộ] --> J[JobScamModule]
  J --> D[Content detector: rule + privacy + semantic]
  D --> A[Gemini adapter hoặc provider inject]
  J --> V[Company / Job evidence checks]
  V --> T[Catalog nguồn chính thức]
  V --> H[HTTPS read-only có allowlist / search tùy chọn]
  C --> O[Kiểm ảnh / OCR local adapter khi được phép]
  O --> J
  J --> R[JobReport local hoặc ModuleResult để ghép]
```

Danh mục đã có FPT/Vietcombank/BIDV/Thế Giới Di Động; chưa legal registry/identity verification. HTTP gọi `assess()` và `job_response()`, giữ guidance và đối chiếu catalog, không bật fetch website trực tiếp. JobReport chứa source URL/date/mode; response public vẫn giữ schema v1. OCR/semantic Gemini live của bản merge chưa kiểm; không lấy mock làm bằng chứng. CLI có khả năng đọc nguồn allowlist riêng theo cấu hình component, không suy từ đó HTTP đã bật. Chi tiết tại README Job Scam.

## 9. Investigations sau P0 — local đã triển khai

```mermaid
flowchart LR
  W[Web local] --> G[Graph API: current input]
  G --> P[PSL offline: same registered domain]
  W --> A[Analyze image]
  A --> O[OCR một lần: chữ đọc từ ảnh]
  O --> V[Đối chiếu 3 brand và URL]
  V --> F[Rule nghi vấn, không hạ risk đã có]
  W --> C[Đồng ý HEAD URL gốc]
  C --> R[Redirect API: root privacy + semaphore]
  R --> D[Container tạm mỗi hop, không secrets/mount]
  D --> N[Resolve, chặn IP đặc biệt, pin socket, TLS verify]
  N --> H[Website công khai: HEAD, không body/JS]
  H --> R
```

Graph không đọc DB/history, V không xác thực logo/ảnh, redirect không nằm trong pipeline offline. API chỉ loopback có Origin/Host/rate/body guard; container giới hạn process/filesystem/CPU/RAM, dùng Docker bridge, không firewall hoặc VM riêng. Chuyển hướng trả masked origins/status, không tự kết luận phishing. Metadata repository/schema không đổi. Chi tiết quyền riêng tư/giới hạn và flag mặc định tắt ở docs/api.md/README.
