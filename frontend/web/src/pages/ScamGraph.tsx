import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import I, { type IconType } from '../components/icons'
import Glyph from '../components/ui/Glyph'
import RiskChip from '../components/ui/RiskChip'
import { useApp } from '../lib/app'
import { GRAPH_EDGES, GRAPH_NODES } from '../lib/demoData'
import { fold, num, shortDate } from '../lib/format'
import { investigate, urlGraphSchema } from '../lib/investigations'
import type { UrlGraph } from '../lib/types'
import type { GraphNode, NavParams } from '../lib/models'

const W = 800
const H = 540
const CX = W / 2
const CY = H / 2

const KIND: Record<GraphNode['kind'], { label: string; icon: IconType; color: string; report: 'link' | 'call' | 'bank' }> = {
  domain: { label: 'Website', icon: I.Globe, color: '#039AE0', report: 'link' },
  phone: { label: 'Số điện thoại', icon: I.PhoneFill, color: '#B57A00', report: 'call' },
  bank: { label: 'Tài khoản ngân hàng', icon: I.CreditcardFill, color: '#01072E', report: 'bank' },
}
const RISK_DOT = {
  DANGEROUS: '#F80A0B',
  SUSPICIOUS: '#FBAD01',
  SAFE: '#039AE0',
  UNKNOWN: '#B8BFCC',
}

type Pos = { x: number; y: number; ring: 0 | 1 | 2 }

function layout(center: string, adj: Map<string, string[]>, nodes: GraphNode[]): Map<string, Pos> {
  if (!center) return new Map()
  const pos = new Map<string, Pos>([[center, { x: CX, y: CY, ring: 0 }]])
  const n1 = adj.get(center) ?? []
  const angle = new Map<string, number>()
  n1.forEach((id, i) => {
    // Offset by half a step so small sets spread sideways rather than stacking vertically.
    const a = -Math.PI / 2 + Math.PI / n1.length + (i * 2 * Math.PI) / n1.length
    angle.set(id, a)
    pos.set(id, { x: CX + 180 * Math.cos(a), y: CY + 120 * Math.sin(a), ring: 1 })
  })
  const children = new Map<string, string[]>()
  n1.forEach((id) =>
    (adj.get(id) ?? []).forEach((j) => {
      if (pos.has(j) || [...children.values()].some((c) => c.includes(j))) return
      children.set(id, [...(children.get(id) ?? []), j])
    }),
  )
  let p = 0
  children.forEach((kids, parent) => {
    const base = angle.get(parent)!
    // A lone child is nudged off-axis so it never sits on the same line as its parent.
    const nudge = kids.length === 1 ? (p++ % 2 ? -0.42 : 0.42) : 0
    kids.forEach((j, k) => {
      const a = base + nudge + (k - (kids.length - 1) / 2) * 0.62
      pos.set(j, { x: CX + 285 * Math.cos(a), y: CY + 205 * Math.sin(a), ring: 2 })
    })
  })
  // Isolated origins are still visible, but never gain invented edges.
  const remaining = nodes.filter(n => !pos.has(n.id))
  remaining.forEach((n, i) => {
    const a = -Math.PI / 2 + (i * 2 * Math.PI) / remaining.length
    pos.set(n.id, { x: CX + 285 * Math.cos(a), y: CY + 205 * Math.sin(a), ring: 2 })
  })
  return pos
}

