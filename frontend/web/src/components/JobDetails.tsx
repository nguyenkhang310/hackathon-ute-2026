import type { AnalyzeResponse } from '../lib/types'
import SourceLink from './SourceLink'
import { CLEAR_JOB, clearJobFindings, clearJobObservation } from '../lib/jobScore'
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
  const findings = clearJobFindings(response)
  const source = method && <div className="result-source flex flex-wrap items-center justify-between gap-2 py-3">
    <div>
      <p className="font-medium text-navy">{METHOD[method]}</p>
      {card?.read_note_vi && <details className="text-[14px] text-muted"><summary>Chi tiết nguồn</summary><p className="mt-2">{card.read_note_vi}</p></details>}
    </div>
    {method === 'UNREADABLE' && onPaste && <button type="button" className="btn btn-glass" onClick={onPaste}>Dán nội dung</button>}
  </div>

  if (clearJobObservation(response)) return <div className="job-result mt-4" aria-label="Kết quả tuyển dụng">
    {source}
    <p className="mt-3 text-[14px] text-muted">Kết quả dưới đây chỉ dựa trên phần nội dung hệ thống đã đọc.</p>
    {findings.supporting.length > 0 && <div className="mt-5">
      <h3 className="mb-2 text-[16px] font-medium text-navy">Điểm hỗ trợ đối chiếu</h3>
      <ul className="divide-y divide-line rounded-[14px] border border-line bg-white px-4">
        {findings.supporting.map(item => <li key={item.label} className="flex gap-3 py-3 text-[15px]">
          <I.CheckmarkCircleFill className="mt-0.5 size-4 shrink-0 text-safe-ink" />
          <div><p>{item.label}</p>{item.evidence && <p className="mt-1 text-[13px] text-muted">{item.evidenceSource}: “{item.evidence}”</p>}</div>
        </li>)}
      </ul>
    </div>}
    <div className="mt-5">
      <h3 className="mb-2 text-[16px] font-medium text-navy">Thông tin trong bài tuyển dụng</h3>
      <ul className="divide-y divide-line rounded-[14px] border border-line bg-white px-4">
        {gap?.fields.map(field => <li key={field.label_vi} className="flex items-center justify-between gap-3 py-2.5 text-[15px]">
          <span className="flex items-center gap-2.5">
            {field.present ? <I.CheckmarkCircleFill className="size-4 shrink-0 text-safe-ink" /> : <I.QuestionCircleFill className="size-4 shrink-0 text-muted" />}
            {field.label_vi}
          </span>
          <span className={`shrink-0 text-[13px] ${field.present ? 'text-safe-ink' : 'text-muted'}`}>{field.present ? 'Có nêu' : 'Chưa thấy'}</span>
        </li>)}
      </ul>
      <p className="mt-2 text-[13px] text-muted">“Có nêu” chỉ xác nhận bài viết chứa mục thông tin, chưa đánh giá nội dung đó là đúng hoặc đầy đủ.</p>
    </div>
    {findings.notSeen.length > 0 && <div className="mt-5">
      <h3 className="mb-2 text-[16px] font-medium text-navy">Dấu hiệu chưa thấy trong phần đã đọc</h3>
      <ul className="divide-y divide-line rounded-[14px] border border-line bg-white px-4">
        {findings.notSeen.map(item => <li key={item} className="flex items-center gap-2.5 py-2.5 text-[15px]">
          <I.CheckmarkCircleFill className="size-4 shrink-0 text-safe-ink" />{item}
        </li>)}
      </ul>
    </div>}
    {findings.wage && <div className="mt-5 rounded-[14px] border border-line bg-white p-4">
      <h3 className="text-[16px] font-medium text-navy">Phân tích mức lương đã nêu</h3>
      <p className="mt-2 text-[14px] text-ink">{findings.wage.explanation_vi}</p>
    </div>}
    <div className="mt-5 border-t border-line pt-4 text-[14px]">
      <p className="text-muted">{CLEAR_JOB.limit}</p>
      <p className="mt-2 text-navy"><strong>Bước tiếp theo:</strong> {CLEAR_JOB.action}</p>
    </div>
    <details className="result-disclosure mt-4">
      <summary className="cursor-pointer text-[14px] text-muted">Chi tiết kiểm tra</summary>
      <p className="mt-2 text-[14px] text-muted">Điểm cảnh báo theo tiêu chí: {index}/100. {card?.index_note_vi}</p>
      {card?.criteria && <ul className="mt-2 space-y-1 text-[13px] text-muted">
        {card.criteria.map(item => <li key={item.code}>{item.status === 'HIT' ? 'Ghi nhận' : 'Không khớp tiêu chí'}: {item.code === 'OFFICIAL_CHANNEL' ? 'Tên doanh nghiệp có trong danh mục kênh chính thức; chưa xác minh bài đăng' : item.label_vi}</li>)}
      </ul>}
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
            <SourceLink className="text-navy underline underline-offset-2" url={source.url}>{source.title}</SourceLink>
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
