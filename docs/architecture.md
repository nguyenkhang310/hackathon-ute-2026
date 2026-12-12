# ShipCODE SENTINAL — Kiến trúc và phần đã triển khai

**Trạng thái:** thiết kế phục vụ triển khai, chưa phải sơ đồ hệ thống đã chạy. **Writer:** Long. Nguyên Khang review UX, Nghĩa review data/provider, Trung Khang review trust boundary. Khi code đổi phải cập nhật sơ đồ.

**Luồng Phishing đã chạy local ngày 12/12/2026:** web Khang → HTTP `app.main` → URL validation hoặc QR decode local → rules + ML hostname → TI adapter → policy Hybrid D-11 → masked repository → PostgreSQL → UI hiển thị bằng chứng. Chrome desktop/mobile emulation đã gửi HTTP thật; 6 QR dataset giải mã và lưu DB thật. TI live/camera điện thoại chưa kiểm. Sơ đồ tổng thể bên dưới vẫn là đích tích hợp; Job mới nối content detector, Scam Assistant chưa nối, không coi là ba module đã hoàn thiện.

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

Gemini không đổi risk. Các URL đích không được fetch; Safe Browsing là API chính thức cố định, không phải HTTP tới website đáng ngờ. ML/rules tiếp tục khi API ngoài lỗi; persistence lỗi hiện limitation, không giả đã lưu.

## 1. Ranh giới và luồng dữ liệu

Một FastAPI backend có router, preprocessing, ba detector hoạt động, provider adapter và fusion. Các detector độc lập; không gọi nội bộ nhau, không tự kết nối DB hoặc tạo SDK client. Orchestrator chịu trách nhiệm chọn module, context/budget, lỗi từng module, tổng hợp và persistence.

HTTP → validate → preprocessing một lần → routing xác định → module(s) → fusion → response validation/masking → transaction lưu metadata tối thiểu → kết quả. Temp cleanup ở mọi nhánh. Lỗi DB không làm giả tuyên bố đã lưu; lỗi một detector không xóa output detector khác.

Nguồn contract/interface: [api.md](api.md). Quy tắc risk/security/giới hạn: [decisions.md](decisions.md). Source runtime ở `backend/app`, task/status theo [plan.md](../plan.md).

Binding đã triển khai một phần ngày 12/12/2026: shared schemas/context, Job Scam core, session factory lazy tại `app/core/database.py`, và `app/services/media.py` ghép file handle theo case với helper TK-01. Repository nhận `async_sessionmaker[AsyncSession]`, mở session/transaction **sau fusion**, không chia sẻ session qua detector hay các task. Orchestration/HTTP/Fusion và repository/migration N-03 chưa có tại checkout đã kiểm; các sơ đồ dưới vẫn là thiết kế, không chứng minh một luồng đã tích hợp.

## 2. System Architecture — dự kiến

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

## 3. Use Case tổng quát — dự kiến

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

## 4. Sequence — text tuyển dụng có URL, dự kiến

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
  User->>Web: Gửi text tuyển dụng có URL
  Web->>API: POST /api/v1/analyze (JSON)
  API->>O: Input đã validate
  O->>O: Extract/mask và chọn module một lần
  par Các detector dùng context/budget chung
    O->>S: analyze(prepared, context)
    S-->>O: ModuleResult
  and
    O->>J: analyze(prepared, context)
    J-->>O: ModuleResult hoặc lỗi typed
  and
    O->>P: analyze(prepared, context)
    P-->>O: ModuleResult, không fetch URL
  end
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

Các nhánh file thêm validation và OCR/ASR trước routing, temp cleanup trong finally. Nếu timeout hoặc toàn bộ xử lý lỗi phải phản hồi đúng API doc, không trả SAFE.

## 5. Collaboration / Communication — dự kiến

Thông điệp được đánh số để giải thích các đối tượng cộng tác; không phải service tách riêng.

```mermaid
flowchart LR
  W[Web] -->|1. submit input| A[API]
  A -->|2. validate và normalize| O[Orchestrator]
  O -->|3. preprocess qua context| H[Helpers + Provider]
  H -->|4. text / entity / extraction status| O
  O -->|5. analyze input đúng module| M[Detector registry]
  M -->|6. signals + evidence + status| O
  O -->|7. merge / hard floor / uncertainty| R[Risk Fusion]
  R -->|8. common result| O
  O -->|9. masked metadata| D[Repository]
  O -->|10. result / limitations| A
  A -->|11. JSON| W
```

## 6. ERD tối thiểu — dự kiến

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

Một case có 0..n signal, 0..n execution (tối đa một row/module/case nhờ unique constraint). Case có UNKNOWN/không module vẫn hợp lệ. Nghĩa thêm constraint enum/FK/index và transaction trước khi coi schema này là triển khai. Không raw phone/account/audio/image/prompt, chưa có graph/công khai history.

## 7. Điểm mở rộng sau Gate 4

Provider abstraction có thể trở thành một phần LLM Gateway sau này; hiện chưa có Gateway dashboard hay AI Agent. Endpoint/client khác dùng cùng orchestration khi được giao. Mọi thay đổi private history/auth/agent tools cần thiết kế trust boundary và quyền riêng, không suy ra đã có từ sơ đồ này.

## 8. Job Scam độc lập — source đã triển khai, API chung chưa ghép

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

Danh mục hiện FPT/Vietcombank; chưa legal registry/identity verification. Source URL/date/mode
được trả trong JobReport; public AnalysisResponse chưa thêm các field này. OCR/semantic Gemini
thật còn NOT_TESTED; không lấy mock làm bằng chứng. HTTP media/registry/API/persistence toàn
hệ thống trong các sơ đồ dự kiến ở trên vẫn chưa được nghiệm thu. Chi tiết chạy và giới hạn
tại README Job Scam; các module khác không phụ thuộc vào adapter local này.
