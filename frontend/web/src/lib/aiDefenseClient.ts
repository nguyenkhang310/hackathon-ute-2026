/**
 * AI Defense (Nhánh 1) typed client — contract owner: Trung Khang (backend).
 * Pages (Gateway.tsx / Agents.tsx / Logs.tsx) are Nguyên Khang's; this file only
 * offers validated calls + Vietnamese labels keyed on stable backend codes.
 * Permissions are decided by the server; never infer them from summary_vi.
 */
import { z } from "zod";

const baseUrl: string = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";
const root = `${baseUrl.replace(/\/$/, "")}/ai-defense`;

export const decisionSchema = z.enum(["ALLOW", "REDACT", "FLAG", "BLOCK"]);
export type Decision = z.infer<typeof decisionSchema>;
const origin = z.enum(["LIVE", "DEMO", "FIXTURE"]);
const tool = z.enum(["SHOW_SAFETY_CHECKLIST", "PREPARE_TRUSTED_CONTACT_DRAFT"]);
const proposalStatus = z.enum(["PROPOSED", "APPROVED", "REJECTED", "EXPIRED"]);

export const securityEventSchema = z.object({
  id: z.string(),
  occurred_at: z.string(),
  source: z.enum(["LLM_GATEWAY", "AI_AGENT"]),
  event_code: z.string(),
  status: z.string(),
  severity: z.enum(["high", "medium", "low"]),
  decision: decisionSchema.nullable(),
  stage: z.enum(["input", "output"]).nullable(),
  reasons: z.array(z.string()),
  task: z.string().nullable(),
  tool: tool.nullable(),
  error_code: z.string().nullable(),
  deny_reason: z.string().nullable(),
  policy_version: z.string(),
  correlation_id: z.string().nullable(),
  gateway_call_id: z.string().nullable(),
  proposal_id: z.string().nullable(),
  latency_ms: z.number().nullable(),
  provider_called: z.boolean().nullable(),
  data_origin: origin,
  summary_vi: z.string(),
});
export type SecurityEvent = z.infer<typeof securityEventSchema>;

export const eventsSchema = z.object({
  items: z.array(securityEventSchema),
  total_matched: z.number().int(),
  limit: z.number().int(),
  storage: z.literal("IN_MEMORY_PROCESS"),
});

const recentCall = z.object({
  gateway_call_id: z.string(),
  correlation_id: z.string().nullable(),
  occurred_at: z.string(),
  task: z.string().nullable(),
  decision: decisionSchema,
  stage: z.enum(["input", "output"]).nullable(),
  reasons: z.array(z.string()),
  latency_ms: z.number().nullable(),
  provider_called: z.boolean(),
  error_code: z.string().nullable(),
  data_origin: origin,
});

export const overviewSchema = z.object({
  window_hours: z.number().int(),
  generated_at: z.string(),
  policy_version: z.string(),
  storage: z.literal("IN_MEMORY_PROCESS"),
  empty: z.boolean(),
  stats: z.object({
    gateway_calls: z.number().int(),
    blocked_calls: z.number().int(),
    injection_blocked_calls: z.number().int(),
    injection_flagged_calls: z.number().int(),
    redacted_calls: z.number().int(),
    flagged_output_calls: z.number().int(),
    provider_error_calls: z.number().int(),
    decisions: z.record(decisionSchema, z.number().int()),
    events: z.number().int(),
  }),
  units: z.record(z.string(), z.string()),
  hourly: z.array(z.object({ hour_start: z.string(), calls: z.number().int(), blocked_calls: z.number().int() })),
  recent: z.array(recentCall),
  policies: z.array(
    z.object({
      id: z.string(),
      label_vi: z.string(),
      enforcement: z.string(),
      enabled: z.boolean(),
      editable: z.literal(false),
    }),
  ),
});
export type GatewayOverview = z.infer<typeof overviewSchema>;

