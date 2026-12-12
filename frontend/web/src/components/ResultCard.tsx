import { Fragment, type ReactNode, type Ref } from 'react'
import type { SelectedFile } from '../lib/files'
import { MODULE_STATUS_LABEL, RISK, moduleLabel } from '../lib/labels'
import type { ScreenConfig } from '../lib/screens'
import type { AnalyzeResponse, Evidence } from '../lib/types'
import { scamCatalog, scamExplanation } from '../lib/scamExplanation'
import { CLEAR_JOB, clearJobFindings, clearJobObservation, jobHeadline } from '../lib/jobScore'
import ScamExplanation from './ScamExplanation'
import I from './icons'
import PhishingDetails from './PhishingDetails'
import JobDetails from './JobDetails'

interface Props {
  ref?: Ref<HTMLElement>
  response: AnalyzeResponse
  screen: ScreenConfig
  file: SelectedFile | null
  embedded?: boolean
  onReset?: () => void
  onEdit?: () => void
  onPasteJobContent?: () => void
  onCopy: (text: string) => void
  onViewImage: (f: SelectedFile) => void
}

const escapeRe = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

const receiptFields = {
  amount: 'Số tiền', transaction_reference: 'Mã giao dịch', account: 'Tài khoản',
  timestamp: 'Thời gian', bank: 'Ngân hàng', merchant: 'Đơn vị bán',
  tax_code: 'Mã số thuế', invoice_reference: 'Số hóa đơn',
}

function Highlighted({ text, terms = [] }: { text: string; terms?: string[] }) {
  if (!terms.length) return <>{text}</>
  const parts = text.split(new RegExp(`(${terms.map(escapeRe).join('|')})`, 'gi'))
  const lower = terms.map((t) => t.toLowerCase())
  return (
    <>
      {parts.map((part, i) =>
        lower.includes(part.toLowerCase()) ? (
          <mark key={i} className="evidence">
            {part}
          </mark>
        ) : (
          <Fragment key={i}>{part}</Fragment>
        ),
      )}
    </>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="mt-6">
      <h3 className="eyebrow mb-2.5 px-1">{title}</h3>
      {children}
    </div>
  )
}

function visibleResultReasons(r: AnalyzeResponse, screen: ScreenConfig): string[] {
  if (screen.id === 'job' && r.job_details?.risk_index === 0 && r.signals.length > 0) {
    return [...new Set(r.signals.map(signal => signal.message_vi))].slice(0, 3)
  }
  return r.reasons_vi.slice(0, 3)
}

function summarize(r: AnalyzeResponse, screen: ScreenConfig) {
  const clearJob = screen.id === 'job' && clearJobObservation(r)
  const warn = r.risk_level === 'SUSPICIOUS' || r.risk_level === 'DANGEROUS'
  const verdict = clearJob ? CLEAR_JOB.title : jobHeadline(r)?.label ?? (r.receipt_assessment && r.risk_level === 'UNKNOWN'
    ? 'Chứng từ cần đối chiếu' : RISK[r.risk_level].label)
  const lines = [`ShipCODE SENTINAL · ${screen.nav}`, `Kết quả: ${verdict}`]
  if (r.status === 'PARTIAL' && !clearJob) lines.push('Lưu ý: Một phần nội dung chưa được kiểm tra.')
  if (r.receipt_assessment) lines.push('Chứng từ: chưa xác minh tiền vào hoặc tính xác thực của ảnh.')
  if (clearJob) {
    const findings = clearJobFindings(r)
    if (findings.present.length) lines.push('', 'Thông tin có trong tin:', ...findings.present.map(x => `• ${x}`))
    if (findings.missing.length) lines.push('', 'Thông tin chưa thấy:', ...findings.missing.map(x => `• ${x}`))
    if (findings.supporting.length) lines.push('', 'Điểm hỗ trợ đối chiếu:', ...findings.supporting.map(x => `• ${x.label}${x.evidence ? `: ${x.evidence}` : ''}`))
    if (findings.notSeen.length) lines.push('', 'Dấu hiệu chưa thấy trong phần đã đọc:', ...findings.notSeen.map(x => `• ${x}`))
    if (findings.wage) lines.push('', `Phân tích lương: ${findings.wage.explanation_vi}`)
    lines.push('', CLEAR_JOB.limit, `Bước tiếp theo: ${CLEAR_JOB.action}`)
  } else {
    const reasons = visibleResultReasons(r, screen)
    if (reasons.length) lines.push('', warn ? 'Điểm đáng ngờ:' : 'Nhận xét:', ...reasons.map((x) => `• ${x}`))
    if (r.recommendations_vi.length) lines.push('', 'Nên làm gì:', ...r.recommendations_vi.slice(0, 3).map((x) => `• ${x}`))
  }
  const { urls, phones_masked, bank_accounts_masked } = r.entities
  if (urls.length || phones_masked.length || bank_accounts_masked.length) lines.push('')
  if (urls.length) lines.push(`Tên miền: ${urls.join(', ')}`)
  if (phones_masked.length) lines.push(`Số điện thoại: ${phones_masked.join(', ')}`)
  if (bank_accounts_masked.length) lines.push(`Số tài khoản: ${bank_accounts_masked.join(', ')}`)
  const reference = scamExplanation(r.signals)
  const sources = [...new Map(reference.findings.flatMap(f => f.sources).map(s => [s.url, s])).values()]
  if (sources.length) lines.push('', `Nguồn đối chiếu (${scamCatalog.version}, hướng dẫn tham khảo):`,
    ...sources.map(s => `• ${s.publisher}: ${s.url}`))
  return lines.join('\n')
}

