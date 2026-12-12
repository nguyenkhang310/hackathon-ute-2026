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
export async function investigate<T>(kind: 'graph', payload: unknown, schema: z.ZodType<T>, signal?: AbortSignal): Promise<T> {
  const base = (import.meta.env.VITE_API_BASE_URL ?? '/api/v1').replace(/\/+$/, '').replace(/\/api\/v1$/, '')
  const response = await fetch(`${base}/api/v1/phishing/${kind}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
    signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(40_000)]) : AbortSignal.timeout(40_000),
  })
  if (!response.ok) throw new Error(response.status === 429 ? 'Bạn thử lại sau một phút nhé.' : 'Chưa kiểm tra được. Hãy kiểm tra kết nối backend rồi thử lại.')
  return schema.parse(await response.json())
}
