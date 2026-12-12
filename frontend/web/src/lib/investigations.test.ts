import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { RedirectCheck, UrlRelations, VisualEvidence } from '../components/InvestigationEvidence'
import { investigate, redirectSchema, urlGraphSchema, visualSchema } from './investigations'

const graph = {
  scope: 'CURRENT_INPUT' as const,
  nodes: [{ id: 'u0', origin: 'https://shop.example.com' }, { id: 'u1', origin: 'https://login.example.com' }],
  edges: [{ source: 'u0', target: 'u1', relation: 'SAME_REGISTERED_DOMAIN' as const }],
}
afterEach(() => vi.restoreAllMocks())

describe('Investigation evidence', () => {
  it('validates graph references, bounded size and safe origins', () => {
    expect(urlGraphSchema.parse(graph)).toEqual(graph)
    expect(() => urlGraphSchema.parse({ ...graph, edges: [{ ...graph.edges[0], target: 'missing' }] })).toThrow()
    expect(() => urlGraphSchema.parse({ ...graph, nodes: [...graph.nodes, graph.nodes[0]] })).toThrow()
    expect(() => urlGraphSchema.parse({ ...graph, nodes: [{ id: 'u0', origin: 'https://x.com/?token=secret' }] })).toThrow()
    expect(() => urlGraphSchema.parse({ ...graph, nodes: [{ id: 'u0', origin: 'javascript:alert(1)' }] })).toThrow()
  })
  it('shows real graph edges, keyboard buttons and an honest relationship explanation', () => {
    const html = renderToStaticMarkup(createElement(UrlRelations, { graph }))
    expect(html).toContain('<line')
    expect(html).toContain('https://shop.example.com')
    expect(html).toContain('aria-pressed="false"')
    expect(html).toContain('Không chứng minh cùng chủ sở hữu')
    expect(html).not.toContain('<a ')
  })
  it('requires consent before redirect and keeps optional details collapsed', () => {
    const html = renderToStaticMarkup(createElement(RedirectCheck, { origin: 'https://example.com' }))
    expect(html).toContain('disabled=""')
    expect(html).toContain('Tôi đồng ý')
    expect(html).toContain('Không kiểm tra đường dẫn')
    expect(html).not.toContain('<details open')
  })
  it('does not certify a logo or permit arbitrary model brand references', () => {
    const a = visualSchema.parse({
      basis: 'OCR_TEXT_ONLY', status: 'NEED_REVIEW', credential_prompt: true,
      extraction_complete: false, logo_authenticity: 'UNVERIFIED',
      observations: [{ brand: 'Vietcombank', official_domain: 'vietcombank.com.vn',
        reference_url: 'https://www.vietcombank.com.vn/', different_origins: ['https://other.com'] }],
      limitations_vi: ['Chưa xác thực logo.'],
    })
    const html = renderToStaticMarkup(createElement(VisualEvidence, { assessment: a }))
    expect(html).toContain('Có tên miền cần xem kỹ')
    expect(html).toContain('Ảnh còn phần chưa đọc được')
    expect(html).not.toContain('<details open')
    expect(() => visualSchema.parse({ ...a, logo_authenticity: 'GENUINE' })).toThrow()
    expect(() => visualSchema.parse({ ...a, basis: 'LOGO_VERIFIED' })).toThrow()
  })
  it('posts an explicit opt-in and handles server failure', async () => {
    const report = { status: 'DISABLED', hops: [], cross_domain: false, limitations_vi: [] }
    const fetch = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify(report)))
    expect(await investigate('redirects', { url: 'https://example.com', consent: true }, redirectSchema)).toEqual(report)
    const [url, init] = fetch.mock.calls[0]
    expect(url).toBe('/api/v1/phishing/redirects')
    expect(JSON.parse(init!.body as string).consent).toBe(true)
    fetch.mockResolvedValue(new Response('', { status: 429 }))
    await expect(investigate('graph', { urls: [] }, urlGraphSchema)).rejects.toThrow('một phút')
  })
})
