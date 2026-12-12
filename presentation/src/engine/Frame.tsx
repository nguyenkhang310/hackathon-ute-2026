import type { CSSProperties, ReactNode } from 'react'
import { useSlide } from './context'
import { mainCount, pageLabel } from './numbering'
import { ZoomShade } from './devices'

export function Logos({ pill = false }: { pill?: boolean }) {
  return (
    <div className={`dk-logos ${pill ? 'dk-logos--pill' : ''}`}>
      <img src="/img/hcmute.png" alt="HCM-UTE" width={260} height={315} />
      <span aria-hidden />
      <img src="/img/shipcode-logo.png" alt="ShipCODE" width={400} height={400} />
    </div>
  )
}

/** Standard slide chrome: logos, section label, footer with presenter and page number. */
export function Frame({ children, className = '', style, tag }: { children: ReactNode; className?: string; style?: CSSProperties; tag?: string }) {
  const { def, index } = useSlide()
  const theme = def.theme ?? 'light'
  return (
    <div className={`dk-frame dk-frame--${theme} ${className}`} style={style}>
      {children}
      {!def.hideChrome && (
        <>
          <header className="dk-top">
            <Logos pill={def.pillLogos ?? (theme === 'dark' || theme === 'orange')} />
            <span className="dk-section">
              {tag && <span className="dk-tag">{tag}</span>}
              {def.section}
            </span>
          </header>
          <footer className="dk-foot">
            <span>
              HCMUTE-ShipCODE · <em>{def.presenter}</em>
            </span>
            <span className="dk-page">
              {pageLabel(index)} <i>/ {String(mainCount()).padStart(2, '0')}</i>
            </span>
          </footer>
        </>
      )}
      <ZoomShade />
    </div>
  )
}

/** Slide title with optional kicker. `<em>` inside the title renders orange. */
export function Title({ kicker, children, size, d = 1, style }: { kicker?: ReactNode; children: ReactNode; size?: number; d?: number; style?: CSSProperties }) {
  return (
    <div style={style}>
      {kicker && (
        <p className="dk-kicker dk-in" style={{ '--d': d - 0.5 } as CSSProperties}>
          {kicker}
        </p>
      )}
      <h2 className="dk-title dk-in" style={{ '--d': d, fontSize: size } as CSSProperties}>
        {children}
      </h2>
    </div>
  )
}

/** Hand-drawn orange ellipse around a phrase. */
export function Circled({ children }: { children: ReactNode }) {
  return (
    <span className="dk-circled">
      {children}
      <svg viewBox="0 0 600 130" preserveAspectRatio="none" aria-hidden>
        <path pathLength={1} d="M486 22 C 360 4, 150 6, 58 30 C 4 46, 6 96, 118 110 C 262 128, 478 122, 562 90 C 612 70, 600 28, 470 16 C 404 10, 344 12, 300 18" />
        <path pathLength={1} d="M452 14 C 330 2, 140 14, 64 40 C 22 56, 30 102, 140 116 C 280 130, 492 112, 570 80 C 598 66, 584 34, 504 22" />
      </svg>
    </span>
  )
}

/** Shorthand for an absolutely positioned block in stage pixels. */
export const at = (left: number, top: number, width?: number, height?: number, extra?: CSSProperties): CSSProperties => ({
  position: 'absolute',
  left,
  top,
  width,
  height,
  ...extra,
})

export const delay = (d: number): CSSProperties => ({ '--d': d }) as CSSProperties
