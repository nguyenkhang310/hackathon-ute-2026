import type { CSSProperties } from 'react'
import { Frame, Title, at, delay } from '../engine/Frame'

/* ---------------- 13 · Summary ---------------- */
const CARDS = [
  ['/img/link.jpg', 'Giải thích tận gốc', 'Chỉ rõ chữ giả trong tên miền'],
  ['/img/jobok.jpg', 'Hiểu tiếng Việt', '“Không thu phí” không bị báo nhầm'],
  ['/img/receipt.jpg', 'Trung thực khi chưa chắc', 'Biên lai luôn phải tự đối chiếu'],
]

export function Summary() {
  return (
    <Frame className="sum">
      <div style={at(96, 165, 1728)}>
        <Title kicker="Tổng kết demo">
          Cảnh báo có căn cứ, <em>không phán bừa</em>
        </Title>
      </div>
      <div className="sum__cards">
        {CARDS.map(([img, t, s], i) => (
          <div key={t} className="sum__card dk-in" style={{ ...delay(3 + i), '--i': i - 1 } as CSSProperties}>
            <div className="sum__shot">
              <img src={img} alt={t} />
            </div>
            <div className="sum__txt">
              <span className="dk-outline-num">0{i + 1}</span>
              <div>
                <b>{t}</b>
                <small>{s}</small>
              </div>
            </div>
          </div>
        ))}
      </div>
    </Frame>
  )
}

/* ---------------- 14 · Results ---------------- */
const BARS: [string, number, number, string, string][] = [
  ['F1', 66.85, 85.4, '66,9%', '85,4%'],
  ['ROC-AUC', 81.19, 93.19, '0,81', '0,93'],
  ['Bắt giọng giả', 60.17, 85.33, '60,2%', '85,3%'],
]
const TILES = [
  ['Phishing', '74,17%', 'F1 trên 29.770 tên miền chưa từng gặp'],
  ['Tuyển dụng', '0,04%', 'báo nhầm trên 4.700 tin thật'],
  ['Trợ lý tin nhắn', '90,91%', 'đúng trên 44 mẫu đối chiếu'],
  ['Kiểm thử', '1.777+', 'test backend, 537 test bảo mật'],
]

export function Results() {
  const H = 320
  return (
    <Frame className="res">
      <div style={at(96, 160, 900)}>
        <Title kicker="Số liệu đã kiểm">
          Kết quả <em>đo được</em>
        </Title>
      </div>

      <div className="res__voice" style={at(96, 330, 860, 620)}>
        <p className="res__h dk-in" style={delay(2)}>
          Giọng nói: Ishiki trước và sau khi tinh chỉnh
        </p>
        <div className="res__legend dk-in" style={delay(2.5)}>
          <span className="is-pre">Trước</span>
          <span className="is-post">Sau</span>
        </div>
        <div className="res__chart" style={{ height: H + 50 }}>
          {BARS.map(([name, a, b, la, lb], i) => (
            <div key={name} className="res__group">
              <div className="res__bars" style={{ height: H }}>
                <div className="res__bar is-pre" style={{ height: (a / 100) * H, '--d': 3 + i * 0.5 } as CSSProperties}>
                  <i>{la}</i>
                </div>
                <div className="res__bar is-post" style={{ height: (b / 100) * H, '--d': 3.3 + i * 0.5 } as CSSProperties}>
                  <i>{lb}</i>
                </div>
              </div>
              <span className="res__name">{name}</span>
            </div>
          ))}
          <div className="res__vc dk-pop" style={delay(6)}>
            <span className="dk-display-num">278/280</span>
            <small>mẫu giọng chuyển đổi bị phát hiện</small>
          </div>
        </div>
        <p className="res__warn dk-in" style={delay(7)}>
          Kết quả pilot trên 1.200 mẫu. Còn yếu khi âm thanh nén MP3 hoặc qua cuộc gọi.
        </p>
      </div>

      <div className="res__tiles" style={at(1010, 330, 814, 560)}>
        {TILES.map(([h, n, s], i) => (
          <div key={h} className="res__tile dk-pop" style={delay(3 + i * 0.6)}>
            <p>{h}</p>
            <span className="dk-display-num">{n}</span>
            <em>{s}</em>
          </div>
        ))}
      </div>
    </Frame>
  )
}

/* ---------------- 15 · Roadmap & thanks ---------------- */
const ROAD = [
  ['Hôm nay', '4 chức năng chống lừa đảo + AI Defense', ['Web, app, extension, Telegram']],
  ['Sắp tới', 'Kiểm định giọng nói kỹ hơn', ['So sánh 4 model', 'Thử với âm thanh cuộc gọi']],
  ['Mở rộng', 'Đưa lên cloud, phát hành chính thức', ['HTTPS, giới hạn truy cập', 'Chrome Web Store']],
] as const

export function Closing() {
  return (
    <Frame className="end">
      <div style={at(96, 160, 1200)}>
        <Title kicker="Định hướng">
          Trung thực về <em>giới hạn</em>
        </Title>
      </div>
      <div className="end__road" style={at(96, 330, 1728, 270)}>
        <span className="end__line" aria-hidden />
        {ROAD.map(([when, name, items], i) => (
          <div key={when} className="end__step dk-in" style={delay(2 + i)}>
            <span className="end__dot" />
            <p className="end__when">{when}</p>
            <b>{name}</b>
            <ul className="dash">
              {items.map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="end__limits dk-in" style={{ ...at(96, 625, 1728), ...delay(5) }}>
        <span>Còn hạn chế</span>
        <b className="dk-chip">Model link chỉ xét tên miền</b>
        <b className="dk-chip">Giọng nói nhạy với âm thanh nén</b>
        <b className="dk-chip">Demo đang chạy trên máy local</b>
      </div>
      <div className="end__quote dk-in" style={{ ...at(96, 730, 1728, 240), ...delay(6) }}>
        <img src="/img/assistant.png" alt="" />
        <div>
          <p>Không ai phải đơn độc trong <em>30 giây</em> đối mặt với bẫy lừa đảo.</p>
          <small>Cảm ơn Hội đồng! - Đội Astra.ShipCODE: Nguyên Khang, Vũ Hoàng Long, Trung Khang, Trung Nghĩa</small>
        </div>
      </div>
    </Frame>
  )
}
