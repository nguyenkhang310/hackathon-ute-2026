import type { CSSProperties } from 'react'
import { Circled, Frame, Logos, Title, at, delay } from '../engine/Frame'
import { Phone } from '../engine/devices'

/* ---------------- 01 · Cover ---------------- */
export function Cover() {
  return (
    <Frame className="cv">
      <div className="cv__panel" aria-hidden />
      <header className="dk-top">
        <Logos />
      </header>
      <div className="cv__copy">
        <p className="dk-kicker dk-in" style={delay(0.5)}>
          Hackathon HCM-UTE 2026 · AI Defense &amp; Anti-Scam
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
            <span>Mẹ nhận ảnh “biên lai chuyển nhầm”, bị giục gửi mã OTP để hoàn tiền.</span>
          </div>
          <div className="cv__time dk-in" style={delay(5)}>
            <b>19:52</b>
            <span>Con nhận lời rủ “việc nhẹ lương cao, đóng 300k giữ suất phỏng vấn”.</span>
          </div>
        </div>
      </div>

      <div className="cv__stage" aria-hidden>
        <svg className="dk-svg" viewBox="0 0 1920 1080">
          <path className="ln ln--o ln--flow" d="M1300 290 C 1330 360, 1340 600, 1360 760" />
          <path className="ln ln--o ln--flow" d="M1290 520 C 1320 600, 1330 700, 1350 780" />
          <path className="ln ln--o ln--flow" d="M1310 760 C 1320 790, 1320 820, 1330 830" />
        </svg>
        <div className="cv__phone cv__phone--back dk-in" style={delay(3)}>
          <Phone style={{ '--dx': -1, '--dy': 0.5 }}>
            <img src="/img/mobile-home.jpg" alt="" />
          </Phone>
        </div>
        <div className="cv__phone cv__phone--hero dk-in" style={delay(2)}>
          <Phone style={{ '--dx': 1, '--dy': 0.4 }}>
            <img src="/img/mobile-result.jpg" alt="" />
          </Phone>
        </div>
        <div className="cv__bubble dk-pop" style={{ ...at(990, 240), ...delay(6) }}>
          <i>🔗</i>
          <span>
            <b>Link ngân hàng giả</b>
            <small>vietcombank-xacminh.invalid</small>
          </span>
        </div>
        <div className="cv__bubble dk-pop" style={{ ...at(950, 470), ...delay(7), '--fd': '-1.2s' } as CSSProperties}>
          <i>🧾</i>
          <span>
            <b>Ảnh biên lai chuyển tiền</b>
            <small>“gửi OTP để mình hoàn lại”</small>
          </span>
        </div>
        <div className="cv__bubble dk-pop" style={{ ...at(990, 700), ...delay(8), '--fd': '-2.4s' } as CSSProperties}>
          <i>💼</i>
          <span>
            <b>Tin tuyển CTV thu phí</b>
            <small>“đóng 300k giữ suất”</small>
          </span>
        </div>
        <div className="cv__shield dk-pop" style={delay(9)}>
          <img src="/img/assistant.png" alt="" />
        </div>
      </div>
      <p className="cv__team dk-in" style={delay(6)}>
        Đội HCMUTE-ShipCODE · Trường ĐH Công nghệ Kỹ thuật TP.HCM
      </p>
    </Frame>
  )
}

/* ---------------- 02 · Urgency ---------------- */
const ATTACKS = [
  ['01', 'Link / QR giả', 'Tên miền đồng tự Unicode/Punycode, mới tạo vài giờ'],
  ['02', 'Tin nhắn + biên lai giả', 'Ép đọc OTP, “đã chuyển tiền, giao hàng ngay”'],
  ['03', 'Bẫy tuyển dụng', '“Việc nhẹ lương cao”, phí giữ suất, đi nước ngoài'],
  ['04', 'Cuộc gọi giả giọng', 'Giọng tổng hợp chi phí rẻ, khó nghe ra bằng tai'],
]

export function Urgency() {
  return (
    <Frame className="ur">
      <div style={at(96, 170, 900)}>
        <Title kicker="Tính cấp thiết">
          Khi AI tạo sinh
          <br />
          <em>tiếp tay lừa đảo</em> đa kênh
        </Title>
        <div className="ur__stat dk-in" style={delay(2)}>
          <span className="dk-display-num">8.000+</span>
          <b>tỷ đồng</b>
        </div>
        <p className="ur__cap dk-in" style={delay(3)}>
          Thiệt hại lừa đảo trực tuyến tại Việt Nam năm 2025 — số liệu Bộ Công an được nêu trong đề thi Hackathon 2026.
        </p>
        <div className="ur__who dk-in" style={delay(4)}>
          <span>Dễ tổn thương nhất</span>
          <b className="dk-chip">Phụ huynh</b>
          <b className="dk-chip">Người lớn tuổi</b>
          <b className="dk-chip">Sinh viên tìm việc</b>
        </div>
      </div>

      <div className="ur__attacks">
        <p className="ur__label dk-in" style={delay(2)}>
          4 mũi tấn công phối hợp
        </p>
        {ATTACKS.map(([n, t, s], i) => (
          <div key={n} className="ur__card dk-pop" style={{ ...delay(3 + i), '--i': i } as CSSProperties}>
            <span className="dk-outline-num">{n}</span>
            <div>
              <b>{t}</b>
              <small>{s}</small>
            </div>
          </div>
        ))}
      </div>

      <div className="ur__band">
        <div className="ur__gap dk-in" style={delay(7)}>
          <p className="ur__label">Giải pháp rời rạc hụt ở đâu</p>
          <ul>
            <li>Blacklist đi sau tên miền mới; chỉ báo “Độc hại / Không tìm thấy”</li>
            <li>Nơi chỉ quét link, nơi chỉ đọc chữ — người dùng tự ghép</li>
            <li>LLM tự do dễ “ảo giác”, phán bừa “An toàn”</li>
          </ul>
        </div>
        <div className="ur__arrow dk-in" style={delay(8)}>
          →
        </div>
        {[
          ['Đa phương thức', 'trong một nơi, tiếng Việt'],
          ['Bằng chứng có nguồn', 'không hộp đen'],
          ['Không “An toàn” giả', 'khi thiếu dữ liệu'],
        ].map(([a, b], i) => (
          <div className="ur__pillar dk-in" style={delay(9 + i)} key={a}>
            <span className="dk-outline-num">0{i + 1}</span>
            <b>{a}</b>
            <small>{b}</small>
          </div>
        ))}
      </div>
    </Frame>
  )
}