/** Spring-tween node positions between layouts. */
function useTweened(target: Map<string, Pos>, origin: string) {
  const [frame, setFrame] = useState(target)
  const current = useRef(target)

  useEffect(() => {
    const from = current.current
    const start = from.get(origin) ?? { x: CX, y: CY }
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      current.current = target
      setFrame(target)
      return
    }
    const t0 = performance.now()
    const dur = 360
    let raf = 0
    const spring = (t: number) => 1 - Math.pow(1 - t, 3)
    const tick = (now: number) => {
      const t = Math.min(1, (now - t0) / dur)
      const e = t === 1 ? 1 : spring(t)
      const next = new Map<string, Pos>()
      target.forEach((p, id) => {
        const f = from.get(id) ?? { x: start.x, y: start.y }
        next.set(id, { x: f.x + (p.x - f.x) * e, y: f.y + (p.y - f.y) * e, ring: p.ring })
      })
      current.current = next
      setFrame(next)
      if (t < 1) raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [target, origin])

  return frame
}

export default function ScamGraph({ params }: { params?: NavParams }) {
  const { openReport, navigate } = useApp()
  const [mode, setMode] = useState<'demo' | 'input'>(params?.query ? 'input' : 'demo')
  const [liveGraph, setLiveGraph] = useState<UrlGraph | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])
  const nodes = useMemo<GraphNode[]>(() => mode === 'demo' ? GRAPH_NODES :
    (liveGraph?.nodes ?? []).map(n => ({
      id: n.id, kind: 'domain', value: n.origin, risk: 'UNKNOWN', reports: 0, firstSeen: 0,
    })), [mode, liveGraph])
  const graphEdges = useMemo<[string, string][]>(() => mode === 'demo' ? GRAPH_EDGES :
    (liveGraph?.edges ?? []).map(e => [e.source, e.target]), [mode, liveGraph])
  const byId = useMemo(() => new Map(nodes.map(n => [n.id, n])), [nodes])
  const adj = useMemo(() => {
    const map = new Map<string, string[]>()
    graphEdges.forEach(([a, b]) => {
      map.set(a, [...(map.get(a) ?? []), b])
      map.set(b, [...(map.get(b) ?? []), a])
    })
    return map
  }, [graphEdges])
  const graphScroll = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    const element = graphScroll.current
    if (!element) return
    const observer = new ResizeObserver(() => {
      element.scrollLeft = (element.scrollWidth - element.clientWidth) / 2
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [mode, liveGraph])
  const [center, setCenter] = useState('d1')
  const [selected, setSelected] = useState('d1')
  const [hover, setHover] = useState<string | null>(null)
  const [query, setQuery] = useState(params?.query ?? '')
  const [miss, setMiss] = useState(false)

  useEffect(() => {
    if (params?.graphFocus && byId.has(params.graphFocus)) {
      setCenter(params.graphFocus)
      setSelected(params.graphFocus)
    }
  }, [params, byId])

  const visibleCenter = byId.has(center) ? center : nodes[0]?.id ?? ''
  const target = useMemo(() => layout(visibleCenter, adj, nodes), [visibleCenter, adj, nodes])
  const pos = useTweened(target, visibleCenter)
  const node = byId.get(selected) ?? byId.get(visibleCenter)
  const neighbours = (adj.get(node?.id ?? '') ?? []).map((id) => byId.get(id)!)

  const matches = useMemo(() => {
    const f = fold(query.trim())
    return f
      ? nodes.filter((n) =>
          fold(`${n.value} ${n.sub ?? ''}`)
            .replace(/[•\s]/g, '')
            .includes(f.replace(/[•\s]/g, '')),
        )
      : []
  }, [query, nodes])

  const focus = (id: string) => {
    setCenter(id)
    setSelected(id)
    setMiss(false)
  }

  const search = async () => {
    if (mode === 'demo') {
      if (matches[0]) { focus(matches[0].id); setQuery('') }
      else if (query.trim()) setMiss(true)
      return
    }
    const urls = query.trim().split(/\s+/).filter(Boolean)
    if (!urls.length || urls.length > 10) { setError('Nhập từ 1 đến 10 URL.'); return }
    active.current?.abort()
    const controller = new AbortController()
    active.current = controller
    setBusy(true); setError('')
    try {
      const graph = await investigate('graph', { urls }, urlGraphSchema, controller.signal)
      if (controller.signal.aborted) return
      setLiveGraph(graph); setCenter(graph.nodes[0]?.id ?? ''); setSelected(graph.nodes[0]?.id ?? '')
    } catch {
      if (!controller.signal.aborted) { setLiveGraph(null); setError('Chưa nối được dữ liệu. Hãy kiểm tra backend rồi thử lại.') }
    } finally { if (!controller.signal.aborted) setBusy(false) }
  }
  const switchMode = (next: 'demo' | 'input') => {
    active.current?.abort(); setBusy(false); setError(''); setMiss(false); setHover(null)
    setMode(next); setQuery('')
    setCenter(next === 'demo' ? 'd1' : liveGraph?.nodes[0]?.id ?? '')
    setSelected(next === 'demo' ? 'd1' : liveGraph?.nodes[0]?.id ?? '')
  }
  const edges = graphEdges.filter(([a, b]) => pos.has(a) && pos.has(b))
  const hot = hover ?? selected

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <div role="group" aria-label="Nguồn dữ liệu ScamGraph" className="well inline-flex rounded-full p-1">
          <button type="button" aria-pressed={mode === 'demo'} onClick={() => switchMode('demo')} className={`btn px-4 ${mode === 'demo' ? 'bg-white text-navy shadow-sm' : 'text-muted'}`}>Minh họa</button>
          <button type="button" aria-pressed={mode === 'input'} onClick={() => switchMode('input')} className={`btn px-4 ${mode === 'input' ? 'bg-white text-navy shadow-sm' : 'text-muted'}`}>URL của bạn</button>
        </div>
        <p className="text-[13px] text-muted">{mode === 'demo' ? 'Dữ liệu minh họa · Không phải cảnh báo thật.' : 'Chỉ URL vừa gửi · Không mở website.'}</p>
      </div>
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
      <div className="min-w-0 space-y-4">
        <div className="relative">
          <label className="well flex min-h-14 items-center gap-2.5 rounded-full px-4">
            <span className="sr-only">{mode === 'demo' ? 'Tra cứu minh họa' : 'URL cần đối chiếu'}</span>
            <I.Search className="size-4 text-muted" />
            <textarea
              rows={mode === 'demo' ? 1 : 2}
              maxLength={20500}
              value={query}
              onChange={(e) => {
                setQuery(e.target.value)
                setMiss(false)
              }}
              onKeyDown={(e) => { if (e.key === 'Enter' && (mode === 'demo' || e.ctrlKey || e.metaKey)) { e.preventDefault(); void search() } }}
              placeholder={mode === 'demo' ? 'Tra cứu website, số điện thoại…' : 'Dán URL, mỗi dòng một link (tối đa 10)'}
              className="min-w-0 flex-1 resize-none bg-transparent text-[15px] outline-none placeholder:text-[#9aa2b4]"
            />
            <button type="button" onClick={() => void search()} disabled={busy} className="btn btn-primary h-9 min-h-11 px-4 text-[15px]">
              {busy ? 'Đang nối…' : mode === 'demo' ? 'Tra cứu' : 'Xem quan hệ'}
            </button>
          </label>
          {mode === 'demo' && query.trim() && matches.length > 0 && (
            <ul className="lg pop-in absolute top-full right-0 left-0 z-30 mt-2 rounded-[22px] bg-white p-2">
              {matches.slice(0, 5).map((n) => (
                <li key={n.id}>
                  <button
                    type="button"
                    onClick={() => {
                      focus(n.id)
                      setQuery('')
                    }}
                    className="flex w-full items-center gap-3 rounded-2xl px-2.5 py-2 text-left hover:bg-hover"
                  >
                    <Glyph kind={n.kind} size="sm" />
                    <span className="flex-1 font-mono text-[15px] text-ink">{n.value}</span>
                    <RiskChip level={n.risk} />
                  </button>
                </li>
              ))}
            </ul>
          )}
          {error && <p role="alert" className="mt-2 px-4 text-[14px] text-danger-ink">{error}</p>}
          {miss && (
            <p role="status" className="mt-2 px-4 text-[15px] text-muted">
              Chưa có dữ liệu cho “{query.trim()}”.
            </p>
          )}
        </div>

        <section className="card relative p-2" aria-label="Sơ đồ liên kết">
          {!nodes.length && <div className="grid min-h-80 place-items-center px-6 text-center text-muted">Dán các URL để xem quan hệ cùng tên miền.</div>}
          {nodes.length > 0 && <div ref={graphScroll} className="overflow-x-auto rounded-xl">
            <svg
              viewBox={`0 0 ${W} ${H}`}
              className="block h-auto w-full min-w-[800px] select-none"
              role="group"
              aria-label={`Liên kết của ${byId.get(visibleCenter)?.value ?? ''}`}
            >
              <ellipse cx={CX} cy={CY} rx={180} ry={120} fill="none" stroke="#01072E" strokeOpacity={0.06} strokeDasharray="2 7" />
              <ellipse cx={CX} cy={CY} rx={285} ry={205} fill="none" stroke="#01072E" strokeOpacity={0.045} strokeDasharray="2 7" />
              {edges.map(([a, b]) => {
                const pa = pos.get(a)!
                const pb = pos.get(b)!
                const on = a === hot || b === hot
                return (
                  <line
                    key={`${a}-${b}`}
                    x1={pa.x}
                    y1={pa.y}
                    x2={pb.x}
                    y2={pb.y}
                    stroke="#01072E"
                    strokeOpacity={on ? 0.35 : 0.1}
                    strokeWidth={1.25}
                    style={{ transition: 'stroke-opacity .25s, stroke-width .25s' }}
                  />
                )
              })}
              {[...pos.entries()].filter(([id]) => byId.has(id)).map(([id, p]) => {
                const n = byId.get(id)!
                const k = KIND[n.kind]
                const r = p.ring === 0 ? 34 : p.ring === 1 ? 27 : 21
                const Icon = k.icon
                const isSel = id === (node?.id)
                return (
                  <g
                    key={id}
                    transform={`translate(${p.x} ${p.y})`}
                    role="button"
                    tabIndex={0}
                    aria-label={`${k.label} ${n.value}`}
                    aria-pressed={isSel}
                    onClick={() => focus(id)}
                    onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), focus(id))}
                    onMouseEnter={() => setHover(id)}
                    onMouseLeave={() => setHover(null)}
                    className="cursor-pointer outline-none [&:focus-visible>circle:first-of-type]:stroke-sky"
                    opacity={p.ring === 2 ? 0.88 : 1}
                  >
                    <circle r={r + 5} fill="none" stroke={isSel ? '#01072E' : 'transparent'} strokeWidth={1.5} />
                    <circle r={r} fill={p.ring === 0 ? '#F1F3F4' : '#fff'} stroke={k.color} strokeOpacity={0.55} strokeWidth={1.25} />
                    <foreignObject x={-r} y={-r} width={r * 2} height={r * 2} className="pointer-events-none">
                      <div className="grid size-full place-items-center" style={{ color: k.color }}>
                        <Icon style={{ fontSize: Math.round(r * 0.95) }} />
                      </div>
                    </foreignObject>
                    {mode === 'demo' && <circle cx={r * 0.72} cy={-r * 0.72} r={5.5} fill={RISK_DOT[n.risk]} stroke="#fff" strokeWidth={2} />}
                    <text
                      y={r + 20}
                      textAnchor="middle"
                      className="fill-ink font-mono"
                      style={{
                        fontSize: p.ring === 2 ? 14 : 15,
                        fontWeight: p.ring === 0 ? 600 : 500,
                      }}
                    >
                      {n.value}
                    </text>
                  </g>
                )
              })}
            </svg>
          </div>}
          <p className="mt-2 px-2 text-[14px] text-muted sm:hidden">Vuốt ngang để xem các liên kết.</p>
          <div className="mt-3 flex flex-wrap gap-x-4 gap-y-2 px-2 pb-2 text-[14px] font-medium text-muted">
            {(mode === 'demo' ? Object.values(KIND) : [KIND.domain]).map((k) => (
              <span key={k.label} className="flex items-center gap-1.5">
                <span className="size-2.5 rounded-full border-[1.5px] bg-white" style={{ borderColor: k.color }} />
                {k.label}
              </span>
            ))}
          </div>
        </section>
      </div>

      {/* Details */}
      {node && <aside className="card self-start p-5 xl:sticky xl:top-6" aria-live="polite">
        <div className="flex items-center gap-3">
          <Glyph kind={node.kind} size="lg" />
          <div className="min-w-0">
            <p className="text-[14px] font-medium text-muted">{KIND[node.kind].label}</p>
            <p className="truncate font-mono text-[19px] font-medium text-navy">{node.value}</p>
            {node.sub && <p className="text-[14px] text-muted">{node.sub}</p>}
          </div>
        </div>
        <div className="mt-4 text-[13px] text-muted">
          {mode === 'demo' ? <RiskChip level={node.risk} /> : 'Quan hệ tên miền, không phải kết luận rủi ro.'}
        </div>
        <dl className="mt-5 grid grid-cols-3 gap-2">
          {(mode === 'demo' ? [
            ['Báo cáo', num(node.reports)], ['Liên kết', String(neighbours.length)], ['Từ', shortDate(node.firstSeen)],
          ] : [['URL gốc', String(nodes.length)], ['Liên kết', String(neighbours.length)], ['Phạm vi', 'Lần này']]).map(([k, v]) => (
            <div key={k} className="rounded-[16px] bg-white px-3 py-2.5 border border-line">
              <dt className="text-[14px] font-medium text-muted">{k}</dt>
              <dd className="text-[19px] font-medium tracking-[-0.02em] text-ink tabular-nums">{v}</dd>
            </div>
          ))}
        </dl>

        <h3 className="eyebrow mt-6 mb-2 px-1">Liên quan trực tiếp</h3>
        <ul className="overflow-hidden rounded-[18px] border border-line bg-white">
          {!neighbours.length && <li className="px-3 py-3 text-[13px] text-muted">Chưa có URL cùng tên miền trong nội dung này.</li>}
          {neighbours.map((n) => (
            <li key={n.id} className="border-b border-line last:border-0">
              <button
                type="button"
                onClick={() => focus(n.id)}
                className="flex w-full items-center gap-3 px-3 py-2.5 text-left hover:bg-hover"
              >
                <Glyph kind={n.kind} size="sm" />
                <span className="min-w-0 flex-1 truncate font-mono text-[15px] text-ink">{n.value}</span>
                {mode === 'demo' && <span className="size-2 rounded-full" style={{ background: RISK_DOT[n.risk] }} />}
                <I.ChevronRight className="size-2.5 text-[#b3b9c6]" />
              </button>
            </li>
          ))}
        </ul>

        {mode === 'demo' ? <div className="mt-5 grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => openReport({ type: KIND[node.kind].report, entity: node.value })}
            className="btn btn-glass h-10"
          >
            <I.ExclamationmarkBubble className="size-4" />
            Báo cáo
          </button>
          <button type="button" onClick={() => navigate('community', { query: node.value })} className="btn btn-glass h-10">
            <I.Person3Fill className="size-4" />
            Cảnh báo
          </button>
        </div> : <p className="mt-5 text-[13px] text-muted">Đường nối = cùng tên miền đăng ký. Không chứng minh cùng chủ sở hữu hay cùng nhóm lừa đảo.</p>}
      </aside>}
    </div>
    </div>
  )
}
