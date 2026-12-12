import { Frame, Title, at, delay } from '../engine/Frame'

/* ---------------- B1 · Use case + full sequence ---------------- */
const UC = [
  'Kiểm tra tin nhắn & ảnh chụp / biên lai',
  'Kiểm tra URL & giải mã ảnh QR',
  'Xem quan hệ tên miền trên ScamGraph (URL vừa nhập)',
  'Đánh giá tin / link tuyển dụng công khai',
  'Kiểm tra file ghi âm WAV/MP3',
  'Xem mức nguy cơ, trích dẫn & hướng xử lý',
  'Đồng ý (opt-in) trước khi gửi ảnh/âm thanh tới AI',
]
const SEQ = [
  'Người dùng gửi tin rủ CTV kèm MST & link đăng nhập lạ',
  'Client → POST /api/v1/analyze (module_hint=job_scam)',
  'API → Preprocessing: extract_entities() + mask_text()',
  'PreparedInput: URL giữ trong RAM, SĐT/STK đã che',
  'API → Scam Assistant: analyze_shared()',
  'Assistant → Gemini [Call 1/3]: JSON trích dẫn',
  'Kiểm khớp chuỗi con & phủ định → Result 1',
  'API → Job Scam: job_result()',
  'Job → Gemini [Call 2/3] + rule_reviews',
  'Job → VietQR: tra MST (timeout 4–5 s)',
  'Result 2: Scorecard 0–100, lương, căn cứ pháp lý',
  'API → Phishing: analyze_phishing() · không fetch URL',
  'Phishing → Safe Browsing v5: chỉ root domain',
  'Result 3: Rules + RF 64 cây + TI',
  'Max-risk fusion (MULTI) + public_text()',
  'DB: BEGIN → INSERT case, signal, module_execution → COMMIT',
  'Lỗi DB → rollback, hạ SAFE xuống UNKNOWN',
  'HTTP 200 AnalysisResponse → hiển thị cảnh báo & bước hành động',
]

export function BackupUseCase() {
  return (
    <Frame className="bk">
      <div style={at(96, 150, 1700)}>
        <Title kicker="Phụ lục B1" size={50}>
          Use Case &amp; <em>Sequence 18 bước</em>
        </Title>
      </div>
      <div className="bk__uc" style={at(96, 280, 800, 690)}>
        <div className="bk__actor dk-in" style={{ ...at(0, 150), ...delay(2) }}>
          <span>👤</span>
          <b>Người dùng phổ thông</b>
          <small>Phụ huynh · sinh viên · không cần tài khoản</small>
        </div>
        <div className="bk__actor dk-in" style={{ ...at(0, 470), ...delay(2.5) }}>
          <span>🛠️</span>
          <b>Người vận hành</b>
          <small>Dashboard metadata · CLI chỉ đọc</small>
        </div>
        <div className="bk__system">
          <p>Hệ thống ShipCODE SENTINAL</p>
          {UC.map((u, i) => (
            <span key={u} className="dk-in" style={delay(3 + i * 0.3)}>
              {u}
            </span>
          ))}
          <span className="is-op dk-in" style={delay(6)}>
            Xem báo cáo metadata & benchmark chỉ đọc
          </span>
        </div>
      </div>
      <ol className="bk__seq" style={at(940, 280, 884, 700)}>
        {SEQ.map((s, i) => (
          <li key={s} className="dk-in" style={delay(2 + i * 0.15)}>
            <b>{i + 1}</b>
            {s}
          </li>
        ))}
      </ol>
    </Frame>
  )
}

/* ---------------- B2 · ERD + masking ---------------- */
const MASK = [
  ['SĐT', 'Gọi 0912345678', 'Gọi 091*****78'],
  ['Số tài khoản', 'STK 0071000123456', 'STK **********456'],
  ['CCCD', 'CCCD 079203001234', 'CCCD *********234'],
  ['OTP', 'Mã OTP là 482913', 'Mã OTP là ******'],
  ['Mật khẩu', 'mật khẩu: Abc@12345', 'mật khẩu: ***'],
  ['Email', 'nguyenvana@gmail.com', 'n***@gmail.com'],
  ['Token URL', '…/login?token=abcd1234', '…/login?token=***'],
]

