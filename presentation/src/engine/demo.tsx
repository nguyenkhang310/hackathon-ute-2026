import { createContext, useCallback, useContext, useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { CLIPS, type ClipName } from './clips'
import { useSlide } from './context'
import { onSoundOwnerChange, post, soundAllowed } from './bus'

export interface Cue {
  label: string
  sub?: string
  /** Video to play for this cue. */
  clip?: ClipName
  /** Seconds into the clip where this cue starts / ends (defaults: 0 / clip end). */
  start?: number
  end?: number
  /** Non-video cue (scripted animation), duration in ms. */
  ms?: number
}

interface DemoState {
  cues: Cue[]
  index: number
  progress: number
  /** The clip currently on screen (stays on the last one when a timer cue runs). */
  shown: ClipName | null
  register: (name: ClipName, el: HTMLVideoElement | null) => void
  go: (i: number) => void
}

const DemoContext = createContext<DemoState | null>(null)
export const useDemo = () => {
  const v = useContext(DemoContext)
  if (!v) throw new Error('useDemo outside <Demo>')
  return v
}

export { soundAllowed }
function syncSound() {
  for (const v of document.querySelectorAll<HTMLVideoElement>('video[data-sound]')) {
    if (!soundAllowed()) v.muted = true
    else if (v.dataset.userMuted !== '1') v.muted = false
  }
}
if (typeof window !== 'undefined') onSoundOwnerChange(syncSound)

/** Jump the visible slide's demo to cue N (sent by the presenter window). */
export const CUE_EVENT = 'dk-demo-cue'

/** Pause/resume the demo on the visible slide (keyboard "K"). */
export const PAUSE_EVENT = 'dk-demo-toggle'

export function Demo({ cues, children }: { cues: Cue[]; children: ReactNode }) {
  const { active, still } = useSlide()
  const videos = useRef(new Map<ClipName, HTMLVideoElement>())
  const [index, setIndex] = useState(0)
  const [progress, setProgress] = useState(0)
  const [run, setRun] = useState(0) // bump to restart the same cue
  const paused = useRef(false)
  /** pause state as shown to the presenter window */
  const pausedState = useRef(false)

  const register = useCallback((name: ClipName, el: HTMLVideoElement | null) => {
    if (el) videos.current.set(name, el)
    else videos.current.delete(name)
  }, [])

  const go = useCallback((i: number) => {
    paused.current = false
    pausedState.current = false
    setIndex(i)
    setProgress(0)
    setRun((r) => r + 1)
  }, [])

  const { index: slideIndex } = useSlide()
  // tell the presenter window which demo segment is running
  const step = Math.round(progress * 50)
  useEffect(() => {
    if (!active || still) return
    post({ type: 'demo', slide: slideIndex, cue: index, progress: step / 50, labels: cues.map((c) => c.label), paused: pausedState.current })
  }, [active, still, slideIndex, index, step, cues])
  useEffect(() => {
    if (!active || still) return
    const onCue = (e: Event) => {
      const i = (e as CustomEvent<number>).detail
      if (typeof i === 'number' && i >= 0 && i < cues.length) go(i)
    }
    const onPause = () => {
      pausedState.current = !pausedState.current
      post({ type: 'demo', slide: slideIndex, cue: index, progress: step / 50, labels: cues.map((c) => c.label), paused: pausedState.current })
    }
    window.addEventListener(CUE_EVENT, onCue)
    window.addEventListener(PAUSE_EVENT, onPause)
    return () => {
      window.removeEventListener(CUE_EVENT, onCue)
      window.removeEventListener(PAUSE_EVENT, onPause)
    }
  }, [active, still, cues, go, slideIndex, index, step])

  // reset when the slide is left / entered
  useEffect(() => {
    if (!active) {
      videos.current.forEach((v) => v.pause())
      setIndex(0)
      setProgress(0)
      return
    }
    paused.current = false
    pausedState.current = false
    setRun((r) => r + 1)
  }, [active])

  useEffect(() => {
    if (!active || still) return
    const cue = cues[index]
    if (!cue) return
    let raf = 0
    let done = false
    const next = () => {
      if (done) return
      done = true
      if (index < cues.length - 1) {
        setIndex(index + 1)
        setProgress(0)
      } else setProgress(1)
    }
    videos.current.forEach((v, name) => {
      if (name !== cue.clip) v.pause()
    })
    if (cue.clip) {
      const v = videos.current.get(cue.clip)
      if (!v) return
      const start = cue.start ?? 0
      const end = cue.end ?? CLIPS[cue.clip].duration
      const onTime = () => {
        const p = (v.currentTime - start) / (end - start)
        setProgress(Math.max(0, Math.min(1, p)))
        if (cue.end !== undefined && v.currentTime >= end) next()
      }
      const onEnd = () => next()
      v.addEventListener('timeupdate', onTime)
      v.addEventListener('ended', onEnd)
      const begin = () => {
        try {
          v.currentTime = start
        } catch {
          /* metadata not ready yet */
        }
        if (paused.current) return
        if (v.dataset.sound !== undefined) v.muted = !soundAllowed() || v.dataset.userMuted === '1'
        v.play().catch(() => {
          // autoplay with sound refused: fall back to muted playback
          if (!v.muted) {
            v.muted = true
            v.play().catch(() => {})
          }
        })
      }
      if (v.readyState >= 1) begin()
      else v.addEventListener('loadedmetadata', begin, { once: true })
      // watchdog: a play() that stalled (slow load, refused audio) gets one more try
      const watchdog = window.setTimeout(() => {
        if (done || paused.current || !v.paused) return
        v.play().catch(() => {
          v.muted = true
          v.play().catch(() => {})
        })
      }, 1500)
      const toggle = () => {
        paused.current = !paused.current
        if (paused.current) v.pause()
        else v.play().catch(() => {})
      }
      window.addEventListener(PAUSE_EVENT, toggle)
      return () => {
        done = true
        clearTimeout(watchdog)
        v.removeEventListener('timeupdate', onTime)
        v.removeEventListener('ended', onEnd)
        v.removeEventListener('loadedmetadata', begin)
        window.removeEventListener(PAUSE_EVENT, toggle)
      }
    }
    if (cue.ms) {
      const total = cue.ms
      let last = performance.now()
      let elapsed = 0
      const tick = (now: number) => {
        if (!paused.current) elapsed += now - last
        last = now
        const p = Math.min(1, elapsed / total)
        setProgress(p)
        if (p >= 1) next()
        else raf = requestAnimationFrame(tick)
      }
      raf = requestAnimationFrame(tick)
      const toggle = () => {
        paused.current = !paused.current
      }
      window.addEventListener(PAUSE_EVENT, toggle)
      return () => {
        done = true
        cancelAnimationFrame(raf)
        window.removeEventListener(PAUSE_EVENT, toggle)
      }
    }
  }, [active, still, index, run, cues])

  // the last clip seen stays on screen during timer cues
  let shown: ClipName | null = null
  for (let i = index; i >= 0; i--) {
    if (cues[i]?.clip) {
      shown = cues[i].clip!
      break
    }
  }
  if (!shown) shown = cues.find((c) => c.clip)?.clip ?? null

  return <DemoContext.Provider value={{ cues, index, progress, shown, register, go }}>{children}</DemoContext.Provider>
}

export function Cues({ className = '', style }: { className?: string; style?: CSSProperties }) {
  const { cues, index, progress, go } = useDemo()
  return (
    <div className={`dk-cues ${className}`} style={style}>
      {cues.map((c, i) => (
        <button
          key={c.label}
          type="button"
          className={`dk-cue dk-in ${i < index ? 'is-seen is-done' : ''} ${i === index ? 'is-seen is-on' : ''}`}
          style={{ '--d': 3 + i, '--p': i === index ? progress : 0 } as CSSProperties}
          onClick={(e) => {
            e.stopPropagation()
            go(i)
          }}
        >
          <span className="dk-cue__num">{String(i + 1).padStart(2, '0')}</span>
          <span className="dk-cue__txt">
            <strong>{c.label}</strong>
            {c.sub && <small>{c.sub}</small>}
          </span>
          <span className="dk-cue__bar" />
        </button>
      ))}
    </div>
  )
}

/**
 * A recorded clip, shown as a poster image in still mode. Clips with sound
 * try to play unmuted (the presenter's key press counts as a user gesture);
 * if the browser refuses, they play muted and offer a sound button.
 */
export function Clip({ name, fit = 'cover', style }: { name: ClipName; fit?: 'cover' | 'contain'; style?: CSSProperties }) {
  const { active, still, def } = useSlide()
  const { register, shown } = useDemo()
  const meta = CLIPS[name]
  const ref = useRef<HTMLVideoElement | null>(null)
  const [muted, setMuted] = useState(!meta.sound)
  const visible = shown === name

  useEffect(() => {
    const v = ref.current
    if (!v || !meta.sound) return
    const sync = () => setMuted(v.muted)
    v.addEventListener('volumechange', sync)
    sync()
    return () => v.removeEventListener('volumechange', sync)
  }, [meta.sound])

  const layer: CSSProperties = { opacity: visible ? 1 : 0, transition: 'opacity .45s ease', objectFit: fit, ...style }
  if (still) return <img src={meta.poster} alt="" style={layer} />
  return (
    <>
      <video
        ref={(el) => {
          ref.current = el
          register(name, el)
        }}
        src={meta.src}
        poster={meta.poster}
        muted={!meta.sound || !soundAllowed()}
        data-sound={meta.sound ? '' : undefined}
        playsInline
        preload={active ? 'auto' : 'metadata'}
        style={layer}
        aria-label={`Video demo: ${def.title}`}
      />
      {meta.sound && visible && (
        <button
          type="button"
          className="dk-sound"
          onClick={(e) => {
            e.stopPropagation()
            const v = ref.current
            if (!v) return
            v.muted = !v.muted
            v.dataset.userMuted = v.muted ? '1' : ''
            setMuted(v.muted)
          }}
        >
          {muted ? 'Bật tiếng' : 'Tắt tiếng'}
        </button>
      )}
    </>
  )
}
