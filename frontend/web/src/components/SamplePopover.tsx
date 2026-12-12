import { useCallback, useId, useRef, useState } from 'react'
import type { Sample } from '../lib/fixtures'
import { useDismiss } from '../lib/useDismiss'
import I from './icons'

interface Props {
  samples: Sample[]
  disabled: boolean
  onPick: (sample: Sample, failOnce: boolean) => void
}

function iconFor(s: Sample) {
  if (s.file?.kind === 'wav') return I.Waveform
  if (s.linkMode === 'qr') return I.Qrcode
  if (s.url) return I.Link
  if (s.file) return I.PhotoFill
  return I.TextBubbleFill
}

export default function SamplePopover({ samples, disabled, onPick }: Props) {
  const [open, setOpen] = useState(false)
  const wrap = useRef<HTMLDivElement>(null)
  const btn = useRef<HTMLButtonElement>(null)
  const id = useId()
  const close = useCallback(() => setOpen(false), [])
  useDismiss(open, close, wrap, btn)

  const pick = (s: Sample, failOnce: boolean) => {
    setOpen(false)
    onPick(s, failOnce)
  }
  const row = 'flex w-full items-center gap-3 rounded-2xl px-2.5 py-2 text-left transition-colors hover:bg-hover focus-visible:bg-hover'

  return (
    <div ref={wrap} className="relative">
      <button
        ref={btn}
        type="button"
        className="btn btn-glass h-9 min-h-9 px-3.5 text-[13px]"
        aria-expanded={open}
        aria-controls={id}
        disabled={disabled}
        onClick={() => setOpen((v) => !v)}
      >
        Ví dụ
        <I.ChevronDown className={`size-3 ${open ? 'rotate-180' : ''}`} />
      </button>

      {open && (
        <div
          id={id}
          role="menu"
          aria-label="Ví dụ"
          className="lg pop-in absolute top-full right-0 z-40 mt-2 w-[min(320px,calc(100vw-40px))] rounded-[24px] bg-white p-2"
        >
          {samples.map((s) => {
            const Icon = iconFor(s)
            return (
              <button key={s.id} type="button" role="menuitem" className={row} onClick={() => pick(s, false)}>
                <span className="grid size-8 shrink-0 place-items-center rounded-full bg-hover text-navy">
                  <Icon className="size-4" />
                </span>
                <span className="min-w-0">
                  <span className="block text-[14px] font-medium text-ink">{s.label}</span>
                  <span className="block truncate text-[12.5px] text-muted">{s.preview}</span>
                </span>
              </button>
            )
          })}
          <div className="mx-3 my-1 h-px bg-line" />
          <button type="button" role="menuitem" className={row} onClick={() => pick(samples[0], true)}>
            <span className="grid size-8 shrink-0 place-items-center rounded-full bg-hover text-muted">
              <I.WifiSlash className="size-4" />
            </span>
            <span className="text-[14px] font-medium text-ink">Mất kết nối</span>
          </button>
        </div>
      )}
    </div>
  )
}
