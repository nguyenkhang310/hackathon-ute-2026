import type { SelectedFile } from './files'
import type { ScreenId } from './types'

export interface ScreenConfig {
  id: ScreenId
  nav: string
  kind: 'textImage' | 'link' | 'media'
  textInputType?: 'text' | 'job'
  fieldLabel: string
  placeholder?: string
}

export const SCREENS: ScreenConfig[] = [
  {
    id: 'message',
    nav: 'Tin nhắn & hình ảnh',
    kind: 'textImage',
    textInputType: 'text',
    fieldLabel: 'Nội dung tin nhắn',
    placeholder: 'Dán tin nhắn tại đây…',
  },
  { id: 'link', nav: 'Liên kết & QR', kind: 'link', fieldLabel: 'Liên kết cần kiểm tra' },
  {
    id: 'job',
    nav: 'Tuyển dụng',
    kind: 'textImage',
    textInputType: 'job',
    fieldLabel: 'Nội dung tuyển dụng',
    placeholder: 'Dán nội dung tuyển dụng tại đây…',
  },
]

// Keep old history readable without advertising the discontinued module.
const LEGACY_VOICE_SCREEN: ScreenConfig = {
  id: 'voice', nav: 'Giọng nói (đã dừng)', kind: 'media', fieldLabel: 'Nội dung cũ',
}
export const screenById = (id: ScreenId) => id === 'voice' ? LEGACY_VOICE_SCREEN : SCREENS.find((s) => s.id === id)!

export interface Draft {
  text: string
  url: string
  linkMode: 'url' | 'qr'
  file: SelectedFile | null
  /** Known preview sample currently filled in; cleared on any edit. */
  fixtureId: string | null
  failOnce: boolean
}

export const EMPTY_DRAFT: Draft = { text: '', url: '', linkMode: 'url', file: null, fixtureId: null, failOnce: false }
