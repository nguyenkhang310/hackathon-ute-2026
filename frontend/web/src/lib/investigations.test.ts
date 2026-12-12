import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ScamGraph from '../pages/ScamGraph'
import { UrlRelations } from '../components/InvestigationEvidence'
import { investigate, urlGraphSchema } from './investigations'

const graph = {
  scope: 'CURRENT_INPUT' as const,
  nodes: [{ id: 'u0', origin: 'https://shop.example.com' }, { id: 'u1', origin: 'https://login.example.com' }],
  edges: [{ source: 'u0', target: 'u1', relation: 'SAME_REGISTERED_DOMAIN' as const }],
}
vi.mock('./app', () => ({ useApp: () => ({ openReport: vi.fn(), navigate: vi.fn() }) }))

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
  it('restores the orbital graph with explicit demo labeling and a real-input mode', () => {
    const html = renderToStaticMarkup(createElement(ScamGraph))
    expect(html).toContain('Dữ liệu minh họa')
    expect(html).toContain('Không phải cảnh báo thật')
    expect(html).toContain('URL của bạn')
    expect(html).toContain('<ellipse')
    expect(html).toContain('aria-pressed="true"')
    expect(html).toContain('tabindex="0"')
    expect(html).not.toContain('Kiểm tra chuyển hướng')
    const live = renderToStaticMarkup(createElement(ScamGraph, { params: { query: 'https://example.com' } }))
    expect(live).toContain('Chỉ URL vừa gửi')
    expect(live).not.toContain('bank-login.invalid')
    expect(live).not.toContain('Báo cáo</dt>')
  })
  it('posts only current URLs to graph and reports server throttling', async () => {
    const fetch = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify(graph)))
    expect(await investigate('graph', { urls: ['https://example.com'] }, urlGraphSchema)).toEqual(graph)
    const [url, init] = fetch.mock.calls[0]
    expect(url).toBe('/api/v1/phishing/graph')
    expect(JSON.parse(init!.body as string)).toEqual({ urls: ['https://example.com'] })
    fetch.mockResolvedValue(new Response('', { status: 429 }))
    await expect(investigate('graph', { urls: [] }, urlGraphSchema)).rejects.toThrow('một phút')
  })
})
