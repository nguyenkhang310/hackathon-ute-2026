import type { SelectedFile } from '../lib/files'
import I from './icons'
import Modal from './Modal'

export default function ImageLightbox({ image, onClose }: { image: SelectedFile | null; onClose: () => void }) {
  return (
    <Modal
      open={!!image}
      onClose={onClose}
      label={image ? `Ảnh: ${image.file.name}` : 'Ảnh'}
      className="sheet m-auto w-[min(880px,calc(100vw-24px))] max-w-none bg-transparent p-0 text-ink"
    >
      {image && (
        <div className="lg rounded-[30px] bg-white p-3 sm:p-4">
          <div className="flex items-center justify-between gap-3 px-2 pb-3">
            <p className="truncate text-[16px] font-medium">{image.file.name}</p>
            <button
              type="button"
              onClick={onClose}
              aria-label="Đóng"
              className="grid size-9 shrink-0 place-items-center rounded-full bg-hover hover:bg-active"
            >
              <I.Xmark className="size-3.5" />
            </button>
          </div>
          <img
            src={image.url}
            alt={`Ảnh đã chọn: ${image.file.name}`}
            className="max-h-[74vh] w-full rounded-[22px] bg-white object-contain"
          />
        </div>
      )}
    </Modal>
  )
}
