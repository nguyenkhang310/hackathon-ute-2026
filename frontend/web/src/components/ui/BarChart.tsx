import { useId, useState } from 'react'
import { useWidth } from './useWidth'

export interface Series {
  key: string
  label: string
  color: string
}

export interface Datum {
  label: string
  /** Optional longer label for the tooltip. */
  title?: string
  values: Record<string, number>
}

interface Props {
  data: Datum[]
  series: Series[]
  /** Fixed height; omit to fill the parent (min 220px). */
  height?: number
  /** Show every n-th x label. */
  labelEvery?: number
  emphasizeLast?: boolean
  /** Single-series mode: muted bars, last bar in the accent colour. */
  mono?: boolean
  ariaLabel: string
}

function niceMax(v: number) {
  if (v <= 4) return Math.max(1, Math.ceil(v))
  const pow = 10 ** Math.floor(Math.log10(v))
  const n = v / pow
  const step = n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10
  return step * pow
}

const PAD = { top: 12, right: 4, bottom: 26, left: 32 }

/** Stacked bar chart with y gridlines and a hover tooltip. */
export default function BarChart({ data, series, height: fixed, labelEvery = 1, emphasizeLast, mono, ariaLabel }: Props) {
  const [ref, width, measured] = useWidth<HTMLDivElement>()
  const height = fixed ?? Math.max(220, measured)
  const [hover, setHover] = useState<number | null>(null)
  const uid = useId().replace(/:/g, '')

  const totals = data.map((d) => series.reduce((s, x) => s + (d.values[x.key] ?? 0), 0))
  const max = niceMax(Math.max(1, ...totals))
  const ticks = max <= 4 ? [0, max] : [0, max / 2, max]

  const innerW = Math.max(0, width - PAD.left - PAD.right)
  const innerH = height - PAD.top - PAD.bottom
  const slot = data.length ? innerW / data.length : 0
  const barW = Math.max(4, Math.min(mono ? 30 : 28, slot * 0.42))
  const y = (v: number) => PAD.top + innerH - (v / max) * innerH
  const fmt = (v: number) => (v >= 1000 ? `${Math.round(v / 100) / 10}k` : String(Math.round(v)))

  return (
    <div
      ref={ref}
      className={`relative w-full select-none ${fixed ? '' : 'min-h-[220px] flex-1'}`}
      style={fixed ? { height: fixed } : undefined}
    >
      {width > 0 && (
        <svg
          width={width}
          height={height}
          className="absolute inset-0"
          role="img"
          aria-label={ariaLabel}
          onMouseLeave={() => setHover(null)}
        >
          {ticks.map((t) => (
            <g key={t}>
              <line x1={PAD.left} x2={width - PAD.right} y1={y(t)} y2={y(t)} stroke={t === 0 ? '#e3e3e3' : '#f1f3f4'} />
              <text x={PAD.left - 8} y={y(t)} dy="0.32em" textAnchor="end" fontSize={13} fill="#80868b">
                {fmt(t)}
              </text>
            </g>
          ))}

          {data.map((d, i) => {
            const cx = PAD.left + slot * i + slot / 2
            const x = cx - barW / 2
            const top = y(totals[i])
            let acc = 0
            return (
              <g key={i}>
                {hover === i && <rect x={PAD.left + slot * i + 2} y={PAD.top} width={slot - 4} height={innerH} rx={6} fill="#f8f9fa" />}
                <clipPath id={`${uid}-c${i}`}>
                  <rect x={x} y={top} width={barW} height={Math.max(0, PAD.top + innerH - top) + 4} rx={Math.min(4, barW / 2)} />
                </clipPath>
                <g clipPath={`url(#${uid}-c${i})`} opacity={hover === null || hover === i ? 1 : 0.55}>
                  {series.map((s) => {
                    const v = d.values[s.key] ?? 0
                    if (!v) return null
                    const y0 = y(acc)
                    acc += v
                    const y1 = y(acc)
                    const fill = mono ? (i === data.length - 1 ? '#FBAD01' : '#FDE7A6') : s.color
                    return <rect key={s.key} x={x} y={y1} width={barW} height={y0 - y1} fill={fill} />
                  })}
                </g>
                {(i % labelEvery === 0 || i === data.length - 1) && (
                  <text
                    x={cx}
                    y={height - 8}
                    textAnchor="middle"
                    fontSize={13}
                    fill={emphasizeLast && i === data.length - 1 ? '#1f1f1f' : '#80868b'}
                    fontWeight={emphasizeLast && i === data.length - 1 ? 500 : 400}
                  >
                    {d.label}
                  </text>
                )}
                <rect
                  x={PAD.left + slot * i}
                  y={PAD.top}
                  width={slot}
                  height={innerH}
                  fill="transparent"
                  onMouseEnter={() => setHover(i)}
                />
              </g>
            )
          })}
        </svg>
      )}

      {hover !== null && width > 0 && (
        <div
          className="lg pointer-events-none absolute z-10 min-w-[148px] rounded-[10px] px-3 py-2"
          style={{
            left: Math.min(Math.max(PAD.left, PAD.left + slot * hover + slot / 2 - 74), width - 152),
            top: Math.max(0, y(totals[hover]) - 12),
            transform: 'translateY(-100%)',
          }}
        >
          <p className="text-[14px] font-medium text-ink">{data[hover].title ?? data[hover].label}</p>
          <ul className="mt-1 space-y-0.5">
            {series.map((s) => (
              <li key={s.key} className="flex items-center gap-2 text-[14px] text-subtle">
                {!mono && <span className="size-2 rounded-[2px]" style={{ background: s.color }} />}
                <span className="flex-1">{s.label}</span>
                <span className="font-medium text-ink tabular-nums">{(data[hover].values[s.key] ?? 0).toLocaleString('vi-VN')}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
