import { Fragment, useRef, useState } from 'react'
import logo from '../assets/shipcode-logo.png'
import type { PageId } from '../lib/models'
import { NAV_GROUPS, PAGES, type PageDef } from '../lib/pages'
import { useStore } from '../lib/store'
import I from './icons'
import Wordmark from './Wordmark'
import { initials } from '../lib/format'

interface Props {
  active: PageId
  onSelect: (id: PageId) => void
  variant?: 'rail' | 'drawer'
  collapsed?: boolean
  onToggle?: () => void
  onClose?: () => void
}

export default function Sidebar({ active, onSelect, variant = 'rail', collapsed = false, onToggle, onClose }: Props) {
  const { approvals, history, profile } = useStore()
  const isCollapsed = variant === 'rail' && collapsed
  const rootRef = useRef<HTMLDivElement>(null)
  const [tip, setTip] = useState<{ label: string; x: number; y: number } | null>(null)

  const badges: Partial<Record<PageId, number>> = {
    history: history.length,
    agents: approvals.length,
  }

  const showTip = (el: HTMLElement, label: string) => {
    if (!isCollapsed || !rootRef.current) return
    const r = el.getBoundingClientRect()
    setTip({
      label,
      x: rootRef.current.getBoundingClientRect().right + 8,
      y: r.top + r.height / 2,
    })
  }

  const item = (p: PageDef) => {
    const sel = p.id === active
    const Icon = p.icon
    const badge = badges[p.id]
    return (
      <button
        key={p.id}
        type="button"
        onClick={() => onSelect(p.id)}
        aria-current={sel ? 'page' : undefined}
        aria-label={isCollapsed ? p.label : undefined}
        onMouseEnter={(e) => showTip(e.currentTarget, p.label)}
        onMouseLeave={() => setTip(null)}
        onFocus={(e) => showTip(e.currentTarget, p.label)}
        onBlur={() => setTip(null)}
        className={`flex h-12 w-full items-center gap-3 rounded-full pr-3 pl-[14px] text-left text-[16px] transition-colors ${
          sel ? 'is-selected font-medium text-ink' : 'text-subtle hover:bg-hover hover:text-ink'
        }`}
      >
        <span className="relative grid size-5 shrink-0 place-items-center">
          <Icon className={`size-5 ${sel ? 'text-orange' : ''}`} />
          {isCollapsed && p.id === 'agents' && !!badge && (
            <span className="absolute -top-0.5 -right-0.5 size-2 rounded-full bg-flag ring-2 ring-canvas" />
          )}
        </span>
        <span className="nav-label min-w-0 flex-1 truncate whitespace-nowrap">{p.label}</span>
        {!!badge && (
          <span
            className={`nav-label text-[14px] tabular-nums ${
              p.id === 'agents' ? 'grid h-5 min-w-5 place-items-center rounded-full bg-flag px-1.5 font-medium text-white' : 'text-muted'
            }`}
          >
            {badge}
          </span>
        )}
      </button>
    )
  }

  return (
    <div
      ref={rootRef}
      className={`flex h-full flex-col bg-canvas ${variant === 'rail' ? 'border-r border-line' : 'rounded-r-[20px]'} ${
        isCollapsed ? 'is-collapsed' : ''
      }`}
    >
      <div className="flex h-16 shrink-0 items-center gap-2.5 pr-3 pl-4">
        <img src={logo} alt="ShipCODE" width={40} height={38} className="size-10 shrink-0 object-contain" draggable={false} />
        <span className="nav-label min-w-0 flex-1">
          <Wordmark className="text-[24px]" />
        </span>
        {variant === 'rail' && onToggle && !isCollapsed && (
          <button type="button" onClick={onToggle} aria-label="Thu gọn thanh bên" aria-expanded className="icon-btn size-9">
            <I.DockLeft className="size-5" />
          </button>
        )}
        {onClose && (
          <button type="button" onClick={onClose} aria-label="Đóng menu" className="icon-btn size-9">
            <I.Xmark className="size-5" />
          </button>
        )}
      </div>
      {isCollapsed && onToggle && (
        <div className="px-3 pb-1">
          <button
            type="button"
            onClick={() => {
              setTip(null)
              onToggle()
            }}
            aria-label="Mở rộng thanh bên"
            aria-expanded={false}
            className="icon-btn mx-auto size-10"
          >
            <I.DockRight className="size-5" />
          </button>
        </div>
      )}

      <nav aria-label="Điều hướng chính" className="no-scrollbar min-h-0 flex-1 overflow-x-hidden overflow-y-auto px-3 pb-3">
        <div className="flex min-h-full flex-col">
          {NAV_GROUPS.map((g) => (
            <Fragment key={g.id}>
              {g.label && (
                <div className="relative mt-5 mb-1 h-6" aria-hidden={isCollapsed}>
                  <p className="nav-label eyebrow absolute inset-0 flex items-center gap-2 px-[14px] whitespace-nowrap">
                    {g.label}
                    {g.tag && <span className="rounded bg-active px-1.5 text-[12px] font-medium tracking-normal">{g.tag}</span>}
                  </p>
                  <span className="nav-rule absolute top-1/2 left-1/2 h-px w-6 -translate-x-1/2 bg-line" />
                </div>
              )}
              <div className="space-y-0.5">{PAGES.filter((p) => p.group === g.id).map(item)}</div>
            </Fragment>
          ))}
          <div className="mt-auto space-y-0.5 pt-6">{PAGES.filter((p) => p.group === 'personal').map(item)}</div>
        </div>
      </nav>

      <div className="flex h-14 shrink-0 items-center gap-2.5 border-t border-line pr-3 pl-[18px]">
        <span className="grid size-7 shrink-0 place-items-center rounded-full bg-navy text-[12px] font-medium text-white">
          {initials(profile.name)}
        </span>
        <span className="nav-label min-w-0 truncate text-[15px] text-subtle">{profile.email}</span>
      </div>

      {tip && (
        <div
          role="tooltip"
          className="pointer-events-none fixed z-50 -translate-y-1/2 rounded-md bg-[#3c4043] px-2 py-1 text-[14px] whitespace-nowrap text-white"
          style={{ left: tip.x, top: tip.y }}
        >
          {tip.label}
        </div>
      )}
    </div>
  )
}
