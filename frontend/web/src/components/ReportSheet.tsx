import { useEffect, useState } from 'react'
import { useApp } from '../lib/app'
import { GRAPH_NODES } from '../lib/demoData'
import { maskDigits } from '../lib/format'
import type { ReportDraft, ReportType } from '../lib/models'
import { useStore } from '../lib/store'
import { REPORT_TYPES } from '../lib/reportTypes'
import Segmented from './ui/Segmented'
import Sheet from './ui/Sheet'
import Switch from './ui/Switch'

const EMPTY: ReportDraft = { type: 'message', title: '', entity: '', detail: '', anonymous: true }

const ENTITY_HINT: Record<ReportType, string> = {
  message: 'Số điện thoại hoặc tên miền',
  link: 'https://…',
  call: 'Số điện thoại',
  job: 'Tên miền hoặc số điện thoại',
  bank: 'Số tài khoản',
}

export default function ReportSheet({ prefill, onClose }: { prefill: Partial<ReportDraft> | null; onClose: () => void }) {
  const { addReport, addNotification } = useStore()
  const { toast } = useApp()
  const [d, setD] = useState<ReportDraft>(EMPTY)

  useEffect(() => {
    if (prefill) setD({ ...EMPTY, ...prefill })
  }, [prefill])

  const submit = () => {
    if (!d.title.trim()) return
    const raw = d.entity.trim()
    const entity = raw ? (/^[\d\s.+•-]+$/.test(raw) ? maskDigits(raw) : raw) : null
    const graph = entity ? GRAPH_NODES.find((n) => n.value === entity) : undefined
    addReport({ type: d.type, title: d.title.trim(), entity, graphId: graph?.id })
    addNotification({
      title: 'Báo cáo của bạn đang chờ duyệt',
      kind: 'community',
      target: { page: 'community' },
    })
    toast('Đã gửi báo cáo')
    onClose()
  }

  const field = 'well block w-full rounded-[16px] px-4 text-[17px] text-ink placeholder:text-[#9aa2b4]'

  return (
    <Sheet
      open={!!prefill}
      onClose={onClose}
      title="Báo cáo lừa đảo"
      footer={
        <>
          <button type="button" onClick={onClose} className="btn btn-glass h-10 px-5">
            Hủy
          </button>
          <button type="button" onClick={submit} disabled={!d.title.trim()} className="btn btn-primary">
            Gửi báo cáo
          </button>
        </>
      }
    >
      <div className="space-y-4">
        <div className="no-scrollbar -mx-1 overflow-x-auto px-1">
          <Segmented<ReportType> label="Loại" value={d.type} onChange={(type) => setD({ ...d, type })} size="sm" options={REPORT_TYPES} />
        </div>
        <label className="block">
          <span className="mb-1.5 block px-1 text-[14px] font-medium text-muted">Tiêu đề</span>
          <input
            className={`${field} h-12`}
            value={d.title}
            onChange={(e) => setD({ ...d, title: e.target.value })}
            placeholder="Ví dụ: Giả danh ngân hàng đòi OTP"
          />
        </label>
        <label className="block">
          <span className="mb-1.5 block px-1 text-[14px] font-medium text-muted">Đối tượng liên quan</span>
          <input
            className={`${field} h-12 font-mono text-[16px]`}
            value={d.entity}
            onChange={(e) => setD({ ...d, entity: e.target.value })}
            placeholder={ENTITY_HINT[d.type]}
            autoComplete="off"
            spellCheck={false}
          />
        </label>
        <label className="block">
          <span className="mb-1.5 block px-1 text-[14px] font-medium text-muted">Chi tiết</span>
          <textarea
            rows={3}
            className={`${field} resize-none py-3`}
            value={d.detail}
            onChange={(e) => setD({ ...d, detail: e.target.value })}
            placeholder="Không ghi mã OTP hay mật khẩu"
          />
        </label>
        <div className="flex items-center justify-between gap-4 rounded-[16px] bg-white px-4 py-3 border border-line">
          <span className="text-[16px] font-medium text-ink">Gửi ẩn danh</span>
          <Switch checked={d.anonymous} onChange={(anonymous) => setD({ ...d, anonymous })} label="Gửi ẩn danh" />
        </div>
      </div>
    </Sheet>
  )
}
