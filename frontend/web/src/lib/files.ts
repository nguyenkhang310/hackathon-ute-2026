export const MAX_FILE_BYTES = 10 * 1024 * 1024
export const MAX_VIDEO_BYTES = 50 * 1024 * 1024
export const MAX_AUDIO_SECONDS = 60

export interface SelectedFile {
  file: File
  url: string
  duration?: number | null
}

const ext = (name: string) => name.toLowerCase().split('.').pop() ?? ''

export function validateImage(file: File): string | null {
  const okType = ['image/png', 'image/jpeg'].includes(file.type) || ['png', 'jpg', 'jpeg'].includes(ext(file.name))
  if (!okType) return 'Chọn ảnh PNG hoặc JPG.'
  if (file.size > MAX_FILE_BYTES) return 'Tệp vượt quá dung lượng cho phép.'
  return null
}

const AUDIO_TYPES = ['audio/wav', 'audio/x-wav', 'audio/wave', 'audio/vnd.wave', 'audio/mpeg', 'audio/mp3']
const VIDEO_TYPES = ['video/mp4', 'video/quicktime', 'video/webm']

export const isVideo = (file: File) =>
  VIDEO_TYPES.includes(file.type) || ['mp4', 'mov', 'webm'].includes(ext(file.name))

export function validateMedia(file: File): string | null {
  const audio = AUDIO_TYPES.includes(file.type) || ['wav', 'mp3'].includes(ext(file.name))
  const video = isVideo(file)
  if (!audio && !video) return 'Chọn tệp WAV, MP3, MP4 hoặc MOV.'
  if (file.size > (video ? MAX_VIDEO_BYTES : MAX_FILE_BYTES)) return 'Tệp vượt quá dung lượng cho phép.'
  return null
}

export function canDecodeImage(url: string) {
  return new Promise<boolean>((resolve) => {
    const img = new Image()
    img.onload = () => resolve(img.naturalWidth > 0)
    img.onerror = () => resolve(false)
    img.src = url
  })
}

export function readMediaDuration(url: string, video = false) {
  return new Promise<number | null>((resolve) => {
    const a = document.createElement(video ? 'video' : 'audio')
    const done = (v: number | null) => {
      clearTimeout(t)
      resolve(v)
    }
    const t = setTimeout(() => done(null), 4000)
    a.preload = 'metadata'
    a.onloadedmetadata = () => done(Number.isFinite(a.duration) ? a.duration : null)
    a.onerror = () => done(null)
    a.src = url
  })
}

export function formatBytes(n: number) {
  if (n < 1024 * 1024) return `${Math.max(1, Math.round(n / 1024))} KB`
  return `${(n / 1024 / 1024).toFixed(1).replace('.', ',')} MB`
}

export function formatTime(s: number | null | undefined) {
  if (s == null || !Number.isFinite(s)) return '–:––'
  const total = Math.round(s)
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`
}

/** A short, quiet synthetic WAV used only as the voice sample. */
export function makeSampleWav(seconds: number, name: string): File {
  const rate = 16000
  const n = rate * seconds
  const buf = new ArrayBuffer(44 + n * 2)
  const v = new DataView(buf)
  const str = (o: number, s: string) => [...s].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)))
  str(0, 'RIFF')
  v.setUint32(4, 36 + n * 2, true)
  str(8, 'WAVE')
  str(12, 'fmt ')
  v.setUint32(16, 16, true)
  v.setUint16(20, 1, true)
  v.setUint16(22, 1, true)
  v.setUint32(24, rate, true)
  v.setUint32(28, rate * 2, true)
  v.setUint16(32, 2, true)
  v.setUint16(34, 16, true)
  str(36, 'data')
  v.setUint32(40, n * 2, true)
  for (let i = 0; i < n; i++) {
    const t = i / rate
    const syllable = Math.max(0, Math.sin(t * Math.PI * 3.2)) ** 2
    const fade = Math.min(1, t * 4, (seconds - t) * 4)
    const s = (Math.sin(2 * Math.PI * 220 * t) * 0.6 + Math.sin(2 * Math.PI * 330 * t) * 0.4) * syllable * fade * 0.12
    v.setInt16(44 + i * 2, s * 32767, true)
  }
  return new File([buf], name, { type: 'audio/wav' })
}
