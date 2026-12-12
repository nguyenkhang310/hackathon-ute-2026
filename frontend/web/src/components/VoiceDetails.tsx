import type { AnalyzeResponse } from '../lib/types'
import { RISK } from '../lib/labels'
import I from './icons'

const audioErrors: Record<string, string> = {
  SILENT_OR_TOO_QUIET: 'Bản ghi im lặng hoặc quá nhỏ',
  AUDIO_TOO_SHORT: 'Bản ghi quá ngắn',
  AUDIO_CLIPPED: 'Bản ghi bị rè hoặc vỡ tiếng',
  MODEL_ENV_UNAVAILABLE: 'Model chưa sẵn sàng',
  MODEL_NOT_READY: 'Model chưa sẵn sàng',
  INFERENCE_TIMEOUT: 'Phân tích âm thanh quá thời gian',
}

export default function VoiceDetails({ response: r }: { response: AnalyzeResponse }) {
  const voice = r.voice_assessment
  const pilot = voice?.pilot_detection
  const spoof = pilot?.decision === 'SPOOF_LIKE'
  const acousticTitle = pilot
    ? spoof ? 'Có dấu hiệu giọng tổng hợp' : 'Chưa thấy dấu hiệu giọng tổng hợp'
    : voice?.error_code ? audioErrors[voice.error_code] ?? 'Chưa phân tích được âm thanh'
    : voice?.status === 'SCORED_UNVALIDATED' ? 'Điểm âm thanh cần xác minh' : 'Chưa có kết quả âm thanh'
  const AcousticIcon = spoof ? I.ExclamationmarkTriangleFill : I.Waveform
  const transcript = r.transcript_masked_vi
  const contentTone = RISK[r.risk_level]

  return (
    <div className="voice-details mt-3 overflow-hidden rounded-[18px] border border-line bg-white">
      <div className={`p-5 sm:p-6 ${spoof ? 'bg-warn-bg' : 'bg-info-bg/50'}`}>
        <div className="flex items-center gap-2 text-[13px] font-medium text-muted">
          <I.Waveform className="size-4" />
          <span>Âm thanh</span>
          {voice && <span className="ml-auto rounded-full border border-line bg-white px-2.5 py-1 text-[12px] text-navy">{voice.model}</span>}
        </div>
        <div className="mt-3 flex items-start gap-3">
          <AcousticIcon className={`mt-0.5 size-6 shrink-0 ${spoof ? 'text-warn-ink' : 'text-navy'}`} />
          <div>
            <h3 className={`text-[20px] font-medium leading-snug ${spoof ? 'text-warn-ink' : 'text-navy'}`}>{acousticTitle}</h3>
            <p className="mt-2 text-[14px] leading-relaxed text-muted">{pilot
              ? `Đã xét ${pilot.analyzed_seconds.toFixed(2)} giây đầu. Kết quả thử nghiệm, không xác nhận danh tính người nói.`
              : 'Thử bản ghi rõ tiếng, từ 2 đến 60 giây. Kết quả này không xác nhận danh tính người nói.'}</p>
          </div>
        </div>
        {voice && <details className="voice-model-details mt-4 border-t border-navy/10 pt-1 text-[13px] text-muted">
          <summary className="flex min-h-11 cursor-pointer items-center justify-between font-medium text-navy">
            Chi tiết mô hình<I.ChevronDown className="chev size-4" />
          </summary>
          <div className="space-y-2 pb-2">
            <p>Bản ghi {voice.duration_seconds.toFixed(1)} giây · xử lý {voice.elapsed_seconds.toFixed(2)} giây.</p>
            {pilot && <><p>Điểm thô {pilot.score.toFixed(3)} · ngưỡng pilot {pilot.threshold.toFixed(3)}.</p>
              <p>Điểm cao hơn hoặc bằng ngưỡng nghiêng về giọng tổng hợp; không phải xác suất.</p></>}
            {voice.acoustic_summary && <p>Chênh điểm spoof − bonafide: {voice.acoustic_summary.spoof_margin.toFixed(3)}; không phải xác suất.</p>}
            <p>Chưa xác nhận độ tin cậy trên mọi giọng Việt. Giọng ít dấu hiệu tổng hợp vẫn có thể nói nội dung lừa đảo.</p>
            {voice.error_code && <p>Mã trạng thái: {voice.error_code}</p>}
            {voice.limitations_vi.map(line => <p key={line}>{line}</p>)}
          </div>
        </details>}
      </div>
      <div className="border-t border-line p-5 sm:px-6">
        <div className="flex items-start gap-3">
          <I.TextBubbleFill className="mt-0.5 size-5 shrink-0 text-muted" />
          <div className="min-w-0 flex-1">
            <h3 className="text-[14px] font-medium text-muted">Nội dung lời nói</h3>
            <p className={`mt-1 text-[16px] font-medium ${transcript ? contentTone.title : 'text-subtle'}`}>
              {transcript ? contentTone.label : 'Chưa có bản chép lời'}
            </p>
            {transcript ? <details className="mt-2 text-[14px]">
              <summary className="flex min-h-11 cursor-pointer items-center gap-2 text-navy">Đọc lời nói đã nhận dạng<I.ChevronDown className="chev size-4" /></summary>
              <p className="pt-1 leading-relaxed whitespace-pre-wrap text-ink">{transcript}</p>
            </details> : <p className="mt-1 text-[13px] text-muted">Cần bật tùy chọn Gemini và có bản ghi đủ rõ để phân tích phần này.</p>}
          </div>
        </div>
      </div>
    </div>
  )
}
