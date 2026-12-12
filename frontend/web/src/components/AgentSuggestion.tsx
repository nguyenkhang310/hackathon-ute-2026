import { useEffect, useState } from 'react'
import { useApp } from '../lib/app'
import { aiDefense, type Proposal } from '../lib/aiDefenseClient'
import { isLiveCaseId, refreshPending } from '../lib/aiDefenseStore'
import type { AnalyzeResponse } from '../lib/types'
import I from './icons'
import Glyph from './ui/Glyph'

/**
 * After a real backend analysis, asks the server to propose safe internal actions.
 * The server reads its own stored result; nothing from this response is trusted.
 */
export default function AgentSuggestion({ response }: { response: AnalyzeResponse }) {
  const { navigate } = useApp()
  const [items, setItems] = useState<Proposal[] | null>(null)
  const eligible =
    isLiveCaseId(response.case_id) && response.analysis_mode !== 'MOCK' && response.risk_level !== 'SAFE'

  useEffect(() => {
    if (!eligible) return
    const ctrl = new AbortController()
    setItems(null)
    aiDefense
      .createProposals({ case_id: response.case_id }, ctrl.signal)
      .then((r) => {
        setItems(r.items)
        void refreshPending()
      })
      .catch(() => setItems([])) // AI Defense unavailable: the analysis result still stands.
    return () => ctrl.abort()
  }, [eligible, response.case_id])

  const pending = (items ?? []).filter((p) => p.status === 'PROPOSED')
  if (!eligible || pending.length === 0) return null
  return (
    <section className="card rise-in mt-5 flex flex-col gap-4 p-5 sm:flex-row sm:items-center" data-testid="agent-suggestion">
      <Glyph kind="agent" size="lg" />
      <div className="min-w-0 flex-1">
        <p className="text-[17px] font-medium text-navy">Trợ lý an toàn đề xuất {pending.length} thao tác</p>
        <p className="text-[15px] text-muted">{pending.map((p) => p.tool_label_vi).join(' · ')} — chỉ thực hiện khi bạn duyệt, không gửi gì ra ngoài.</p>
      </div>
      <button type="button" className="btn btn-primary h-10 px-5" onClick={() => navigate('agents')}>
        Xem và duyệt
        <I.ChevronRight className="size-4" />
      </button>
    </section>
  )
}
