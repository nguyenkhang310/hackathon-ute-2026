import { useMemo, useState } from 'react'
import I from '../components/icons'
import EmptyState from '../components/ui/EmptyState'
import SearchField from '../components/ui/SearchField'
import Segmented from '../components/ui/Segmented'
import { useApp } from '../lib/app'
import { clock, dayLabel, fold } from '../lib/format'
import type { Severity } from '../lib/models'
import { useStore } from '../lib/store'

const SEV: Record<Severity, { label: string; cls: string; dot: string }> = {
  high: { label: 'Cao', cls: 'text-danger-ink', dot: 'bg-flag' },
  medium: { label: 'Trung bình', cls: 'text-warn-ink', dot: 'bg-amber' },
  low: { label: 'Thấp', cls: 'text-subtle', dot: 'bg-[#b8bfcc]' },
}

export default function Logs() {
  const { logs } = useStore()
  const { toast } = useApp()
  const [sev, setSev] = useState<'all' | Severity>('all')
  const [query, setQuery] = useState('')

  const rows = useMemo(() => {
    const f = fold(query.trim())
    return logs.filter((l) => (sev === 'all' || l.severity === sev) && (!f || fold(`${l.event} ${l.source} ${l.action}`).includes(f)))
  }, [logs, sev, query])

  const exportCsv = () => {
    const esc = (v: string) => `"${v.replace(/"/g, '""')}"`
    const csv = [
      ['Thời gian', 'Mức độ', 'Sự kiện', 'Nguồn', 'Hành động'].join(','),
      ...rows.map((l) => [new Date(l.createdAt).toISOString(), SEV[l.severity].label, l.event, l.source, l.action].map(esc).join(',')),
    ].join('\n')
    const url = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' }))
    const a = document.createElement('a')
    a.href = url
    a.download = 'security-logs.csv'
    a.click()
    URL.revokeObjectURL(url)
    toast('Đã xuất CSV')
  }

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center gap-3">
        <SearchField
          value={query}
          onChange={setQuery}
          label="Tìm nhật ký"
          placeholder="Tìm sự kiện, nguồn…"
          className="w-full sm:w-[280px]"
        />
        <Segmented<'all' | Severity>
          label="Mức độ"
          value={sev}
          onChange={setSev}
          size="sm"
          options={[
            { value: 'all', label: 'Tất cả' },
            { value: 'high', label: 'Cao' },
            { value: 'medium', label: 'Trung bình' },
            { value: 'low', label: 'Thấp' },
          ]}
        />
        <button type="button" onClick={exportCsv} disabled={!rows.length} className="btn btn-glass ml-auto h-10">
          <I.ArrowDownDoc className="size-4" />
          Xuất CSV
        </button>
      </div>

      <section className="card overflow-hidden p-2 sm:p-3">
        {rows.length === 0 ? (
          <EmptyState icon={I.DocTextFill} title="Không có sự kiện phù hợp" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[880px] text-left">
              <thead>
                <tr className="eyebrow whitespace-nowrap">
                  <th className="px-4 py-2.5 font-medium">Thời gian</th>
                  <th className="px-4 py-2.5 font-medium">Mức độ</th>
                  <th className="px-4 py-2.5 font-medium">Sự kiện</th>
                  <th className="px-4 py-2.5 font-medium">Nguồn</th>
                  <th className="px-4 py-2.5 font-medium">Hành động</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((l) => (
                  <tr key={l.id} className="border-t border-line text-[15px] transition-colors hover:bg-hover">
                    <td className="px-4 py-3.5 text-[15px] whitespace-nowrap text-muted tabular-nums">
                      {dayLabel(l.createdAt)}, {clock(l.createdAt)}
                    </td>
                    <td className="px-4 py-3.5">
                      <span className={`chip ${SEV[l.severity].cls}`}>
                        <span className={`size-1.5 rounded-full ${SEV[l.severity].dot}`} />
                        {SEV[l.severity].label}
                      </span>
                    </td>
                    <td className="min-w-[300px] px-4 py-3.5 text-ink">{l.event}</td>
                    <td className="px-4 py-3.5 whitespace-nowrap text-muted">{l.source}</td>
                    <td className="px-4 py-3.5 whitespace-nowrap text-ink">{l.action}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
