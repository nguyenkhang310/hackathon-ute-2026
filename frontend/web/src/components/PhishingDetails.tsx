import type { PhishingDetails as Details } from '../lib/types'
import I from './icons'
import UrlFindings from './UrlFindings'

const percent = (value: number) => new Intl.NumberFormat('vi-VN', {
  style: 'percent', maximumFractionDigits: 1,
}).format(value)

const TI_LABEL: Record<Details['threat_intelligence']['status'], string> = {
  MATCH: 'Có trong nguồn cảnh báo',
  NO_MATCH: 'Chưa tìm thấy trong nguồn cảnh báo',
  UNAVAILABLE: 'Chưa tra cứu được',
  SKIPPED_SENSITIVE: 'Không gửi URL có thông tin nhạy cảm',
  NOT_CONFIGURED: 'Chưa cấu hình dịch vụ tra cứu',
}

const STAGE_LABEL: Record<Details['stages'][number]['name'], string> = {
  rules: 'Quy tắc kỹ thuật', ml: 'Mô hình ML', threat_intelligence: 'Nguồn cảnh báo', gemini: 'Gemini giải thích',
}

function stageLabel(status: string) {
  const labels: Record<string, string> = {
    ok: 'Đã chạy', succeeded: 'Đã chạy', SUCCEEDED: 'Đã chạy',
    partial: 'Một phần', PARTIAL: 'Một phần',
    unavailable: 'Chưa khả dụng', UNAVAILABLE: 'Chưa khả dụng',
    invalid: 'Đầu vào không hợp lệ', disabled: 'Chưa bật', skipped: 'Bỏ qua', SKIPPED: 'Bỏ qua',
    MATCH: 'Có cảnh báo', NO_MATCH: 'Chưa thấy cảnh báo',
    NOT_CONFIGURED: 'Chưa cấu hình', SKIPPED_SENSITIVE: 'Đã giữ riêng tư',
  }
  return labels[status] ?? 'Xem ghi chú'
}