/* ---------------- 03 · Overview (hub & spoke) ---------------- */
const INPUTS = ['Văn bản · tin nhắn', 'Ảnh chụp · biên lai', 'Liên kết · mã QR', 'Tin / link tuyển dụng', 'File ghi âm WAV/MP3']
const MODULES = [
  ['01', 'Hybrid Phishing & QR', 'Luật Unicode · RF 64 cây · Safe Browsing'],
  ['02', 'Scam Assistant', '12 quy tắc · 8 nguồn · Receipt Guard'],
  ['03', 'Job Scam Scorecard', '27 tiêu chí · lương · MST VietQR'],
  ['04', 'DeepVoice Ishiki', 'Âm học local · ASR khi đồng ý'],
]

export function Overview() {
  const iy = (i: number) => 360 + i * 96
  return (
    <Frame className="ov">
      <div style={at(96, 165, 1728)}>
        <Title kicker="Giới thiệu ShipCODE SENTINAL · trợ lý an toàn số tiếng Việt" size={60}>
          Một lõi phân tích — <em>đa điểm chạm</em> bảo vệ
        </Title>
      </div>

      <svg className="dk-svg" viewBox="0 0 1920 1080" aria-hidden>
        {INPUTS.map((_, i) => (
          <path key={i} className="ln ln--o ln--flow" d={`M432 ${iy(i) + 32} C 500 ${iy(i) + 32}, 500 ${590}, 560 ${590}`} />
        ))}
        {[0, 1, 2, 3].map((i) => (
          <path key={i} className="ln ln--flow" d={`M1300 590 C 1360 590, 1360 ${380 + i * 74}, 1420 ${380 + i * 74}`} />
        ))}
        <path className="ln ln--flow" d="M1300 590 C 1360 590, 1360 720, 1420 720" />
        <path className="ln ln--flow" d="M1300 590 C 1360 590, 1360 800, 1420 800" />
      </svg>

      {INPUTS.map((t, i) => (
        <div key={t} className="ov__in dk-in" style={{ ...at(96, iy(i), 336, 64), ...delay(2 + i * 0.6) }}>
          {t}
        </div>
      ))}

      <div className="ov__core dk-pop" style={{ ...at(560, 330, 740, 520), ...delay(4) }}>
        <p className="ov__core-title">
          <b>ShipCODE SENTINAL</b> · 1 backend FastAPI dùng chung
        </p>
        <div className="ov__mods">
          {MODULES.map(([n, t, s], i) => (
            <div key={n} className="ov__mod dk-in" style={delay(5 + i * 0.6)}>
              <span>{n}</span>
              <b>{t}</b>
              <small>{s}</small>
            </div>
          ))}
        </div>
        <div className="ov__fusion dk-in" style={delay(8)}>
          Deterministic Risk Fusion · <b>SAFE Gate</b>
        </div>
      </div>
      <div className="ov__channels dk-in" style={{ ...at(560, 870, 740), ...delay(9) }}>
        {['Web', 'Mobile', 'Chrome Extension', 'Telegram Bot'].map((c) => (
          <span key={c} className="dk-chip">
            {c}
          </span>
        ))}
      </div>

      <div className="ov__out" style={at(1420, 350, 404)}>
        {[
          ['rk--danger', 'Nguy cơ cao'],
          ['rk--warn', 'Cần kiểm tra thêm'],
          ['rk--unknown', 'Chưa đủ dữ liệu'],
          ['rk--safe', 'Chưa thấy dấu hiệu'],
        ].map(([c, t], i) => (
          <span key={t} className={`rk ${c} dk-in`} style={{ ...at(0, i * 74), ...delay(9 + i * 0.5) }}>
            {t}
          </span>
        ))}
        <div className="ov__outbox dk-in" style={{ ...at(0, 340, 404), ...delay(11) }}>
          Trích dẫn bằng chứng <b>đã che PII</b>
        </div>
        <div className="ov__outbox dk-in" style={{ ...at(0, 420, 404), ...delay(12) }}>
          ≤ 3 lý do · ≤ 3 bước hành động tiếng Việt
        </div>
      </div>

      <div className="ov__diff">
        {[
          ['Hybrid Evidence-First', 'Rule + ML local + cổng chính thức + Gemini có kiểm trích dẫn'],
          ['Safety Floor', 'AI không tự gán “An toàn”, không hạ cảnh báo luật cứng'],
          ['Privacy-by-Design', 'Không mở link lạ; che SĐT, STK, CCCD, OTP trước khi gọi AI'],
        ].map(([a, b], i) => (
          <div key={a} className="dk-in" style={delay(12 + i)}>
            <b>{a}</b>
            <small>{b}</small>
          </div>
        ))}
      </div>
    </Frame>
  )
}
