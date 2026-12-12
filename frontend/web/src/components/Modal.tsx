import { useEffect, useRef, type CSSProperties, type ReactNode } from 'react'

interface Props {
  open: boolean
  onClose: () => void
  labelledBy?: string
  label?: string
  className?: string
  style?: CSSProperties
  children: ReactNode
}

/** Native <dialog>: focus trap, Escape and focus return come from the platform. */
export default function Modal({ open, onClose, labelledBy, label, className, style, children }: Props) {
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const d = ref.current
    if (!d) return
    if (open && !d.open) d.showModal()
    if (!open && d.open) d.close()
  }, [open])

  return (
    <dialog
      ref={ref}
      aria-labelledby={labelledBy}
      aria-label={label}
      onClose={onClose}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
      className={className}
      style={style}
    >
      {open && children}
    </dialog>
  )
}
