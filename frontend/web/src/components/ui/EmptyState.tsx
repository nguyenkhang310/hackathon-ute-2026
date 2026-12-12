import type { ReactNode } from 'react'
import type { IconType } from '../icons'

export default function EmptyState({ icon: Icon, title, action }: { icon: IconType; title: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-3 px-6 py-14 text-center">
      <span className="grid size-14 place-items-center rounded-full bg-hover text-muted">
        <Icon className="size-6" />
      </span>
      <p className="text-[17px] font-medium text-ink">{title}</p>
      {action}
    </div>
  )
}
