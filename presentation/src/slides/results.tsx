import type { CSSProperties } from 'react'
import { Frame, Title, at, delay } from '../engine/Frame'

/* ---------------- 11 · Summary ---------------- */
const CARDS = [
  ['/img/link.jpg', 'Giải thích tận gốc', 'Chỉ rõ ký tự Cyrillic, dạng Punycode và từng dấu hiệu — không phán cảm tính.'],
  ['/img/jobok.jpg', 'Hiểu phủ định tiếng Việt', '“Không đóng bất kỳ khoản phí nào” không bị báo nhầm thành đòi phí.'],
  ['/img/receipt.jpg', 'Trung thực trước bất định', 'Biên lai luôn “Cần đối chiếu”; DeepVoice giữ nhãn pilot, không cấp SAFE giả.'],
]

export function Summary() {
  return (
    <Frame className="sum">
      <div style={at(96, 165, 1728)}>
        <Title kicker="Tổng kết các clip demo" size={54}>
          Cảnh báo có căn cứ — <em>không phán bừa “An toàn”</em>
        </Title>
      </div>
      <div className="sum__touch" style={at(96, 320, 1728)}>
        {[
          ['Chrome Extension', 'link giả'],
          ['Web App', 'biên lai · tuyển dụng · DeepVoice'],
          ['Telegram Bot', 'tư vấn lời rủ Campuchia'],
          ['AI Defense Gateway', 'chặn / gắn cờ'],
        ].map(([a, b], i) => (
          <span key={a} className="dk-chip dk-in" style={delay(2 + i * 0.4)}>
            <b>{a}</b> {b}
          </span>
        ))}
        <span className="sum__one dk-in" style={delay(4)}>
          → 1 backend chung
        </span>
      </div>
      <div className="sum__cards">
        {CARDS.map(([img, t, s], i) => (
          <div key={t} className="sum__card dk-in" style={{ ...delay(4 + i), '--i': i - 1 } as CSSProperties}>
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

/* ---------------- 12 · Results ---------------- */
const BARS: [string, number, number, string, string][] = [
  ['F1', 66.85, 85.4, '66,85%', '85,40%'],
  ['ROC-AUC', 81.19, 93.19, '0,8119', '0,9319'],
  ['Recall spoof', 60.17, 85.33, '60,17%', '85,33%'],
  ['FPR ↓', 19.83, 14.5, '19,83%', '14,50%'],
]

export function Results() {
  const H = 300
  return (
    <Frame className="res">
      <div style={at(96, 160, 900)}>
        <Title kicker="Số liệu đã kiểm · không thổi phồng" size={60}>
          Kết quả <em>đo được</em>
        </Title>
      </div>

      <div className="res__voice" style={at(96, 320, 900, 640)}>
        <p className="res__h dk-in" style={delay(2)}>
          <b>DeepVoice · Ishiki Compact 86,8M</b> — pilot 8k VSASV, cùng 1.200 mẫu evaluation/raw
        </p>
        <div className="res__legend dk-in" style={delay(2.5)}>
          <span className="is-pre">Ishiki pretrained</span>
          <span className="is-post">+ linear head (15 tham số)</span>
        </div>
        <div className="res__chart" style={{ height: H + 70 }}>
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
          <div className="res__cm dk-in" style={delay(6)}>
            <p>Confusion matrix · raw</p>
            <div>
              <span className="is-ok">
                TN <b>513</b>
              </span>
              <span>
                FP <b>87</b>
              </span>
              <span>
                FN <b>88</b>
              </span>
              <span className="is-ok">
                TP <b>512</b>
              </span>
            </div>
            <p className="res__vc">
              VC recall <b>99,29%</b> (278/280)
            </p>
          </div>
        </div>
        <p className="res__warn dk-in" style={delay(7)}>
          Pilot development evaluation, chưa phải final test/full 50k. Giới hạn: MP3 64k FPR 55% · kênh telephone VC recall 54,64%.
        </p>
      </div>

      <div className="res__tiles" style={at(1040, 320, 784, 640)}>
        {[
          ['Phishing · Random Forest', '74,17%', 'F1', '33.957 URL · 29.770 domain chưa gặp · CPU p95 2,31 ms'],
          ['Job Scam', '0,04%', 'báo nhầm', '2 / 4.700 tin VietJobs thật · 17/17 mẫu rủi ro'],
          ['Scam Assistant', '90,91%', 'đúng', '44 mẫu đối chiếu 8 nguồn chính thống'],
          ['Kiểm thử backend', '1.777+', 'test', '537 test bảo mật/fuzz · 9 test PostgreSQL thật'],
        ].map(([h, n, u, s], i) => (
          <div key={h} className="res__tile dk-pop" style={delay(3 + i * 0.6)}>
            <p>{h}</p>
            <div>
              <span className="dk-display-num">{n}</span>
              <small>{u}</small>
            </div>
            <em>{s}</em>
          </div>
        ))}
      </div>
    </Frame>
  )
}

/* ---------------- 13 · Value, limits, roadmap, closing ---------------- */
const ROAD = [
  ['Hôm nay', '4 chức năng Anti-Scam + AI Defense trên 1 backend', ['Web · Mobile · Extension · Telegram', 'Lưu metadata ẩn danh PostgreSQL']],
  ['Ngắn hạn', 'Kiểm định DeepVoice & codec thoại', ['Đối sánh đủ 4 model DeepVoice', 'Benchmark MP3 / telephone']],
  ['Mở rộng', 'Cloud HTTPS & phát hành chính thức', ['Redis rate limit · Web Risk', 'Chrome Web Store · thu âm tab có kiểm soát']],
] as const

export function Closing() {
  return (
    <Frame className="end">
      <div style={at(96, 160, 1200)}>
        <Title kicker="Giá trị thực tiễn" size={60}>
          Trung thực cả về khả năng <em>lẫn giới hạn</em>
        </Title>
      </div>
      <div className="end__road" style={at(96, 372, 1728, 280)}>
        <span className="end__line" aria-hidden />
        {ROAD.map(([when, name, items], i) => (
          <div key={when} className="end__step dk-in" style={delay(2 + i)}>
            <span className="end__dot" />
            <p className="end__when">{when}</p>
            <b>{name}</b>
            <ul>
              {items.map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="end__limits dk-in" style={{ ...at(96, 672, 1728), ...delay(5) }}>
        <span>Hạn chế hiện tại</span>
        <b className="dk-chip">URL model chỉ xét hostname</b>
        <b className="dk-chip">Chưa có CV nhận diện logo toàn trang</b>
        <b className="dk-chip">DeepVoice nhạy codec thoại / MP3</b>
        <b className="dk-chip">Demo local một tiến trình</b>
      </div>
      <div className="end__quote dk-in" style={{ ...at(96, 762, 1728, 210), ...delay(6) }}>
        <img src="/img/assistant.png" alt="" />
        <div>
          <p>
            <b>ShipCODE SENTINAL</b> — Dùng AI có kiểm soát để không ai phải đơn độc trong <em>30 giây</em> đối mặt với bẫy lừa đảo.
          </p>
          <small>Cảm ơn Hội đồng! · Nguyên Khang · Vũ Hoàng Long · Trung Khang · Trung Nghĩa</small>
        </div>
      </div>
    </Frame>
  )
}
