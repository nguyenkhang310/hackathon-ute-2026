import { useState } from 'react'
import I from '../components/icons'
import CardHeader from '../components/ui/CardHeader'
import EmptyState from '../components/ui/EmptyState'
import Glyph from '../components/ui/Glyph'
import Switch from '../components/ui/Switch'
import { useApp } from '../lib/app'
import { SEED_AGENTS } from '../lib/demoData'
import { timeAgo } from '../lib/format'
import { useStore } from '../lib/store'

export default function Agents() {
  const { approvals, resolveApproval, addLog } = useStore()
  const { toast } = useApp()
  const [agents, setAgents] = useState(SEED_AGENTS)
  const anyRunning = agents.some((a) => a.running)

  const setRunning = (id: string, running: boolean) => setAgents((all) => all.map((a) => (a.id === id ? { ...a, running } : a)))

  return (
    <div className="space-y-5">
      <section className="card p-4 sm:p-5">
        <div className="px-2 pt-1">
          <CardHeader
            title="Chờ phê duyệt"
            action={
              <button
                type="button"
                onClick={() => {
                  setAgents((all) => all.map((a) => ({ ...a, running: !anyRunning })))
                  addLog({
                    severity: 'medium',
                    event: anyRunning ? 'Tạm dừng toàn bộ AI Agent' : 'Bật lại toàn bộ AI Agent',
                    source: 'Quản trị',
                    action: 'Ghi nhận',
                  })
                  toast(anyRunning ? 'Đã tạm dừng tất cả' : 'Đã bật lại tất cả')
                }}
                className={`btn btn-glass h-10 ${anyRunning ? 'text-danger-ink' : ''}`}
              >
                {anyRunning ? <I.PauseFill className="size-3.5" /> : <I.PlayFill className="size-3.5" />}
                {anyRunning ? 'Tạm dừng tất cả' : 'Bật lại tất cả'}
              </button>
            }
          />
        </div>
        {approvals.length === 0 ? (
          <EmptyState icon={I.CheckmarkSealFill} title="Không có hành động chờ duyệt" />
        ) : (
          <ul className="divide-y divide-line">
            {approvals.map((a) => (
              <li key={a.id} className="rise-in flex flex-col gap-3 px-2 py-3.5 sm:flex-row sm:items-center">
                <div className="flex min-w-0 flex-1 items-center gap-3.5">
                  <Glyph kind="agent" />
                  <div className="min-w-0">
                    <p className="text-[16px] font-medium text-ink">{a.action}</p>
                    <p className="text-[14px] text-muted">
                      {a.agent} · {timeAgo(a.createdAt)}
                    </p>
                    <p className="mt-1 flex items-center gap-1.5 text-[14px] font-medium text-warn-ink">
                      <I.ExclamationmarkTriangleFill className="size-3.5 text-amber" />
                      {a.reason}
                    </p>
                  </div>
                </div>
                <div className="flex gap-2 sm:shrink-0">
                  <button
                    type="button"
                    onClick={() => {
                      resolveApproval(a, false)
                      toast('Đã từ chối')
                    }}
                    className="btn btn-glass h-10 flex-1 px-4 sm:flex-none"
                  >
                    Từ chối
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      resolveApproval(a, true)
                      toast('Đã phê duyệt')
                    }}
                    className="btn btn-primary h-10 flex-1 px-4 sm:flex-none"
                  >
                    Phê duyệt
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
        {agents.map((ag) => (
          <section key={ag.id} className="card p-5">
            <div className="flex items-center gap-3">
              <Glyph kind="agent" />
              <div className="min-w-0 flex-1">
                <h2 className="text-[17px] font-medium text-ink">{ag.name}</h2>
                <p className="flex items-center gap-1.5 text-[14px] text-muted">
                  <span className={`size-1.5 rounded-full ${ag.running ? 'bg-[#22c55e]' : 'bg-[#b8bfcc]'}`} />
                  {ag.running ? 'Đang chạy' : 'Tạm dừng'}
                </p>
              </div>
              <Switch checked={ag.running} onChange={(v) => setRunning(ag.id, v)} label={`Bật ${ag.name}`} />
            </div>
            <h3 className="eyebrow mt-5 mb-2 px-1">Công cụ</h3>
            <ul className="overflow-hidden rounded-[18px] border border-line bg-white">
              {ag.tools.map((t) => (
                <li key={t.id} className="flex min-h-13 items-center gap-3 border-b border-line px-4 py-2 last:border-0">
                  <span className="flex-1 text-[16px] font-medium text-ink">{t.label}</span>
                  {t.approval && (
                    <span className="chip h-6 bg-hover px-2 text-[13px] text-subtle">
                      <I.LockFill className="size-3" />
                      Cần duyệt
                    </span>
                  )}
                  <Switch
                    checked={t.on}
                    disabled={!ag.running}
                    label={`${t.label} cho ${ag.name}`}
                    onChange={(on) =>
                      setAgents((all) =>
                        all.map((a) =>
                          a.id === ag.id
                            ? {
                                ...a,
                                tools: a.tools.map((x) => (x.id === t.id ? { ...x, on } : x)),
                              }
                            : a,
                        ),
                      )
                    }
                  />
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  )
}
