import { useCallback, useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { useSlide } from './context'

type Vars = CSSProperties & Record<`--${string}`, string | number>

/**
 * iPhone 15 Pro style frame. The Dynamic Island sits in its own status-bar
 * strip, so the recorded app (393×793 content) is never covered.
 */
export function Phone({ children, className = '', style, dark = false, overlay }: { children: ReactNode; className?: string; style?: Vars; dark?: boolean; overlay?: ReactNode }) {
  return (
    <div className={`ip ${dark ? 'ip--dark' : ''} ${className}`} style={style}>
      <div className="ip__frame">
        <span className="ip__btn ip__btn--action" />
        <span className="ip__btn ip__btn--up" />
        <span className="ip__btn ip__btn--down" />
        <span className="ip__btn ip__btn--power" />
        <div className="ip__bezel">
          <div className="ip__screen">
            <div className="ip__status">
              <b>9:41</b>
              <span className="ip__island" />
              <span className="ip__icons">
                <i className="ip__signal">
                  <s />
                  <s />
                  <s />
                  <s />
                </i>
                <i className="ip__wifi" />
                <i className="ip__battery" />
              </span>
            </div>
            <div className="ip__content">{children}</div>
            {overlay}
          </div>
        </div>
      </div>
    </div>
  )
}

export function Laptop({ children }: { children: ReactNode }) {
  return (
    <div className="sp-laptop">
      <div className="sp-laptop__lid">
        <span className="sp-laptop__camera" />
        <div className="sp-laptop__screen">
          {children}
          <span className="sp-laptop__glare" />
        </div>
      </div>
      <div className="sp-laptop__base">
        <span />
      </div>
    </div>
  )
}

/**
 * A device placed in 3D. Hover tilts it with the mouse; click flattens and
 * enlarges it to the centre of the slide so the jury can read the recording.
 */
export function Device3D({
  children,
  style,
  pose = { ry: -12, rx: 5 },
  fit = [1720, 930],
  d = 2,
  className = '',
}: {
  children: ReactNode
  style?: CSSProperties
  pose?: { ry?: number; rx?: number; rz?: number }
  fit?: [number, number]
  d?: number
  className?: string
}) {
  const { active, still } = useSlide()
  const ref = useRef<HTMLDivElement>(null)
  const tiltRef = useRef<HTMLDivElement>(null)
  const [zoom, setZoom] = useState<string | null>(null)

  const unzoom = useCallback(() => {
    setZoom(null)
    ref.current?.closest('.dk-frame')?.classList.remove('has-zoom')
  }, [])

  useEffect(() => {
    if (!active) unzoom()
  }, [active, unzoom])

  useEffect(() => {
    const frame = ref.current?.closest('.dk-frame')
    if (!frame) return
    const handler = () => unzoom()
    frame.addEventListener('dk-unzoom', handler)
    return () => frame.removeEventListener('dk-unzoom', handler)
  }, [unzoom])

  const toggle = () => {
    if (still) return
    const el = ref.current
    const frame = el?.closest('.dk-frame') as HTMLElement | null
    if (!el || !frame) return
    if (zoom) return unzoom()
    const f = frame.getBoundingClientRect()
    const r = el.getBoundingClientRect()
    const k = f.width / 1920
    const x = (r.left - f.left) / k
    const y = (r.top - f.top) / k
    const w = r.width / k
    const h = r.height / k
    const s = Math.min(fit[0] / w, fit[1] / h)
    const dx = 960 - (x + w / 2)
    const dy = 540 - (y + h / 2)
    frame.classList.add('has-zoom')
    setZoom(`translate(${dx}px, ${dy}px) scale(${s})`)
  }

  const onMove = (e: React.MouseEvent) => {
    if (zoom || still || !tiltRef.current) return
    const r = e.currentTarget.getBoundingClientRect()
    const px = (e.clientX - r.left) / r.width - 0.5
    const py = (e.clientY - r.top) / r.height - 0.5
    tiltRef.current.style.setProperty('--ty', `${(px * 9).toFixed(2)}deg`)
    tiltRef.current.style.setProperty('--tx', `${(-py * 7).toFixed(2)}deg`)
  }
  const onLeave = () => {
    tiltRef.current?.style.setProperty('--ty', '0deg')
    tiltRef.current?.style.setProperty('--tx', '0deg')
  }

  const poseVars: Vars = { '--ry': `${pose.ry ?? -12}deg`, '--rx': `${pose.rx ?? 5}deg`, '--rz': `${pose.rz ?? 0}deg`, '--d': d }
  return (
    <div
      ref={ref}
      className={`dk-zoomable ${zoom ? 'is-zoomed' : ''} ${className}`}
      style={{ perspective: '2600px', ...style, transform: zoom ?? undefined }}
      onClick={toggle}
      onMouseMove={onMove}
      onMouseLeave={onLeave}
      title={zoom ? 'Bấm để thu nhỏ' : 'Bấm để phóng to video'}
    >
      <div className="dk-tilt" ref={tiltRef}>
        <div className="dk-pose dk-swing" style={poseVars}>
          {children}
        </div>
      </div>
    </div>
  )
}

/** Dim layer behind a zoomed device; click to close. */
export function ZoomShade() {
  return (
    <div
      className="dk-shade"
      onClick={(e) => e.currentTarget.closest('.dk-frame')?.dispatchEvent(new Event('dk-unzoom'))}
    />
  )
}
