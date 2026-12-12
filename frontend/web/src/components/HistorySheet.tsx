import { useApp } from '../lib/app'
import { clock, dayLabel } from '../lib/format'
import type { HistoryEntry } from '../lib/models'
import { screenById } from '../lib/screens'
import { useStore } from '../lib/store'
import I from './icons'
import ResultCard from './ResultCard'
import Sheet from './ui/Sheet'

export default function HistorySheet({ entry, onClose }: { entry: HistoryEntry | null; onClose: () => void }) {
  const { removeHistory } = useStore()
  const { copy, viewImage, toast } = useApp()
  const screen = entry ? screenById(entry.screen) : null

  return (
    <Sheet
      open={!!entry}
      onClose={onClose}
      width={760}
      title={screen ? `${screen.nav} · ${entry ? `${dayLabel(entry.createdAt)}, ${clock(entry.createdAt)}` : ''}` : ''}
      footer={
        entry && (
          <button
            type="button"
            onClick={() => {
              removeHistory(entry.id)
              toast('Đã xóa khỏi lịch sử')
              onClose()
            }}
            className="btn btn-glass h-10 px-4 text-danger-ink"
          >
            <I.TrashFill className="size-4" />
            Xóa khỏi lịch sử
          </button>
        )
      }
    >
      {entry && screen && (
        <>
          <p className="mb-4 rounded-[18px] bg-white px-4 py-3 text-[15px] break-words text-ink border border-line">
            {entry.title}
          </p>
          <ResultCard embedded response={entry.response} screen={screen} file={null} onCopy={copy} onViewImage={viewImage} />
        </>
      )}
    </Sheet>
  )
}
