import type { AnalyzeResponse } from '../lib/types'
import I from './icons'

const METHOD = {
  CONTENT: 'Nội dung đã dán', IMAGE: 'Chữ đọc từ ảnh', HTML: 'Bài đăng công khai',
  JSONLD: 'Dữ liệu trên trang', GEMINI: 'Bài đăng qua Gemini', UNREADABLE: 'Chưa đọc được bài',
} as const

export default function JobDetails({ response, onPaste }: {
  response: AnalyzeResponse
  onPaste?: () => void
}) {
  const card = response.job_details
  const gap = card?.information_gap
  const method = card?.read_method
  const flags = card?.criteria?.filter(item => item.status === 'HIT' && (item.points ?? 0) > 0) ?? []
  const criteria = flags.filter(item => item.evidence).sort((a, b) => (b.points ?? 0) - (a.points ?? 0)).slice(0, 3)
  const signals = response.signals.filter(item => item.module === 'job_scam')
  const index = card?.risk_index

  return <div className="mt-4 space-y-3" aria-label="Kết quả tuyển dụng">
    {method && <div className="flex flex-wrap items-center justify-between gap-2 rounded-[14px] border border-line bg-white px-4 py-3">
      <div>
        <p className="font-medium text-navy">{METHOD[method]}</p>
        {card?.read_note_vi && <p className="mt-0.5 text-[14px] text-muted">{card.read_note_vi}</p>}
      </div>
      {method === 'UNREADABLE' && onPaste && <button type="button" className="btn btn-glass" onClick={onPaste}>Dán nội dung</button>}
    </div>}
    <div className="grid gap-3 sm:grid-cols-2">
      <div className="rounded-[14px] border border-line bg-white px-4 py-3">
        <p className="text-[14px] font-medium text-muted">Điểm cảnh báo theo tiêu chí</p>
        <p className={`mt-1 text-[24px] font-semibold tabular-nums ${signals.length ? 'text-danger-ink' : 'text-navy'}`}>
          {index == null ? 'Chưa chấm được' : `${index}/100`}
        </p>
        <p className="text-[14px] text-muted">{criteria.length ? `${criteria.length} tiêu chí có bằng chứng` : `${signals.length} dấu hiệu tuyển dụng`}</p>
      </div>
      {gap && <div className="rounded-[14px] border border-line bg-white px-4 py-3">
        <p className="text-[14px] font-medium text-muted">Thiếu thông tin trong bài</p>
        <p className="mt-1 text-[24px] font-semibold tabular-nums text-navy">{gap.missing_percent}%</p>
        <details>
          <summary className="cursor-pointer text-[14px] text-muted">{gap.fields.filter(f => f.present).length}/{gap.fields.length} mục có thông tin</summary>
          <ul className="mt-2 space-y-1.5">
            {gap.fields.map(field => <li key={field.label_vi} className="flex justify-between gap-2 text-[14px]">
              <span>{field.label_vi}</span><span className={field.present ? 'text-navy' : 'text-warn-ink'}>{field.present ? 'Có' : 'Chưa thấy'}</span>
            </li>)}
          </ul>
        </details>
      </div>}
    </div>
    {criteria.length > 0 && <div className="space-y-2">
      <h3 className="px-1 text-[16px] font-medium text-ink">Dấu hiệu và bằng chứng</h3>
      {criteria.map(item => <div key={item.code} className="rounded-[14px] border border-line bg-white px-4 py-3">
        <p className="flex gap-2 font-medium"><I.ExclamationmarkTriangleFill className="mt-1 size-4 shrink-0 text-amber" />{item.label_vi}</p>
        <blockquote className="mt-2 border-l-2 border-amber pl-3 text-[15px] break-words text-ink">{item.evidence}</blockquote>
        {item.advice_vi && <p className="mt-2 text-[14px] text-muted">{item.advice_vi}</p>}
        {item.basis.length > 0 && <details className="mt-2 text-[14px]">
          <summary className="cursor-pointer text-navy">Nguồn đối chiếu</summary>
          <ul className="mt-1 space-y-1">{item.basis.map(source => <li key={source.url}>
            <a className="text-navy underline underline-offset-2" href={source.url} target="_blank" rel="noreferrer">{source.title}</a>
          </li>)}</ul>
        </details>}
      </div>)}
    </div>}
    {!criteria.length && signals.length > 0 && <ul className="space-y-2 rounded-[14px] border border-line bg-white px-4 py-3 text-[15px]">
      {signals.slice(0, 3).map((signal, i) => <li key={`${signal.code}-${i}`}>{signal.message_vi}</li>)}
    </ul>}
    {method !== 'UNREADABLE' && !criteria.length && response.recommendations_vi[0] &&
      <p className="px-1 text-[14px] text-muted">{response.recommendations_vi[0]}</p>}
  </div>
}
