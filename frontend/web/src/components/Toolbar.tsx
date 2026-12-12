import AccountAvatar from './AccountAvatar'
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useApp } from '../lib/app'
import { GRAPH_NODES } from '../lib/demoData'
import { fold, timeAgo } from '../lib/format'
import type { AppNotification } from '../lib/models'
import { screenById } from '../lib/screens'
import { useStore } from '../lib/store'
import { useDismiss } from '../lib/useDismiss'
import I from './icons'
import Glyph, { type GlyphKind } from './ui/Glyph'
import RiskChip from './ui/RiskChip'

const field =
  'inline-flex h-12 items-center gap-2 rounded-full bg-hover text-[15px] text-ink transition-[background-color,box-shadow] focus-within:bg-white focus-within:shadow-[inset_0_0_0_1px_#c4c7c5]'

/* ——— Global search: history, community reports and ScamGraph entities ——— */
function GlobalSearch({ compact = false }: { compact?: boolean }) {
  const { history, reports } = useStore()
  const { navigate, openHistory } = useApp()
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const [cursor, setCursor] = useState(-1)
  const wrap = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const close = useCallback(() => setOpen(false), [])
  useDismiss(open, close, wrap)

  type Row = {
    key: string
    group: string
    title: string
    meta: string
    glyph: GlyphKind
    extra?: ReactNode
    go: () => void
  }
  const rows = useMemo<Row[]>(() => {
    const f = fold(q.trim())
    if (!f) return []
    const h: Row[] = history
      .filter((e) => fold(e.title).includes(f))
      .slice(0, 3)
      .map((e) => ({
        key: e.id,
        group: 'Lịch sử',
        title: e.title,
        meta: `${screenById(e.screen).nav} · ${timeAgo(e.createdAt)}`,
        glyph: e.screen,
        extra: <RiskChip level={e.response.risk_level} />,
        go: () => openHistory(e.id),
      }))
    const r: Row[] = reports
      .filter((x) => fold(`${x.title} ${x.entity ?? ''}`).includes(f))
      .slice(0, 3)
      .map((x) => ({
        key: x.id,
        group: 'Cộng đồng',
        title: x.title,
        meta: `${x.count} báo cáo`,
        glyph: x.type,
        go: () => navigate('community', { query: q.trim() }),
      }))
    const g: Row[] = GRAPH_NODES.filter((n) => fold(`${n.value} ${n.sub ?? ''}`).includes(f))
      .slice(0, 3)
      .map((n) => ({
        key: n.id,
        group: 'ScamGraph',
        title: n.value,
        meta: `${n.reports} báo cáo`,
        glyph: n.kind,
        extra: <RiskChip level={n.risk} />,
        go: () => navigate('graph', { graphFocus: n.id }),
      }))
    return [...h, ...r, ...g]
  }, [q, history, reports, navigate, openHistory])

  const pick = (row?: Row) => {
    if (row) row.go()
    else if (q.trim()) navigate('history', { query: q.trim() })
    setOpen(false)
    setQ('')
    input.current?.blur()
  }

  return (
    <div ref={wrap} className={`relative ${compact ? 'w-full' : 'w-[min(320px,30vw)]'}`}>
      <label className={`${field} w-full px-4`}>
        <span className="sr-only">Tìm kiếm</span>
        <I.Search className="size-5 shrink-0 text-subtle" />
        <input
          ref={input}
          type="search"
          value={q}
          onChange={(e) => {
            setQ(e.target.value)
            setOpen(true)
            setCursor(-1)
          }}
          onFocus={() => q && setOpen(true)}
          onKeyDown={(e) => {
            if (e.key === 'ArrowDown') {
              e.preventDefault()
              setCursor((c) => Math.min(rows.length - 1, c + 1))
            } else if (e.key === 'ArrowUp') {
              e.preventDefault()
              setCursor((c) => Math.max(-1, c - 1))
            } else if (e.key === 'Enter') {
              e.preventDefault()
              pick(rows[cursor])
            }
          }}
          role="combobox"
          aria-expanded={open && !!q}
          aria-controls="global-search-results"
          aria-autocomplete="list"
          placeholder="Tìm lịch sử, tên miền, SĐT…"
          className="h-full min-w-0 flex-1 bg-transparent text-[16px] font-normal text-ink outline-none placeholder:text-[#8a93a6] [&::-webkit-search-cancel-button]:hidden"
        />
        {!compact && (
          <kbd className="hidden rounded bg-white px-1.5 py-0.5 font-sans text-[13px] text-muted shadow-[inset_0_0_0_1px_#e3e3e3] xl:inline">
            ↵
          </kbd>
        )}
      </label>

      {open && q.trim() && (
        <div
          id="global-search-results"
          role="listbox"
          className="lg pop-in absolute top-full right-0 left-0 z-40 mt-2 max-h-[420px] min-w-[300px] overflow-y-auto rounded-[24px] bg-white p-2"
        >
          {rows.length === 0 ? (
            <button
              type="button"
              onClick={() => pick()}
              className="flex w-full items-center gap-3 rounded-2xl px-3 py-3 text-left hover:bg-hover"
            >
              <I.ClockFill className="size-4 text-muted" />
              <span className="text-[15px] text-ink">Tìm “{q.trim()}” trong lịch sử</span>
            </button>
          ) : (
            rows.map((row, i) => (
              <div key={row.key}>
                {(i === 0 || rows[i - 1].group !== row.group) && <p className="eyebrow px-3 pt-2.5 pb-1">{row.group}</p>}
                <button
                  type="button"
                  role="option"
                  aria-selected={cursor === i}
                  onMouseEnter={() => setCursor(i)}
                  onClick={() => pick(row)}
                  className={`flex w-full items-center gap-3 rounded-2xl px-2.5 py-2 text-left ${cursor === i ? 'bg-hover' : ''}`}
                >
                  <Glyph kind={row.glyph} size="sm" />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[15px] font-medium text-ink">{row.title}</span>
                    <span className="block truncate text-[14px] text-muted">{row.meta}</span>
                  </span>
                  {row.extra}
                </button>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  )
}

const NOTIF_GLYPH: Record<AppNotification['kind'], GlyphKind> = {
  community: 'call',
  contacts: 'message',
  agents: 'agent',
  history: 'shield',
}

function Notifications() {
  const { notifications, readNotification, readAllNotifications } = useStore()
  const { navigate } = useApp()
  const [open, setOpen] = useState(false)
  const wrap = useRef<HTMLDivElement>(null)
  const btn = useRef<HTMLButtonElement>(null)
  const close = useCallback(() => setOpen(false), [])
  useDismiss(open, close, wrap, btn)
  const unread = notifications.filter((n) => n.unread).length

  return (
    <div ref={wrap} className="relative">
      <button
        ref={btn}
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-label={unread ? `Thông báo, ${unread} chưa đọc` : 'Thông báo'}
        className="icon-btn relative"
      >
        <I.BellFill className="size-[22px]" />
        {unread > 0 && <span className="absolute top-2 right-2 size-2 rounded-full bg-flag ring-2 ring-white" />}
      </button>
      {open && (
        <div className="lg pop-in absolute top-full right-0 z-40 mt-2 w-[min(360px,calc(100vw-24px))] rounded-[24px] bg-white p-2">
          <div className="flex items-center justify-between px-3 pt-1.5 pb-1">
            <p className="text-[16px] font-medium text-navy">Thông báo</p>
            {unread > 0 && (
              <button type="button" onClick={readAllNotifications} className="btn btn-plain min-h-11 px-2 text-[14px]">
                Đánh dấu đã đọc
              </button>
            )}
          </div>
          <ul>
            {notifications.map((n) => (
              <li key={n.id}>
                <button
                  type="button"
                  onClick={() => {
                    readNotification(n.id)
                    navigate(n.target.page, n.target.params)
                    setOpen(false)
                  }}
                  className="flex w-full items-start gap-3 rounded-2xl px-2.5 py-2.5 text-left hover:bg-hover"
                >
                  <Glyph kind={NOTIF_GLYPH[n.kind]} size="sm" />
                  <span className="min-w-0 flex-1">
                    <span className={`block text-[15px] leading-snug ${n.unread ? 'font-medium text-ink' : 'text-ink'}`}>{n.title}</span>
                    <span className="block text-[14px] text-muted">{timeAgo(n.createdAt)}</span>
                  </span>
                  {n.unread && <span className="mt-1.5 size-2 shrink-0 rounded-full bg-sky" />}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

function Account() {
  const { profile } = useStore()
  const { navigate } = useApp()
  const [open, setOpen] = useState(false)
  const wrap = useRef<HTMLDivElement>(null)
  const btn = useRef<HTMLButtonElement>(null)
  const close = useCallback(() => setOpen(false), [])
  useDismiss(open, close, wrap, btn)
  const go = (p: 'settings' | 'contacts' | 'guide') => {
    navigate(p)
    setOpen(false)
  }
  const rows = [
    { id: 'settings' as const, label: 'Hồ sơ & cài đặt', icon: I.GearAltFill },
    { id: 'contacts' as const, label: 'Người thân tin cậy', icon: I.Person2Fill },
    { id: 'guide' as const, label: 'Hướng dẫn sử dụng', icon: I.QuestionCircle },
  ]
  return (
    <div ref={wrap} className="relative">
      <button
        ref={btn}
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-label="Tài khoản"
        className="ml-1 grid size-11 place-items-center rounded-full bg-navy text-[14px] font-medium text-white ring-offset-2 hover:ring-4 hover:ring-hover"
      >
        <AccountAvatar />
      </button>
      {open && (
        <div className="lg pop-in absolute top-full right-0 z-40 mt-2 w-[260px] rounded-[24px] bg-white p-2">
          <div className="flex items-center gap-3 px-2.5 pt-1.5 pb-3">
            <span className="grid size-10 place-items-center rounded-full bg-navy text-[14px] font-medium text-white">
              <AccountAvatar />
            </span>
            <span className="min-w-0">
              <span className="block truncate text-[16px] font-medium text-ink">{profile.name}</span>
              <span className="block truncate text-[14px] text-muted">{profile.email}</span>
            </span>
          </div>
          <div className="mx-2.5 mb-1 h-px bg-line" />
          {rows.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => go(id)}
              className="flex w-full items-center gap-3 rounded-2xl px-3 py-2.5 text-left text-[15px] font-medium text-ink hover:bg-hover"
            >
              <Icon className="size-5 text-subtle" />
              {label}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

interface Props {
  onMenu: () => void
}

export function greetingAt(date: Date): string {
  const hour = Number(new Intl.DateTimeFormat('en-GB', {
    hour: 'numeric', hourCycle: 'h23', timeZone: 'Asia/Ho_Chi_Minh',
  }).format(date))
  if (hour >= 5 && hour < 11) return 'Chào buổi sáng'
  if (hour >= 11 && hour < 14) return 'Chào buổi trưa'
  if (hour >= 14 && hour < 18) return 'Chào buổi chiều'
  return 'Chào buổi tối'
}

export default function Toolbar({ onMenu }: Props) {
  const { openReport } = useApp()
  const { profile } = useStore()
  const [mobileSearch, setMobileSearch] = useState(false)
  const [greeting, setGreeting] = useState(() => greetingAt(new Date()))
  const [scrolled, setScrolled] = useState(false)

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 4)
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  useEffect(() => {
    const update = () => setGreeting(greetingAt(new Date()))
    const timer = window.setInterval(update, 30_000)
    document.addEventListener('visibilitychange', update)
    return () => {
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', update)
    }
  }, [])

  return (
    <header className={`toolbar-glass sticky top-0 z-30 ${scrolled ? 'is-scrolled' : ''}`}>
      <div className="flex min-h-20 items-center gap-2 px-3 py-3 sm:px-6">
        <button type="button" onClick={onMenu} aria-label="Mở menu" className="icon-btn lg:hidden">
          <I.LineHorizontal3 className="size-[22px]" />
        </button>
        <div className="min-w-0 flex-1">
          <p className="text-[20px] leading-snug font-medium text-ink sm:text-[26px] lg:text-[28px]" data-greeting>
            {greeting}<span className="hidden sm:inline">, <span className="font-bold text-orange">{profile.name}</span></span>
          </p>
        </div>
        <div className="hidden lg:block">
          <GlobalSearch />
        </div>
        <button type="button" onClick={() => openReport()} className="btn btn-glass hidden h-10 lg:inline-flex">
          <I.ExclamationmarkBubble className="size-[18px]" />
          Báo cáo
        </button>
        <button
          type="button"
          onClick={() => setMobileSearch((v) => !v)}
          aria-label="Tìm kiếm"
          aria-expanded={mobileSearch}
          className="icon-btn lg:hidden"
        >
          <I.Search className="size-[22px]" />
        </button>
        <Notifications />
        <Account />
      </div>
      {mobileSearch && (
        <div className="px-3 pb-3 sm:px-6 lg:hidden">
          <GlobalSearch compact />
        </div>
      )}
    </header>
  )
}
