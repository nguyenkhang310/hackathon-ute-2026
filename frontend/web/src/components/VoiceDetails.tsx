import type { AnalyzeResponse } from '../lib/types'
import { RISK } from '../lib/labels'
import I from './icons'

const audioErrors: Record<string, string> = {
  SILENT_OR_TOO_QUIET: 'Bản ghi im lặng hoặc quá nhỏ',
  AUDIO_TOO_SHORT: 'Bản ghi quá ngắn',
  AUDIO_CLIPPED: 'Bản ghi bị rè hoặc vỡ tiếng',
  MODEL_ENV_UNAVAILABLE: 'Chưa thể kiểm tra giọng nói',
  MODEL_NOT_READY: 'Chưa thể kiểm tra giọng nói',
  INFERENCE_TIMEOUT: 'Phân tích âm thanh quá thời gian',
}

export function hasVoiceContentResult(r: AnalyzeResponse): boolean {
  return Boolean(r.transcript_masked_vi) || r.modules_run.includes('scam_assistant')
}

export default function VoiceDetails({ response: r, contentRequested = false }: { response: AnalyzeResponse; contentRequested?: boolean }) {
  const voice = r.voice_assessment
  const pilot = voice?.pilot_detection
  const spoof = pilot?.decision === 'SPOOF_LIKE'
  const acousticTitle = pilot
    ? spoof ? 'Có dấu hiệu giả giọng' : 'Chưa thấy dấu hiệu giả giọng'
    : voice?.error_code ? audioErrors[voice.error_code] ?? 'Chưa phân tích được âm thanh'
    : voice?.status === 'SCORED_UNVALIDATED' ? 'Điểm âm thanh cần xác minh' : 'Chưa có kết quả âm thanh'
  const AcousticIcon = spoof ? I.ExclamationmarkTriangleFill : I.Waveform
  // Error reports carry the schema's default model name, not the model that was configured.
  const scored = Boolean(pilot) || voice?.status === 'SCORED_UNVALIDATED'
  const serverSide = Boolean(voice?.error_code?.startsWith('MODEL_') || voice?.error_code === 'INFERENCE_TIMEOUT')
  const transcript = r.transcript_masked_vi
  const hasContent = hasVoiceContentResult(r)
  const contentTone = RISK[r.risk_level]

  return (
    <div className="voice-details mt-3 overflow-hidden rounded-[20px] border border-line bg-white">
      <div className={`border-l-4 p-5 sm:p-6 ${spoof ? 'border-amber bg-warn-bg' : 'border-navy bg-info-bg/50'}`}>
        <div className="flex items-start gap-4">
          <span className={`grid size-12 shrink-0 place-items-center rounded-2xl ${spoof ? 'bg-white/80 text-warn-ink' : 'bg-navy text-white'}`}>
            <AcousticIcon className="size-6" />
          </span>
          <div>
            <h3 className={`max-w-[28ch] text-[21px] font-semibold leading-snug text-balance ${spoof ? 'text-warn-ink' : 'text-navy'}`}>{acousticTitle}</h3>
            <p className="mt-2 text-[14px] leading-relaxed text-muted">{pilot
              ? spoof ? 'Hãy xác minh người gửi trước khi tin lời nhắn.' : 'Chưa thể xác nhận người nói là ai.'
              : serverSide ? 'Mô hình giọng nói trên máy chủ chưa sẵn sàng. Thử lại sau.' : 'Thử lại với bản ghi rõ tiếng, từ 2 đến 60 giây.'}</p>
          </div>
        </div>
      </div>
      {voice && <details className="voice-model-details px-5 text-[13px] text-muted sm:px-6">
          <summary className="flex min-h-13 cursor-pointer items-center justify-between gap-3 font-medium text-navy">
            Chi tiết kết quả<I.ChevronDown className="chev size-4 transition-transform duration-200" />
          </summary>
          <div className="space-y-4 border-t border-line pt-4 pb-5">
            <dl className="grid grid-cols-2 gap-x-4 gap-y-3">
              <div><dt>Mô hình</dt><dd className="mt-1 text-[14px] font-medium text-ink">{scored ? voice.model : 'Chưa chạy'}</dd></div>
              <div><dt>Phạm vi kiểm tra</dt><dd className="mt-1 text-[14px] font-medium text-ink">{pilot ? `${pilot.analyzed_seconds.toFixed(2)} giây đầu` : 'Chưa chấm điểm'}</dd></div>
              {pilot && <>
                <div><dt>Điểm thô</dt><dd className="mt-1 text-lg font-semibold text-navy">{pilot.score.toFixed(3)}</dd></div>
                <div><dt>Ngưỡng điểm</dt><dd className="mt-1 text-lg font-semibold text-navy">{pilot.threshold.toFixed(3)}</dd></div>
              </>}
            </dl>
            {pilot && <p className="leading-relaxed">Điểm ≥ ngưỡng: có dấu hiệu giả giọng. Điểm có thể âm, không phải xác suất hay phần trăm. Ngưỡng được chọn từ bộ dữ liệu pilot.</p>}
            <p className="leading-relaxed">Kết quả có thể sai, nhất là bản ghi bị nén hoặc thu qua điện thoại. Không dùng để xác nhận danh tính.</p>
          </div>
        </details>}
      {hasContent && <div className="border-t border-line p-5 sm:px-6">
        <div className="flex items-start gap-3">
          <I.TextBubbleFill className="mt-0.5 size-5 shrink-0 text-muted" />
          <div className="min-w-0 flex-1">
            <h3 className="text-[14px] font-medium text-muted">Nội dung lời nói</h3>
            <p className={`mt-1 text-[16px] font-medium ${contentTone.title}`}>
              {r.risk_level === 'UNKNOWN' ? 'Chưa đủ căn cứ cảnh báo' : contentTone.label}
            </p>
            {transcript && <details className="mt-2 text-[14px]">
              <summary className="flex min-h-11 cursor-pointer items-center gap-2 text-navy">Đọc lời nói đã nhận dạng<I.ChevronDown className="chev size-4" /></summary>
              <p className="pt-1 leading-relaxed whitespace-pre-wrap text-ink">{transcript}</p>
            </details>}
          </div>
        </div>
      </div>}
      {contentRequested && !hasContent && <p role="status" className="border-t border-line px-5 py-4 text-[14px] leading-relaxed text-muted sm:px-6">
        Chưa phân tích được lời nói. Bạn có thể thử lại sau.
      </p>}
    </div>
  )
}
