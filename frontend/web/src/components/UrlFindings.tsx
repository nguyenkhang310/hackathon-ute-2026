import { useId } from 'react'
import type { UrlFinding } from '../lib/types'

/** Highlight only the masked origin and spans observed by the backend. */
export default function UrlFindings({ findings }: { findings: UrlFinding[] }) {
  const id = useId()
  return (
    <div className="mb-5" aria-label="Dấu hiệu trực tiếp trên URL">
      <h3 className="text-[18px] font-medium text-navy">Nhìn kỹ liên kết này</h3>
      <p className="mt-1 text-[13px] leading-relaxed text-muted">
        Gạch đỏ: dấu hiệu cần chú ý. Gạch vàng: cần kiểm tra thêm. Số bên cạnh nối với lời giải thích phía dưới.
      </p>
      <div className="mt-3 space-y-4">
        {findings.map((finding, urlIndex) => {
          const { display_url: url, observations } = finding
          const boundaries = [...new Set([0, url.length, ...observations.flatMap(o => [o.start, o.end])])].sort((a, b) => a - b)
          return (
            <div key={`${url}-${urlIndex}`} className="overflow-hidden rounded-[16px] border border-line bg-white">
              <div className="border-b border-line bg-canvas px-4 py-4 sm:px-5">
                <p className="mb-2 text-[12px] text-muted">Địa chỉ gốc đã bỏ đường dẫn và thông tin riêng tư</p>
                <p dir="ltr" className="break-all text-left text-[20px] leading-[1.9] font-medium text-navy sm:text-[23px]" data-url-highlight>
                  {boundaries.slice(0, -1).map((start, i) => {
                    const end = boundaries[i + 1]
                    const active = observations.map((o, n) => ({ ...o, n })).filter(o => o.start <= start && o.end >= end)
                    const strong = active.some(o => o.severity !== 'low')
                    const references = active.filter(o => o.end === end)
                    return (
                      <span key={start}>
                        <span
                          className={active.length ? `underline decoration-[3px] underline-offset-[6px] ${strong ? 'decoration-danger-ink bg-danger-bg' : 'decoration-[#b77900] bg-warn-bg'}` : undefined}
                          aria-describedby={active.length ? active.map(o => `${id}-${urlIndex}-${o.n}`).join(' ') : undefined}
                        >{url.slice(start, end)}</span>
                        {references.map(o => <sup key={o.n} className={`ml-0.5 text-[11px] ${o.severity === 'low' ? 'text-warn-ink' : 'text-danger-ink'}`} aria-hidden="true">[{o.n + 1}]</sup>)}
                      </span>
                    )
                  })}
                </p>
                {finding.unicode_hostname !== finding.ascii_hostname && (
                  <dl className="mt-3 grid gap-1 text-[13px] leading-relaxed text-subtle">
                    <div><dt className="inline font-medium">Dạng Unicode: </dt><dd className="inline break-all"><bdi dir="ltr">{finding.unicode_hostname}</bdi></dd></div>
                    <div><dt className="inline font-medium">Dạng ASCII/Punycode: </dt><dd className="inline break-all"><bdi dir="ltr">{finding.ascii_hostname}</bdi></dd></div>
                  </dl>
                )}
              </div>
              {observations.length > 0 ? (
                <ol className="divide-y divide-line px-4 sm:px-5">
                  {observations.map((o, index) => (
                    <li key={`${o.code}-${index}`} id={`${id}-${urlIndex}-${index}`} className="flex gap-3 py-4">
                      <span aria-hidden="true" className={`mt-0.5 grid size-6 shrink-0 place-items-center rounded-full text-[12px] font-bold ${o.severity === 'low' ? 'bg-warn-bg text-warn-ink' : 'bg-danger-bg text-danger-ink'}`}>{index + 1}</span>
                      <div className="min-w-0 text-[14px] leading-relaxed">
                        <p className="text-ink"><span aria-hidden="true">↳ </span>{o.message_vi}</p>
                        {o.example_vi && <p className="mt-1 text-[13px] text-muted"><span className="font-medium">Ví dụ minh họa: </span>{o.example_vi.replace(/^Ví dụ minh họa:\s*/u, '')}</p>}
                      </div>
                    </li>
                  ))}
                </ol>
              ) : <p className="px-4 py-3 text-[13px] text-muted sm:px-5">Chưa có đoạn URL bị bộ quy tắc đánh dấu. Hãy đọc thêm kết quả model và nguồn cảnh báo; điều này không chứng minh an toàn.</p>}
            </div>
          )
        })}
      </div>
    </div>
  )
}
