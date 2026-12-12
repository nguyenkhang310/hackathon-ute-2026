import { RISK } from '../../lib/labels'
import type { RiskLevel } from '../../lib/types'

/** Quiet status: small dot + neutral label. */
export default function RiskChip({ level }: { level: RiskLevel }) {
  const t = RISK[level]
  return (
    <span className="inline-flex shrink-0 items-center gap-1.5 text-[14px] whitespace-nowrap text-subtle">
      <span className={`size-1.5 rounded-full ${t.dot}`} />
      {t.short}
    </span>
  )
}
