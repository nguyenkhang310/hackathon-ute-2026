import I from './icons'

export default function Toast({ toast }: { toast: { id: number; text: string } | null }) {
  return (
    <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-6 z-[60] flex justify-center px-4">
      {toast && (
        <div
          key={toast.id}
          className="lg pop-in inline-flex h-11 items-center gap-2 rounded-full bg-white px-4 text-[16px] font-medium text-navy"
        >
          <I.CheckmarkCircleFill className="size-[18px] text-sky" />
          {toast.text}
        </div>
      )}
    </div>
  )
}
