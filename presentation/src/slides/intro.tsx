import { Ban, Briefcase, EyeOff, FileSearch, Globe, GraduationCap, HeartHandshake, Link2, MessageSquareWarning, Mic, PhoneCall, Puzzle, Send, ShieldCheck, Smartphone, Users } from 'lucide-react'
import { Circled, Frame, Logos, Title, at, delay } from '../engine/Frame'
import { Laptop, Phone } from '../engine/devices'
import { Demo } from '../engine/demo'
import { TelegramChat } from './telegram'

/* ---------------- 01 · Cover: one core, four real clients ---------------- */
export function Cover() {
  return (
    <Frame className="cv">
      <div className="cv__panel" aria-hidden />
      <header className="dk-top">
        <Logos />
      </header>
      <div className="cv__copy">
        <p className="dk-kicker dk-in" style={delay(0.5)}>
          Hackathon HCM-UTE 2026 - AI Defense &amp; Anti-Scam
        </p>
        <h1 className="cv__wordmark dk-in" style={delay(1)}>
          ShipCODE
          <br />
          <span>SENTINAL</span>
        </h1>
        <p className="cv__tagline dk-in" style={delay(2)}>
          Điểm dừng kiểm chứng trước
          <br />
          <Circled>bẫy lừa đảo</Circled> thời AI
        </p>
        <div className="cv__story">
          <div className="cv__time dk-in" style={delay(4)}>
            <b>19:50</b>
            <span>Mẹ nhận ảnh biên lai giả, bị giục gửi mã OTP</span>
          </div>
          <div className="cv__time dk-in" style={delay(5)}>
            <b>19:52</b>
            <span>Con được rủ làm cộng tác viên, phải đóng 300k giữ chỗ</span>
          </div>
        </div>
      </div>

      <div className="eco" aria-hidden>
        <div className="eco__laptop dk-swing" style={delay(2)}>
          <Laptop>
            <img src="/img/web-home.jpg" alt="" />
          </Laptop>
          <span className="eco__tag eco__tag--web">
            <Globe size={18} /> Web
          </span>
        </div>
        <div className="eco__ext dk-swing" style={delay(4)}>
          <div className="eco__ext-bar">
            <i />
            <i />
            <i />
            <img src="/img/assistant.png" alt="" />
          </div>
          <img src="/img/ext-home.jpg" alt="" />
          <span className="eco__tag">
            <Puzzle size={18} /> Chrome Extension
          </span>
        </div>
        <div className="eco__app dk-swing" style={delay(3)}>
          <Phone>
            <img src="/img/app-home.jpg" alt="" />
          </Phone>
          <span className="eco__tag">
            <Smartphone size={18} /> App
          </span>
        </div>
        <div className="eco__tg dk-swing" style={delay(5)}>
          <Demo cues={[]}>
            <Phone>
              <TelegramChat cue={0} full home />
            </Phone>
          </Demo>
          <span className="eco__tag">
            <Send size={18} /> Telegram Bot
          </span>
        </div>
        <div className="eco__core dk-pop" style={delay(7)}>
          <img src="/img/assistant.png" alt="" />
          <span>1 backend</span>
        </div>
      </div>
      <p className="cv__team dk-in" style={delay(6)}>
        Đội <b>Astra.ShipCODE</b> - Trường ĐH Công nghệ Kỹ thuật TP.HCM
      </p>
    </Frame>
  )
}

/* ---------------- 02 · Problem ---------------- */
const ATTACKS = [
  [Link2, 'Link, QR giả', 'Tên miền nhái ngân hàng'],
  [MessageSquareWarning, 'Tin nhắn, biên lai giả', 'Ép đọc OTP, chuyển tiền'],
  [Briefcase, 'Tuyển dụng thu phí', 'Việc nhẹ lương cao, đóng phí'],
  [PhoneCall, 'Cuộc gọi giả giọng', 'Giọng tổng hợp như người thân'],
] as const