export function BackupData() {
  return (
    <Frame className="bk">
      <div style={at(96, 150, 1700)}>
        <Title kicker="Phụ lục B2" size={50}>
          Schema PostgreSQL &amp; <em>che dữ liệu nhạy cảm</em>
        </Title>
      </div>
      <div className="bk__erd" style={at(96, 290, 820)}>
        {[
          ['analysis_case', ['id uuid PK', 'created_at timestamptz · INDEX', 'input_type CHECK text|url|image|qr|audio|job', 'status CHECK ANALYZED|NEED_REVIEW|PARTIAL|ERROR', 'category CHECK 6 giá trị', 'risk_level CHECK SAFE|SUSPICIOUS|DANGEROUS|UNKNOWN', 'risk_score CHECK IS NULL', 'analysis_mode CHECK REAL|RULES_ONLY|MOCK', 'entities_masked jsonb object']],
          ['signal', ['id PK · case_id FK ON DELETE CASCADE', 'module CHECK 4 module · code', 'severity CHECK low…critical', 'hard CHECK NOT hard OR (rule AND high/critical)', 'source CHECK rule|model|reputation', 'evidence_masked ≤ 320 · contributors jsonb array']],
          ['module_execution', ['id PK · case_id FK · UNIQUE(case_id, module)', 'status CHECK SUCCEEDED|PARTIAL|FAILED|NOT_SUPPORTED', 'safe_error_code NULL hoặc 11 mã an toàn']],
        ].map(([t, rows], i) => (
          <div key={t as string} className="bk__table dk-in" style={delay(2 + i)}>
            <b>{t}</b>
            {(rows as string[]).map((r) => (
              <span key={r}>{r}</span>
            ))}
          </div>
        ))}
      </div>
      <div style={at(980, 290, 844)}>
        <p className="bk__h dk-in" style={delay(3)}>
          mask_text() — output thật trên chuỗi tổng hợp
        </p>
        <table className="bk__mask dk-in" style={delay(3.5)}>
          <tbody>
            {MASK.map(([k, a, b]) => (
              <tr key={k}>
                <th>{k}</th>
                <td>{a}</td>
                <td>→</td>
                <td>
                  <code>{b}</code>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="bk__fuzz dk-in" style={delay(5)}>
          <div>
            <b>30.000</b>
            <small>chuỗi fuzz kiểm lộ PII / crash</small>
          </div>
          <div>
            <b>5.000</b>
            <small>file hỏng: magic-bytes, pixel-bomb</small>
          </div>
          <div>
            <b>537</b>
            <small>test bảo mật/fuzz</small>
          </div>
        </div>
      </div>
    </Frame>
  )
}

/* ---------------- B3 · Detailed metrics ---------------- */
export function BackupMetrics() {
  return (
    <Frame className="bk">
      <div style={at(96, 150, 1700)}>
        <Title kicker="Phụ lục B3" size={50}>
          Số liệu chi tiết <em>Phishing &amp; DeepVoice</em>
        </Title>
      </div>
      <div style={at(96, 285, 830)}>
        <p className="bk__h dk-in" style={delay(2)}>
          Phishing · UCI PhiUSIIL · 33.957 URL test · 29.770 domain chưa gặp
        </p>
        <table className="bk__tbl dk-in" style={delay(2.5)}>
          <thead>
            <tr>
              <th>Phương pháp</th>
              <th>Precision</th>
              <th>Recall</th>
              <th>F1</th>
              <th>p95 CPU</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Quy tắc</td>
              <td>100%</td>
              <td>0,78%</td>
              <td>1,55%</td>
              <td>0,098 ms</td>
            </tr>
            <tr>
              <td>Logistic Regression</td>
              <td>81,53%</td>
              <td>62,55%</td>
              <td>70,79%</td>
              <td>—</td>
            </tr>
            <tr className="is-hi">
              <td>Random Forest 64 cây</td>
              <td>81,65%</td>
              <td>67,95%</td>
              <td>74,17%</td>
              <td>2,31 ms</td>
            </tr>
            <tr>
              <td>RF hoặc quy tắc</td>
              <td>81,65%</td>
              <td>67,95%</td>
              <td>74,17%</td>
              <td>2,29 ms</td>
            </tr>
          </tbody>
        </table>
        <p className="bk__small dk-in" style={delay(3)}>
          Trạng thái EXPLORATORY_REUSED_TEST_SPLIT; tách theo tên miền. Mô hình v1 F1 ~99,48% đã bị loại do học vẹt dấu vết thu thập (www/scheme/path).
        </p>
      </div>
      <div style={at(994, 285, 830)}>
        <p className="bk__h dk-in" style={delay(3)}>
          DeepVoice · Ishiki pilot · 600 bonafide + 600 spoof (raw)
        </p>
        <table className="bk__tbl dk-in" style={delay(3.5)}>
          <thead>
            <tr>
              <th>Chỉ số</th>
              <th>Pretrained</th>
              <th>+ head H100</th>
            </tr>
          </thead>
          <tbody>
            {[
              ['Precision', '75,21%', '85,48%'],
              ['Recall spoof', '60,17%', '85,33%'],
              ['F1', '66,85%', '85,40%'],
              ['ROC-AUC', '0,8119', '0,9319'],
              ['EER (chẩn đoán)', '27,83%', '14,67%'],
              ['FPR', '19,83%', '14,50%'],
            ].map(([a, b, c]) => (
              <tr key={a} className={a === 'F1' ? 'is-hi' : ''}>
                <td>{a}</td>
                <td>{b}</td>
                <td>{c}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="bk__attack dk-in" style={delay(4.5)}>
          <span>
            Voice Conversion <b>278/280 · 99,29%</b>
          </span>
          <span>
            Adversarial <b>213/280 · 76,07%</b>
          </span>
          <span>
            Replay <b>21/40 · 52,50%</b>
          </span>
          <span className="is-bad">
            Telephone: F1 <b>40,16%</b> · VC recall <b>54,64%</b>
          </span>
          <span className="is-bad">
            MP3 64k: FPR <b>55,00%</b>
          </span>
        </div>
        <p className="bk__small dk-in" style={delay(5)}>
          Split 5.600 / 800 / 400 / 1.200; ngưỡng chọn trên calibration/raw; chưa chạm final test.
        </p>
      </div>
    </Frame>
  )
}
