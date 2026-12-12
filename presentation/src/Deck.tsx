import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from 'react'
import { SLIDES } from './slides'
import { SlideContext, type SlideDef } from './engine/context'
import { PAUSE_EVENT } from './engine/demo'
import { pageLabel } from './engine/numbering'

const TOTAL = SLIDES.length
const CHANNEL = 'sentinal-deck'
const clamp = (i: number) => Math.max(0, Math.min(TOTAL - 1, i))

type Route = { view: 'deck' | 'presenter'; index: number } | { view: 'print'; index: 0 }

function readRoute(): Route {
  const h = location.hash.replace(/^#\/?/, '')
  if (h.startsWith('print')) return { view: 'print', index: 0 }
  const m = h.match(/^(slides|presenter)\/(\d+)/)
  const index = m ? clamp(Number(m[2]) - 1) : 0
  return { view: m?.[1] === 'presenter' ? 'presenter' : 'deck', index }
}

function useChannel(onGoto: (i: number) => void) {
  const ref = useRef<BroadcastChannel | null>(null)
  useEffect(() => {
    if (!('BroadcastChannel' in window)) return
    const ch = new BroadcastChannel(CHANNEL)
    ch.onmessage = (e) => {
      if (e.data?.type === 'goto') onGoto(e.data.index)
    }
    ref.current = ch
    return () => ch.close()
  }, [onGoto])
  return useCallback((index: number) => ref.current?.postMessage({ type: 'goto', index }), [])
}

/** One slide, live or still. */
function SlideView({ def, index, state, still = false }: { def: SlideDef; index: number; state: 'is-active' | 'is-past' | 'is-future'; still?: boolean }) {
  return (
    <SlideContext.Provider value={{ def, index, active: state === 'is-active' && !still, still }}>
      <section
        className={`dk-slide ${state} ${still ? 'is-still' : ''}`}
        aria-hidden={state !== 'is-active'}
        aria-label={`Slide ${pageLabel(index)}: ${def.title}`}
      >
        {def.render()}
      </section>
    </SlideContext.Provider>
  )
}

/** Still thumbnail that scales a 1920×1080 slide into its box. */
function Thumb({ index }: { index: number }) {
  const ref = useRef<HTMLDivElement>(null)
  const [k, setK] = useState(0.15)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const ro = new ResizeObserver(() => setK(el.clientWidth / 1920))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  return (
    <div className="dk-view" ref={ref}>
      <div className="dk-view__canvas is-still" style={{ transform: `scale(${k})` }}>
        <SlideView def={SLIDES[index]} index={index} state="is-active" still />
      </div>
    </div>
  )
}

function useStageScale() {
  const [scale, setScale] = useState(1)
  useLayoutEffect(() => {
    const fit = () => setScale(Math.min(innerWidth / 1920, innerHeight / 1080))
    fit()
    addEventListener('resize', fit)
    return () => removeEventListener('resize', fit)
  }, [])
  return scale
}

function Notes({ index }: { index: number }) {
  const def = SLIDES[index]
  return (
    <aside className="dk-notes" aria-label="Ghi chú người nói">
      <header>
        <span>
          <b>{pageLabel(index)}</b> · {def.title}
        </span>
        <span>
          {def.presenter} · {def.seconds} giây
        </span>
      </header>
      {def.notes.map((n) => (
        <p key={n}>{n}</p>
      ))}
      {def.hints && <p className="dk-notes__meta">Lưu ý: {def.hints.join(' · ')}</p>}
    </aside>
  )
}

export function Deck() {
  const [index, setIndex] = useState(() => readRoute().index)
  const [overview, setOverview] = useState(false)
  const [notes, setNotes] = useState(false)
  const [idle, setIdle] = useState(false)
  const scale = useStageScale()
  const touch = useRef<number | null>(null)

  const apply = useCallback((i: number) => {
    setIndex(clamp(i))
    history.replaceState(null, '', `#slides/${clamp(i) + 1}`)
  }, [])
  const post = useChannel(apply)
  const go = useCallback(
    (i: number) => {
      apply(i)
      post(clamp(i))
    },
    [apply, post],
  )

  useEffect(() => {
    const onHash = () => {
      const r = readRoute()
      if (r.view === 'deck') setIndex(r.index)
    }
    addEventListener('hashchange', onHash)
    return () => removeEventListener('hashchange', onHash)
  }, [])

  useEffect(() => {
    const zoomed = () => document.querySelector('.dk-slide.is-active .dk-frame.has-zoom')
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return
      const k = e.key
      if (k === 'Escape') {
        const z = zoomed()
        if (z) z.dispatchEvent(new Event('dk-unzoom'))
        else {
          setOverview(false)
          setNotes(false)
        }
        return
      }
      if (zoomed() && ['ArrowRight', 'ArrowLeft', ' ', 'PageDown', 'PageUp'].includes(k)) {
        zoomed()!.dispatchEvent(new Event('dk-unzoom'))
      }
      if (['ArrowRight', 'PageDown', ' ', 'Enter'].includes(k)) {
        e.preventDefault()
        go(index + 1)
      } else if (['ArrowLeft', 'PageUp', 'Backspace'].includes(k)) {
        e.preventDefault()
        go(index - 1)
      } else if (k === 'Home') go(0)
      else if (k === 'End') go(TOTAL - 1)
      else if (k === 'g' || k === 'o') setOverview((v) => !v)
      else if (k === 'n') setNotes((v) => !v)
      else if (k === 'k') dispatchEvent(new Event(PAUSE_EVENT))
      else if (k === 'f') toggleFullscreen()
      else if (k === 'p') openPresenter(index)
    }
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  }, [index, go])

  const overBar = useRef(false)
  useEffect(() => {
    let t = 0
    const hideSoon = (ms: number) => {
      clearTimeout(t)
      t = window.setTimeout(() => {
        if (!overBar.current) setIdle(true)
      }, ms)
    }
    const wake = () => {
      setIdle(false)
      hideSoon(1800)
    }
    const leave = (e: MouseEvent) => {
      if (!e.relatedTarget) {
        overBar.current = false
        clearTimeout(t)
        setIdle(true)
      }
    }
    hideSoon(1800)
    addEventListener('mousemove', wake)
    addEventListener('mousedown', wake)
    document.addEventListener('mouseout', leave)
    return () => {
      clearTimeout(t)
      removeEventListener('mousemove', wake)
      removeEventListener('mousedown', wake)
      document.removeEventListener('mouseout', leave)
    }
  }, [])

  return (
    <div
      className={`dk-deck ${idle && !overview && !notes ? 'is-idle' : ''}`}
      style={{ '--scale': scale } as CSSProperties}
      onTouchStart={(e) => (touch.current = e.touches[0].clientX)}
      onTouchEnd={(e) => {
        if (touch.current === null) return
        const dx = e.changedTouches[0].clientX - touch.current
        if (Math.abs(dx) > 50) go(index + (dx < 0 ? 1 : -1))
        touch.current = null
      }}
    >
      <div className="dk-stage">
        {SLIDES.map((def, i) =>
          Math.abs(i - index) <= 2 ? (
            <SlideView key={def.id} def={def} index={i} state={i === index ? 'is-active' : i < index ? 'is-past' : 'is-future'} />
          ) : null,
        )}
      </div>

      {notes && <Notes index={index} />}

      <nav
        className="dk-ui"
        aria-label="Điều khiển trình chiếu"
        onMouseEnter={() => (overBar.current = true)}
        onMouseLeave={() => (overBar.current = false)}
        onMouseUp={(e) => (e.target as HTMLElement).closest('button')?.blur()}
      >
        <button type="button" onClick={() => go(index - 1)} disabled={index === 0} aria-label="Slide trước">
          ←
        </button>
        <span className="dk-ui__count">
          {pageLabel(index)} / {TOTAL - SLIDES.filter((s) => s.backup).length}
        </span>
        <button type="button" onClick={() => go(index + 1)} disabled={index === TOTAL - 1} aria-label="Slide sau">
          →
        </button>
        <span className="dk-ui__sep" />
        <button type="button" onClick={() => setOverview((v) => !v)}>
          Tất cả slide
        </button>
        <button type="button" className={notes ? 'is-on' : ''} onClick={() => setNotes((v) => !v)}>
          Ghi chú người nói
        </button>
        <button type="button" onClick={() => openPresenter(index)}>
          Người nói
        </button>
        <button type="button" onClick={toggleFullscreen}>
          Toàn màn hình
        </button>
        <a href="#print" target="_blank" rel="noopener">
          PDF
        </a>
      </nav>

      <div className="dk-progress" aria-hidden>
        <span style={{ transform: `scaleX(${(index + 1) / TOTAL})` }} />
      </div>

      {overview && (
        <div className="dk-overview" role="dialog" aria-label="Tất cả slide">
          <div className="dk-overview__head">
            <strong>ShipCODE SENTINAL · {TOTAL} slide (gồm 3 slide phụ lục Q&amp;A)</strong>
            <button type="button" onClick={() => setOverview(false)}>
              Đóng (Esc)
            </button>
          </div>
          <div className="dk-overview__grid">
            {SLIDES.map((s, i) => (
              <div
                role="button"
                tabIndex={0}
                key={s.id}
                className={`dk-overview__item ${i === index ? 'is-current' : ''}`}
                onClick={() => {
                  go(i)
                  setOverview(false)
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.stopPropagation()
                    go(i)
                    setOverview(false)
                  }
                }}
              >
                <Thumb index={i} />
                <span>
                  {pageLabel(i)} · {s.title}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

function toggleFullscreen() {
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {})
  else document.documentElement.requestFullscreen().catch(() => {})
}

function openPresenter(index: number) {
  window.open(`${location.pathname}#presenter/${index + 1}`, 'sentinal-presenter', 'width=1400,height=860')
}

const fmt = (s: number) => `${Math.floor(Math.abs(s) / 60)}:${String(Math.floor(Math.abs(s) % 60)).padStart(2, '0')}`

export function Presenter() {
  const [index, setIndex] = useState(() => readRoute().index)
  const [start, setStart] = useState<number | null>(null)
  const [now, setNow] = useState(Date.now())
  const apply = useCallback((i: number) => {
    setIndex(clamp(i))
    history.replaceState(null, '', `#presenter/${clamp(i) + 1}`)
  }, [])
  const post = useChannel(apply)
  const go = useCallback(
    (i: number) => {
      apply(i)
      post(clamp(i))
    },
    [apply, post],
  )
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 500)
    return () => clearInterval(t)
  }, [])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (['ArrowRight', 'PageDown', ' '].includes(e.key)) {
        e.preventDefault()
        go(index + 1)
      } else if (['ArrowLeft', 'PageUp'].includes(e.key)) go(index - 1)
    }
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  }, [index, go])

  const def = SLIDES[index]
  const elapsed = start ? (now - start) / 1000 : 0
  const planned = SLIDES.slice(0, index + 1)
    .filter((s) => !s.backup)
    .reduce((a, s) => a + s.seconds, 0)
  const diff = elapsed - planned
  return (
    <div className="dk-presenter">
      <div className="dk-presenter__bar">
        <span>
          <em>ShipCODE SENTINAL</em> · Chế độ người nói · {pageLabel(index)} — {def.title}
        </span>
        <span className="dk-presenter__clock">
          <span>
            Đã nói <b>{fmt(elapsed)}</b>
          </span>
          <span>
            Mốc kế hoạch hết slide này <b>{fmt(planned)}</b>
          </span>
          {start && <span className={diff > 5 ? 'is-late' : 'is-early'}>{diff > 5 ? `Chậm ${fmt(diff)}` : `Đúng nhịp`}</span>}
          <button type="button" onClick={() => setStart(start ? null : Date.now())}>
            {start ? 'Đặt lại giờ' : 'Bắt đầu tính giờ'}
          </button>
        </span>
      </div>
      <div className="dk-presenter__main">
        <div>
          <p className="dk-presenter__label">Đang chiếu</p>
          <Thumb index={index} key={`c${index}`} />
          <div className="dk-presenter__nav">
            <button type="button" onClick={() => go(index - 1)}>
              ← Trước
            </button>
            <button type="button" onClick={() => go(index + 1)}>
              Sau →
            </button>
          </div>
        </div>
        <div className="dk-presenter__side">
          <div>
            <p className="dk-presenter__label">Slide kế tiếp</p>
            {index < TOTAL - 1 ? <Thumb index={index + 1} key={`n${index}`} /> : <p>Hết bài.</p>}
          </div>
          <div className="dk-presenter__notes">
            <p className="dk-presenter__label">
              {def.presenter} · {def.seconds} giây
            </p>
            {def.notes.map((n) => (
              <p key={n}>{n}</p>
            ))}
            {def.hints && (
              <p style={{ color: '#9a9a9a', fontSize: 16 }}>
                Lưu ý: {def.hints.join(' · ')}
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

export function PrintView() {
  return (
    <div className="dk-print">
      <div className="dk-ui" style={{ position: 'fixed', zIndex: 50 }} data-noprint>
        <button type="button" onClick={() => print()}>
          In / Lưu PDF (khổ 1920×1080)
        </button>
        <a href="#slides/1">Quay lại trình chiếu</a>
      </div>
      <style>{'@media print { [data-noprint] { display: none !important; } }'}</style>
      {SLIDES.map((def, i) => (
        <div className="dk-printpage" key={def.id}>
          <SlideView def={def} index={i} state="is-active" still />
        </div>
      ))}
    </div>
  )
}

export function App() {
  const [route, setRoute] = useState(readRoute)
  useEffect(() => {
    const on = () => {
      const r = readRoute()
      setRoute((old) => (old.view === r.view ? old : r))
    }
    addEventListener('hashchange', on)
    return () => removeEventListener('hashchange', on)
  }, [])
  if (route.view === 'print') return <PrintView />
  if (route.view === 'presenter') return <Presenter />
  return <Deck />
}
