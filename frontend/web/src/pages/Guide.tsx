import I, { type IconType } from '../components/icons'
import { useApp } from '../lib/app'

const STEPS = [
  { t: 'Dán hoặc chọn', d: 'Tin nhắn, liên kết, tin tuyển dụng, ghi âm.' },
  { t: 'Bấm Kiểm tra', d: 'Xem nhãn, bằng chứng và lý do.' },
  { t: 'Làm theo gợi ý', d: 'Còn nghi ngờ thì dừng lại.' },
]

const SIGNS: { icon: IconType; t: string; items: string[] }[] = [
  {
    icon: I.LockFill,
    t: 'Đòi mã OTP, mật khẩu',
    items: ['Ngân hàng không bao giờ hỏi OTP.', 'Không đọc mã cho bất kỳ ai, kể cả người tự xưng nhân viên.'],
  },
  {
    icon: I.BoltFill,
    t: 'Hối thúc chuyển tiền',
    items: ['Dặn giữ bí mật, “đừng gọi cho ai”.', 'Gác máy và gọi lại số bạn đã biết.'],
  },
  {
    icon: I.Link,
    t: 'Liên kết lạ, tên miền nhái',
    items: ['Tự gõ địa chỉ chính thức thay vì bấm liên kết.', 'Kiểm tra kỹ chữ cái trong tên miền.'],
  },
  {
    icon: I.BriefcaseFill,
    t: 'Việc nhẹ lương cao',
    items: ['Không đóng phí trước khi nhận việc.', 'Không nạp tiền để “làm nhiệm vụ”.'],
  },
  {
    icon: I.PhoneFill,
    t: 'Giả danh cơ quan, người thân',
    items: ['Công an không làm việc qua điện thoại hay Zalo.', 'Hỏi một câu chỉ người thân thật mới biết.'],
  },
]

const IF_SCAMMED = [
  'Gọi ngay tổng đài ngân hàng để khóa giao dịch.',
  'Đổi mật khẩu, đăng xuất khỏi các thiết bị lạ.',
  'Lưu tin nhắn, số điện thoại, biên lai làm bằng chứng.',
  'Báo công an nơi gần nhất hoặc gọi 113.',
]

export default function Guide() {
  const { navigate, openReport } = useApp()
  return (
    <div className="grid min-w-0 grid-cols-1 items-start gap-6 xl:grid-cols-2">
      <ol className="grid gap-4 md:grid-cols-3 xl:col-span-2">
        {STEPS.map((s, i) => (
          <li key={s.t} className="card p-5">
            <span className="sun-glass grid size-11 place-items-center rounded-full text-[18px] font-medium text-navy">{i + 1}</span>
            <p className="mt-4 text-[18px] font-medium text-ink">{s.t}</p>
            <p className="mt-0.5 text-[15px] text-muted">{s.d}</p>
          </li>
        ))}
      </ol>

      <section>
        <h2 className="eyebrow mb-2 px-5">Dấu hiệu thường gặp</h2>
        <div className="card overflow-hidden px-1 py-1">
          {SIGNS.map((s) => (
            <details key={s.t} className="border-b border-line last:border-0">
              <summary className="flex min-h-14 cursor-pointer items-center gap-3.5 rounded-2xl px-4 text-[17px] font-medium text-ink hover:bg-hover">
                <span className="grid size-8 place-items-center rounded-full bg-hover text-navy">
                  <s.icon className="size-4" />
                </span>
                <span className="flex-1">{s.t}</span>
                <I.ChevronDown className="chev size-3 text-muted transition-transform duration-300" />
              </summary>
              <ul className="space-y-1.5 pr-4 pb-4 pl-[60px]">
                {s.items.map((x) => (
                  <li key={x} className="text-[16px] text-ink">
                    {x}
                  </li>
                ))}
              </ul>
            </details>
          ))}
        </div>
      </section>

      <section className="card p-6">
        <h2 className="text-[18px] font-medium text-navy">Nếu đã lỡ chuyển tiền</h2>
        <ol className="mt-4 space-y-3">
          {IF_SCAMMED.map((x, i) => (
            <li key={x} className="flex items-start gap-3 text-[16px] text-ink">
              <span className="grid size-6 shrink-0 place-items-center rounded-full bg-navy text-[14px] font-medium text-white">
                {i + 1}
              </span>
              <span className="pt-0.5">{x}</span>
            </li>
          ))}
        </ol>
        <div className="mt-6 flex flex-wrap gap-2">
          <button type="button" onClick={() => navigate('message')} className="btn btn-primary">
            Bắt đầu kiểm tra
          </button>
          <button type="button" onClick={() => openReport()} className="btn btn-glass h-10 px-5">
            <I.ExclamationmarkBubble className="size-4" />
            Báo cáo lừa đảo
          </button>
        </div>
      </section>
    </div>
  )
}
