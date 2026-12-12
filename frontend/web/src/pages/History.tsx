import { useEffect, useMemo, useState } from 'react'
import I from '../components/icons'
import EmptyState from '../components/ui/EmptyState'
import Glyph from '../components/ui/Glyph'
import RiskChip from '../components/ui/RiskChip'
import SearchField from '../components/ui/SearchField'
import Segmented from '../components/ui/Segmented'
import { useApp } from '../lib/app'
import { clock, dayLabel, fold, startOfDay } from '../lib/format'
import type { NavParams } from '../lib/models'
import { SCREENS, screenById } from '../lib/screens'
import { useStore } from '../lib/store'
import type { RiskLevel, ScreenId } from '../lib/types'

type RiskFilter = 'all' | RiskLevel

function TypeSelect({ value, onChange }: { value: 'all' | ScreenId; onChange: (v: 'all' | ScreenId) => void }) {
  return (
    <label className="relative block sm:shrink-0">
      <span className="sr-only">Loại kiểm tra</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value as 'all' | ScreenId)}
        className="btn btn-glass h-11 w-full appearance-none sm:w-auto pr-9 pl-4"
      >
        <option value="all">Mọi loại</option>
        {SCREENS.map((s) => (
          <option key={s.id} value={s.id}>
            {s.nav}
          </option>
        ))}
      </select>
      <I.ChevronDown className="pointer-events-none absolute top-1/2 right-3 size-4 -translate-y-1/2 text-muted" />
    </label>
  )
}

export default function History({ params }: { params?: NavParams }) {
  const { history } = useStore()
  const { openHistory, navigate } = useApp()
  const [query, setQuery] = useState('')
  const [risk, setRisk] = useState<RiskFilter>('all')
  const [type, setType] = useState<'all' | ScreenId>('all')

  useEffect(() => {
    if (params?.query) setQuery(params.query)
  }, [params])

  const groups = useMemo(() => {
    const f = fold(query.trim())
    const rows = history.filter(
      (e) =>
        (risk === 'all' || e.response.risk_level === risk) && (type === 'all' || e.screen === type) && (!f || fold(e.title).includes(f)),
    )
    const map = new Map<number, typeof rows>()
    rows.forEach((e) => {
      const k = startOfDay(e.createdAt)
      map.set(k, [...(map.get(k) ?? []), e])
    })
    return [...map.entries()]
  }, [history, query, risk, type])

  const filtered = query || risk !== 'all' || type !== 'all'

  return (
    <div className="w-full min-w-0">
      <div className="mb-6 flex flex-col gap-3">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <SearchField
            value={query}
            onChange={setQuery}
            label="Tìm trong lịch sử"
            placeholder="Tìm nội dung, tên miền…"
            className="min-w-0 flex-none sm:flex-1"
          />
          <TypeSelect value={type} onChange={setType} />
        </div>
        <div className="py-1">
          <Segmented<RiskFilter>
            label="Lọc theo mức nguy cơ"
            value={risk}
            onChange={setRisk}
            size="sm"
            options={[
              { value: 'all', label: 'Tất cả' },
              { value: 'DANGEROUS', label: 'Nguy cơ cao' },
              { value: 'SUSPICIOUS', label: 'Cần kiểm tra' },
              { value: 'SAFE', label: 'Chưa thấy dấu hiệu' },
              { value: 'UNKNOWN', label: 'Chưa đủ dữ liệu' },
            ]}
          />
        </div>
      </div>

      {groups.length === 0 ? (
        <div className="card">
          <EmptyState
            icon={I.ClockFill}
            title={filtered ? 'Không có kết quả phù hợp' : 'Chưa có lần kiểm tra nào'}
            action={
              filtered ? (
                <button
                  type="button"
                  onClick={() => {
                    setQuery('')
                    setRisk('all')
                    setType('all')
                  }}
                  className="btn btn-glass"
                >
                  Xóa bộ lọc
                </button>
              ) : (
                <button type="button" onClick={() => navigate('message')} className="btn btn-primary">
                  Kiểm tra ngay
                </button>
              )
            }
          />
        </div>
      ) : (
        <div className="space-y-6">
          {groups.map(([day, rows]) => (
            <section key={day}>
              <h2 className="eyebrow mb-2 px-4">{dayLabel(day)}</h2>
              <ul className="card overflow-hidden p-1.5">
                {rows.map((e) => (
                  <li key={e.id} className="border-b border-line last:border-0">
                    <button
                      type="button"
                      onClick={() => openHistory(e.id)}
                      className="grid w-full grid-cols-[auto_minmax(0,1fr)] items-center gap-x-3.5 gap-y-2 rounded-[16px] px-3 py-4 text-left transition-colors hover:bg-hover sm:flex"
                    >
                      <Glyph kind={e.screen} />
                      <span className="min-w-0 flex-1">
                        <span className="block break-words text-[16px] font-medium text-ink">{e.title}</span>
                        <span className="block text-[14px] text-muted">
                          {screenById(e.screen).nav} · {clock(e.createdAt)}
                        </span>
                      </span>
                      <span className="col-start-2 sm:ml-auto">
                        <RiskChip level={e.response.risk_level} />
                      </span>
                      <I.ChevronRight className="hidden size-3 text-[#b3b9c6] sm:block" />
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
    </div>
  )
}
