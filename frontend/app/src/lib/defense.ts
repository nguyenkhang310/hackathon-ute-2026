/**
 * AI Defense client (same backend and contract as the web app):
 * Gateway overview, agent proposals with server-side approval, security events.
 * Permissions are decided by the server; labels below are display only.
 */
import { z } from 'zod';
import { baseUrl } from './client';

const root = `${(baseUrl ?? '/api/v1').replace(/\/$/, '')}/ai-defense`;
const decision = z.enum(['ALLOW', 'REDACT', 'FLAG', 'BLOCK']);
export type Decision = z.infer<typeof decision>;
const origin = z.enum(['LIVE', 'DEMO', 'FIXTURE']);

export const eventSchema = z.object({
  id: z.string(), occurred_at: z.string(), source: z.enum(['LLM_GATEWAY', 'AI_AGENT']), event_code: z.string(),
  status: z.string(), severity: z.enum(['high', 'medium', 'low']), decision: decision.nullable(),
  stage: z.enum(['input', 'output']).nullable(), reasons: z.array(z.string()), task: z.string().nullable(),
  tool: z.string().nullable(), error_code: z.string().nullable(), deny_reason: z.string().nullable(),
  correlation_id: z.string().nullable(), proposal_id: z.string().nullable(), data_origin: origin, summary_vi: z.string(),
}).passthrough();
export type SecurityEvent = z.infer<typeof eventSchema>;

const overviewSchema = z.object({
  window_hours: z.number(), empty: z.boolean(), policy_version: z.string(),
  stats: z.object({
    gateway_calls: z.number(), blocked_calls: z.number(), injection_blocked_calls: z.number(),
    injection_flagged_calls: z.number(), redacted_calls: z.number(), flagged_output_calls: z.number(),
    provider_error_calls: z.number(), decisions: z.record(z.string(), z.number()), events: z.number(),
  }),
  hourly: z.array(z.object({ hour_start: z.string(), calls: z.number(), blocked_calls: z.number() })),
  recent: z.array(z.object({
    gateway_call_id: z.string(), occurred_at: z.string(), task: z.string().nullable(), decision,
    reasons: z.array(z.string()), latency_ms: z.number().nullable(), error_code: z.string().nullable(), data_origin: origin,
  }).passthrough()),
  policies: z.array(z.object({ id: z.string(), label_vi: z.string(), enabled: z.boolean() }).passthrough()),
}).passthrough();
export type GatewayOverview = z.infer<typeof overviewSchema>;

const inspectSchema = z.object({
  decision, reasons: z.array(z.string()), redacted_preview: z.string().nullable(), task: z.string(),
}).passthrough();
export type InspectResult = z.infer<typeof inspectSchema>;

export const proposalSchema = z.object({
  id: z.string(), case_id: z.string(), correlation_id: z.string(), tool: z.string(), tool_label_vi: z.string(),
  status: z.enum(['PROPOSED', 'APPROVED', 'REJECTED', 'EXPIRED']), created_at: z.string(), expires_at: z.string(),
  decided_at: z.string().nullable(),
  preview: z.object({ title_vi: z.string(), items_vi: z.array(z.string()), body_vi: z.string().nullable() }),
  rationale: z.object({ risk_level: z.string(), category: z.string(), signal_codes: z.array(z.string()) }).passthrough(),
  consequences_vi: z.string(), data_origin: z.enum(['LIVE', 'FIXTURE']),
  result: z.object({ kind: z.string(), delivery: z.string(), items_vi: z.array(z.string()), draft_vi: z.string().nullable() }).passthrough().nullable(),
}).passthrough();
export type Proposal = z.infer<typeof proposalSchema>;

export class DefenseError extends Error {
  constructor(public status: number, public code: string, public messageVi: string) { super(code); }
}

async function call<T>(schema: z.ZodType<T>, path: string, init?: RequestInit, timeoutMs = 15000): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  let response: Response;
  try {
    response = await fetch(`${root}${path}`, { ...init, signal: controller.signal, cache: 'no-store' });
  } catch {
    throw new DefenseError(0, 'NETWORK', 'Chưa kết nối được dịch vụ.');
  } finally {
    clearTimeout(timer);
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const error = (body as { error?: { code?: string; message_vi?: string } } | null)?.error;
    throw new DefenseError(response.status, error?.code ?? 'HTTP_ERROR', error?.message_vi ?? 'Chưa xử lý được yêu cầu.');
  }
  const parsed = schema.safeParse(body);
  if (!parsed.success) throw new DefenseError(response.status, 'BAD_RESPONSE', 'Phản hồi chưa đúng định dạng.');
  return parsed.data;
}
const post = (body: unknown): RequestInit => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

export const defense = {
  overview: () => call(overviewSchema, '/gateway/overview'),
  inspect: (task: string, text: string) => call(inspectSchema, '/gateway/inspect', post({ task, text })),
  events: (filters: { source?: 'LLM_GATEWAY' | 'AI_AGENT'; correlation_id?: string } = {}) => {
    const query = Object.entries({ ...filters, limit: '200' }).filter(([, v]) => v).map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join('&');
    return call(z.object({ items: z.array(eventSchema), total_matched: z.number() }).passthrough(), `/events?${query}`);
  },
  proposals: () => call(z.object({ items: z.array(proposalSchema) }).passthrough(), '/proposals'),
  createProposals: (from: { case_id: string } | { fixture_id: string }) =>
    call(z.object({ items: z.array(proposalSchema), reason_code: z.string().nullable() }).passthrough(), '/proposals', post(from)),
  decide: (id: string, choice: 'APPROVE' | 'REJECT') =>
    call(z.object({ proposal: proposalSchema, replayed: z.boolean() }), `/proposals/${encodeURIComponent(id)}/decision`, post({ decision: choice })),
};

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
export const isLiveCase = (id: string) => UUID.test(id);

