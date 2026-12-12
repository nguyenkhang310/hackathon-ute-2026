import type { ReportType } from './models'

export const REPORT_TYPES: { value: ReportType; label: string }[] = [
  { value: 'message', label: 'Tin nhắn' },
  { value: 'link', label: 'Liên kết' },
  { value: 'call', label: 'Cuộc gọi' },
  { value: 'job', label: 'Tuyển dụng' },
  { value: 'bank', label: 'Tài khoản' },
]
