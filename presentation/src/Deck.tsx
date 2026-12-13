import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from 'react'
import { SLIDES } from './slides'
import { SlideContext, type SlideDef } from './engine/context'
import { CUE_EVENT, PAUSE_EVENT } from './engine/demo'
import { listen, post, registerDeckWindow, type BusMessage } from './engine/bus'
import { pageLabel } from './engine/numbering'

const TOTAL = SLIDES.length
const MAIN = SLIDES.filter((s) => !s.backup).length
const PLANNED = SLIDES.filter((s) => !s.backup).reduce((a, s) => a + s.seconds, 0)
export const PDF_URL = '/ShipCODE-SENTINAL.pdf'
const clamp = (i: number) => Math.max(0, Math.min(TOTAL - 1, i))

/* Keys sent by presentation clickers: next/prev, blackout, start show. */
const NEXT_KEYS = ['ArrowRight', 'ArrowDown', 'PageDown', ' ', 'Enter', 'n']
const PREV_KEYS = ['ArrowLeft', 'ArrowUp', 'PageUp', 'Backspace']
const BLACK_KEYS = ['b', 'B', '.', 'w', 'W']

type Route = { view: 'deck' | 'presenter'; index: number } | { view: 'print'; index: 0 }

function readRoute(): Route {
  const h = location.hash.replace(/^#\/?/, '')
  if (h.startsWith('print')) return { view: 'print', index: 0 }
  const m = h.match(/^(slides|presenter)\/(\d+)/)
  const index = m ? clamp(Number(m[2]) - 1) : 0
  return { view: m?.[1] === 'presenter' ? 'presenter' : 'deck', index }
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
          <b>{pageLabel(index)}</b> - {def.title}
        </span>
        <span>
          {def.presenter} - {def.seconds} giây
        </span>
      </header>
      {def.notes.map((n) => (
        <p key={n}>{n}</p>
      ))}
      {def.hints && <p className="dk-notes__meta">Lưu ý: {def.hints.join(' - ')}</p>}
    </aside>
  )
}

function toggleFullscreen() {
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {})
  else document.documentElement.requestFullscreen().catch(() => {})
}

function openPresenter(index: number) {
  return window.open(`${location.pathname}#presenter/${index + 1}`, 'sentinal-presenter', 'popup,width=1360,height=860')
}

type ScreenDetails = { screens: (Screen & { isPrimary?: boolean; left?: number; top?: number })[]; currentScreen: Screen }

/**
 * Two screens: this window goes fullscreen on the projector, the presenter
 * window opens on the laptop. Uses the Window Management API when the browser
 * offers it; otherwise asks the user to drag this window to the projector.
 */
async function startTwoScreens(index: number, notify: (msg: string) => void) {
  const presenter = openPresenter(index)
  const w = window as unknown as { getScreenDetails?: () => Promise<ScreenDetails> }
  let placed = false
  if (w.getScreenDetails) {
    try {
      const details = await w.getScreenDetails()
      const external = details.screens.find((s) => s !== details.currentScreen) ?? details.screens.find((s) => !s.isPrimary)
      if (external) {
        await document.documentElement.requestFullscreen({ screen: external } as FullscreenOptions)
        const laptop = details.screens.find((s) => s !== external)
        if (presenter && laptop && laptop.left !== undefined) {
          presenter.moveTo(laptop.left, laptop.top ?? 0)
          presenter.resizeTo(laptop.availWidth, laptop.availHeight)
        }
        placed = true
      }
    } catch {
      /* permission denied or single screen */
    }
  }
  if (!placed) {
    notify('Kéo cửa sổ slide này sang màn hình máy chiếu rồi bấm F để toàn màn hình. Cửa sổ người nói đã mở trên laptop.')
  }
  if (!presenter) notify('Trình duyệt chặn cửa sổ người nói: cho phép popup rồi bấm lại.')
}

