const DAY = 86_400_000

export function startOfDay(ts: number) {
  const d = new Date(ts)
  d.setHours(0, 0, 0, 0)
  return d.getTime()
}

export function timeAgo(ts: number) {
  const diff = Date.now() - ts
  const min = Math.round(diff / 60_000)
  if (min < 1) return 'Vừa xong'
  if (min < 60) return `${min} phút trước`
  const h = Math.round(min / 60)
  if (h < 24 && startOfDay(ts) === startOfDay(Date.now())) return `${h} giờ trước`
  const days = Math.round((startOfDay(Date.now()) - startOfDay(ts)) / DAY)
  if (days <= 1) return 'Hôm qua'
  if (days < 7) return `${days} ngày trước`
  return shortDate(ts)
}

export const clock = (ts: number) =>
  new Date(ts).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', hour12: false })

export const shortDate = (ts: number) =>
  new Date(ts).toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit' })

const WEEKDAYS = ['Chủ Nhật', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy']
const WEEKDAYS_SHORT = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7']

export function dayLabel(ts: number) {
  const days = Math.round((startOfDay(Date.now()) - startOfDay(ts)) / DAY)
  if (days === 0) return 'Hôm nay'
  if (days === 1) return 'Hôm qua'
  return `${WEEKDAYS[new Date(ts).getDay()]}, ${shortDate(ts)}`
}

export const weekdayShort = (ts: number) => WEEKDAYS_SHORT[new Date(ts).getDay()]

export const num = (n: number) => n.toLocaleString('vi-VN')

/** Keep the last 3 digits; mask the rest. */
export function maskDigits(value: string) {
  const digits = value.replace(/\D/g, '')
  if (digits.length < 6) return value.trim()
  return `•••• ${digits.slice(-3)}`
}

/** Accent/case-insensitive matching for Vietnamese. */
export const fold = (s: string) =>
  s
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/đ/g, 'd')
    .replace(/Đ/g, 'D')
    .toLowerCase()

/** First letter of the family name + first letter of the given name, e.g. "Nguyễn Thị Hoa" → "NH". */
export function initials(name: string) {
  const w = name.trim().split(/\s+/).filter(Boolean)
  if (!w.length) return ''
  return (w.length === 1 ? w[0].slice(0, 2) : w[0][0] + w[w.length - 1][0]).toUpperCase()
}

export { DAY }
