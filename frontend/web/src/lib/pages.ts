import I, { type IconType } from '../components/icons'
import type { PageId } from './models'

export type GroupId = 'main' | 'check' | 'safety' | 'ai' | 'personal'

export interface PageDef {
  id: PageId
  label: string
  icon: IconType
  group: GroupId
  tag?: string
}

export const PAGES: PageDef[] = [
  { id: 'overview', label: 'Tổng quan', icon: I.SquareGrid2x2Fill, group: 'main' },
  { id: 'message', label: 'Tin nhắn & hình ảnh', icon: I.ChatBubbleTextFill, group: 'check' },
  { id: 'link', label: 'Liên kết & QR', icon: I.Qrcode, group: 'check' },
  { id: 'job', label: 'Tuyển dụng', icon: I.BriefcaseFill, group: 'check' },
  { id: 'voice', label: 'Giọng nói', icon: I.Waveform, group: 'check', tag: 'Thử nghiệm' },
  { id: 'history', label: 'Lịch sử phân tích', icon: I.ClockFill, group: 'safety' },
  { id: 'community', label: 'Cảnh báo cộng đồng', icon: I.Person3Fill, group: 'safety' },
  { id: 'graph', label: 'ScamGraph', icon: I.CircleGridHexFill, group: 'safety' },
  { id: 'contacts', label: 'Người thân tin cậy', icon: I.Person2Fill, group: 'safety' },
  { id: 'gateway', label: 'LLM Gateway', icon: I.ShieldLefthalfFill, group: 'ai', tag: 'Giai đoạn 2' },
  { id: 'agents', label: 'AI Agent Security', icon: I.LockShieldFill, group: 'ai', tag: 'Giai đoạn 2' },
  { id: 'logs', label: 'Security Logs', icon: I.DocTextFill, group: 'ai', tag: 'Giai đoạn 2' },
  { id: 'guide', label: 'Hướng dẫn sử dụng', icon: I.QuestionCircle, group: 'personal' },
  { id: 'settings', label: 'Hồ sơ & cài đặt', icon: I.GearAltFill, group: 'personal' },
]

export const NAV_GROUPS: { id: GroupId; label: string | null; tag?: string }[] = [
  { id: 'main', label: null },
  { id: 'check', label: 'Kiểm tra lừa đảo' },
  { id: 'safety', label: 'Quản lý an toàn' },
  { id: 'ai', label: 'AI Defense', tag: 'GĐ 2' },
]

export const pageById = (id: PageId) => PAGES.find((p) => p.id === id)!
export const isPageId = (v: string): v is PageId => PAGES.some((p) => p.id === v)
