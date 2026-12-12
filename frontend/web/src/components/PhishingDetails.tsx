import { useId, useState } from 'react'
import type { PhishingDetails as Details, ModelEvaluation } from '../lib/types'
import I from './icons'
import UrlFindings from './UrlFindings'
import { RedirectCheck, UrlRelations } from './InvestigationEvidence'

const percent = (n: number) => new Intl.NumberFormat('vi-VN', { style: 'percent', maximumFractionDigits: 1 }).format(n)
const number = (n: number) => n.toLocaleString('vi-VN')
const TI_LABEL: Record<Details['threat_intelligence']['status'], string> = {
  MATCH: 'Có trong nguồn cảnh báo', NO_MATCH: 'Chưa thấy trong nguồn cảnh báo', UNAVAILABLE: 'Chưa tra cứu được',
  SKIPPED_SENSITIVE: 'Giữ riêng tư URL', NOT_CONFIGURED: 'Chưa cấu hình dịch vụ tra cứu',
}
const STAGE_LABEL = { rules: 'Quy tắc', ml: 'Model local', threat_intelligence: 'Nguồn cảnh báo', gemini: 'Gemini' }

function Evaluation({ report }: { report: ModelEvaluation }) {
  const matrixId = useId()
  const [selected, setSelected] = useState(Math.max(0, report.methods.findIndex(m => m.name === 'Random Forest')))
  const method = report.methods[selected]
  const [[tn, fp], [fn, tp]] = method.matrix
  return <div className="mt-4" data-benchmark>
    <h4 className="font-medium text-navy">Benchmark thăm dò · {report.dataset}</h4>
    <p className="mt-1 text-[12px] text-muted">{number(report.test_urls)} URL · {number(report.unseen_domains)} domain chưa gặp · Test đã dùng lại sau audit</p>
    <div className="mt-3 overflow-x-auto"><table className="benchmark-table">
      <caption className="sr-only">So sánh bộ phân loại URL, nhãn dương là phishing</caption>
      <thead><tr><th>Phương pháp</th><th>Precision</th><th>Recall</th><th>F1</th><th>p95 CPU</th></tr></thead>
      <tbody>{report.methods.map(m => <tr key={m.name}><th>{m.name}</th><td>{percent(m.precision)}</td><td>{percent(m.recall)}</td><td>{percent(m.f1)}</td><td>{m.p95_ms === null ? 'Chưa đo' : `${m.p95_ms.toFixed(2)} ms`}</td></tr>)}</tbody>
    </table></div>
    <div className="mt-4 flex flex-wrap items-center gap-2"><label htmlFor={matrixId} className="text-[13px] font-medium">Ma trận dự đoán</label>
      <select id={matrixId} value={selected} onChange={e => setSelected(Number(e.target.value))} className="rounded-lg border border-line bg-white px-2 py-1 text-[13px]">
        {report.methods.map((m, i) => <option key={m.name} value={i}>{m.name}</option>)}
      </select></div>
    <div className="mt-2 overflow-x-auto"><table className="benchmark-table confusion-table"><caption className="sr-only">Hàng là thực tế; cột là dự đoán; dương là phishing</caption>
      <thead><tr><th>Thực tế ↓ / Dự đoán →</th><th>Hợp lệ</th><th>Phishing</th></tr></thead>
      <tbody><tr><th>Hợp lệ</th><td className="matrix-correct"><strong>TN {number(tn)}</strong><small>Đúng: hợp lệ</small></td><td className="matrix-error"><strong>FP {number(fp)}</strong><small>Báo nhầm</small></td></tr>
        <tr><th>Phishing</th><td className="matrix-error"><strong>FN {number(fn)}</strong><small>Bỏ sót</small></td><td className="matrix-correct"><strong>TP {number(tp)}</strong><small>Đúng: phishing</small></td></tr></tbody>
    </table></div>
    <ul className="mt-3 space-y-1 text-[12px] leading-relaxed text-muted">{report.limitations_vi.map(line => <li key={line}>• {line}</li>)}</ul>
    <details className="mt-3 text-[12px] text-muted"><summary className="cursor-pointer">{report.feature_names.length} đặc trưng hostname</summary><p className="mt-2 break-words">{report.feature_names.join(', ')}</p></details>
  </div>
}

