import type { Risk } from './analysis';
import type { LogEntry } from './workspace-models';
import type { RecentResult } from '@/state/app-state';

export const fold = (value: string) => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();
export const when = (time: number) => new Date(time).toLocaleString('vi-VN', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
export const maskPhone = (value: string) => { const digits = value.replace(/\D/g, ''); return `${digits.slice(0, 2)}•• ••• ${digits.slice(-3)}`; };
export const REPORT_TYPES = [
  { value: 'message', label: 'Tin nhắn' }, { value: 'link', label: 'Liên kết' }, { value: 'job', label: 'Tuyển dụng' },
  { value: 'call', label: 'Cuộc gọi' }, { value: 'bank', label: 'Tài khoản' },
] as const;
export const PAGE_ROUTES = { overview: '/', message: '/message', link: '/link', job: '/job', voice: '/voice',
  history: '/recent', community: '/community', graph: '/graph', contacts: '/contacts', gateway: '/gateway',
  agents: '/agents', logs: '/logs', guide: '/guide', settings: '/settings' } as const;
export const RISK_SHORT: Record<Risk, string> = { DANGEROUS: 'Nguy cơ cao', SUSPICIOUS: 'Cần kiểm tra', SAFE: 'Chưa thấy dấu hiệu', UNKNOWN: 'Chưa đủ dữ liệu' };
export function summarize(items: RecentResult[], period: number, now = Date.now()) {
  const today = new Date(now); today.setHours(0, 0, 0, 0);
  const days = Array.from({ length: period }, (_, index) => {
    const date = new Date(today); date.setDate(date.getDate() - period + index + 1);
    return { start: date.getTime(), total: 0, alerts: 0 };
  });
  const totals: Record<Risk, number> = { DANGEROUS: 0, SUSPICIOUS: 0, SAFE: 0, UNKNOWN: 0 };
  for (const item of items) {
    const day = days.find(d => item.createdAt >= d.start && item.createdAt < d.start + 86400000);
    if (!day || item.createdAt > now) continue;
    day.total++; totals[item.analysis.risk_level]++;
    if (['DANGEROUS', 'SUSPICIOUS'].includes(item.analysis.risk_level)) day.alerts++;
  }
  const total = Object.values(totals).reduce((a, b) => a + b, 0);
  return { days, totals, total, alertRate: total ? Math.round((totals.DANGEROUS + totals.SUSPICIOUS) / total * 100) : 0 };
}
export function logsCsv(rows: LogEntry[]) {
  // Quote CSV and neutralize spreadsheet formulas, including leading whitespace.
  const cell = (value: string) => `"${(/^[\s]*[=+@-]/.test(value) ? "'" + value : value).replace(/"/g, '""')}"`;
  return '\ufeff' + [['Thời gian', 'Mức độ', 'Sự kiện', 'Nguồn', 'Hành động'], ...rows.map(row =>
    [new Date(row.createdAt).toISOString(), row.severity, row.event, row.source, row.action])].map(row => row.map(cell).join(',')).join('\r\n');
}