export default function ResultCard({ ref, response: r, screen, file, embedded, onReset, onEdit, onPasteJobContent, onCopy, onViewImage }: Props) {
  const clearJob = screen.id === 'job' && clearJobObservation(r)
  const job = jobHeadline(r)
  const otherSignals = r.signals.some(s => s.module !== 'job_scam')
  const compactJob = screen.id === 'job' && !!r.job_details?.information_gap && !otherSignals
  const tone = job?.tone ?? RISK[r.risk_level]
  const Icon = tone.icon
  const warn = r.risk_level === 'SUSPICIOUS' || r.risk_level === 'DANGEROUS'
  const unanalyzed = r.analysis_mode === 'MOCK' && r.modules_run.length === 0
  const headingId = `${screen.id}-result-title${embedded ? '-sheet' : ''}`

  const seen = new Set<string>()
  const evidence = r.signals
    .flatMap((s) => s.evidence)
    .filter((e: Evidence) => {
      const key = e.kind === 'file' ? `file:${e.caption}` : e.text
      if (seen.has(key)) return false
      seen.add(key)
      return true
    })
    .slice(0, 3)

  const reasons = visibleResultReasons(r, screen)
  const jobBasis = r.job_details?.criteria?.filter(c => c.status === 'HIT' && c.evidence && c.basis.length).slice(0, 3) ?? []
  const explanation = scamExplanation(r.signals)
  const hasExplanation = explanation.findings.length > 0
  const onlyPhishing = r.modules_run.length === 1 && r.modules_run[0] === 'phishing' && !!r.phishing_details
  const showEvidence = !compactJob && !onlyPhishing && (!hasExplanation || r.signals.some(s => s.module !== 'scam_assistant'))
  const visibleReasons = clearJob ? [] : showEvidence ? reasons : !compactJob && !onlyPhishing && r.status === 'PARTIAL' ? reasons.slice(-1) : []
  const recs = clearJob ? [] : r.recommendations_vi.slice(0, onlyPhishing ? 1 : 3)
  const statuses = r.module_statuses.length
    ? r.module_statuses
    : r.modules_run.map((module) => ({ module, status: 'OK' as const, error_code: null }))

  const note =
    screen.id === 'voice'
      ? 'Thử nghiệm âm thanh; chưa kết luận giọng thật hay giả.'
      : r.risk_level === 'SAFE'
        ? 'Luôn xác minh trước khi cung cấp thông tin.'
        : null

  const copy = () => onCopy(summarize(r, screen))

  return (
    <section
      ref={ref}
      tabIndex={-1}
      aria-labelledby={headingId}
      className={`scroll-mt-24 outline-none ${embedded ? '' : 'analysis-result rise-in mt-7 focus-visible:ring-2 focus-visible:ring-navy/40'}`}
    >
      <div className={`result-heading flex items-center gap-3.5 px-1 py-4 ${tone.title}`}>
        <span className="grid size-10 shrink-0 place-items-center rounded-full bg-white">
          <Icon className={`size-[22px] ${tone.iconColor}`} />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-[14px] font-medium text-muted">Kết quả{r.analysis_mode === 'MOCK' ? ' · Ví dụ có sẵn' : ''}</p>
          <h2 id={headingId} className={`text-[20px] leading-snug font-medium sm:text-[22px] ${tone.title}`}>
            {clearJob ? CLEAR_JOB.title
              : compactJob && r.risk_level === 'UNKNOWN'
              ? r.job_details?.read_method === 'UNREADABLE' ? 'Chưa đọc được bài' : 'Cần xác minh nhà tuyển dụng'
              : compactJob ? RISK[r.risk_level].label
              : job?.label ?? (r.receipt_assessment && r.risk_level === 'UNKNOWN' ? 'Chứng từ cần đối chiếu' : tone.label)}
          </h2>
          {job && !compactJob && !clearJob && <p className="text-[13px] text-muted">{job.note}</p>}
        </div>
        <button type="button" onClick={copy} className="btn btn-glass hidden sm:inline-flex">
          <I.DocOnDoc className="size-4" />
          Sao chép kết quả
        </button>
      </div>

      <div className="result-body pb-2">
        {r.status === 'PARTIAL' && !compactJob && !onlyPhishing && !clearJob && (
          <p className="mt-3 flex items-center gap-2.5 rounded-2xl bg-warn-bg px-4 py-3 text-[15px] font-medium text-warn-ink">
            <I.ExclamationmarkTriangleFill className="size-4 shrink-0 text-amber" />
            Một phần nội dung chưa được kiểm tra.
          </p>
        )}
        {unanalyzed && (
          <p className="mt-3 flex items-center gap-2.5 rounded-2xl bg-info-bg px-4 py-3 text-[15px] font-medium text-navy">
            <I.InfoCircleFill className="size-4 shrink-0 text-sky" />
            Chưa kết nối dịch vụ phân tích.
          </p>
        )}

        {r.voice_assessment && <div className={`mt-4 rounded-[14px] border p-4 text-[14px] ${r.voice_assessment.pilot_detection?.decision === 'SPOOF_LIKE' ? 'border-amber-300 bg-amber-50' : 'border-line bg-white'}`}>
          <h3 className="font-medium text-navy">Phân tích âm thanh thử nghiệm · {r.voice_assessment.model}</h3>
          <p className="mt-2 font-medium">{r.voice_assessment.pilot_detection
            ? r.voice_assessment.pilot_detection.decision === 'SPOOF_LIKE'
              ? 'Có dấu hiệu giọng tổng hợp theo ngưỡng pilot.'
              : 'Chưa thấy dấu hiệu giọng tổng hợp theo ngưỡng pilot.'
            : r.voice_assessment.status === 'SCORED_UNVALIDATED' ? 'Đã có điểm thử nghiệm; cần xác minh độc lập.' : 'Chưa đủ điều kiện chạy model âm thanh.'}</p>
          <p className="mt-1 text-[13px] text-muted">{r.voice_assessment.pilot_detection
            ? `Đã xét ${r.voice_assessment.pilot_detection.analyzed_seconds.toFixed(2)} giây đầu. Kết quả pilot, không xác nhận giọng thật hay danh tính.`
            : 'Chưa được xác nhận cho sử dụng thực tế trên tiếng Việt; không xác nhận danh tính người nói.'}</p>
          <details className="mt-2 text-[12px] text-muted"><summary className="cursor-pointer">Chi tiết âm thanh</summary>
            {r.voice_assessment.error_code && <p className="mt-2">Trạng thái: {r.voice_assessment.error_code}</p>}
            <p>{r.voice_assessment.duration_seconds.toFixed(1)} giây · {r.voice_assessment.elapsed_seconds.toFixed(2)} giây xử lý</p>
            {r.voice_assessment.acoustic_summary && <p>Chênh điểm thô spoof − bonafide: {r.voice_assessment.acoustic_summary.spoof_margin.toFixed(3)} (không phải xác suất).</p>}
            {r.voice_assessment.pilot_detection && <p>Điểm thô {r.voice_assessment.pilot_detection.score.toFixed(3)} · ngưỡng {r.voice_assessment.pilot_detection.threshold.toFixed(3)}. Điểm cao hơn ngưỡng nghiêng về giọng tổng hợp; không phải xác suất.</p>}
            {r.voice_assessment.limitations_vi.map(line => <p key={line} className="mt-1">{line}</p>)}
          </details>
        </div>}
        {r.receipt_assessment && <div className="evidence-row mt-4 text-[15px]">
          <h3 className="font-medium text-warn-ink">{r.receipt_assessment.document_type === 'invoice' ? 'Hóa đơn' : 'Biên lai chuyển tiền'} · Cần đối chiếu</h3>
          <p className="mt-1 text-ink">{r.receipt_assessment.document_type === 'invoice'
            ? 'Chưa xác minh hóa đơn với đơn vị phát hành.'
            : 'Ảnh biên lai chưa chứng minh tiền đã vào.'}</p>
          <details className="mt-2 text-[13px] text-muted">
            <summary className="cursor-pointer">Đã đọc được gì?</summary>
            <p className="mt-2">Nhãn thông tin: {r.receipt_assessment.observed_fields.map(f => receiptFields[f]).join(' · ')}.</p>
            {!r.receipt_assessment.extraction_complete && <p className="mt-1">Nội dung còn thiếu hoặc chưa đọc rõ.</p>}
            <p className="mt-1">Tự kiểm tra giao dịch trong app ngân hàng; hóa đơn cần đối chiếu đơn vị phát hành. Chưa xác minh ảnh có bị chỉnh sửa.</p>
          </details>
        </div>}
        {hasExplanation && <ScamExplanation explanation={explanation} />}
        {visibleReasons.length > 0 && (
          <Section title={warn ? 'Điểm đáng ngờ' : 'Nhận xét'}>
            <ul className="result-rows">
              {visibleReasons.map((x) => (
                <li key={x} className="flex items-start gap-3 border-b border-line px-4 py-3 text-[17px] text-ink last:border-0">
                  {warn ? (
                    <I.ExclamationmarkTriangleFill className={`mt-1 size-4 shrink-0 ${tone.iconColor}`} />
                  ) : (
                    <I.InfoCircleFill className="mt-1 size-4 shrink-0 text-muted" />
                  )}
                  {x}
                </li>
              ))}
            </ul>
          </Section>
        )}

        {showEvidence && evidence.length > 0 && (
          <Section title="Bằng chứng">
            <div className="space-y-2">
              {evidence.map((ev, i) =>
                ev.kind === 'file' ? (
                  <div key={i} className="flex items-center gap-3 rounded-[14px] bg-white p-2.5 pr-4 border border-line">
                    {file && file.file.type.startsWith('image/') ? (
                      <button
                        type="button"
                        onClick={() => onViewImage(file)}
                        aria-label={`Xem ảnh lớn: ${file.file.name}`}
                        className="size-16 shrink-0 overflow-hidden rounded-[14px] bg-white border border-line"
                      >
                        <img src={file.url} alt="" className="size-full object-cover" />
                      </button>
                    ) : (
                      <span className="grid size-16 shrink-0 place-items-center rounded-[14px] bg-hover text-navy">
                        <I.PhotoFill className="size-6" />
                      </span>
                    )}
                    <div className="min-w-0">
                      <p className="text-[16px] text-ink">{ev.caption}</p>
                      {file && <p className="truncate text-[14px] text-muted">{file.file.name}</p>}
                    </div>
                  </div>
                ) : (
                  <blockquote
                    key={i}
                    className={`evidence-quote leading-relaxed break-words text-ink ${
                      ev.kind === 'url' ? 'font-mono text-[16px]' : 'text-[17px]'
                    }`}
                  >
                    <Highlighted text={ev.text} terms={ev.highlight} />
                  </blockquote>
                ),
              )}
            </div>
          </Section>
        )}

        {(compactJob || clearJob) && <JobDetails response={r} onPaste={onPasteJobContent} />}

        {screen.id === 'link' && !r.phishing_details?.url_findings?.length && r.entities.urls.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-[14px] bg-white px-4 py-3 border border-line">
            <I.Globe className="size-4 text-sky" />
            <span className="text-[15px] font-medium text-muted">Tên miền</span>
            <span className="font-mono text-[16px] break-all text-ink">{r.entities.urls.join(', ')}</span>
          </div>
        )}

        {r.phishing_details && (compactJob ? (
          <details className="result-disclosure mt-4">
            <summary className="cursor-pointer text-[16px] font-medium">Kiểm tra liên kết · {r.phishing_details.rules.signal_count} dấu hiệu</summary>
            <PhishingDetails details={r.phishing_details} />
          </details>
        ) : <PhishingDetails details={r.phishing_details} />)}

        {!compactJob && jobBasis.length > 0 && (
          <Section title="Nguồn đối chiếu">
            <ul className="space-y-2 text-[15px]">
              {jobBasis.map(criterion => (
                <li key={criterion.code} className="rounded-[14px] border border-line px-4 py-3">
                  <p className="font-medium text-ink">{criterion.label_vi}</p>
                  <ul className="mt-1 space-y-1">
                    {criterion.basis.map(source => (
                      <li key={source.url}>
                        <a className="text-navy underline underline-offset-2" href={source.url} target="_blank" rel="noreferrer">{source.title}</a>
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          </Section>
        )}

        {!compactJob && recs.length > 0 && (
          <Section title="Nên làm gì">
            <ol className="space-y-1">
              {recs.map((x, i) => (
                <li key={x} className="flex items-start gap-3 border-t border-line py-3 text-[16px] text-ink">
                  <span className="grid size-6 shrink-0 place-items-center rounded-full bg-hover text-[14px] font-medium text-subtle">
                    {i + 1}
                  </span>
                  <span>{x}</span>
                </li>
              ))}
            </ol>
          </Section>
        )}

        <div className="result-disclosure mt-5">
          {r.transcript_masked_vi && (
            <details className="border-b border-line">
              <summary className="flex min-h-12 cursor-pointer items-center justify-between gap-3 px-4 text-[16px] font-medium text-ink">
                Nội dung ghi âm
                <I.ChevronDown className="chev size-3 text-muted transition-transform duration-300" />
              </summary>
              <p className="px-4 pb-4 text-[16px] leading-relaxed text-ink">{r.transcript_masked_vi}</p>
            </details>
          )}
          <details>
            <summary className="flex min-h-12 cursor-pointer items-center justify-between gap-3 px-4 text-[16px] font-medium text-ink">
              Xem chi tiết
              <I.ChevronDown className="chev size-3 text-muted transition-transform duration-300" />
            </summary>
            <div className="grid gap-5 px-4 pb-4 sm:grid-cols-2">
              <div>
                <h4 className="eyebrow mb-2">Phần đã chạy</h4>
                {statuses.length ? (
                  <ul className="space-y-1.5">
                    {statuses.map((m) => (
                      <li key={m.module} className="flex items-center gap-2 text-[15px] text-ink">
                        {m.status === 'OK' ? (
                          <I.CheckmarkCircleFill className="size-4 shrink-0 text-sky" />
                        ) : (
                          <I.ExclamationmarkTriangleFill className="size-4 shrink-0 text-amber" />
                        )}
                        {moduleLabel(m.module)}
                        <span className="text-muted">· {MODULE_STATUS_LABEL[m.status]}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-[15px] text-muted">Chưa có phần nào được phân tích.</p>
                )}
              </div>
              <div>
                <h4 className="eyebrow mb-2">Giới hạn</h4>
                <ul className="space-y-1.5">
                  {r.limitations_vi.map((l) => (
                    <li key={l} className="text-[15px] text-ink">
                      {l}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </details>
        </div>

        <div className="mt-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <p className="text-[15px] text-muted">{note}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={copy} className="btn btn-glass sm:hidden">
              <I.DocOnDoc className="size-4" />
              Sao chép kết quả
            </button>
            {r.risk_level === 'UNKNOWN' && onEdit && (
              <button type="button" onClick={onEdit} className="btn btn-glass">
                <I.Pencil className="size-4" />
                Sửa và gửi lại
              </button>
            )}
            {onReset && (
              <button type="button" onClick={onReset} className="btn btn-glass">
                <I.ArrowCounterclockwise className="size-4" />
                Kiểm tra nội dung khác
              </button>
            )}
          </div>
        </div>
      </div>
    </section>
  )
}
