import { useEffect, useRef, useState } from 'react'
import { formatBytes, formatTime, isVideo, type SelectedFile } from '../lib/files'
import I from './icons'

interface Props {
  kind: 'image' | 'media'
  selected: SelectedFile
  busy: boolean
  active: boolean
  onRemove: () => void
  onView?: () => void
}

export default function FilePreview({ kind, selected, busy, active, onRemove, onView }: Props) {
  const { file, url } = selected
  const video = kind === 'media' && isVideo(file)
  const mediaRef = useRef<HTMLAudioElement>(null)
  const videoRef = useRef<HTMLVideoElement>(null)
  const [playing, setPlaying] = useState(false)
  const [time, setTime] = useState(0)
  const [duration, setDuration] = useState<number | null>(selected.duration ?? null)

  useEffect(() => {
    if (!active) {
      mediaRef.current?.pause()
      videoRef.current?.pause()
    }
  }, [active])

  const meta =
    kind === 'image'
      ? `${file.type === 'image/png' ? 'PNG' : 'JPG'} · ${formatBytes(file.size)}`
      : `${formatTime(duration)} · ${formatBytes(file.size)}`

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3">
        {kind === 'image' ? (
          <button
            type="button"
            onClick={onView}
            aria-label={`Xem ảnh lớn: ${file.name}`}
            className="size-14 shrink-0 overflow-hidden rounded-[14px] bg-white border border-line"
          >
            <img src={url} alt="" className="size-full object-cover" />
          </button>
        ) : (
          <span className="grid size-14 shrink-0 place-items-center rounded-[14px] bg-white text-navy border border-line">
            {video ? <I.VideocamFill className="size-6" /> : <I.Waveform className="size-6" />}
          </span>
        )}
        <div className="min-w-[120px] flex-1">
          <p className="truncate text-[16px] font-medium text-ink">{file.name}</p>
          <p className="text-[14px] text-muted">{meta}</p>
        </div>
        <div className="flex shrink-0 gap-1.5">
          {kind === 'image' && (
            <button type="button" onClick={onView} className="btn btn-glass h-9 min-h-11 px-3 text-[14px]">
              Xem
            </button>
          )}
          <button type="button" onClick={onRemove} disabled={busy} className="btn btn-glass h-9 min-h-11 px-3 text-[14px]">
            <I.Xmark className="size-3" />
            Xóa
          </button>
        </div>
      </div>

      {video && (
        <video
          ref={videoRef}
          src={url}
          controls
          playsInline
          preload="metadata"
          onLoadedMetadata={(e) => Number.isFinite(e.currentTarget.duration) && setDuration(e.currentTarget.duration)}
          className="max-h-72 w-full rounded-[18px] bg-navy"
        />
      )}

      {kind === 'media' && !video && (
        <div className="flex items-center gap-3 rounded-full bg-white py-1.5 pr-4 pl-1.5 border border-line">
          <button
            type="button"
            onClick={() => {
              const a = mediaRef.current
              if (!a) return
              if (a.paused) void a.play()
              else a.pause()
            }}
            aria-label={playing ? 'Tạm dừng' : 'Phát'}
            className="grid size-10 shrink-0 place-items-center rounded-full bg-navy text-white"
          >
            {playing ? <I.PauseFill className="size-4" /> : <I.PlayFill className="ml-0.5 size-4" />}
          </button>
          <input
            type="range"
            className="seek min-w-0 flex-1"
            min={0}
            max={duration ?? 0}
            step={0.1}
            value={Math.min(time, duration ?? 0)}
            onChange={(e) => {
              const a = mediaRef.current
              if (a) a.currentTime = Number(e.target.value)
            }}
            aria-label="Vị trí phát"
          />
          <span className="shrink-0 text-[14px] text-muted tabular-nums">
            {formatTime(time)} / {formatTime(duration)}
          </span>
          <audio
            ref={mediaRef}
            src={url}
            preload="metadata"
            onLoadedMetadata={(e) => Number.isFinite(e.currentTarget.duration) && setDuration(e.currentTarget.duration)}
            onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
            onPlay={() => setPlaying(true)}
            onPause={() => setPlaying(false)}
            onEnded={() => setPlaying(false)}
          />
        </div>
      )}
    </div>
  )
}
