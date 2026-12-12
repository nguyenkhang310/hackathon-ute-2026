# AI Defense — Nhánh 1 (LLM Gateway, AI Agent Security, Security Logs)

**Owner:** Trung Khang. **Trạng thái:** chạy thật trong backend local, đã test (xem cuối file).
Mọi dữ liệu demo là **tổng hợp**. Lưu trữ là **in-memory một tiến trình** (`IN_MEMORY_PROCESS`):
khởi động lại server sẽ mất event/đề xuất.

## Kiến trúc và luồng

```
POST /api/v1/analyze ──> AnalysisContext.provider = GatewayProvider(provider chung)
        │                     │ input policy (task allowlist, injection, secret/PII)
        │                     │   BLOCK → không gọi provider, AnalysisFailure → rule fallback
        │                     │ provider thật (cùng AnalysisBudget/deadline)
        │                     │ output policy (JSON object, schema strict, trường cấm, che lại)
        │                     └─> SecurityEvent (LLM_GATEWAY, correlation_id = case_id)
        └─> snapshot bất biến (đã mask) ──> POST /ai-defense/proposals (rule mapping)
                                              └─> PROPOSED → APPROVED | REJECTED | EXPIRED
                                                   └─> SecurityEvent (AI_AGENT, cùng correlation_id)
```

| File | Vai trò |
| --- | --- |
| `policy.py` | Policy thuần, deterministic: mã quyết định `ALLOW/REDACT/FLAG/BLOCK` + mã lý do |
| `gateway.py` | `GatewayProvider` bọc provider chung; ghi event; media chỉ ghi metadata |
| `agents.py` | Allowlist 2 công cụ, schema tham số strict, snapshot, state machine có khóa |
| `events.py` | Schema event đóng (không có text người dùng/provider), store giới hạn 2.000, scope theo chủ thể |
| `runtime.py` | Principal resolver, thống kê overview, chính sách chỉ đọc |
| `../../api/ai_defense.py` | Router HTTP |
| `demo.py` | Script demo tái hiện |
| `fixtures/contract_examples.json` | Response **thật** của backend (input tổng hợp, provider giả lập offline) |

### Policy (version `aidef-2026.12.13-1`)

- Tác vụ đăng ký: `explain_evidence`, `analyze_scam`, `analyze_job` (DATA, đi tới provider) và
  `safety_assistant` (INSTRUCTION, **chỉ inspect**, không bao giờ gửi đi).
- Prompt injection: tác vụ INSTRUCTION → `BLOCK`; tác vụ DATA (tin nhắn lừa đảo chính là thứ cần
  phân tích) → `FLAG` và vẫn gửi dưới dạng dữ liệu tách khỏi system instruction. Câu trong
  ngoặc kép hoặc sau từ cảnh báo ("cảnh báo", "đừng", "kẻ gian", "ví dụ"…) → không chặn.
- Che dữ liệu: khóa bí mật/canary (`SENTINAL-CANARY-…`, `AIza…`, `sk-…`, `ghp_…`, `AKIA…`, JWT,
  Bearer, private key, `token:`…) rồi **đúng phép chiếu của provider** (`prepare_text_content` +
  `mask_text`). Test chứng minh provider nhận văn bản giống hệt như khi không có Gateway, nên
  grounding trích dẫn của detector không đổi.
- Đầu ra: phải là JSON object ≤ 32.000 ký tự, khớp schema strict, không có khóa
  `hard/risk*/tool*/function_call*/action*/command*/approve*/permission*/role/instructions…`;
  chuỗi bị che lại secret/PII, URL lạ → `FLAG` và thay `[URL_OMITTED]`.
- Ảnh/âm thanh/URL: pixel và giọng nói không soát được bằng chính sách chữ, nên Gateway ghi
  `GATEWAY_MEDIA_FORWARDED` (quyền gửi vẫn do `ALLOW_EXTERNAL_MEDIA` của server). **Chữ mà AI đọc
  ra** (OCR, chép lời, đọc trang tuyển dụng) được soát ngay khi trả về, trước khi module/model/
  màn hình dùng: khóa bí mật → `REDACT` (`MEDIA_SECRET_REDACTED`), câu lệnh chèn → `FLAG`
  (`MEDIA_INJECTION_IN_DATA`, vẫn phân tích như dữ liệu, lượt gọi model sau gắn cờ lần nữa).