/* ======================= Projector deck ======================= */
export function Deck() {
  const [index, setIndex] = useState(() => readRoute().index)
  const [overview, setOverview] = useState(false)
  const [notes, setNotes] = useState(false)
  const [idle, setIdle] = useState(false)
  const [black, setBlack] = useState(false)
  const [toast, setToast] = useState('')
  const scale = useStageScale()
  const touch = useRef<number | null>(null)
  const indexRef = useRef(index)
  indexRef.current = index

  useEffect(() => registerDeckWindow(), [])
  // Chrome only lets a window autoplay sound after the user clicked it once.
  useEffect(() => {
    const report = () => post({ type: 'deck', activated: navigator.userActivation?.hasBeenActive ?? true })
    report()
    addEventListener('pointerdown', report)
    addEventListener('keydown', report)
    return () => {
      removeEventListener('pointerdown', report)
      removeEventListener('keydown', report)
    }
  }, [])

  const apply = useCallback((i: number) => {
    setIndex(clamp(i))
    history.replaceState(null, '', `#slides/${clamp(i) + 1}`)
  }, [])
  const go = useCallback(
    (i: number) => {
      apply(i)
      post({ type: 'goto', index: clamp(i) })
    },
    [apply],
  )
  const setBlackout = useCallback((on: boolean) => {
    setBlack(on)
    post({ type: 'black', on })
  }, [])

  useEffect(
    () =>
      listen((m: BusMessage) => {
        if (m.type === 'goto') apply(m.index)
        else if (m.type === 'hello') {
          post({ type: 'goto', index: indexRef.current })
          post({ type: 'deck', activated: navigator.userActivation?.hasBeenActive ?? true })
          setBlack((b) => {
            post({ type: 'black', on: b })
            return b
          })
        } else if (m.type === 'cmd') {
          if (m.cmd === 'pause') dispatchEvent(new Event(PAUSE_EVENT))
          else if (m.cmd === 'black') setBlackout(m.value === 1)
          else if (m.cmd === 'cue') dispatchEvent(new CustomEvent(CUE_EVENT, { detail: m.value }))
        }
      }),
    [apply, setBlackout],
  )

  useEffect(() => {
    if (!toast) return
    const t = setTimeout(() => setToast(''), 7000)
    return () => clearTimeout(t)
  }, [toast])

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
      if ((e.target as HTMLElement)?.closest?.('input, textarea')) return
      const k = e.key
      // clicker "start show" button sends F5 / Shift+F5: go fullscreen instead of reloading
      if (k === 'F5') {
        e.preventDefault()
        if (!document.fullscreenElement) toggleFullscreen()
        return
      }
      if (k === 'Escape') {
        const z = zoomed()
        if (z) z.dispatchEvent(new Event('dk-unzoom'))
        else if (black) setBlackout(false)
        else {
          setOverview(false)
          setNotes(false)
        }
        return
      }
      if (BLACK_KEYS.includes(k)) {
        e.preventDefault()
        setBlackout(!black)
        return
      }
      if (black && (NEXT_KEYS.includes(k) || PREV_KEYS.includes(k))) setBlackout(false)
      if (zoomed() && (NEXT_KEYS.includes(k) || PREV_KEYS.includes(k))) zoomed()!.dispatchEvent(new Event('dk-unzoom'))
      if (NEXT_KEYS.includes(k)) {
        e.preventDefault()
        go(index + 1)
      } else if (PREV_KEYS.includes(k)) {
        e.preventDefault()
        go(index - 1)
      } else if (k === 'Home') go(0)
      else if (k === 'End') go(MAIN - 1)
      else if (k === 'g' || k === 'o') setOverview((v) => !v)
      else if (k === 'N') setNotes((v) => !v)
      else if (k === 'k' || k === 'K') dispatchEvent(new Event(PAUSE_EVENT))
      else if (k === 'f' || k === 'F') toggleFullscreen()
      else if (k === 'p' || k === 'P') openPresenter(index)
    }
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  }, [index, go, black, setBlackout])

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

      {black && <div className="dk-black" onClick={() => setBlackout(false)} aria-label="Màn đen, bấm để tiếp tục" />}
      {notes && <Notes index={index} />}
      {toast && <div className="dk-toast">{toast}</div>}

      <nav
        className="dk-ui"
        aria-label="Điều khiển trình chiếu"
        onMouseEnter={() => (overBar.current = true)}
        onMouseLeave={() => (overBar.current = false)}
        onMouseUp={(e) => (e.target as HTMLElement).closest<HTMLElement>('button, a')?.blur()}
      >
        <button type="button" onClick={() => go(index - 1)} disabled={index === 0} aria-label="Slide trước">
          ←
        </button>
        <span className="dk-ui__count">
          {pageLabel(index)} / {MAIN}
        </span>
        <button type="button" onClick={() => go(index + 1)} disabled={index === TOTAL - 1} aria-label="Slide sau">
          →
        </button>
        <span className="dk-ui__sep" />
        <button type="button" onClick={() => setOverview((v) => !v)}>
          Tất cả slide
        </button>
        <button type="button" className={notes ? 'is-on' : ''} onClick={() => setNotes((v) => !v)}>
          Ghi chú
        </button>
        <button type="button" onClick={() => void startTwoScreens(index, setToast)} title="Slide lên máy chiếu, ghi chú và đồng hồ trên laptop">
          Trình chiếu 2 màn hình
        </button>
        <button type="button" onClick={toggleFullscreen}>
          Toàn màn hình
        </button>
        <a href={PDF_URL} download="ShipCODE-SENTINAL.pdf">
          Tải PDF
        </a>
      </nav>

      <div className="dk-progress" aria-hidden>
        <span style={{ transform: `scaleX(${(index + 1) / TOTAL})` }} />
      </div>

      {overview && (
        <div className="dk-overview" role="dialog" aria-label="Tất cả slide">
          <div className="dk-overview__head">
            <strong>ShipCODE SENTINAL - {MAIN} slide chính + {TOTAL - MAIN} slide phụ lục</strong>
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
                  {pageLabel(i)} - {s.title}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

/* ======================= Presenter (laptop) ======================= */
const fmt = (s: number) => `${s < 0 ? '-' : ''}${Math.floor(Math.abs(s) / 60)}:${String(Math.floor(Math.abs(s) % 60)).padStart(2, '0')}`
const plannedUntil = (i: number) => SLIDES.slice(0, i + 1).filter((s) => !s.backup).reduce((a, s) => a + s.seconds, 0)

export function Presenter() {
  const [index, setIndex] = useState(() => readRoute().index)
  const [startAt, setStartAt] = useState<number | null>(null)
  const [pausedFor, setPausedFor] = useState(0)
  const [pauseAt, setPauseAt] = useState<number | null>(null)
  const [slideAt, setSlideAt] = useState(Date.now())
  const [now, setNow] = useState(Date.now())
  const [black, setBlack] = useState(false)
  const [demo, setDemo] = useState<Extract<BusMessage, { type: 'demo' }> | null>(null)
  const [font, setFont] = useState(22)
  const [lastSeen, setLastSeen] = useState(0)
  const [deckSound, setDeckSound] = useState(true)

  const apply = useCallback((i: number) => {
    setIndex((old) => {
      if (old !== clamp(i)) setSlideAt(Date.now())
      return clamp(i)
    })
    history.replaceState(null, '', `#presenter/${clamp(i) + 1}`)
  }, [])
  const go = useCallback(
    (i: number) => {
      apply(i)
      post({ type: 'goto', index: clamp(i) })
      // the clock starts with the first click of the talk
      setStartAt((s) => s ?? Date.now())
    },
    [apply],
  )

  useEffect(() => {
    document.title = 'Người nói - ShipCODE SENTINAL'
    const off = listen((m) => {
      setLastSeen(Date.now())
      if (m.type === 'goto') apply(m.index)
      else if (m.type === 'black') setBlack(m.on)
      else if (m.type === 'demo') setDemo(m)
      else if (m.type === 'deck') setDeckSound(m.activated)
    })
    post({ type: 'hello' })
    return off
  }, [apply])

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 250)
    return () => clearInterval(t)
  }, [])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return
      const k = e.key
      if (k === 'F5') {
        e.preventDefault()
        return
      }
      if (NEXT_KEYS.includes(k)) {
        e.preventDefault()
        if (black) post({ type: 'cmd', cmd: 'black', value: 0 })
        go(index + 1)
      } else if (PREV_KEYS.includes(k)) {
        e.preventDefault()
        if (black) post({ type: 'cmd', cmd: 'black', value: 0 })
        go(index - 1)
      } else if (BLACK_KEYS.includes(k)) {
        e.preventDefault()
        post({ type: 'cmd', cmd: 'black', value: black ? 0 : 1 })
      } else if (k === 'k' || k === 'K') post({ type: 'cmd', cmd: 'pause' })
      else if (k === 'Home') go(0)
      else if (k === 'End') go(MAIN - 1)
      else if (k === 't' || k === 'T') toggleClock()
      else if (k === '+' || k === '=') setFont((f) => Math.min(34, f + 2))
      else if (k === '-') setFont((f) => Math.max(16, f - 2))
      else if (/^[1-9]$/.test(k) && demo?.slide === index) post({ type: 'cmd', cmd: 'cue', value: Number(k) - 1 })
    }
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  })

  function toggleClock() {
    if (!startAt) {
      setStartAt(Date.now())
      return
    }
    if (pauseAt) {
      setPausedFor((p) => p + Date.now() - pauseAt)
      setPauseAt(null)
    } else setPauseAt(Date.now())
  }

  const def = SLIDES[index]
  const elapsed = startAt ? ((pauseAt ?? now) - startAt - pausedFor) / 1000 : 0
  const onSlide = (now - slideAt) / 1000
  const planned = def.backup ? PLANNED : plannedUntil(index)
  const diff = elapsed - planned
  const remain = PLANNED - elapsed
  const connected = now - lastSeen < 4000 || lastSeen === 0
  const demoHere = demo && demo.slide === index
  const pace = !startAt ? 'idle' : diff > 10 ? 'late' : diff < -20 ? 'early' : 'ok'

  return (
    <div className="pr" style={{ '--pr-font': `${font}px` } as CSSProperties}>
      <header className="pr__bar">
        <div className="pr__brand">
          <img src="/img/shipcode-logo.png" alt="" />
          <span>
            <b>Người nói</b> - {pageLabel(index)} / {MAIN}
          </span>
          {black && <span className="pr__badge pr__badge--black">Màn chiếu đang đen</span>}
          {!connected && <span className="pr__badge">Chưa thấy cửa sổ chiếu</span>}
          {connected && !deckSound && <span className="pr__badge">Bấm 1 lần vào cửa sổ chiếu để demo có tiếng</span>}
        </div>
        <div className="pr__clocks">
          <div>
            <small>Đã nói</small>
            <b>{fmt(elapsed)}</b>
          </div>
          <div>
            <small>Còn lại / 10:00</small>
            <b className={remain < 60 ? 'is-late' : ''}>{fmt(remain)}</b>
          </div>
          <div>
            <small>Slide này</small>
            <b className={!def.backup && onSlide > def.seconds ? 'is-late' : ''}>
              {fmt(onSlide)}
              {!def.backup && <i> / {fmt(def.seconds)}</i>}
            </b>
          </div>
          <div className={`pr__pace is-${pace}`}>
            {pace === 'idle' ? 'Bấm sang slide để bắt đầu tính giờ' : pace === 'late' ? `Chậm ${fmt(diff)}` : pace === 'early' ? `Nhanh ${fmt(-diff)}` : 'Đúng nhịp'}
          </div>
          <div className="pr__now">{new Date(now).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })}</div>
        </div>
      </header>

      <main className="pr__main">
        <section className="pr__current">
          <Thumb index={index} key={`c${index}`} />
          {demoHere && demo && demo.labels.length > 0 && (
            <div className="pr__demo">
              <p>
                Demo đang chạy trên màn chiếu {demo.paused && <span className="pr__badge">Đang dừng (K)</span>}
              </p>
              <ol>
                {demo.labels.map((l, i) => (
                  <li key={l} className={i === demo.cue ? 'is-on' : i < demo.cue ? 'is-done' : ''}>
                    <button type="button" onClick={() => post({ type: 'cmd', cmd: 'cue', value: i })}>
                      <b>{i + 1}</b>
                      {l}
                    </button>
                    <span style={{ transform: `scaleX(${i < demo.cue ? 1 : i === demo.cue ? demo.progress : 0})` }} />
                  </li>
                ))}
              </ol>
            </div>
          )}
          <div className="pr__nav">
            <button type="button" onClick={() => go(index - 1)} disabled={index === 0}>
              ← Trước
            </button>
            <button type="button" className="is-main" onClick={() => go(index + 1)} disabled={index === TOTAL - 1}>
              Sau →
            </button>
            <button type="button" onClick={() => post({ type: 'cmd', cmd: 'black', value: black ? 0 : 1 })}>
              {black ? 'Bật lại màn chiếu' : 'Màn đen (B)'}
            </button>
            <button type="button" onClick={() => post({ type: 'cmd', cmd: 'pause' })}>
              Dừng/Phát demo (K)
            </button>
            <button type="button" onClick={toggleClock}>
              {!startAt ? 'Bắt đầu giờ (T)' : pauseAt ? 'Chạy tiếp giờ' : 'Dừng giờ (T)'}
            </button>
            <button
              type="button"
              onClick={() => {
                setStartAt(null)
                setPauseAt(null)
                setPausedFor(0)
                setSlideAt(Date.now())
              }}
            >
              Đặt lại
            </button>
          </div>
        </section>

        <section className="pr__side">
          <div className="pr__next">
            <p>Tiếp theo</p>
            {index < TOTAL - 1 ? (
              <>
                <Thumb index={index + 1} key={`n${index}`} />
                <span>
                  {pageLabel(index + 1)} - {SLIDES[index + 1].title} ({SLIDES[index + 1].presenter})
                </span>
              </>
            ) : (
              <span>Hết bài</span>
            )}
          </div>
          <div className="pr__notes">
            <p>
              <b>{def.presenter}</b> - {def.title} {!def.backup && `- ${def.seconds} giây`}
              <span className="pr__font">
                <button type="button" onClick={() => setFont((f) => Math.max(16, f - 2))} aria-label="Chữ nhỏ hơn">
                  A-
                </button>
                <button type="button" onClick={() => setFont((f) => Math.min(34, f + 2))} aria-label="Chữ lớn hơn">
                  A+
                </button>
              </span>
            </p>
            {def.notes.map((n) => (
              <p key={n} className="pr__note">
                {n}
              </p>
            ))}
            {def.hints && (
              <ul className="pr__hints">
                {def.hints.map((h) => (
                  <li key={h}>{h}</li>
                ))}
              </ul>
            )}
          </div>
        </section>
      </main>

      <footer className="pr__strip">
        {SLIDES.map((s, i) => (
          <button
            type="button"
            key={s.id}
            className={`${i === index ? 'is-current' : ''} ${i < index ? 'is-done' : ''} ${s.backup ? 'is-backup' : ''}`}
            onClick={() => go(i)}
            title={s.title}
          >
            {pageLabel(i)}
          </button>
        ))}
        <span className="pr__keys">Bấm máy / phím: → ← sang slide - B màn đen - K dừng demo - 1-4 nhảy đoạn demo - T giờ - A+/A- cỡ chữ</span>
      </footer>
    </div>
  )
}

/* ======================= Print / PDF ======================= */
export function PrintView() {
  const [k, setK] = useState(1)
  useLayoutEffect(() => {
    const fit = () => setK(Math.min(1, (innerWidth - 48) / 1920))
    fit()
    addEventListener('resize', fit)
    return () => removeEventListener('resize', fit)
  }, [])
  return (
    <div className="dk-print" style={{ '--pk': k } as CSSProperties}>
      <div className="dk-ui dk-print__ui" data-noprint>
        <a href={PDF_URL} download="ShipCODE-SENTINAL.pdf">
          Tải file PDF dựng sẵn
        </a>
        <button type="button" onClick={() => print()}>
          In trang này
        </button>
        <a href="#slides/1">Quay lại trình chiếu</a>
      </div>
      {SLIDES.map((def, i) => (
        <div className="dk-printslot" key={def.id}>
          <div className="dk-printpage">
            <SlideView def={def} index={i} state="is-active" still />
          </div>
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