/** Show evidence received from the backend. Risk fusion stays entirely on the server. */
export default function PhishingDetails({ details }: { details: Details }) {
  const { ml, rules, threat_intelligence: ti } = details
  const hasEstimate = ml.status === 'ok' && ml.probability_phishing !== null
  const checkedAt = ti.checked_at ? new Date(ti.checked_at) : null

  return (
    <section className="mt-6" aria-label="Chi tiết kiểm tra liên kết">
      {details.url_findings && details.url_findings.length > 0 && <UrlFindings findings={details.url_findings} />}
      <h3 className="eyebrow mb-2.5 px-1">Các nguồn bằng chứng</h3>
      <div className="grid gap-3 lg:grid-cols-3">
        <div className="min-w-0 rounded-[14px] border border-line bg-white p-4">
          <h4 className="text-[15px] font-medium text-ink">Mô hình ML chạy local</h4>
          {hasEstimate ? (
            <>
              <p className="mt-3 text-[29px] font-medium leading-none text-navy">
                {percent(ml.probability_phishing!)}
              </p>
              <p className="mt-2 text-[13px] leading-relaxed text-muted">Ước lượng của mô hình (chưa hiệu chuẩn)</p>
              <div className="mt-3 h-2 overflow-hidden rounded-full bg-hover" aria-hidden="true">
                <div className="h-full rounded-full bg-navy" style={{ width: `${ml.probability_phishing! * 100}%` }} />
              </div>
              <p className="mt-3 text-[14px] text-ink">
                {ml.predicted_phishing === null ? 'Chưa có phân loại từ mô hình.' : ml.predicted_phishing ? 'Mô hình nghi ngờ phishing.' : 'Mô hình chưa phát hiện phishing.'}
              </p>
              {ml.threshold !== null && <p className="mt-1 text-[12.5px] text-muted">Ngưỡng phân loại: {percent(ml.threshold)}</p>}
            </>
          ) : (
            <p className="mt-3 text-[14px] leading-relaxed text-muted">
              {ml.status === 'invalid' ? 'URL chưa phù hợp để mô hình phân tích.' : 'Chưa có kết quả mô hình. Các nguồn bằng chứng khác được hiển thị riêng.'}
            </p>
          )}
          {ml.model_id && <p className="mt-3 break-words text-[12px] text-muted">Model: {ml.model_id}</p>}
          <p className="mt-2 text-[12.5px] leading-relaxed text-muted">Model thử nghiệm trên PhiUSIIL 2024; dữ liệu huấn luyện có thể khác URL thực tế.</p>
        </div>

        <div className="min-w-0 rounded-[14px] border border-line bg-white p-4">
          <h4 className="text-[15px] font-medium text-ink">Quy tắc kỹ thuật</h4>
          <p className="mt-3 text-[29px] font-medium leading-none text-navy">{rules.status === 'unavailable' ? '—' : rules.signal_count}</p>
          <p className="mt-2 text-[13px] text-muted">Dấu hiệu được backend ghi nhận</p>
          <p className="mt-3 text-[14px] leading-relaxed text-ink">
            {rules.status === 'unavailable' ? 'Chưa chạy được kiểm tra quy tắc.' : rules.status === 'partial' ? 'Chỉ kiểm tra được một phần URL.' : rules.signal_count ? 'Xem dấu hiệu cụ thể trong phần bằng chứng phía trên.' : 'Chưa thấy dấu hiệu thuộc bộ quy tắc hiện tại.'}
          </p>
          <p className="mt-2 text-[12.5px] leading-relaxed text-muted">Không có dấu hiệu không đồng nghĩa liên kết an toàn.</p>
        </div>

        <div className="min-w-0 rounded-[14px] border border-line bg-white p-4">
          <h4 className="text-[15px] font-medium text-ink">Threat Intelligence</h4>
          <p className={`mt-3 text-[15px] font-medium leading-relaxed ${ti.status === 'MATCH' ? 'text-danger-ink' : 'text-navy'}`}>
            {TI_LABEL[ti.status]}
          </p>
          {ti.provider && <p className="mt-2 text-[13px] text-muted">Nguồn: {ti.provider}</p>}
          {ti.threat_types.length > 0 && <p className="mt-2 break-words text-[13px] text-ink">Loại cảnh báo: {ti.threat_types.join(', ')}</p>}
          {checkedAt && !Number.isNaN(checkedAt.getTime()) && <p className="mt-2 text-[12px] text-muted">Tra cứu lúc {checkedAt.toLocaleString('vi-VN')}</p>}
          <p className="mt-3 text-[12.5px] leading-relaxed text-muted">Đối chiếu mối đe dọa đã được ghi nhận. Chưa có trong danh sách không có nghĩa là an toàn.</p>
          {ti.limitations_vi.map((line, i) => <p key={i} className="mt-2 text-[12.5px] leading-relaxed text-muted">{line}</p>)}
        </div>
      </div>

      <p className="mt-2 px-1 text-[12.5px] leading-relaxed text-muted">
        Ước lượng ML không phải điểm rủi ro cuối cùng. Với nhiều URL, hiển thị ước lượng cao nhất; kết luận phía trên do backend tổng hợp.
      </p>

      {details.stages.length > 0 && (
        <details className="mt-3 rounded-[14px] border border-line bg-white">
          <summary className="flex min-h-12 cursor-pointer items-center justify-between gap-3 px-4 text-[14px] font-medium text-ink">
            Trạng thái từng bước
            <I.ChevronDown className="chev size-3 text-muted transition-transform duration-300" />
          </summary>
          <ul className="space-y-3 px-4 pb-4">
            {details.stages.map((stage, i) => (
              <li key={`${stage.name}-${i}`} className="text-[13px] leading-relaxed">
                <p className="font-medium text-ink">{STAGE_LABEL[stage.name]} · {stageLabel(stage.status)}</p>
                {stage.detail_vi && <p className="mt-0.5 text-muted">{stage.detail_vi}</p>}
              </li>
            ))}
          </ul>
        </details>
      )}

      {details.explanation_vi && (
        <div className="mt-3 rounded-[14px] bg-info-bg p-4">
          <h4 className="text-[14px] font-medium text-navy">Gemini giải thích bằng chứng</h4>
          <p className="mt-2 whitespace-pre-line text-[14px] leading-relaxed text-ink">{details.explanation_vi}</p>
          <p className="mt-2 text-[12.5px] text-muted">Phần giải thích không thay đổi mức cảnh báo do backend quyết định.</p>
        </div>
      )}
    </section>
  )
}
