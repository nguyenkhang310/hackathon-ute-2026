import type { AnalyzeResponse } from '../lib/types'
import { CLEAR_JOB, clearJobObservation } from '../lib/jobScore'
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
  const source = method && <div className="result-source flex flex-wrap items-center justify-between gap-2 py-3">
    <div>
      <p className="font-medium text-navy">{METHOD[method]}</p>
      {card?.read_note_vi && <details className="text-[14px] text-muted"><summary>Chi tiết nguồn</summary><p className="mt-2">{card.read_note_vi}</p></details>}
    </div>
    {method === 'UNREADABLE' && onPaste && <button type="button" className="btn btn-glass" onClick={onPaste}>Dán nội dung</button>}
  </div>

  if (clearJobObservation(response)) return <div className="job-result mt-4" aria-label="Kết quả tuyển dụng">
    {source}
    <p className="mt-3 text-[16px] text-ink">{CLEAR_JOB.observation}</p>
    <p className="mt-2 text-[15px] text-muted">{CLEAR_JOB.limit}</p>
    <p className="mt-4 text-[15px] text-navy"><strong>Bước tiếp theo:</strong> {CLEAR_JOB.action}</p>
    <details className="result-disclosure mt-4">
      <summary className="cursor-pointer text-[14px] text-muted">Chi tiết kiểm tra</summary>
      <p className="mt-2 text-[14px] text-muted">Điểm cảnh báo theo tiêu chí: {index}/100. {card?.index_note_vi}</p>
      {gap && gap.missing_percent > 0 && <p className="mt-1 text-[14px] text-muted">Chưa thấy {gap.fields.filter(field => !field.present).length}/{gap.fields.length} mục thông tin cơ bản trong bài.</p>}
    </details>
  </div>

  return <div className="job-result mt-4" aria-label="Kết quả tuyển dụng">
    {source}
    <div className="result-metrics">
      <div className="result-metric">
        <p className="text-[14px] font-medium text-muted">Điểm cảnh báo</p>
        <p className={`mt-1 text-[32px] font-semibold tabular-nums ${signals.length ? 'text-danger-ink' : 'text-navy'}`}>
          {index == null ? 'Chưa chấm được' : `${index}/100`}
        </p>
        <p className="text-[14px] text-muted">{criteria.length ? `${criteria.length} tiêu chí có bằng chứng` : `${signals.length} dấu hiệu tuyển dụng`}</p>
      </div>
      {gap && <div className="result-metric">
        <p className="text-[14px] font-medium text-muted">Thiếu thông tin trong bài</p>
        <p className="mt-1 text-[32px] font-semibold tabular-nums text-navy">{gap.missing_percent}%</p>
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
    {criteria.length > 0 && <div className="mt-5">
      <h3 className="mb-2 text-[16px] font-medium text-ink">Dấu hiệu và bằng chứng</h3>
      {criteria.map(item => <div key={item.code} className="evidence-row">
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
    {!criteria.length && signals.length > 0 && <ul className="divide-y divide-line py-3 text-[15px]">
      {signals.slice(0, 3).map((signal, i) => <li key={`${signal.code}-${i}`}>{signal.message_vi}</li>)}
    </ul>}
    {method !== 'UNREADABLE' && !criteria.length && response.recommendations_vi[0] &&
      <p className="px-1 text-[14px] text-muted">{response.recommendations_vi[0]}</p>}
  </div>
}
