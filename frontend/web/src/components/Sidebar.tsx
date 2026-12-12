import AccountAvatar from './AccountAvatar'
import { Fragment, useEffect, useLayoutEffect, useRef, useState } from 'react'
import logo from '../assets/shipcode-logo.png'
import type { PageId } from '../lib/models'
import { NAV_GROUPS, PAGES, type PageDef } from '../lib/pages'
import { usePendingCount } from '../lib/aiDefenseStore'
import { useStore } from '../lib/store'
import I from './icons'
import Wordmark from './Wordmark'

interface Props {
  active: PageId
  onSelect: (id: PageId) => void
  variant?: 'rail' | 'drawer'
  collapsed?: boolean
  onToggle?: () => void
  onClose?: () => void
}

export default function Sidebar({ active, onSelect, variant = 'rail', collapsed = false, onToggle, onClose }: Props) {
  const { history, profile } = useStore()
  const pendingProposals = usePendingCount(true)
  const isCollapsed = variant === 'rail' && collapsed
  const rootRef = useRef<HTMLDivElement>(null)
  const navRef = useRef<HTMLElement>(null)
  const [selection, setSelection] = useState({ top: 0, height: 0 })
  const [tip, setTip] = useState<{ label: string; x: number; y: number } | null>(null)

  useEffect(() => {
    const root = rootRef.current
    const motion = window.matchMedia('(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)')
    if (!root || !isCollapsed) return
    const buttons = [...root.querySelectorAll<HTMLButtonElement>('.sidebar-item')]
    let frame = 0
    let pointerY = 0

    const reset = () => {
      cancelAnimationFrame(frame)
      frame = 0
      root.classList.remove('dock-hovering')
      for (const button of buttons) {
        button.style.removeProperty('--dock-scale')
        button.style.removeProperty('--dock-shift')
      }
    }
    const paint = () => {
      frame = 0
      for (const button of buttons) {
        const rect = button.getBoundingClientRect()
        const distance = Math.min(Math.abs(pointerY - rect.top - rect.height / 2) / 90, 1)
        const influence = (Math.cos(distance * Math.PI) + 1) / 2
        button.style.setProperty('--dock-scale', String(1 + influence * 0.5))
        button.style.setProperty('--dock-shift', `${influence * 4}px`)
      }
    }
    const move = (event: PointerEvent) => {
      if (!motion.matches || event.pointerType !== 'mouse') return
      if (!(event.target instanceof Element) || !event.target.closest('.sidebar-nav, .sidebar-bottom')) {
        reset()
        return
      }
      pointerY = event.clientY
      root.classList.add('dock-hovering')
      if (!frame) frame = requestAnimationFrame(paint)
    }
    root.addEventListener('pointermove', move)
    root.addEventListener('pointerleave', reset)
    root.addEventListener('scroll', reset, true)
    motion.addEventListener('change', reset)
    return () => {
      reset()
      root.removeEventListener('pointermove', move)
      root.removeEventListener('pointerleave', reset)
      root.removeEventListener('scroll', reset, true)
      motion.removeEventListener('change', reset)
    }
  }, [isCollapsed])

  useLayoutEffect(() => {
    const nav = navRef.current
    const selected = nav?.querySelector<HTMLElement>('[aria-current="page"]')
    if (!nav) return
    if (!selected) {
      setSelection(current => ({ ...current, height: 0 }))
      return
    }
    const update = () => {
      const parent = nav.getBoundingClientRect()
      const child = selected.getBoundingClientRect()
      setSelection({ top: child.top - parent.top + nav.scrollTop, height: child.height })
    }
    update()
    const observer = new ResizeObserver(update)
    observer.observe(nav)
    return () => observer.disconnect()
  }, [active, isCollapsed])

  const badges: Partial<Record<PageId, number>> = {
    history: history.length,
    agents: pendingProposals,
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
        aria-label={p.label}
        onMouseEnter={(e) => showTip(e.currentTarget, p.label)}
        onMouseLeave={() => setTip(null)}
        onFocus={(e) => showTip(e.currentTarget, p.label)}
        onBlur={() => setTip(null)}
        className={`sidebar-item ${sel ? 'sidebar-item-active' : ''}`}
      >
        <span className="sidebar-icon relative grid size-6 shrink-0 place-items-center">
          <Icon className={`size-[22px] ${sel ? 'text-orange' : ''}`} />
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
      className={`sidebar-glass flex h-full flex-col ${variant === 'drawer' ? 'sidebar-drawer' : ''} ${
        isCollapsed ? 'is-collapsed' : ''
      }`}
    >
      <div className="sidebar-brand">
        <img src={logo} alt="ShipCODE" width={40} height={38} className="size-10 shrink-0 object-contain" draggable={false} />
        <span className="nav-label min-w-0 flex-1">
          <Wordmark className="text-[25px]" />
        </span>
        {variant === 'rail' && onToggle && (
          <button type="button" onClick={() => { setTip(null); onToggle() }} aria-label={isCollapsed ? 'Mở rộng thanh bên' : 'Thu gọn thanh bên'} aria-expanded={!isCollapsed} className="sidebar-toggle">
            <I.ChevronRight className={`size-4 ${isCollapsed ? '' : 'rotate-180'}`} />
          </button>
        )}
        {onClose && (
          <button type="button" onClick={onClose} aria-label="Đóng menu" className="icon-btn size-9">
            <I.Xmark className="size-5" />
          </button>
        )}
      </div>
      <nav ref={navRef} aria-label="Điều hướng chính" className="sidebar-nav no-scrollbar">
        <span className="sidebar-selection" aria-hidden="true" style={{ height: selection.height, opacity: selection.height ? 1 : 0, transform: `translateY(${selection.top}px)` }} />
        <div className="flex min-h-full flex-col">
          {NAV_GROUPS.map((g) => (
            <Fragment key={g.id}>
              {g.label && (
                <div className="relative mt-5 mb-1 h-6" aria-hidden={isCollapsed}>
                  <p className="nav-label eyebrow absolute inset-0 flex items-center gap-2 px-[14px] whitespace-nowrap">
                    {g.label}
                  </p>
                  <span className="nav-rule absolute top-1/2 left-1/2 h-px w-6 -translate-x-1/2 bg-line" />
                </div>
              )}
              <div className="space-y-0.5">{PAGES.filter((p) => p.group === g.id).map(item)}</div>
            </Fragment>
          ))}
        </div>
      </nav>
      <nav className="sidebar-bottom" aria-label="Trợ giúp và cài đặt">
        {PAGES.filter(p => p.group === 'personal').map(item)}
      </nav>

      <div className="sidebar-account flex h-14 shrink-0 items-center gap-2.5 pr-3 pl-[18px]">
        <span className="grid size-7 shrink-0 place-items-center rounded-full bg-navy text-[12px] font-medium text-white">
          <AccountAvatar />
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
