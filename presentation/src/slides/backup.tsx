import { User, Wrench } from 'lucide-react'
import { Frame, Title, at, delay } from '../engine/Frame'

/* ---------------- B1 · Use case + sequence ---------------- */
const UC = [
  'Kiểm tra tin nhắn, ảnh chụp, biên lai',
  'Kiểm tra link và ảnh mã QR',
  'Đánh giá tin tuyển dụng',
  'Kiểm tra file ghi âm',
  'Xem mức nguy cơ, bằng chứng, cách xử lý',
  'Đồng ý trước khi gửi ảnh, âm thanh tới AI',
]
const SEQ = [
  'Người dùng gửi tin tuyển dụng kèm link lạ',
  'API nhận yêu cầu, che SĐT, số tài khoản',
  'Trợ lý tin nhắn gọi AI lượt 1, kiểm trích dẫn',
  'Module tuyển dụng gọi AI lượt 2, tra mã số thuế',
  'Module link chạy luật + model, không mở link',
  'Safe Browsing chỉ nhận tên miền gốc',
  'Lấy mức rủi ro cao nhất của các module',
  'Lưu dữ liệu đã che trong 1 giao dịch',
  'Lỗi lưu: không hiện “an toàn”',
  'Trả kết quả, lý do, bước xử lý',
]

export function BackupUseCase() {
  return (
    <Frame className="bk">
      <div style={at(96, 150, 1700)}>
        <Title kicker="Phụ lục B1" size={52}>
          Use case &amp; <em>trình tự xử lý</em>
        </Title>
      </div>
      <div className="bk__uc" style={at(96, 290, 820, 660)}>
        <div className="bk__actor dk-in" style={{ ...at(0, 140), ...delay(2) }}>
          <User size={54} strokeWidth={1.8} />
          <b>Người dùng</b>
          <small>không cần tài khoản</small>
        </div>
        <div className="bk__actor dk-in" style={{ ...at(0, 470), ...delay(2.5) }}>
          <Wrench size={50} strokeWidth={1.8} />
          <b>Người vận hành</b>
          <small>xem báo cáo chỉ đọc</small>
        </div>
        <div className="bk__system">
          <p>Hệ thống SENTINAL</p>
          {UC.map((u, i) => (
            <span key={u} className="dk-in" style={delay(3 + i * 0.3)}>
              {u}
            </span>
          ))}
          <span className="is-op dk-in" style={delay(5.5)}>
            Xem báo cáo dữ liệu đã che
          </span>
        </div>
      </div>
      <ol className="bk__seq" style={at(980, 290, 844, 660)}>
        {SEQ.map((s, i) => (
          <li key={s} className="dk-in" style={delay(2 + i * 0.2)}>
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
  ['Token trong link', '/login?token=abcd1234', '/login?token=***'],
]
const TABLES = [
  ['analysis_case', ['id (khóa chính)', 'loại đầu vào, trạng thái, mức rủi ro', 'risk_score luôn rỗng (CHECK)', 'thực thể đã che (jsonb)']],
  ['signal', ['case_id (khóa ngoại)', 'module, mã dấu hiệu, mức độ', 'cờ “hard” chỉ do luật đặt (CHECK)', 'bằng chứng đã che, tối đa 320 ký tự']],
  ['module_execution', ['case_id (khóa ngoại)', 'mỗi module 1 dòng mỗi lần kiểm tra', 'trạng thái và mã lỗi an toàn']],
] as const

export function BackupData() {
  return (
    <Frame className="bk">
      <div style={at(96, 150, 1700)}>
        <Title kicker="Phụ lục B2" size={52}>
          Cơ sở dữ liệu &amp; <em>che dữ liệu cá nhân</em>
        </Title>
      </div>
      <div className="bk__erd" style={at(96, 290, 820)}>
        {TABLES.map(([t, rows], i) => (
          <div key={t} className="bk__table dk-in" style={delay(2 + i)}>
            <b>{t}</b>
            <ul className="dash">
              {rows.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </div>
        ))}
        <p className="bk__small dk-in" style={delay(5)}>
          Một lần kiểm tra có nhiều dấu hiệu và nhiều module (quan hệ 1 - n)
        </p>
      </div>
      <div style={at(980, 290, 844)}>
        <p className="bk__h dk-in" style={delay(3)}>
          Kết quả che thật của mask_text() trên dữ liệu tổng hợp
        </p>
        <table className="bk__mask dk-in" style={delay(3.5)}>
          <tbody>
            {MASK.map(([k, a, b]) => (
              <tr key={k}>
                <th>{k}</th>
                <td>{a}</td>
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
            <small>chuỗi thử ngẫu nhiên</small>
          </div>
          <div>
            <b>5.000</b>
            <small>file hỏng, file độc</small>
          </div>
          <div>
            <b>537</b>
            <small>test bảo mật</small>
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
        <Title kicker="Phụ lục B3" size={52}>
          Số liệu chi tiết
        </Title>
      </div>
      <div style={at(96, 285, 830)}>
        <p className="bk__h dk-in" style={delay(2)}>
          Phishing: 33.957 link test, 29.770 tên miền chưa từng gặp
        </p>
        <table className="bk__tbl dk-in" style={delay(2.5)}>
          <thead>
            <tr>
              <th>Phương pháp</th>
              <th>Precision</th>
              <th>Recall</th>
              <th>F1</th>
              <th>Thời gian</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Chỉ dùng luật</td>
              <td>100%</td>
              <td>0,78%</td>
              <td>1,55%</td>
              <td>0,1 ms</td>
            </tr>
            <tr>
              <td>Logistic Regression</td>
              <td>81,53%</td>
              <td>62,55%</td>
              <td>70,79%</td>
              <td>-</td>
            </tr>
            <tr className="is-hi">
              <td>Random Forest 64 cây</td>
              <td>81,65%</td>
              <td>67,95%</td>
              <td>74,17%</td>
              <td>2,31 ms</td>
            </tr>
          </tbody>
        </table>
        <p className="bk__small dk-in" style={delay(3)}>
          Bản đầu đạt F1 99,48% nhưng học vẹt dấu vết dữ liệu nên đã bị loại.
        </p>
      </div>
      <div style={at(994, 285, 830)}>
        <p className="bk__h dk-in" style={delay(3)}>
          Giọng nói: 600 giọng thật + 600 giọng giả
        </p>
        <table className="bk__tbl dk-in" style={delay(3.5)}>
          <thead>
            <tr>
              <th>Chỉ số</th>
              <th>Trước</th>
              <th>Sau</th>
            </tr>
          </thead>
          <tbody>
            {[
              ['Precision', '75,21%', '85,48%'],
              ['Recall', '60,17%', '85,33%'],
              ['F1', '66,85%', '85,40%'],
              ['ROC-AUC', '0,8119', '0,9319'],
              ['Báo nhầm (FPR)', '19,83%', '14,50%'],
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
            Chuyển đổi giọng <b>99,29%</b>
          </span>
          <span>
            Tấn công đối kháng <b>76,07%</b>
          </span>
          <span>
            Phát lại <b>52,50%</b>
          </span>
          <span className="is-bad">
            Qua cuộc gọi <b>54,64%</b>
          </span>
          <span className="is-bad">
            MP3 báo nhầm <b>55%</b>
          </span>
        </div>
      </div>
    </Frame>
  )
}