export function Urgency() {
  return (
    <Frame className="ur">
      <div style={at(96, 170, 880)}>
        <Title kicker="Vấn đề">
          AI giúp kẻ gian
          <br />
          <em>lừa nhanh hơn</em>
        </Title>
        <div className="ur__stat dk-in" style={delay(2)}>
          <span className="dk-display-num">8.000+</span>
          <b>tỷ đồng</b>
        </div>
        <p className="ur__cap dk-in" style={delay(3)}>
          Thiệt hại do lừa đảo trực tuyến tại Việt Nam năm 2025 (Bộ Công an, nêu trong đề thi)
        </p>
      </div>

      <div className="ur__attacks">
        {ATTACKS.map(([Icon, t, s], i) => (
          <div key={t} className="ur__card dk-pop" style={delay(3 + i * 0.6)}>
            <span className="ur__icon">
              <Icon size={40} strokeWidth={2} />
            </span>
            <b>{t}</b>
            <small>{s}</small>
          </div>
        ))}
      </div>

      <div className="ur__who dk-in" style={delay(6)}>
        <p>Người dễ bị lừa nhất</p>
        <span>
          <Users size={30} /> Phụ huynh
        </span>
        <span>
          <HeartHandshake size={30} /> Người lớn tuổi
        </span>
        <span>
          <GraduationCap size={30} /> Sinh viên tìm việc
        </span>
      </div>
      <div className="ur__gap dk-in" style={delay(7)}>
        <p>Công cụ hiện có</p>
        <span>
          <Ban size={24} /> Chỉ báo “độc hại”, không giải thích
        </span>
        <span>
          <Ban size={24} /> Mỗi nơi chỉ kiểm tra một loại
        </span>
        <span>
          <Ban size={24} /> Chatbot dễ phán bừa “an toàn”
        </span>
      </div>
    </Frame>
  )
}

/* ---------------- 03 · Solution ---------------- */
const CHANNELS = [
  [Globe, 'Trang web'],
  [Smartphone, 'App điện thoại'],
  [Puzzle, 'Chrome Extension'],
  [Send, 'Telegram Bot'],
] as const
const MODULES = [
  [Link2, 'Link & QR'],
  [MessageSquareWarning, 'Tin nhắn & ảnh'],
  [Briefcase, 'Tuyển dụng'],
  [Mic, 'Giọng nói'],
] as const
const RULES = [
  [FileSearch, 'Có bằng chứng, có nguồn'],
  [ShieldCheck, 'Không phán bừa “an toàn”'],
  [EyeOff, 'Che dữ liệu cá nhân trước khi gọi AI'],
] as const

export function Overview() {
  return (
    <Frame className="ov">
      <div style={at(96, 160, 1728)}>
        <Title kicker="Giải pháp">
          Một trợ lý, <em>bốn lớp kiểm chứng</em>
        </Title>
      </div>

      <svg className="dk-svg" viewBox="0 0 1920 1080" aria-hidden>
        {CHANNELS.map((_, i) => (
          <path key={i} className="ln ln--o ln--flow" d={`M470 ${408 + i * 112} C 560 ${408 + i * 112}, 560 572, 650 572`} />
        ))}
        <path className="ln ln--o ln--flow" d="M1150 572 L 1270 572" />
      </svg>

      <p className="ov__label dk-in" style={{ ...at(96, 330), ...delay(1.5) }}>
        Người dùng gửi qua
      </p>
      {CHANNELS.map(([Icon, t], i) => (
        <div key={t} className="ov__ch dk-in" style={{ ...at(96, 372 + i * 112, 374, 72), ...delay(2 + i * 0.4) }}>
          <Icon size={30} strokeWidth={2} />
          {t}
        </div>
      ))}

      <div className="ov__hub dk-pop" style={{ ...at(650, 352, 500, 440), ...delay(4) }}>
        <div className="ov__hub-head">
          <img src="/img/assistant.png" alt="" />
          <div>
            <b>SENTINAL</b>
            <small>một backend dùng chung</small>
          </div>
        </div>
        <div className="ov__mods">
          {MODULES.map(([Icon, t], i) => (
            <span key={t} className="dk-in" style={delay(5 + i * 0.4)}>
              <Icon size={26} strokeWidth={2.2} />
              {t}
            </span>
          ))}
        </div>
      </div>

      <p className="ov__label dk-in" style={{ ...at(1270, 330), ...delay(7) }}>
        Người dùng nhận
      </p>
      <div className="ov__result dk-pop" style={{ ...at(1270, 372, 554, 420), ...delay(7.5) }}>
        <span className="rk rk--danger">Nguy cơ cao</span>
        <p className="ov__why">Vì sao?</p>
        <q>Gửi mã OTP cho tôi để xác minh, tài khoản sẽ bị khóa sau 10 phút</q>
        <p className="ov__why">Nên làm gì?</p>
        <ul className="dash">
          <li>Không đọc, không gửi mã OTP cho ai</li>
          <li>Tự mở app ngân hàng để kiểm tra</li>
        </ul>
      </div>

      <div className="ov__rules">
        {RULES.map(([Icon, t], i) => (
          <span key={t} className="dk-in" style={delay(9 + i * 0.5)}>
            <Icon size={30} strokeWidth={2} />
            {t}
          </span>
        ))}
      </div>
    </Frame>
  )
}
