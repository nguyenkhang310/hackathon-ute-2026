import type { CSSProperties } from 'react'
import { Bot, Briefcase, Cloud, FileText, ShieldAlert, Users, Database, EyeOff, FileCheck2, Globe, KeyRound, Link2, MessageSquareWarning, Mic, Puzzle, Scale, Send, ShieldCheck, Smartphone, Upload, Cpu, AlertTriangle, CircleHelp, ServerCrash } from 'lucide-react'
import { Frame, Title, at, delay } from '../engine/Frame'

/* ---------------- 09 · Architecture ---------------- */
const CH = [
  [Globe, 'Web'],
  [Smartphone, 'App'],
  [Puzzle, 'Extension'],
  [Send, 'Telegram'],
] as const
const GATE = [
  [KeyRound, 'Chỉ nhận nguồn hợp lệ'],
  [Upload, 'File tối đa 10 MB'],
  [FileCheck2, 'Kiểm tra đúng loại file'],
  [EyeOff, 'Che dữ liệu cá nhân'],
] as const
const MODS = [
  [Link2, 'Link & QR'],
  [MessageSquareWarning, 'Tin nhắn & ảnh'],
  [Briefcase, 'Tuyển dụng'],
  [Mic, 'Giọng nói'],
] as const

export function Architecture() {
  const rowY = (i: number) => 360 + i * 118
  return (
    <Frame className="arc">
      <div style={at(96, 160, 1728)}>
        <Title kicker="Kiến trúc">
          Một lõi, <em>nhiều kênh</em>
        </Title>
      </div>

      <svg className="dk-svg" viewBox="0 0 1920 1080" aria-hidden>
        {CH.map((_, i) => (
          <path key={`a${i}`} className="ln ln--o ln--flow" d={`M330 ${rowY(i) + 40} C 380 ${rowY(i) + 40}, 380 575, 430 575`} />
        ))}
        <path className="ln ln--o ln--flow" d="M790 575 L 860 575" />
        {MODS.map((_, i) => (
          <path key={`b${i}`} className="ln ln--flow" d={`M1190 ${rowY(i) + 40} C 1240 ${rowY(i) + 40}, 1240 575, 1290 575`} />
        ))}
        <path className="ln ln--o ln--flow" d="M1590 575 L 1650 575" />
        <path className="ln ln--dash" d="M1025 830 L 1025 880" />
      </svg>

      <p className="arc__h dk-in" style={{ ...at(96, 318), ...delay(1.5) }}>
        Kênh
      </p>
      {CH.map(([Icon, t], i) => (
        <div key={t} className="arc__tile dk-pop" style={{ ...at(96, rowY(i), 234, 80), ...delay(2 + i * 0.3) }}>
          <Icon size={30} strokeWidth={2} />
          {t}
        </div>
      ))}

      <p className="arc__h dk-in" style={{ ...at(430, 318), ...delay(3) }}>
        Cổng an toàn
      </p>
      <div className="arc__gate dk-pop" style={{ ...at(430, 360, 360, 432), ...delay(3.5) }}>
        <ShieldCheck size={44} strokeWidth={2} className="arc__gate-icon" />
        {GATE.map(([Icon, t]) => (
          <span key={t}>
            <Icon size={24} strokeWidth={2.2} />
            {t}
          </span>
        ))}
      </div>

      <p className="arc__h dk-in" style={{ ...at(860, 318), ...delay(5) }}>
        Bốn module độc lập
      </p>
      {MODS.map(([Icon, t], i) => (
        <div key={t} className="arc__tile arc__tile--mod dk-pop" style={{ ...at(860, rowY(i), 330, 80), ...delay(5.5 + i * 0.3) }}>
          <Icon size={30} strokeWidth={2} />
          {t}
        </div>
      ))}

      <p className="arc__h dk-in" style={{ ...at(1290, 318), ...delay(7) }}>
        Tổng hợp
      </p>
      <div className="arc__fuse dk-pop" style={{ ...at(1290, 360, 300, 432), ...delay(7.5) }}>
        <Scale size={48} strokeWidth={2} />
        <b>Lấy mức rủi ro cao nhất</b>
        <small>Thiếu căn cứ thì không báo “an toàn”</small>
      </div>
      <div className="arc__db dk-pop" style={{ ...at(1650, 470, 174, 210), ...delay(8.5) }}>
        <Database size={44} strokeWidth={2} />
        <b>PostgreSQL</b>
        <small>chỉ lưu dữ liệu đã che</small>
      </div>

      <div className="arc__ext dk-in" style={{ ...at(430, 880, 1394), ...delay(9.5) }}>
        <Cloud size={26} />
        <span>
          <b>Gemini</b> tắt mọi công cụ
        </span>
        <span>
          <b>Safe Browsing</b> chỉ gửi tên miền
        </span>
        <span>
          <b>VietQR</b> tra mã số thuế
        </span>
      </div>
    </Frame>
  )
}

