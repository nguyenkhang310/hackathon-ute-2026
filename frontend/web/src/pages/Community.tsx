import { useEffect, useMemo, useState } from 'react'
import I from '../components/icons'
import EmptyState from '../components/ui/EmptyState'
import Glyph from '../components/ui/Glyph'
import SearchField from '../components/ui/SearchField'
import Segmented from '../components/ui/Segmented'
import { useApp } from '../lib/app'
import { fold, num, timeAgo } from '../lib/format'
import type { NavParams, Report, ReportType } from '../lib/models'
import { REPORT_TYPES } from '../lib/reportTypes'
import { useStore } from '../lib/store'

const STATUS: Record<Report['status'], { label: string; cls: string }> = {
  trending: { label: 'Đang lan rộng', cls: 'text-danger-ink' },
  new: { label: 'Mới', cls: 'text-safe-ink' },
  pending: { label: 'Chờ duyệt', cls: 'text-subtle' },
}

type Sort = 'top' | 'new' | 'mine'

export default function Community({ params }: { params?: NavParams }) {
  const { reports, toggleHelpful } = useStore()
  const { navigate, openReport } = useApp()
  const [sort, setSort] = useState<Sort>('top')
  const [type, setType] = useState<'all' | ReportType>('all')
  const [query, setQuery] = useState('')

  useEffect(() => {
    if (params?.query) setQuery(params.query)
  }, [params])

  const list = useMemo(() => {
    const f = fold(query.trim())
    const rows = reports.filter(
      (r) => (type === 'all' || r.type === type) && (sort !== 'mine' || r.mine) && (!f || fold(`${r.title} ${r.entity ?? ''}`).includes(f)),
    )
    return [...rows].sort((a, b) => (sort === 'top' ? b.count - a.count : b.createdAt - a.createdAt))
  }, [reports, sort, type, query])

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center gap-3">
        <Segmented<Sort>
          label="Sắp xếp"
          value={sort}
          onChange={setSort}
          size="sm"
          options={[
            { value: 'top', label: 'Nổi bật' },
            { value: 'new', label: 'Mới nhất' },
            { value: 'mine', label: 'Của tôi' },
          ]}
        />
        <label className="relative">
          <span className="sr-only">Loại</span>
          <select
            value={type}
            onChange={(e) => setType(e.target.value as 'all' | ReportType)}
            className="btn btn-glass h-10 appearance-none pr-9 pl-4"
          >
            <option value="all">Mọi loại</option>
            {REPORT_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
          <I.ChevronDown className="pointer-events-none absolute top-1/2 right-3.5 size-3 -translate-y-1/2 text-muted" />
        </label>
        <SearchField
          value={query}
          onChange={setQuery}
          label="Tìm cảnh báo"
          placeholder="Tìm cảnh báo…"
          className="min-w-0 basis-full sm:basis-auto sm:flex-1"
        />
        <button type="button" onClick={() => openReport()} className="btn btn-primary ml-auto h-10 px-5">
          <I.Plus className="size-3.5" />
          Gửi báo cáo
        </button>
      </div>

      {list.length === 0 ? (
        <div className="card">
          <EmptyState icon={I.Person3Fill} title={sort === 'mine' ? 'Bạn chưa gửi báo cáo nào' : 'Không có cảnh báo phù hợp'} />
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {list.map((r) => {
            const t = REPORT_TYPES.find((x) => x.value === r.type)!
            return (
              <article key={r.id} className="card rise-in flex flex-col gap-4 p-5">
                <div className="flex items-start gap-3.5">
                  <Glyph kind={r.type} />
                  <div className="min-w-0 flex-1">
                    <h3 className="text-[17px] leading-snug font-medium text-ink">{r.title}</h3>
                    <p className="mt-0.5 text-[14px] text-muted">
                      {t.label} · {timeAgo(r.createdAt)}
                    </p>
                  </div>
                  <span className={`chip shrink-0 ${STATUS[r.status].cls}`}>{STATUS[r.status].label}</span>
                </div>
                {r.entity && (
                  <div className="flex h-9 items-center gap-2 rounded-[10px] bg-canvas px-3 font-mono text-[15px] text-ink">
                    <span className="truncate">{r.entity}</span>
                  </div>
                )}
                <div className="mt-auto flex items-center justify-between gap-3">
                  <span className="text-[14px] text-muted">
                    <b className="font-medium text-ink tabular-nums">{num(r.count)}</b> báo cáo
                  </span>
                  <div className="flex gap-2">
                    {r.graphId && (
                      <button
                        type="button"
                        onClick={() => navigate('graph', { graphFocus: r.graphId })}
                        className="btn btn-glass h-9 min-h-11 px-3 text-[14px]"
                      >
                        <I.CircleGridHexFill className="size-3.5" />
                        ScamGraph
                      </button>
                    )}
                    <button
                      type="button"
                      aria-pressed={r.helpfulByMe}
                      aria-label={`Hữu ích, ${r.helpful}`}
                      onClick={() => toggleHelpful(r.id)}
                      className="btn btn-glass h-9 min-h-11 px-3 text-[14px] tabular-nums"
                    >
                      {r.helpfulByMe ? <I.HandThumbsupFill className="size-3.5" /> : <I.HandThumbsup className="size-3.5" />}
                      {r.helpful}
                    </button>
                  </div>
                </div>
              </article>
            )
          })}
        </div>
      )}
    </div>
  )
}