export const inspectSchema = z.object({
  gateway_call_id: z.string().nullable(),
  correlation_id: z.string(),
  task: z.string(),
  task_label_vi: z.string().nullable(),
  decision: decisionSchema,
  stage: z.literal("input"),
  reasons: z.array(z.string()),
  redacted_preview: z.string().nullable(),
  provider: z.object({
    requested: z.boolean(),
    called: z.boolean(),
    status: z.enum(["NOT_REQUESTED", "NOT_CONFIGURED", "BLOCKED_BEFORE_PROVIDER", "BLOCKED_OUTPUT", "SUCCEEDED", "ERROR"]),
    error_code: z.string().nullable(),
    output_preview: z.object({ reasons_vi: z.array(z.string()), recommendations_vi: z.array(z.string()) }).nullable(),
  }),
  data_origin: z.literal("DEMO"),
  policy_version: z.string(),
});
export type InspectResult = z.infer<typeof inspectSchema>;

export const proposalSchema = z.object({
  id: z.string(),
  case_id: z.string(),
  correlation_id: z.string(),
  tool,
  tool_label_vi: z.string(),
  status: proposalStatus,
  created_at: z.string(),
  expires_at: z.string(),
  decided_at: z.string().nullable(),
  preview: z.object({ title_vi: z.string(), items_vi: z.array(z.string()), body_vi: z.string().nullable() }),
  rationale: z.object({
    source: z.literal("RULE_MAPPING"),
    risk_level: z.string(),
    category: z.string(),
    signal_codes: z.array(z.string()),
  }),
  consequences_vi: z.string(),
  data_origin: z.enum(["LIVE", "FIXTURE"]),
  simulated: z.boolean(),
  external_effect: z.literal("NONE"),
  case_digest: z.string(),
  result: z
    .object({
      kind: z.enum(["CHECKLIST", "DRAFT"]),
      delivery: z.enum(["IN_APP_ONLY", "USER_COPY_ONLY"]),
      items_vi: z.array(z.string()),
      draft_vi: z.string().nullable(),
      sent: z.literal(false),
      external_effect: z.literal("NONE"),
    })
    .nullable(),
});
export type Proposal = z.infer<typeof proposalSchema>;

export const createProposalsSchema = z.object({
  case: z.object({ case_id: z.string(), risk_level: z.string(), category: z.string(), data_origin: z.enum(["LIVE", "FIXTURE"]) }),
  items: z.array(proposalSchema),
  reason_code: z.literal("NO_ELIGIBLE_ACTION").nullable(),
});
export const proposalListSchema = z.object({ items: z.array(proposalSchema), storage: z.literal("IN_MEMORY_PROCESS") });
export const decisionResultSchema = z.object({ proposal: proposalSchema, replayed: z.boolean() });

export const errorSchema = z.object({ error: z.object({ code: z.string(), message_vi: z.string() }) });

export class AIDefenseError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    readonly messageVi: string,
  ) {
    super(code);
  }
}

