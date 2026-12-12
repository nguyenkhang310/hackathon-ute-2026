import { useId, type ReactNode } from 'react'
import I from '../icons'
import Modal from '../Modal'

interface Props {
  open: boolean
  onClose: () => void
  title: string
  children: ReactNode
  footer?: ReactNode
  width?: number
}

export default function Sheet({ open, onClose, title, children, footer, width = 520 }: Props) {
  const id = useId()
  return (
    <Modal
      open={open}
      onClose={onClose}
      labelledBy={id}
      className="sheet m-auto max-w-none bg-transparent p-0 text-ink"
      style={{ width: `min(${width}px, calc(100vw - 24px))` }}
    >
      <div className="lg no-scrollbar max-h-[calc(100dvh-24px)] overflow-y-auto rounded-[24px] p-5 sm:p-6">
        <div className="mb-5 flex items-center justify-between gap-4">
          <h2 id={id} className="text-[18px] font-medium text-ink">
            {title}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng"
            className="icon-btn -mr-2 shrink-0"
          >
            <I.Xmark className="size-5" />
          </button>
        </div>
        {children}
        {footer && <div className="mt-6 flex flex-wrap justify-end gap-2">{footer}</div>}
      </div>
    </Modal>
  )
}
