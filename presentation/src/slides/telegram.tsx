import { useEffect, useRef } from 'react'
import { useSlide } from '../engine/context'
import { useDemo } from '../engine/demo'

/** Job test case T4 (backend/architecture-integration/long/job-scam-manual-test-cases.md). */
const USER_TEXT = "Ngân hàng TMCP Đầu tư và Phát triển Việt Nam (BIDV) tuyển giao dịch viên tại Hà Nội. Mô tả công việc: tiếp nhận hồ sơ khách hàng, hướng dẫn giao dịch tại quầy và tổng hợp báo cáo cuối ngày. Lương 11–14 triệu đồng/tháng. Ứng viên nộp CV và phải chuyển 350.000 đồng lệ phí thi tuyển trước khi được xếp lịch phỏng vấn; khoản này sẽ hoàn lại sau khi nhận việc. Số tổng đài công khai của BIDV để tự đối chiếu: 1900 9247."

/**
 * Exact reply produced by backend/app/bots/telegram.py for USER_TEXT:
 * _infer_module_hint() -> POST /api/v1/analyze on the local API -> format_result().
 * Regenerate with presentation/recording/telegram_reply.py. Only the Telegram
 * chrome is a mock-up.
 */
const BOT_REPLY = "🟠 CÓ DẤU HIỆU ĐÁNG NGỜ\nMình khuyên bạn nên hết sức cảnh giác — chưa nên nhận lời, đi theo hay đóng bất kỳ khoản tiền nào trước khi tự kiểm chứng thật kỹ nhé.\n\n💬 Nhận định về tình huống của bạn\n• Đòi phí, tiền cọc hoặc tiền đồng phục/hồ sơ trước khi nhận việc: Điều 11 khoản 2 Bộ luật Lao động quy định người lao động không phải trả chi phí tuyển dụng. Điều 17 khoản 2 cấm yêu cầu bảo đảm bằng tiền hoặc tài sản để thực hiện hợp đồng lao động.\n• Không có địa chỉ làm việc: Không có địa chỉ văn phòng thì không thể kiểm tra trực tiếp nhà tuyển dụng.\n\n👉 Lời khuyên dành cho bạn\n• Không chuyển bất kỳ khoản phí, tiền cọc hay tiền đồng phục nào để được nhận việc.\n• Yêu cầu địa chỉ văn phòng và phỏng vấn trực tiếp.\n• Không chuyển tiền, không gửi OTP/mật khẩu; lưu lại bằng chứng và báo cơ quan Công an nếu đã bị yêu cầu chuyển tiền.\n\n📌 Lưu ý nhỏ\nMới kiểm tra được một phần thông tin.\n• Tham chiếu kênh chính thức; VietnamWorks là kênh bên thứ ba BIDV có nêu nhưng không đưa vào danh mục.\n• Chưa tra cứu trạng thái đăng ký pháp lý doanh nghiệp.\nMình tư vấn dựa trên nội dung bạn chia sẻ, chưa xác minh được danh tính ngoài đời của người rủ hay nhà tuyển dụng — ngay cả khi là người quen, bạn vẫn nên tự tra cứu giấy phép chính thức trước khi quyết định nhé."

const LINES = BOT_REPLY.split('\n')

/** Real /start reply of backend/app/bots/telegram.py (HELP). */
const HELP_TEXT = "👋 Chào bạn, mình là trợ lý tư vấn phòng chống lừa đảo ShipCODE SENTINAL.\n\nBạn đang phân vân trước một tin nhắn, lời mời làm việc hay đường link lạ? Hãy gửi cho mình để cùng kiểm tra nhé:\n• Tin nhắn, tình huống cần tư vấn hoặc liên kết (tối đa 10.000 ký tự).\n• Ảnh chụp màn hình PNG/JPEG (tối đa 10 MiB), có thể kèm câu hỏi.\n\nLệnh nhanh: /id xem Chat ID · /help xem hướng dẫn.\nTối đa 5 yêu cầu/phút; ảnh có thể cần khoảng một phút để đọc chữ. Hiện mình chưa hỗ trợ file âm thanh.\n\n🔒 Bạn nhớ che thông tin cá nhân nhạy cảm trước khi gửi nhé (nội dung đi qua Telegram; ảnh có thể được gửi tới dịch vụ đọc chữ của Google khi bật OCR).\nMình hỗ trợ nhận diện dấu hiệu rủi ro chứ không xác minh danh tính hay giao dịch thật."
const HELP_LINES = HELP_TEXT.split('\n')

/** Telegram-like chat whose timeline follows the demo cue progress (0..1). */
export function TelegramChat({ cue, full = false, home = false }: { cue: number; full?: boolean; home?: boolean }) {
  const { still } = useSlide()
  const { index, progress } = useDemo()
  const p = still || full ? 1 : index > cue ? 1 : index < cue ? 0 : progress
  const sent = p > 0.04
  const typing = p > 0.12 && p < 0.26
  const lines = home ? HELP_LINES : LINES
  const shown = p < 0.26 ? 0 : Math.ceil(((p - 0.26) / 0.62) * lines.length)
  const body = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = body.current
    if (el) el.scrollTo({ top: home ? 0 : el.scrollHeight, behavior: still ? 'auto' : 'smooth' })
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
          {home ? '/start' : USER_TEXT}
          <i>20:41</i>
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
            {lines.slice(0, Math.min(shown, lines.length)).map((l, i) => (l ? <p key={i}>{l}</p> : <br key={i} />))}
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
