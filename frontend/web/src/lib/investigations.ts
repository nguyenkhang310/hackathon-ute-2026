import { z } from 'zod'

const origin = z.string().min(1).max(500).regex(/^https?:\/\/[a-zA-Z0-9.[\]:-]+$/)
export const urlGraphSchema = z.object({
  scope: z.literal('CURRENT_INPUT'),
  nodes: z.array(z.object({ id: z.string().regex(/^u[0-9]$/), origin })).max(10),
  edges: z.array(z.object({
    source: z.string(), target: z.string(), relation: z.literal('SAME_REGISTERED_DOMAIN'),
  })).max(45),
}).superRefine((graph, ctx) => {
  const ids = new Set(graph.nodes.map(n => n.id))
  if (ids.size !== graph.nodes.length || graph.edges.some(e => !ids.has(e.source) || !ids.has(e.target) || e.source === e.target))
    ctx.addIssue({ code: 'custom', message: 'Invalid graph references' })
})
export const visualSchema = z.object({
  basis: z.literal('OCR_TEXT_ONLY'), status: z.enum(['NEED_REVIEW', 'NO_BRAND_CUE', 'UNREADABLE']),
  credential_prompt: z.boolean(), extraction_complete: z.boolean(), logo_authenticity: z.literal('UNVERIFIED'),
  observations: z.array(z.object({
    brand: z.string().max(50), official_domain: z.string().max(100),
    reference_url: z.string().url().startsWith('https://www.').max(200),
    different_origins: z.array(origin).max(10),
  })).max(3),
  limitations_vi: z.array(z.string().max(500)).max(5),
})
export const redirectSchema = z.object({
  status: z.enum(['DISABLED', 'SKIPPED_SENSITIVE', 'BLOCKED_INPUT', 'BLOCKED_ADDRESS', 'INVALID_RESPONSE', 'TIMEOUT', 'UNAVAILABLE', 'COMPLETE', 'HTTP_ERROR', 'LOOP', 'HOP_LIMIT']),
  hops: z.array(z.object({ origin, status_code: z.number().int().min(100).max(599) })).max(4),
  cross_domain: z.boolean(), limitations_vi: z.array(z.string().max(500)).max(5),
})
export type RedirectReport = z.infer<typeof redirectSchema>

export async function investigate<T>(kind: 'graph' | 'redirects', payload: unknown, schema: z.ZodType<T>, signal?: AbortSignal): Promise<T> {
  const base = (import.meta.env.VITE_API_BASE_URL ?? '/api/v1').replace(/\/+$/, '').replace(/\/api\/v1$/, '')
  const response = await fetch(`${base}/api/v1/phishing/${kind}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
    signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(40_000)]) : AbortSignal.timeout(40_000),
  })
  if (!response.ok) throw new Error(response.status === 429 ? 'Bạn thử lại sau một phút nhé.' : 'Chưa kiểm tra được. Hãy kiểm tra kết nối backend rồi thử lại.')
  return schema.parse(await response.json())
}
