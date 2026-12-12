import { useState } from 'react'
import I, { type IconType } from '../components/icons'
import BarChart from '../components/ui/BarChart'
import CardHeader from '../components/ui/CardHeader'
import Switch from '../components/ui/Switch'
import { useApp } from '../lib/app'
import { GATEWAY_HOURLY, GATEWAY_REQUESTS, GATEWAY_STATS } from '../lib/demoData'
import { clock, num } from '../lib/format'

const RESULT = {
  blocked: { label: 'Đã chặn', cls: 'text-danger-ink' },
  redacted: { label: 'Đã che dữ liệu', cls: 'text-safe-ink' },
  flagged: { label: 'Gắn cờ', cls: 'text-warn-ink' },
  allowed: { label: 'Cho phép', cls: 'text-subtle' },
} as const

export default function Gateway() {
  const { toast } = useApp()
  const [policies, setPolicies] = useState([
    { id: 'inject', label: 'Chống Prompt Injection', on: true },
    { id: 'pii', label: 'Che dữ liệu cá nhân', on: true },
    { id: 'output', label: 'Kiểm tra đầu ra', on: true },
    { id: 'rate', label: 'Giới hạn tần suất', on: false },
  ])

  const stats: [string, number, IconType, string][] = [
    ['Yêu cầu', GATEWAY_STATS.requests, I.ArrowUpCircleFill, 'text-sky'],
    ['Prompt injection đã chặn', GATEWAY_STATS.injections, I.Nosign, 'text-flag'],
    ['Dữ liệu cá nhân đã che', GATEWAY_STATS.pii, I.EyeSlashFill, 'text-navy'],
    ['Đầu ra bị gắn cờ', GATEWAY_STATS.flagged, I.FlagFill, 'text-amber'],
  ]

  return (
    <div className="grid gap-5 lg:grid-cols-12">
      <div className="grid grid-cols-2 gap-4 lg:col-span-12 lg:grid-cols-4">
        {stats.map(([label, value, Icon, color]) => (
          <div key={label} className="card p-5">
            <p className="flex items-center gap-2 text-[14px] font-medium text-muted">
              <Icon className={`size-4 ${color}`} />
              {label}
            </p>
            <p className="mt-3 text-[30px] leading-none font-normal tracking-[-0.02em] text-ink tabular-nums">{num(value)}</p>
            <p className="mt-1.5 text-[14px] text-muted">24 giờ</p>
          </div>
        ))}
      </div>

      <section className="card p-6 lg:col-span-8">
        <CardHeader
          title="Lưu lượng 24 giờ"
          action={
            <span className="flex items-center gap-3 text-[14px] font-medium text-muted">
              <span className="flex items-center gap-1.5">
                <span className="size-2 rounded-[2px] bg-[#FDE7A6]" />
                Cho phép
              </span>
              <span className="flex items-center gap-1.5">
                <span className="size-2 rounded-[2px] bg-[#E5484D]" />
                Bị chặn
              </span>
            </span>
          }
        />
        <BarChart
          ariaLabel="Yêu cầu theo giờ trong 24 giờ qua"
          labelEvery={6}
          series={[
            { key: 'ok', label: 'Cho phép', color: '#FDE7A6' },
            { key: 'blocked', label: 'Bị chặn', color: '#E5484D' },
          ]}
          data={GATEWAY_HOURLY.map((h, i) => {
            const hour = (new Date().getHours() - 23 + i + 24) % 24
            return {
              label: `${hour}h`,
              title: `${hour}:00 – ${hour}:59`,
              values: { ok: h.total - h.blocked, blocked: h.blocked },
            }
          })}
        />
      </section>

      <section className="card p-6 lg:col-span-4">
        <CardHeader title="Chính sách" />
        <ul className="overflow-hidden rounded-[20px] border border-line bg-white">
          {policies.map((p) => (
            <li key={p.id} className="flex min-h-14 items-center justify-between gap-3 border-b border-line px-4 last:border-0">
              <span className="text-[16px] font-medium text-ink">{p.label}</span>
              <Switch
                checked={p.on}
                label={p.label}
                onChange={(on) => {
                  setPolicies((all) => all.map((x) => (x.id === p.id ? { ...x, on } : x)))
                  toast(`${on ? 'Đã bật' : 'Đã tắt'}: ${p.label}`)
                }}
              />
            </li>
          ))}
        </ul>
      </section>

      <section className="card p-4 sm:p-5 lg:col-span-12">
        <div className="px-2 pt-1">
          <CardHeader title="Yêu cầu gần đây" />
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[680px] text-left">
            <thead>
              <tr className="eyebrow whitespace-nowrap">
                <th className="px-3 pb-2 font-medium">Thời gian</th>
                <th className="px-3 pb-2 font-medium">Ứng dụng</th>
                <th className="px-3 pb-2 font-medium">Yêu cầu</th>
                <th className="px-3 pb-2 font-medium">Kết quả</th>
                <th className="px-3 pb-2 text-right font-medium">Độ trễ</th>
              </tr>
            </thead>
            <tbody>
              {GATEWAY_REQUESTS.map((r) => (
                <tr key={r.id} className="border-t border-line text-[15px]">
                  <td className="px-3 py-3 text-muted tabular-nums">{clock(r.at)}</td>
                  <td className="px-3 py-3 font-medium whitespace-nowrap text-ink">{r.app}</td>
                  <td className="max-w-[360px] truncate px-3 py-3 text-[15px] text-subtle">{r.text}</td>
                  <td className="px-3 py-3">
                    <span className={`chip ${RESULT[r.result].cls}`}>{RESULT[r.result].label}</span>
                  </td>
                  <td className="px-3 py-3 text-right text-muted tabular-nums">{r.ms} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
