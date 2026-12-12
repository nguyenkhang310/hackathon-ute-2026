import { useId, useState } from 'react'
import type { UrlFinding } from '../lib/types'

const LABEL = { scheme: 'Giao thức', subdomain: 'Miền phụ', domain: 'Tên miền chính', host: 'Máy chủ', port: 'Cổng' }

function Finding({ finding }: { finding: UrlFinding }) {
  const id = useId()
  const [expanded, setExpanded] = useState(false)
  const { display_url: url, observations } = finding
  const parts = finding.parts ?? [{ kind: 'host' as const, start: 0, end: url.length }]
  const marked = (lo: number, hi: number) => {
    const boundaries = [...new Set([lo, hi, ...observations.flatMap(o => [o.start, o.end]).filter(n => n > lo && n < hi)])].sort((a, b) => a - b)
    return boundaries.slice(0, -1).map((start, i) => {
      const end = boundaries[i + 1]
      const active = observations.map((o, n) => ({ ...o, n })).filter(o => o.start <= start && o.end >= end)
      return <span key={start}>
        <span className={active.length ? `underline decoration-[3px] underline-offset-[6px] ${active.some(o => o.severity !== 'low') ? 'decoration-danger-ink' : 'decoration-[#b77900]'}` : undefined}
          aria-describedby={active.length ? active.map(o => `${id}-${o.n}`).join(' ') : undefined}>{url.slice(start, end)}</span>
        {active.filter(o => o.end === end).map(o => <sup key={o.n} className="url-reference" aria-hidden="true">[{o.n + 1}]</sup>)}
      </span>
    })
  }
  return <div className="url-inspector">
    <button type="button" className="url-explode" aria-label="Tách các phần của liên kết" aria-expanded={expanded}
      onClick={() => setExpanded(v => !v)} dir="ltr" data-url-highlight>
      {parts.map((part, i) => <span className={`url-part url-part-${part.kind}`} key={part.start} style={{ transitionDelay: `${i * 35}ms` }}>
        <span>{marked(part.start, part.end)}</span>
        <span className="url-part-label" aria-hidden="true">{LABEL[part.kind]}</span>
      </span>)}
    </button>
    <p className="px-4 pb-3 text-[12px] text-muted">Rê chuột hoặc chạm để tách URL · Đã ẩn thông tin riêng tư</p>
    {finding.unicode_hostname !== finding.ascii_hostname && <div className="border-t border-line px-4 py-3 text-[13px]">
      <span className="text-muted">Dạng Unicode: </span><bdi dir="ltr" className="break-all font-medium">{finding.unicode_hostname}</bdi>
      <span className="ml-2 text-muted">↔ Punycode ở trên</span>
    </div>}
    {observations.length ? <ol className="divide-y divide-line border-t border-line px-4">
      {observations.slice(0, 3).map((o, i) => <li id={`${id}-${i}`} key={o.code} className="flex gap-2 py-3 text-[14px] leading-relaxed">
        <span className={o.severity === 'low' ? 'text-warn-ink' : 'text-danger-ink'} aria-hidden="true">↳ [{i + 1}]</span>
        <div className="min-w-0"><p>{o.message_vi}</p>{o.example_vi && <details className="mt-1 text-[12px] text-muted"><summary className="cursor-pointer">Ví dụ minh họa</summary><p className="pt-1">{o.example_vi.replace(/^Ví dụ minh họa:\s*/u, '')}</p></details>}</div>
      </li>)}
      {observations.length > 3 && <li><details className="py-2 text-[13px] text-muted"><summary className="cursor-pointer">Thêm {observations.length - 3} dấu hiệu</summary>{observations.slice(3).map((o, i) => <p id={`${id}-${i + 3}`} key={o.code} className="py-1">[{i + 4}] {o.message_vi}</p>)}</details></li>}
    </ol> : <p className="border-t border-line px-4 py-3 text-[13px] text-muted">Chưa thấy dấu hiệu kỹ thuật; không chứng minh an toàn.</p>}
  </div>
}

export default function UrlFindings({ findings }: { findings: UrlFinding[] }) {
  return <div className="mb-4" aria-label="Dấu hiệu trực tiếp trên URL">
    <div className="mb-2 flex flex-wrap items-center justify-between gap-2"><h3 className="text-[17px] font-medium text-navy">Nhìn kỹ liên kết</h3><p className="text-[12px] text-muted"><span className="text-danger-ink">Đỏ: đáng ngờ</span> · <span className="text-warn-ink">Vàng: cần xem</span></p></div>
    <div className="space-y-3">{findings.map((finding, i) => <Finding key={`${finding.display_url}-${i}`} finding={finding} />)}</div>
  </div>
}
