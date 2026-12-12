import { useEffect, useRef, useState } from 'react'
import type { UrlGraph, VisualAssessment } from '../lib/types'
import { investigate, redirectSchema, type RedirectReport } from '../lib/investigations'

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

export function VisualEvidence({ assessment: a }: { assessment: VisualAssessment }) {
  const mismatch = a.observations.some(o => o.different_origins.length)
  return <details className="mt-4 rounded-[14px] border border-line bg-white p-4">
    <summary className="cursor-pointer text-[14px] font-medium text-navy">Đối chiếu ảnh · {mismatch ? 'Có tên miền cần xem kỹ' : a.status === 'UNREADABLE' ? 'Chưa đọc rõ' : 'Chưa có dấu hiệu trong danh mục'}</summary>
    <div className="mt-3 space-y-2 text-[13px] text-muted">
      {a.observations.map(o => <div key={o.brand} className="rounded-lg bg-paper p-3">
        <p className="font-medium text-ink">{o.brand} · tham chiếu {o.official_domain}</p>
        {o.different_origins.length > 0 ? <p className="mt-1 break-all">Khác tên miền: {o.different_origins.join(', ')}</p> : <p>Chưa thấy URL khác tên miền trong chữ đọc được.</p>}
      </div>)}
      {!a.extraction_complete && <p>Ảnh còn phần chưa đọc được.</p>}
      {a.limitations_vi.map(line => <p key={line}>{line}</p>)}
    </div>
  </details>
}

const REDIRECT_STATUS: Record<RedirectReport['status'], string> = {
  DISABLED: 'Chưa bật worker Docker', SKIPPED_SENSITIVE: 'Dừng để giữ riêng tư đường dẫn/tham số',
  BLOCKED_INPUT: 'Đích không hợp lệ', BLOCKED_ADDRESS: 'Đã chặn địa chỉ mạng nội bộ hoặc đặc biệt',
  INVALID_RESPONSE: 'Website trả dữ liệu chưa phù hợp', TIMEOUT: 'Hết thời gian kiểm tra',
  UNAVAILABLE: 'Worker hoặc website chưa sẵn sàng', COMPLETE: 'Đã đọc xong chuỗi HEAD',
  HTTP_ERROR: 'Website từ chối hoặc lỗi', LOOP: 'Phát hiện vòng chuyển hướng', HOP_LIMIT: 'Dừng ở giới hạn 4 bước',
}

export function RedirectCheck({ origin }: { origin: string }) {
  const [report, setReport] = useState<RedirectReport | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [consent, setConsent] = useState(false)
  const active = useRef<AbortController | null>(null)
  useEffect(() => {
    active.current?.abort()
    active.current = null
    setReport(null); setError(''); setConsent(false); setBusy(false)
    return () => { active.current?.abort(); active.current = null }
  }, [origin])
  const run = async () => {
    active.current?.abort()
    const controller = new AbortController()
    active.current = controller
    setBusy(true); setReport(null); setError('')
    try {
      const value = await investigate('redirects', { url: origin, consent }, redirectSchema, controller.signal)
      if (!controller.signal.aborted) setReport(value)
    }
    catch { if (!controller.signal.aborted) setError('Chưa kiểm tra được; hãy thử lại sau.') }
    finally { if (!controller.signal.aborted) setBusy(false) }
  }
  return <details className="mt-3 rounded-[14px] border border-line bg-white p-4">
    <summary className="cursor-pointer text-[14px] font-medium">Kiểm tra chuyển hướng · Tùy chọn</summary>
    <p className="mt-3 text-[13px] text-muted">Worker chỉ mở URL gốc công khai. Không kiểm tra đường dẫn của link bạn nhập.</p>
    <p className="mt-1 break-all text-[13px]">{origin}</p>
    <label className="mt-3 flex items-start gap-2 text-[13px]"><input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} className="mt-1" disabled={busy} />Tôi đồng ý gửi yêu cầu HEAD tới website gốc này.</label>
    <button type="button" onClick={run} disabled={!consent || busy} className="mt-3 rounded-full bg-navy px-4 py-2 text-[13px] text-white disabled:opacity-40">{busy ? 'Đang kiểm tra…' : 'Kiểm tra URL gốc'}</button>
    <div aria-live="polite" className="mt-3 text-[13px]">
      {error && <p>{error}</p>}
      {report && <><p className="font-medium">{REDIRECT_STATUS[report.status]}</p><ol className="mt-2 space-y-1">{report.hops.map((hop, i) => <li key={`${hop.origin}-${i}`} className="break-all">{i + 1}. {hop.origin} · HTTP {hop.status_code}</li>)}</ol><p className="mt-2 text-muted">{report.cross_domain ? 'Có chuyển sang tên miền khác; cần đối chiếu thêm.' : 'Chưa ghi nhận chuyển miền trong các bước đã đọc.'}</p><p className="mt-2 text-muted">HEAD có thể khác trình duyệt; không phải kết luận an toàn.</p></>}
    </div>
  </details>
}