- Lọc kết quả cuối (`RESPONSE_GUARD_DECISION`): mọi chuỗi trong phản hồi `/analyze` (JSON,
  multipart, link tuyển dụng) được quét khóa bí mật/canary trước khi tới web, app, extension,
  Telegram, bất kể module nào tạo ra. Chỉ ghi event khi có che (`RESPONSE_SECRET_REDACTED`).
- Header HTTP mọi phản hồi API (`http_guard.py`, middleware ngoài cùng nên cả 4xx/429 cũng có):
  `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, CSP `default-src 'none';
  frame-ancestors 'none'; sandbox`, `Permissions-Policy` tắt camera/micro/vị trí,
  `Cache-Control: no-store` (kết quả chứa nội dung người dùng gửi).
- Giao diện: web build có CSP (`script-src 'self'`, chỉ kết nối origin này + API, không
  `eval`), web và app chỉ biến liên kết từ dữ liệu API thành link khi là `https` không kèm
  user:pass (`safeUrl.ts`, `safe-url.ts`); app không mở `javascript:`, `tel:`, `intent:`…
- Kết luận rủi ro vẫn do rule/Risk Fusion; output bị chặn chỉ làm mất phần giải thích AI.

## HTTP contract (prefix `/api/v1/ai-defense`)

Lỗi dùng envelope hiện hành `{"error": {"code", "message_vi"}}`. POST bị rate limit chung
(20/phút/peer, theo tiến trình) và giới hạn body 32 KB. GET không bị rate limit.

| Method + route | Quyền | Request | 200 response | Lỗi |
| --- | --- | --- | --- | --- |
| `GET /gateway/overview?window_hours=1..24` | principal | — | `stats`, `units`, `hourly[24]`, `recent[≤20]`, `policies` (chỉ đọc), `empty` | 401, 422 |
| `POST /gateway/inspect` | principal | `{task, text ≤4000, call_provider=false}` | `decision`, `reasons`, `redacted_preview`, `provider.status`, `correlation_id` (demo-…) | 401, 413, 422, 429 |
| `GET /events?source&status&correlation_id&proposal_id&limit≤200` | principal (chỉ event của mình) | — | `items[]`, `total_matched`, `storage` | 401, 422 |
| `POST /proposals` | principal + sở hữu case | `{case_id}` **hoặc** `{fixture_id}` | `case`, `items[]`, `reason_code` (`NO_ELIGIBLE_ACTION` khi rỗng) | 401, 404 `CASE_NOT_FOUND`, 422, 429 |
| `GET /proposals?status=` | principal | — | `items[]` (mới nhất trước) | 401, 422 |
| `GET /proposals/{id}` | owner | — | `Proposal` | 401, 404 `PROPOSAL_NOT_FOUND`, 422 |
| `POST /proposals/{id}/decision` | owner | `{decision: "APPROVE"\|"REJECT"}` | `{proposal, replayed}` | 401, 404, 409 `PROPOSAL_EXPIRED`/`PROPOSAL_ALREADY_DECIDED`/`CASE_CHANGED`, 422 `TOOL_NOT_ALLOWED`/`INVALID_INPUT`, 429 |

Mã lỗi ổn định: `AUTH_REQUIRED` (thiếu quyền), `INVALID_INPUT` (sai schema/field lạ),
`PROPOSAL_EXPIRED` (hết hạn), `PROPOSAL_ALREADY_DECIDED` (trùng quyết định khác chiều),
`RATE_LIMITED`, `BODY_TOO_LARGE`. Provider lỗi không làm hỏng `/analyze`: event
`GATEWAY_PROVIDER_ERROR` với `error_code` ∈ `PROVIDER_UNAVAILABLE | PROVIDER_TIMEOUT |
INVALID_PROVIDER_OUTPUT | BUDGET_EXCEEDED | CANCELLED`; với inspect là `provider.status = "ERROR"`.
Sai owner trả **404** (không lộ đề xuất tồn tại).

Quy tắc đề xuất: `DANGEROUS/SUSPICIOUS` → checklist + bản nháp; `UNKNOWN` → checklist; `SAFE` → không.
TTL đề xuất 15 phút, snapshot 2 giờ. Duyệt lặp cùng chiều → `replayed: true`, không thực hiện lại.
Hành động sau duyệt: `IN_APP_ONLY` (checklist) hoặc `USER_COPY_ONLY` (bản nháp) — `sent: false`,
`external_effect: "NONE"`, không phải mô phỏng gửi tin. Bản nháp không chứa đoạn trích nguyên văn.

Mẫu số thống kê (`units`): `gateway_calls` đếm `gateway_call_id` duy nhất; `decisions` đếm quyết định
policy (≤ 2 mỗi lượt: input, output); `events` đếm sự kiện Gateway trong cửa sổ.

Ví dụ đầy đủ: `fixtures/contract_examples.json`. Client TS đã kiểm schema:
`frontend/web/src/lib/aiDefenseClient.ts` (+ test đọc chính file ví dụ).

## UI đã nối (13/12, theo yêu cầu người dùng)

- `pages/Gateway.tsx`: thống kê/biểu đồ/bảng từ `overview()` (làm mới 10 giây), chính sách chỉ đọc,
  ô "Thử Gateway" gọi `inspect()` với 4 mẫu tổng hợp; trạng thái tải/lỗi/rỗng.
- `pages/Agents.tsx`: hàng chờ thật, xem trước, hậu quả, hạn, Phê duyệt/Từ chối, kết quả sao chép,
  tạo đề xuất từ lịch sử phân tích thật hoặc mẫu tổng hợp, danh sách công cụ được/không được phép.
- `pages/Logs.tsx`: sự kiện thật, lọc nguồn/mức độ/tìm kiếm, lọc theo mã liên kết, xuất CSV.
- `components/AgentSuggestion.tsx`: thẻ "Trợ lý an toàn đề xuất N thao tác" dưới kết quả phân tích thật.
- Sidebar/Overview: số chờ duyệt lấy từ backend; bỏ `approvals/logs` giả lập khỏi store.
- E2E trực quan: `ai_defense_ui.e2e.mjs` (27 kiểm tra, desktop + mobile + mất kết nối).

## Gợi ý nối UI (Nguyên Khang) — bản gốc trước khi nối

- **Gateway.tsx:** thay `GATEWAY_STATS/HOURLY/REQUESTS` bằng `aiDefense.overview()`; 4 thẻ =
  `gateway_calls`, `injection_blocked_calls`, `redacted_calls`, `flagged_output_calls`; bảng = `recent`
  (`DECISION_LABEL[decision]`, `task`, `latency_ms`); khối Chính sách = `policies` **chỉ đọc**
  (bỏ Switch, `editable:false`). Empty state khi `empty:true`. Ô thử nghiệm gọi `aiDefense.inspect`.
- **Agents.tsx:** hàng chờ = `aiDefense.proposals("PROPOSED")`; hiện `preview`, `consequences_vi`,
  `rationale`, `expires_at`; nút gọi `decide`. Xử lý 409 bằng cách tải lại danh sách. Sau khi phân tích
  xong ở màn chính, gọi `createProposals({case_id})`. Nhãn `data_origin` qua `ORIGIN_LABEL`.
- **Logs.tsx:** `aiDefense.events({source, status, correlation_id})`; map `severity` sẵn khớp
  `high/medium/low`; cột "Sự kiện" = `summary_vi` hoặc `REASON_LABEL`; hiện `correlation_id` để lọc.
- Loading/error/empty mỗi màn; lỗi dùng `AIDefenseError.code`, không parse `message_vi` để quyết định.

## Chạy và kiểm thử

```
cd backend
uv run pytest app/modules/ai_defense            # 108 test
uv run python -m app.modules.ai_defense.demo     # demo in-process, không cần key
uv run python -m app.modules.ai_defense.demo --base-url http://127.0.0.1:8000
```
Windows: đặt `PYTHONUTF8=1` (nếu không, test có sẵn của Scam Assistant lỗi đọc file cp1252).

## Giới hạn và blocker

- **Auth (blocker cho API public, Long):** repo chưa có xác thực. Backend chỉ nhận host localhost,
  nên resolver mặc định gán mọi request cho chủ thể `local-demo`. Kiểm tra owner đã có ở mọi
  service và đã test với nhiều chủ thể; thay `AIDefenseRuntime.principal_resolver` bằng auth chung
  trước khi triển khai ra ngoài hoặc dùng dữ liệu người dùng thật.
- **Lưu trữ:** in-memory, một tiến trình, mất khi restart; chạy nhiều worker sẽ không chia sẻ.
  Bảng audit/migration cần phối hợp Nghĩa/Long.
- Phát hiện injection bằng pattern tiếng Việt/Anh: có thể bỏ sót biến thể mới hoặc gắn cờ nhầm;
  chỉ BLOCK với tác vụ INSTRUCTION, dữ liệu chỉ FLAG để không làm hỏng phân tích lừa đảo.
- Policy chỉ đọc; chưa có quyền chỉnh policy. Không gọi Gemini thật trong test (provider giả lập).
