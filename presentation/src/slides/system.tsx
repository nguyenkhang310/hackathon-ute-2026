import type { CSSProperties } from 'react'
import { Frame, Title, at, delay } from '../engine/Frame'

const box = (x: number, y: number, w: number, h: number, d: number): CSSProperties => ({ ...at(x, y, w, h), ...delay(d) })

/* ---------------- 07 · Architecture & Activity ---------------- */
export function Architecture() {
  const clients = [
    ['Web App', 'React · Vite'],
    ['Mobile', 'Expo · RN'],
    ['Extension', 'MV3 · activeTab'],
    ['Telegram Bot', 'loopback HTTP'],
  ]
  const guards = ['Origin / Host', '≤ 10 MiB · 3 Semaphore', 'Magic-bytes · xóa EXIF', 'Che PII · mask_text']
  const mods = ['Phishing & QR', 'Scam Assistant', 'Job Scam', 'Voice (worker)']
  const cx = (i: number) => 96 + i * 262
  return (
    <Frame className="arch">
      <div style={at(96, 160, 1100)}>
        <Title kicker="Modular Monolith · FastAPI + Pydantic strict" size={50}>
          Kiến trúc tổng thể &amp; <em>luồng hạ cấp an toàn</em>
        </Title>
      </div>

      <svg className="dk-svg" viewBox="0 0 1920 1080" aria-hidden style={{ transform: 'translateY(30px)' }}>
        {clients.map((_, i) => (
          <path key={`c${i}`} className="ln ln--o ln--flow" d={`M${cx(i) + 120} 384 L ${cx(i) + 120} 420`} />
        ))}
        <path className="ln ln--o" d="M606 530 L 606 566" />
        {mods.map((_, i) => (
          <path key={`m${i}`} className="ln ln--flow" d={`M606 646 C 606 666, ${cx(i) + 120} 660, ${cx(i) + 120} 686`} />
        ))}
        {mods.map((_, i) => (
          <path key={`f${i}`} className="ln" d={`M${cx(i) + 120} 766 C ${cx(i) + 120} 782, 420 780, 420 800`} />
        ))}
        <path className="ln ln--o" d="M760 838 L 800 838" />
        <path className="ln ln--dash" d="M216 766 L 216 900" />
        <path className="ln ln--dash" d="M478 766 C 478 860, 520 880, 520 900" />
        <path className="ln ln--dash" d="M740 766 C 740 860, 800 880, 800 900" />
      </svg>

      {clients.map(([t, s], i) => (
        <div key={t} className="dk-box dk-pop" style={box(cx(i), 338, 240, 76, 2 + i * 0.4)}>
          <b>{t}</b>
          <small>{s}</small>
        </div>
      ))}
      <div className="arch__band dk-in" style={box(96, 450, 1026, 110, 4)}>
        <span className="arch__band-title">Biên tin cậy server · kiểm tra 1 lần</span>
        <div className="arch__chev">
          {guards.map((g, i) => (
            <span key={g} style={{ '--i': i } as CSSProperties}>
              {g}
            </span>
          ))}
        </div>
      </div>
      <div className="dk-box dk-box--ink dk-in" style={box(96, 596, 1026, 80, 5)}>
        <b>Orchestrator · AnalysisBudget dùng chung: ≤ 3 lượt AI / case, deadline 60 s</b>
      </div>
      {mods.map((m, i) => (
        <div key={m} className="dk-box dk-in" style={box(cx(i), 716, 240, 80, 6 + i * 0.3)}>
          <b>{m}</b>
          <small>độc lập, không gọi chéo</small>
        </div>
      ))}
      <div className="dk-box dk-box--orange dk-in" style={box(96, 830, 664, 76, 8)}>
        <b>Deterministic Risk Fusion · SAFE Gate</b>
      </div>
      <div className="dk-box dk-box--muted dk-in" style={box(800, 830, 322, 76, 8.5)}>
        <b>PostgreSQL 17</b>
        <small>chỉ metadata đã che</small>
      </div>
      <div className="arch__ext dk-in" style={box(96, 926, 1026, 52, 9)}>
        <span>Gemini · tools tắt · key rotation</span>
        <span>Safe Browsing v5 · chỉ domain gốc</span>
        <span>VietQR MST · timeout 4–5 s</span>
      </div>

      <div className="act" style={at(1236, 168, 588)}>
        <p className="act__title dk-in" style={delay(3)}>
          Activity · mọi nhánh lỗi đều <b>không trả SAFE giả</b>
        </p>
        {(
          [
            ['n', 'Nhận Text · URL · Ảnh · QR · Job · Audio', ''],
            ['g', 'Size / MIME / magic-bytes / rate?', '403·413·415·422·429 · xóa file tạm'],
            ['n', 'Tiền xử lý 1 lần · OCR/ASR opt-in · che PII', ''],
            ['g', 'Đọc được nội dung?', 'UNKNOWN + NEED_REVIEW'],
            ['n', 'Detector: luật + ML local + nguồn + Gemini ≤ 3', ''],
            ['g', 'Lỗi AI / timeout / thiếu nguồn?', 'Giữ cảnh báo local · PARTIAL'],
            ['s', 'SAFE Gate: REAL + 0 tín hiệu + đủ coverage + không phải biên lai/audio', 'Không đạt → giữ cảnh báo / UNKNOWN'],
            ['n', 'Lưu metadata 1 transaction', 'Lỗi DB → PARTIAL, hạ SAFE → UNKNOWN'],
          ] as const
        ).map(([k, t, b], i) => (
          <div key={t} className={`act__row act__row--${k} dk-in`} style={delay(4 + i * 0.6)}>
            <span className="act__node">{t}</span>
            {b && <span className="act__branch">{b}</span>}
          </div>
        ))}
      </div>
    </Frame>
  )
}

