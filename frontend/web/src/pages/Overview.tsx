import { useMemo } from 'react'
import I from '../components/icons'
import BarChart from '../components/ui/BarChart'
import CardHeader from '../components/ui/CardHeader'
import RiskChip from '../components/ui/RiskChip'
import { useApp } from '../lib/app'
import { DAY, dayLabel, startOfDay, timeAgo, weekdayShort } from '../lib/format'
import { RISK, RISK_ORDER } from '../lib/labels'
import { SCREENS, screenById } from '../lib/screens'
import { useStore } from '../lib/store'
import type { RiskLevel } from '../lib/types'

export default function Overview() {
  const { history, share, approvals, contacts } = useStore()
  const { navigate, openHistory } = useApp()

  const week = useMemo(() => {
    const today = startOfDay(Date.now())
    const days = Array.from({ length: 7 }, (_, i) => ({ start: today - (6 - i) * DAY, total: 0, danger: 0 }))
    const totals: Record<RiskLevel, number> = { DANGEROUS: 0, SUSPICIOUS: 0, SAFE: 0, UNKNOWN: 0 }
    let all = 0
    for (const e of history) {
      const d = days.find((x) => e.createdAt >= x.start && e.createdAt < x.start + DAY)
      if (!d) continue
      d.total += 1
      if (e.response.risk_level === 'DANGEROUS') d.danger += 1
      totals[e.response.risk_level] += 1
      all += 1
    }
    return { days, totals, all }
  }, [history])

  const stats = [
    { label: 'Lượt kiểm tra', value: week.all },
    { label: RISK.DANGEROUS.short, value: week.totals.DANGEROUS },
    { label: RISK.SUSPICIOUS.short, value: week.totals.SUSPICIOUS },
    { label: RISK.SAFE.short, value: week.totals.SAFE },
  ]
  const perScreen = (id: string) => history.filter((e) => e.screen === id && e.createdAt >= week.days[0].start).length
  const pct = (n: number) => (week.all ? Math.round((n / week.all) * 100) : 0)
  const sharingWith = contacts.filter((c) => c.status === 'accepted' && c.alerts).length

  const row = 'flex w-full items-center gap-3 px-5 py-3 text-left transition-colors hover:bg-canvas'

  return (
    <div className="space-y-5">
      {/* Stats strip */}
      <section aria-label="7 ngày qua" className="card grid grid-cols-2 lg:grid-cols-4">
        {stats.map((s, i) => (
          <div
            key={s.label}
            className={`px-6 py-5 ${i % 2 === 1 ? 'border-l border-line' : ''} ${i >= 2 ? 'border-t border-line lg:border-t-0 lg:border-l' : ''}`}
          >
            <p className="text-[13px] text-muted">{s.label}</p>
            <p className="mt-1.5 text-[28px] leading-none font-normal tracking-[-0.02em] text-ink tabular-nums">{s.value}</p>
          </div>
        ))}
      </section>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Chart */}
        <section className="card flex flex-col p-6 lg:col-span-8">
          <CardHeader title="Lượt kiểm tra" action={<span className="text-[13px] text-muted">7 ngày qua</span>} />
          <BarChart
            mono
            emphasizeLast
            ariaLabel={`Lượt kiểm tra 7 ngày qua: ${week.all}`}
            series={[{ key: 'total', label: 'Lượt kiểm tra', color: '#FBAD01' }]}
            data={week.days.map((d, i) => ({
              label: i === 6 ? 'Hôm nay' : weekdayShort(d.start),
              title: dayLabel(d.start),
              values: { total: d.total },
            }))}
          />
        </section>

        {/* Breakdown */}
        <section className="card p-6 lg:col-span-4">
          <CardHeader title="Theo mức nguy cơ" />
          <ul className="space-y-4">
            {RISK_ORDER.map((r) => (
              <li key={r}>
                <div className="flex items-baseline justify-between text-[13.5px]">
                  <span className="text-ink">{RISK[r].short}</span>
                  <span className="text-muted tabular-nums">
                    <span className="text-ink">{week.totals[r]}</span> · {pct(week.totals[r])}%
                  </span>
                </div>
                <div className="mt-2 h-1 overflow-hidden rounded-full bg-hover">
                  <div className="h-full rounded-full bg-amber" style={{ width: `${pct(week.totals[r])}%` }} />
                </div>
              </li>
            ))}
          </ul>
        </section>

        {/* Recent */}
        <section className="card overflow-hidden lg:col-span-8 lg:self-start">
          <div className="px-6 pt-5">
            <CardHeader
              title="Gần đây"
              action={
                <button type="button" onClick={() => navigate('history')} className="btn btn-plain min-h-8">
                  Xem tất cả
                </button>
              }
            />
          </div>
          <ul className="divide-y divide-line border-t border-line">
            {history.slice(0, 6).map((e) => (
              <li key={e.id}>
                <button type="button" onClick={() => openHistory(e.id)} className={`${row} px-6`}>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[14.5px] text-ink">{e.title}</span>
                    <span className="block text-[12.5px] text-muted">
                      {screenById(e.screen).nav} · {timeAgo(e.createdAt)}
                    </span>
                  </span>
                  <RiskChip level={e.response.risk_level} />
                </button>
              </li>
            ))}
          </ul>
        </section>

        <div className="space-y-5 lg:col-span-4">
          <section className="card overflow-hidden">
            <div className="px-5 pt-5">
              <CardHeader title="Kiểm tra nhanh" />
            </div>
            <ul className="divide-y divide-line border-t border-line">
              {SCREENS.map((s) => (
                <li key={s.id}>
                  <button type="button" onClick={() => navigate(s.id)} className={row}>
                    <span className="min-w-0 flex-1 truncate text-[14.5px] text-ink">{s.nav}</span>
                    <span className="text-[13px] text-muted tabular-nums">{perScreen(s.id)}</span>
                    <I.ChevronRight className="size-5 text-[#b0b3b8]" />
                  </button>
                </li>
              ))}
            </ul>
          </section>

          <section className="card overflow-hidden">
            <ul className="divide-y divide-line">
              <li>
                <button type="button" onClick={() => navigate('agents')} className={row}>
                  <span className="min-w-0 flex-1 truncate text-[14.5px] text-ink">Chờ phê duyệt</span>
                  <span className="text-[13px] text-muted tabular-nums">{approvals.length}</span>
                  <I.ChevronRight className="size-5 text-[#b0b3b8]" />
                </button>
              </li>
              <li>
                <button type="button" onClick={() => navigate('contacts')} className={row}>
                  <span className="min-w-0 flex-1 truncate text-[14.5px] text-ink">Người thân nhận cảnh báo</span>
                  <span className="text-[13px] text-muted tabular-nums">{share.highRisk ? sharingWith : 'Tắt'}</span>
                  <I.ChevronRight className="size-5 text-[#b0b3b8]" />
                </button>
              </li>
            </ul>
          </section>
        </div>
      </div>
    </div>
  )
}