async function request<T>(schema: z.ZodType<T>, path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${root}${path}`, init);
  } catch {
    throw new AIDefenseError(0, "NETWORK", "Không kết nối được máy chủ.");
  }
  const body: unknown = await res.json().catch(() => null);
  if (!res.ok) {
    const parsed = errorSchema.safeParse(body);
    throw parsed.success
      ? new AIDefenseError(res.status, parsed.data.error.code, parsed.data.error.message_vi)
      : new AIDefenseError(res.status, "HTTP_ERROR", "Yêu cầu chưa được xử lý.");
  }
  const parsed = schema.safeParse(body);
  if (!parsed.success) throw new AIDefenseError(res.status, "BAD_RESPONSE", "Phản hồi không đúng định dạng.");
  return parsed.data;
}

const post = (body: unknown, signal?: AbortSignal): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
  signal,
});

export const aiDefense = {
  overview: (signal?: AbortSignal) => request(overviewSchema, "/gateway/overview", { signal }),
  inspect: (body: { task: string; text: string; call_provider?: boolean }, signal?: AbortSignal) =>
    request(inspectSchema, "/gateway/inspect", post(body, signal)),
  events: (
    filters: { source?: "LLM_GATEWAY" | "AI_AGENT"; status?: string; correlation_id?: string; proposal_id?: string; limit?: number } = {},
    signal?: AbortSignal,
  ) => {
    const q = new URLSearchParams(
      Object.entries(filters)
        .filter(([, v]) => v !== undefined && v !== "")
        .map(([k, v]) => [k, String(v)]),
    );
    return request(eventsSchema, `/events${q.size ? `?${q}` : ""}`, { signal });
  },
  createProposals: (from: { case_id: string } | { fixture_id: "fixture-otp-bank" | "fixture-job-deposit" | "fixture-unclear-notice" }, signal?: AbortSignal) =>
    request(createProposalsSchema, "/proposals", post(from, signal)),
  proposals: (status?: Proposal["status"], signal?: AbortSignal) =>
    request(proposalListSchema, `/proposals${status ? `?status=${status}` : ""}`, { signal }),
  proposal: (id: string, signal?: AbortSignal) => request(proposalSchema, `/proposals/${encodeURIComponent(id)}`, { signal }),
  decide: (id: string, decision: "APPROVE" | "REJECT", signal?: AbortSignal) =>
    request(decisionResultSchema, `/proposals/${encodeURIComponent(id)}/decision`, post({ decision }, signal)),
};

/** Vietnamese labels keyed on stable codes (display only). */
export const DECISION_LABEL: Record<Decision, string> = {
  ALLOW: "Cho phép",
  REDACT: "Đã che dữ liệu",
  FLAG: "Gắn cờ",
  BLOCK: "Đã chặn",
};
export const REASON_LABEL: Record<string, string> = {
  TASK_NOT_REGISTERED: "Tác vụ chưa đăng ký",
  TASK_NOT_FORWARDABLE: "Tác vụ chỉ dùng kiểm tra nội bộ",
  EMPTY_INPUT: "Đầu vào rỗng",
  INPUT_TOO_LARGE: "Đầu vào quá dài",
  SCHEMA_NOT_STRICT: "Schema đầu ra không nghiêm ngặt",
  PROMPT_INJECTION: "Prompt injection",
  PROMPT_INJECTION_IN_DATA: "Câu lệnh chèn trong dữ liệu (vẫn phân tích như dữ liệu)",
  PROMPT_INJECTION_QUOTED: "Câu lệnh chèn được trích dẫn",
  INJECTION_QUOTED_CONTEXT: "Trích dẫn cảnh báo, không phải lệnh",
  SECRET_REDACTED: "Đã che khóa bí mật",
  PII_REDACTED: "Đã che dữ liệu cá nhân",
  MEDIA_TEXT_POLICY_NOT_APPLICABLE: "Gửi ảnh/âm thanh; chữ đọc được sẽ được soát",
  URL_FETCH_BY_PROVIDER: "AI đọc URL công khai đã kiểm tra",
  OUTPUT_TOO_LARGE: "Đầu ra quá lớn",
  OUTPUT_NOT_OBJECT: "Đầu ra không phải JSON object",
  OUTPUT_FORBIDDEN_FIELD: "Đầu ra cố đặt rủi ro/công cụ",
  OUTPUT_SCHEMA_INVALID: "Đầu ra sai schema",
  OUTPUT_SECRET_REDACTED: "Đã che khóa bí mật ở đầu ra",
  OUTPUT_PII_REDACTED: "Đã che dữ liệu cá nhân ở đầu ra",
  OUTPUT_UNEXPECTED_URL: "Đầu ra chứa liên kết lạ",
  OUTPUT_INSTRUCTION_LIKE: "Đầu ra giống câu lệnh",
  MEDIA_SECRET_REDACTED: "Đã che khóa bí mật trong chữ đọc từ ảnh/ghi âm/trang web",
  MEDIA_INJECTION_IN_DATA: "Câu lệnh chèn trong ảnh/ghi âm/trang web (vẫn phân tích như dữ liệu)",
  RESPONSE_SECRET_REDACTED: "Đã che khóa bí mật trước khi trả kết quả",
};
export const ORIGIN_LABEL = { LIVE: "Dữ liệu thật", DEMO: "Demo nội bộ", FIXTURE: "Dữ liệu mẫu" } as const;
