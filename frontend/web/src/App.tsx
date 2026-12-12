import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import AnalysisScreen from './components/AnalysisScreen'
import AnimatedBackground from './components/AnimatedBackground'
import HistorySheet from './components/HistorySheet'
import ImageLightbox from './components/ImageLightbox'
import Modal from './components/Modal'
import ReportSheet from './components/ReportSheet'
import Sidebar from './components/Sidebar'
import Toast from './components/Toast'
import Toolbar from './components/Toolbar'
import { AppContext, type AppApi } from './lib/app'
import type { SelectedFile } from './lib/files'
import type { NavParams, PageId, ReportDraft } from './lib/models'
import { isPageId, pageById } from './lib/pages'
import { SCREENS } from './lib/screens'
import StoreProvider, { useStore } from './lib/store'
import Agents from './pages/Agents'
import Community from './pages/Community'
import Contacts from './pages/Contacts'
import Gateway from './pages/Gateway'
import Guide from './pages/Guide'
import History from './pages/History'
import Logs from './pages/Logs'
import Overview from './pages/Overview'
import ScamGraph from './pages/ScamGraph'
import Settings from './pages/Settings'

async function copyText(text: string) {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    const ta = document.createElement('textarea')
    ta.value = text
    ta.setAttribute('readonly', '')
    ta.style.position = 'fixed'
    ta.style.opacity = '0'
    document.body.appendChild(ta)
    ta.select()
    const ok = document.execCommand('copy')
    ta.remove()
    return ok
  }
}

const readHash = (): PageId => {
  const id = window.location.hash.replace(/^#\/?/, '')
  return isPageId(id) ? id : 'overview'
}

const prefersReduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

function Shell() {
  const { history } = useStore()
  const [page, setPage] = useState<PageId>(readHash)
  const [params, setParams] = useState<NavParams | undefined>()
  const [visited, setVisited] = useState<Set<PageId>>(() => new Set([readHash()]))
  const [collapsed, setCollapsed] = useState(() => window.innerWidth < 1280)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [report, setReport] = useState<Partial<ReportDraft> | null>(null)
  const [historyId, setHistoryId] = useState<string | null>(null)
  const [lightbox, setLightbox] = useState<SelectedFile | null>(null)
  const [toast, setToast] = useState<{ id: number; text: string } | null>(null)
  const toastTimer = useRef<number | undefined>(undefined)

  const def = pageById(page)

  useEffect(() => {
    document.title = `${def.label} · ShipCODE SENTINAL`
  }, [def])

  useEffect(() => {
    const onHash = () => {
      const id = readHash()
      setPage(id)
      setVisited((v) => new Set(v).add(id))
    }
    window.addEventListener('hashchange', onHash)
    const mq = window.matchMedia('(min-width: 1024px)')
    const onMq = () => mq.matches && setDrawerOpen(false)
    mq.addEventListener('change', onMq)
    return () => {
      window.removeEventListener('hashchange', onHash)
      mq.removeEventListener('change', onMq)
    }
  }, [])

  const showToast = useCallback((text: string) => {
    window.clearTimeout(toastTimer.current)
    setToast({ id: Date.now(), text })
    toastTimer.current = window.setTimeout(() => setToast(null), 2200)
  }, [])

  const navigate = useCallback((id: PageId, p?: NavParams) => {
    setParams(p ? { ...p } : undefined)
    setVisited((v) => new Set(v).add(id))
    setPage(id)
    if (window.location.hash !== `#/${id}`) window.history.pushState(null, '', `#/${id}`)
    window.scrollTo({ top: 0, behavior: prefersReduced() ? 'auto' : 'smooth' })
  }, [])

  const api = useMemo<AppApi>(
    () => ({
      navigate,
      openReport: (prefill) => setReport(prefill ?? {}),
      openHistory: setHistoryId,
      toast: showToast,
      copy: async (text) => showToast((await copyText(text)) ? 'Đã sao chép' : 'Chưa sao chép được'),
      viewImage: setLightbox,
    }),
    [navigate, showToast],
  )

  const fromDrawer = (id: PageId) => {
    setDrawerOpen(false)
    navigate(id)
  }

  const p = (id: PageId) => (id === page ? params : undefined)
  const pages: Partial<Record<PageId, React.ReactNode>> = {
    overview: <Overview />,
    history: <History params={p('history')} />,
    community: <Community params={p('community')} />,
    graph: <ScamGraph params={p('graph')} />,
    contacts: <Contacts />,
    gateway: <Gateway />,
    agents: <Agents />,
    logs: <Logs params={p('logs')} />,
    guide: <Guide />,
    settings: <Settings />,
  }

  return (
    <AppContext.Provider value={api}>
      <AnimatedBackground />
      <a
        href="#main"
        onClick={(e) => {
          e.preventDefault()
          document.getElementById('main')?.focus()
        }}
        className="sr-only z-50 rounded-full bg-navy px-4 py-2 text-white focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        Bỏ qua đến nội dung
      </a>

      <aside className={`sb fixed z-40 hidden lg:block ${collapsed ? 'sb-compact' : ''}`}>
        <Sidebar active={page} onSelect={navigate} collapsed={collapsed} onToggle={() => setCollapsed((c) => !c)} />
      </aside>

      <Modal
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        label="Menu"
        className="drawer m-0 h-dvh max-h-none w-[min(288px,86vw)] max-w-none bg-transparent p-0"
      >
        <Sidebar active={page} onSelect={fromDrawer} variant="drawer" onClose={() => setDrawerOpen(false)} />
      </Modal>

      <main id="main" tabIndex={-1} className={`main-shell min-h-dvh pb-20 outline-none ${collapsed ? 'shell-compact' : ''}`}>
        <Toolbar onMenu={() => setDrawerOpen(true)} />
        <div className="page-content min-w-0 w-full px-4 pt-6 sm:px-6 lg:px-8 lg:pt-7 2xl:px-10">
          <div className="mb-5 flex items-center gap-3">
            <h1 className="text-[25px] leading-tight font-semibold tracking-[-0.025em] text-ink sm:text-[28px]">{def.label}</h1>
            {def.tag && <span className="chip">{def.tag}</span>}
          </div>
          {SCREENS.map((s) => (
            <AnalysisScreen key={s.id} config={s} active={s.id === page} />
          ))}
          {(Object.keys(pages) as PageId[]).map((id) =>
            visited.has(id) ? (
              <div key={id} hidden={id !== page} className="min-w-0 w-full">
                {pages[id]}
              </div>
            ) : null,
          )}
        </div>
      </main>

      <ReportSheet prefill={report} onClose={() => setReport(null)} />
      <HistorySheet entry={history.find((h) => h.id === historyId) ?? null} onClose={() => setHistoryId(null)} />
      <ImageLightbox image={lightbox} onClose={() => setLightbox(null)} />
      <Toast toast={toast} />
    </AppContext.Provider>
  )
}

export default function App() {
  return (
    <StoreProvider>
      <Shell />
    </StoreProvider>
  )
}
