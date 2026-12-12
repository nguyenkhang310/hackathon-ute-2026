import { useEffect, useRef } from 'react'
import { useSlide } from '../engine/context'
import { useDemo } from '../engine/demo'

const USER_TEXT = 'Bạn rủ qua Campuchia việc nhẹ lương cao, đóng 500k phí giữ suất.'

/**
 * Exact reply produced on 13/12/2026 by backend/app/bots/telegram.py:
 * _infer_module_hint() → POST /api/v1/analyze (local API, module_hint=job_scam,
 * risk SUSPICIOUS) → format_result(). Only the Telegram chrome is a mock-up.
 */
const BOT_REPLY = `🟠 CÓ DẤU HIỆU ĐÁNG NGỜ
Mình khuyên bạn nên hết sức cảnh giác — chưa nên nhận lời, đi theo hay đóng bất kỳ khoản tiền nào trước khi tự kiểm chứng thật kỹ nhé.

💬 Nhận định về tình huống của bạn
• Đòi phí, tiền cọc hoặc tiền đồng phục/hồ sơ trước khi nhận việc: Điều 11 khoản 2 Bộ luật Lao động quy định người lao động không phải trả chi phí tuyển dụng. Điều 17 khoản 2 cấm yêu cầu bảo đảm bằng tiền hoặc tài sản để thực hiện hợp đồng lao động.
• Mời đi làm nước ngoài "việc nhẹ lương cao": Cơ quan chức năng cảnh báo bẫy "việc nhẹ, lương cao" đưa người sang nước ngoài rồi cưỡng bức lao động; chỉ doanh nghiệp có giấy phép mới được đưa người lao động (đủ 18 tuổi) đi làm việc ở nước ngoài.
• Hứa thu nhập dễ dàng: Lời hứa kiếm tiền nhanh, dễ dàng thường đi kèm các kịch bản lừa; riêng dấu hiệu này chưa chứng minh lừa đảo.

👉 Lời khuyên dành cho bạn
• Không chuyển bất kỳ khoản phí, tiền cọc hay tiền đồng phục nào để được nhận việc.
• Tra doanh nghiệp được cấp phép trên dolab.moha.gov.vn; không xuất cảnh theo lời mời qua mạng.
• Đối chiếu mức thu nhập với công việc thực tế trước khi tin.

📌 Lưu ý nhỏ
Mới kiểm tra được một phần thông tin.
• Chưa xác minh giao dịch; ảnh hoặc lời tự nhận không chứng minh tiền đã vào tài khoản.
Mình tư vấn dựa trên nội dung bạn chia sẻ, chưa xác minh được danh tính ngoài đời của người rủ hay nhà tuyển dụng — ngay cả khi là người quen, bạn vẫn nên tự tra cứu giấy phép chính thức trước khi quyết định nhé.`

const LINES = BOT_REPLY.split('\n')

/** Telegram-like chat whose timeline follows the demo cue progress (0..1). */
export function TelegramChat({ cue }: { cue: number }) {
  const { still } = useSlide()
  const { index, progress } = useDemo()
  const p = still ? 1 : index > cue ? 1 : index < cue ? 0 : progress
  const sent = p > 0.04
  const typing = p > 0.12 && p < 0.26
  const shown = p < 0.26 ? 0 : Math.ceil(((p - 0.26) / 0.62) * LINES.length)
  const body = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = body.current
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: still ? 'auto' : 'smooth' })
  }, [shown, typing, still])
  return (
    <div className="tg">
      <div className="tg__head">
        <span className="tg__back">‹</span>
        <img src="/img/assistant.png" alt="" />
        <div>
          <b>SENTINAL Bot</b>
          <small>bot</small>
        </div>
      </div>
      <div className="tg__body" ref={body}>
        <p className="tg__day">Hôm nay</p>
        <div className={`tg__msg tg__msg--me ${sent ? 'is-on' : ''}`}>
          {USER_TEXT}
          <i>20:41 ✓✓</i>
        </div>
        {typing && (
          <div className="tg__msg tg__typing is-on">
            <span />
            <span />
            <span />
          </div>
        )}
        {shown > 0 && (
          <div className="tg__msg tg__msg--bot is-on">
            {LINES.slice(0, Math.min(shown, LINES.length)).map((l, i) => (l ? <p key={i}>{l}</p> : <br key={i} />))}
            <i>20:41</i>
          </div>
        )}
      </div>
      <div className="tg__input">
        <span>Tin nhắn</span>
      </div>
    </div>
  )
}
