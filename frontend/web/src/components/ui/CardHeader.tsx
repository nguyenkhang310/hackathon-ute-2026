import type { ReactNode } from 'react'

export default function CardHeader({ title, action }: { title: string; action?: ReactNode }) {
  return (
    <div className="mb-4 flex min-h-11 flex-wrap items-center justify-between gap-3">
      <h2 className="text-[18px] font-medium text-ink">{title}</h2>
      {action}
    </div>
  )
}