export const DECISION_LABEL: Record<Decision, string> = { ALLOW: 'Cho phép', REDACT: 'Đã che dữ liệu', FLAG: 'Gắn cờ', BLOCK: 'Đã chặn' };
export const REASON_LABEL: Record<string, string> = {
  TASK_NOT_REGISTERED: 'Tác vụ chưa đăng ký', TASK_NOT_FORWARDABLE: 'Chỉ kiểm tra nội bộ', EMPTY_INPUT: 'Đầu vào rỗng',
  INPUT_TOO_LARGE: 'Đầu vào quá dài', SCHEMA_NOT_STRICT: 'Schema không nghiêm ngặt', PROMPT_INJECTION: 'Prompt injection',
  PROMPT_INJECTION_IN_DATA: 'Câu lệnh chèn trong dữ liệu', PROMPT_INJECTION_QUOTED: 'Câu lệnh chèn được trích dẫn',
  INJECTION_QUOTED_CONTEXT: 'Trích dẫn cảnh báo', SECRET_REDACTED: 'Đã che khóa bí mật', PII_REDACTED: 'Đã che dữ liệu cá nhân',
  MEDIA_TEXT_POLICY_NOT_APPLICABLE: 'Ảnh/âm thanh', URL_FETCH_BY_PROVIDER: 'AI đọc URL công khai',
  OUTPUT_TOO_LARGE: 'Đầu ra quá lớn', OUTPUT_NOT_OBJECT: 'Đầu ra sai dạng', OUTPUT_FORBIDDEN_FIELD: 'Đầu ra cố đặt rủi ro/công cụ',
  OUTPUT_SCHEMA_INVALID: 'Đầu ra sai schema', OUTPUT_SECRET_REDACTED: 'Che khóa bí mật ở đầu ra',
  OUTPUT_PII_REDACTED: 'Che dữ liệu cá nhân ở đầu ra', OUTPUT_UNEXPECTED_URL: 'Đầu ra có liên kết lạ', OUTPUT_INSTRUCTION_LIKE: 'Đầu ra giống câu lệnh',
  MEDIA_SECRET_REDACTED: 'Che khóa bí mật trong ảnh/ghi âm', MEDIA_INJECTION_IN_DATA: 'Câu lệnh chèn trong ảnh/ghi âm',
  RESPONSE_SECRET_REDACTED: 'Che khóa bí mật trước khi trả kết quả',
};
export const EVENT_LABEL: Record<string, string> = {
  GATEWAY_INPUT_DECISION: 'Kiểm tra đầu vào AI', GATEWAY_OUTPUT_DECISION: 'Kiểm tra đầu ra AI', GATEWAY_PROVIDER_ERROR: 'Dịch vụ AI lỗi',
  GATEWAY_MEDIA_FORWARDED: 'Gửi ảnh/âm thanh tới AI', RESPONSE_GUARD_DECISION: 'Lọc kết quả trước khi trả về', AGENT_PROPOSAL_CREATED: 'Agent đề xuất thao tác',
  AGENT_PROPOSAL_APPROVED: 'Người dùng duyệt đề xuất', AGENT_PROPOSAL_REJECTED: 'Người dùng từ chối đề xuất',
  AGENT_PROPOSAL_EXPIRED: 'Đề xuất hết hạn', AGENT_ACTION_EXECUTED: 'Thực hiện thao tác nội bộ', AGENT_DECISION_DENIED: 'Quyết định bị từ chối',
};
export const STATUS_LABEL: Record<string, string> = {
  ALLOWED: 'Cho phép', REDACTED: 'Đã che', FLAGGED: 'Gắn cờ', BLOCKED: 'Đã chặn', ERROR: 'Lỗi AI', PROPOSED: 'Chờ duyệt',
  APPROVED: 'Đã duyệt', REJECTED: 'Đã từ chối', EXPIRED: 'Hết hạn', EXECUTED: 'Đã thực hiện', DENIED: 'Bị từ chối',
};
export const ORIGIN_LABEL = { LIVE: 'Dữ liệu thật', DEMO: 'Dữ liệu mẫu', FIXTURE: 'Dữ liệu mẫu' } as const;
export const TASK_LABEL: Record<string, string> = {
  explain_evidence: 'Giải thích bằng chứng', analyze_scam: 'Phân tích tin nhắn', analyze_job: 'Phân tích tuyển dụng',
  safety_assistant: 'Trợ lý an toàn', extract_image_text: 'Đọc chữ trong ảnh', transcribe_audio: 'Chép lời ghi âm',
  read_job_posting: 'Đọc tin từ URL', analysis_response: 'Kết quả trả về', UNREGISTERED: 'Tác vụ chưa đăng ký',
};