/* ---------------- 10 · Failure handling & data ---------------- */
const FLOW = [
  [Upload, 'Nhận dữ liệu'],
  [FileCheck2, 'Kiểm tra file'],
  [EyeOff, 'Che dữ liệu'],
  [Cpu, 'Phân tích'],
  [Scale, 'Tổng hợp'],
] as const
const FAILS = [
  [AlertTriangle, 'AI lỗi hoặc hết lượt', 'Giữ cảnh báo từ luật và model, ghi rõ phần chưa kiểm tra'],
  [CircleHelp, 'Ảnh mờ, file im lặng', 'Trả “Chưa đủ dữ liệu”, không đoán bừa'],
  [ServerCrash, 'Lưu dữ liệu lỗi', 'Không bao giờ hiện “an toàn”'],
] as const

export function Orchestration() {
  return (
    <Frame className="flw">
      <div style={at(96, 160, 1728)}>
        <Title kicker="Luồng xử lý">
          Khi có lỗi, <em>không báo “an toàn” sai</em>
        </Title>
      </div>

      <div className="flw__steps">
        {FLOW.map(([Icon, t], i) => (
          <div key={t} className="flw__step dk-pop" style={delay(2 + i * 0.5)}>
            <span>
              <Icon size={36} strokeWidth={2} />
            </span>
            <b>{t}</b>
            {i === 3 && <small>tối đa 3 lượt AI</small>}
          </div>
        ))}
      </div>

      <div className="flw__fails">
        {FAILS.map(([Icon, a, b], i) => (
          <div key={a} className="flw__fail dk-in" style={delay(5 + i * 0.6)}>
            <Icon size={34} strokeWidth={2} />
            <div>
              <b>{a}</b>
              <small>{b}</small>
            </div>
          </div>
        ))}
      </div>

      <div className="flw__ai dk-in" style={delay(8)}>
        <p>Kiểm soát AI</p>
        <span>AI không được tự kết luận mức rủi ro</span>
        <span>Trích dẫn phải đúng nguyên văn tin gốc</span>
        <span>Không lưu tin nhắn, ảnh, âm thanh gốc</span>
      </div>
    </Frame>
  )
}

/* ---------------- System flow: one request end to end ---------------- */
const STEPS = [
  [Users, 'Người dùng gửi', 'Web, app, extension, Telegram', 'Tin nhắn: “Gửi mã OTP cho tôi…”'],
  [ShieldCheck, 'Cổng an toàn', 'Kiểm tra file, che dữ liệu cá nhân', 'Hợp lệ, SĐT và STK đã che'],
  [ShieldAlert, 'AI Defense', 'Chặn lệnh chèn, kiểm tra đầu vào', 'Không có lệnh chèn'],
  [Cpu, '4 module phân tích', 'Luật, model, nguồn chính thống, AI', 'Phát hiện: đòi mã OTP'],
  [Scale, 'Tổng hợp rủi ro', 'Lấy mức cao nhất, không đoán “an toàn”', 'Nguy cơ cao'],
  [FileText, 'Trả kết quả', 'Lý do, việc nên làm, nhật ký', 'Không gửi mã, tự mở app ngân hàng'],
] as const

export function SystemFlow() {
  return (
    <Frame className="sf">
      <div style={at(96, 160, 1728)}>
        <Title kicker="Luồng hoạt động">
          Một yêu cầu đi qua <em>hệ thống</em> thế nào?
        </Title>
      </div>
      <div className="sf__track" aria-hidden>
        <span className="sf__pulse" />
      </div>
      <div className="sf__steps">
        {STEPS.map(([Icon, t, s], i) => (
          <div key={t} className="sf__step dk-pop" style={delay(2 + i * 0.6)}>
            <span className={`sf__ring ${i === 2 ? 'is-def' : ''} ${i === 4 ? 'is-hot' : ''}`}>
              <Icon size={54} strokeWidth={1.9} />
              <b>{i + 1}</b>
            </span>
            <strong>{t}</strong>
            <small>{s}</small>
          </div>
        ))}
      </div>
      <div className="sf__example dk-in" style={delay(6)}>
        <p>
          <Bot size={24} /> Ví dụ thật trong demo
        </p>
        <div className="sf__chips">
          {STEPS.map(([, t, , ex], i) => (
            <span key={t} className={`sf__chip ${i === 4 ? 'is-hot' : ''}`} style={{ '--i': i } as CSSProperties}>
              {ex}
            </span>
          ))}
        </div>
      </div>
    </Frame>
  )
}
