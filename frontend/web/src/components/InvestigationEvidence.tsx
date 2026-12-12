import { useState } from 'react'
import type { UrlGraph } from '../lib/types'

export function UrlRelations({ graph }: { graph: UrlGraph }) {
  const [selected, setSelected] = useState<string | null>(null)
  const positions = new Map(graph.nodes.map((node, i) => {
    const angle = (i / graph.nodes.length) * 2 * Math.PI - Math.PI / 2
    return [node.id, { x: 250 + Math.cos(angle) * 175, y: 145 + Math.sin(angle) * 105 }]
  }))
  const connected = new Set(graph.edges.filter(e => e.source === selected || e.target === selected).flatMap(e => [e.source, e.target]))
  return <div className="mt-3" aria-label="Quan hệ URL trong nội dung hiện tại">
    {graph.nodes.length ? <>
      <svg viewBox="0 0 500 290" className="w-full max-h-72" aria-hidden="true">
        {graph.edges.map(e => {
          const a = positions.get(e.source)!, b = positions.get(e.target)!
          return <line key={`${e.source}-${e.target}`} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke="#039AE0" strokeWidth={e.source === selected || e.target === selected ? 4 : 1.5} className="transition-all duration-300 motion-reduce:transition-none" />
        })}
        {graph.nodes.map((n, i) => {
          const p = positions.get(n.id)!
          return <g key={n.id} transform={`translate(${p.x}, ${p.y})`}>
            <circle r={selected === n.id ? 24 : 19} fill={connected.has(n.id) || selected === n.id ? '#039AE0' : '#01072E'} className="transition-all duration-300 motion-reduce:transition-none" />
            <text textAnchor="middle" dy=".35em" fill="white" fontSize="14">{i + 1}</text>
          </g>
        })}
      </svg>
      <div className="grid gap-1 sm:grid-cols-2">{graph.nodes.map((n, i) => <button key={n.id} type="button" aria-pressed={selected === n.id} onFocus={() => setSelected(n.id)} onMouseEnter={() => setSelected(n.id)} onClick={() => setSelected(n.id)} className={`rounded-lg px-3 py-2 text-left text-[13px] break-all transition-colors focus-visible:outline-2 focus-visible:outline-sky ${selected === n.id ? 'bg-info-bg text-navy' : 'bg-paper text-muted'}`}>
        {i + 1}. {n.origin}
      </button>)}</div>
    </> : <p className="text-[13px] text-muted">Chưa có URL hợp lệ để nối. Hãy dán đầy đủ https://…</p>}
    <p className="mt-3 text-[12px] text-muted">Đường nối = cùng tên miền đăng ký. Không chứng minh cùng chủ sở hữu hay cùng nhóm lừa đảo.</p>
  </div>
}