/* ---------------- 08 · Orchestration, Gemini control, ERD ---------------- */
const LANES = ['API', 'Assistant', 'Job Scam', 'Phishing', 'Gemini', 'VietQR · SB', 'PostgreSQL']
type Msg = [from: number, to: number, label: string, kind?: 'ai' | 'ext' | 'self' | 'ret' | 'db']
const MSGS: Msg[] = [
  [0, 0, '① extract_entities() + mask_text()', 'self'],
  [0, 1, '② analyze_shared(prepared)'],
  [1, 4, '③ Call 1/3 · JSON trích dẫn → kiểm khớp', 'ai'],
  [0, 2, '④ job_result(prepared)'],
  [2, 4, '⑤ Call 2/3 · rule_reviews', 'ai'],
  [2, 5, '⑥ Tra MST VietQR (4–5 s)', 'ext'],
  [0, 3, '⑦ analyze_phishing · không fetch URL'],
  [3, 5, '⑧ Safe Browsing · chỉ domain gốc', 'ext'],
  [0, 0, '⑨ Max-risk fusion · public_text()', 'self'],
  [0, 6, '⑩ BEGIN → INSERT ×3 → COMMIT', 'db'],
]

export function Orchestration() {
  const lw = 140
  const lx = (i: number) => 60 + i * lw
  const top = 70
  return (
    <Frame className="orc">
      <div style={at(96, 160, 1150)}>
        <Title kicker="Một request · nhiều detector · một ngân sách AI" size={54}>
          Điều phối đa module &amp; <em>Zero-Trust với Gemini</em>
        </Title>
      </div>
      <div className="orc__rules" style={at(96, 318, 1728)}>
        {['≤ 3 lượt AI / case · deadline 60 s', 'Tắt tools & function calling', 'Cấm trường hard, risk_level, risk_score', 'Trích dẫn phải khớp nguyên văn hoặc enum'].map((t, i) => (
          <span key={t} className="dk-chip dk-in" style={delay(2 + i * 0.4)}>
            {t}
          </span>
        ))}
      </div>

      <svg className="orc__seq" viewBox="0 0 1040 560" style={at(70, 380, 1040, 560)} aria-label="Sequence diagram rút gọn">
        {LANES.map((l, i) => (
          <g key={l} className="dk-in" style={delay(2 + i * 0.2)}>
            <rect x={lx(i) - 62} y={0} width={124} height={44} rx={12} className={`orc__lane ${i === 4 ? 'is-ai' : ''}`} />
            <text x={lx(i)} y={28} textAnchor="middle" className="orc__lane-t">
              {l}
            </text>
            <line x1={lx(i)} y1={44} x2={lx(i)} y2={548} className="orc__life" />
          </g>
        ))}
        {MSGS.map(([a, b, label, kind], i) => {
          const y = top + 18 + i * 47
          const x1 = lx(a)
          const x2 = lx(b)
          const self = kind === 'self'
          const cls = kind === 'ai' ? 'is-ai' : kind === 'ext' ? 'is-ext' : kind === 'db' ? 'is-db' : ''
          return (
            <g key={label} className={`orc__msg ${cls} dk-in`} style={delay(4 + i * 0.45)}>
              {self ? (
                <path d={`M${x1} ${y} h 40 v 20 h -40`} />
              ) : (
                <>
                  <line x1={x1} y1={y + 10} x2={x2 + (x2 > x1 ? -8 : 8)} y2={y + 10} />
                  <path d={x2 > x1 ? `M${x2 - 10} ${y + 4} L ${x2} ${y + 10} L ${x2 - 10} ${y + 16}` : `M${x2 + 10} ${y + 4} L ${x2} ${y + 10} L ${x2 + 10} ${y + 16}`} />
                </>
              )}
              <text x={self ? x1 + 50 : Math.min(x1, x2) + 10} y={self ? y + 15 : y + 2} className="orc__msg-t">
                {label}
              </text>
            </g>
          )
        })}
      </svg>

      <div className="erd" style={at(1170, 390, 654, 560)}>
        <svg className="dk-svg" viewBox="0 0 654 560" aria-hidden>
          <path className="ln ln--o" d="M170 214 L 170 300" />
          <path className="ln ln--o" d="M480 214 L 480 300" />
          <path className="ln ln--o" d="M158 288 L 170 300 L 182 288" />
          <path className="ln ln--o" d="M468 288 L 480 300 L 492 288" />
        </svg>
        <div className="erd__t dk-pop" style={{ ...at(80, 0, 494), ...delay(6) }}>
          <b>analysis_case</b>
          <span>id PK · created_at · input_type · status · category</span>
          <span>
            risk_level · <em>risk_score CHECK IS NULL</em> · analysis_mode
          </span>
          <span>entities_masked jsonb (đã che)</span>
        </div>
        <div className="erd__t dk-pop" style={{ ...at(0, 300, 316), ...delay(7) }}>
          <b>signal</b>
          <span>case_id FK · module · code · severity</span>
          <span>
            <em>hard CHECK: chỉ source=rule & high/critical</em>
          </span>
          <span>evidence_masked ≤ 320 ký tự</span>
        </div>
        <div className="erd__t dk-pop" style={{ ...at(338, 300, 316), ...delay(7.5) }}>
          <b>module_execution</b>
          <span>case_id FK · UNIQUE(case_id, module)</span>
          <span>status SUCCEEDED · PARTIAL · FAILED</span>
          <span>safe_error_code (11 mã an toàn)</span>
        </div>
        <p className="erd__cap dk-in" style={{ ...at(0, 500, 654), ...delay(8) }}>
          Không lưu tin nhắn gốc, ảnh, audio hay prompt · AI không thể tự đặt cờ <b>hard</b>
        </p>
      </div>
    </Frame>
  )
}