export default function PhishingDetails({ details }: { details: Details }) {
  const { ml, rules, threat_intelligence: ti } = details
  const hasEstimate = ml.status === 'ok' && ml.probability_phishing !== null
  return <section className="mt-5" aria-label="Chi tiết kiểm tra liên kết">
    {!!details.url_findings?.length && <UrlFindings findings={details.url_findings} />}
    {details.graph && details.graph.nodes.length > 1 && <details className="mt-3 rounded-[14px] border border-line p-4"><summary className="cursor-pointer text-[14px] font-medium">Quan hệ giữa các URL</summary><UrlRelations graph={details.graph} /></details>}
    {details.url_findings?.[0] && <RedirectCheck origin={details.url_findings[0].display_url} />}
    <div className="phishing-evidence-summary">
      <div><span>Model ML chạy local</span><strong>{hasEstimate ? percent(ml.probability_phishing!) : 'Chưa có kết quả mô hình'}</strong><small>{hasEstimate ? 'Ước lượng chưa hiệu chuẩn' : 'Vẫn giữ bằng chứng từ quy tắc'}</small></div>
      <div><span>Quy tắc</span><strong>{rules.status === 'unavailable' ? 'Chưa chạy được' : `${rules.signal_count} dấu hiệu`}</strong><small>{rules.status === 'partial' ? 'Chỉ kiểm tra được một phần' : 'Đối chiếu ngay trên URL'}</small></div>
      <div><span>Nguồn cảnh báo</span><strong className={ti.status === 'MATCH' ? 'text-danger-ink' : ''}>{TI_LABEL[ti.status]}</strong><small>Không có trong danh sách ≠ an toàn</small></div>
    </div>
    {details.explanation_vi && <p className="mt-3 rounded-xl bg-info-bg px-4 py-3 text-[14px] leading-relaxed"><span className="font-medium text-navy">Giải thích: </span>{details.explanation_vi}</p>}
    <details className="model-details mt-3 rounded-[14px] border border-line bg-white" data-model-details>
      <summary className="flex min-h-12 cursor-pointer items-center justify-between gap-3 px-4 text-[14px] font-medium text-ink">Chi tiết mô hình<I.ChevronDown className="chev size-3 text-muted transition-transform duration-300" /></summary>
      <div className="px-4 pb-4 text-[13px]">
        <p className="text-muted">Ước lượng ML không phải điểm rủi ro cuối cùng. Khi có nhiều URL, hiển thị ước lượng cao nhất.</p>
        {ml.model_id && <p className="mt-2 break-all">Model: {ml.model_id}</p>}
        {hasEstimate && ml.threshold !== null && <p className="mt-1">Ngưỡng phân loại: {percent(ml.threshold)} · {ml.predicted_phishing ? 'Nghi phishing' : 'Chưa phát hiện phishing'}</p>}
        {details.evaluation ? <Evaluation report={details.evaluation} /> : <p className="mt-3 text-muted">Chưa có benchmark khớp model đang chạy.</p>}
        <div className="mt-4 border-t border-line pt-3"><p className="font-medium">Nguồn và trạng thái</p><p className="mt-1 text-muted">{ti.provider ?? 'Chưa có nguồn'} · {TI_LABEL[ti.status]}</p>
          {ti.threat_types.length > 0 && <p>{ti.threat_types.join(', ')}</p>}
          <ul className="mt-2 space-y-1 text-muted">{details.stages.map(s => <li key={s.name}>{STAGE_LABEL[s.name]}: {s.detail_vi} ({s.status})</li>)}</ul>
        </div>
      </div>
    </details>
  </section>
}
