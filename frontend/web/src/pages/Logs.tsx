import { useEffect, useMemo, useState } from 'react'
import I from '../components/icons'
import EmptyState from '../components/ui/EmptyState'
import SearchField from '../components/ui/SearchField'
import Segmented from '../components/ui/Segmented'
import { useApp } from '../lib/app'
import { ORIGIN_LABEL, REASON_LABEL, aiDefense, type SecurityEvent } from '../lib/aiDefenseClient'
import { useOnAiDefenseChange, useRemote } from '../lib/aiDefenseStore'
import { clock, dayLabel, fold } from '../lib/format'
import type { NavParams, Severity } from '../lib/models'

const SEV: Record<Severity, { label: string; cls: string; dot: string }> = {
  high: { label: 'Cao', cls: 'text-danger-ink', dot: 'bg-flag' },
  medium: { label: 'Trung bình', cls: 'text-warn-ink', dot: 'bg-amber' },
  low: { label: 'Thấp', cls: 'text-subtle', dot: 'bg-[#b8bfcc]' },
}
const SOURCE = { LLM_GATEWAY: 'LLM Gateway', AI_AGENT: 'AI Agent' } as const
const STATUS_VI: Record<string, string> = {
  ALLOWED: 'Cho phép',
  REDACTED: 'Đã che',
  FLAGGED: 'Gắn cờ',
  BLOCKED: 'Đã chặn',
  ERROR: 'Lỗi AI',
  PROPOSED: 'Chờ duyệt',
  APPROVED: 'Đã duyệt',
  REJECTED: 'Đã từ chối',
  EXPIRED: 'Hết hạn',
  EXECUTED: 'Đã thực hiện',
  DENIED: 'Bị từ chối',
}

const EVENT_LABEL: Record<string, string> = {
  GATEWAY_INPUT_DECISION: 'Kiểm tra đầu vào AI',
  GATEWAY_OUTPUT_DECISION: 'Kiểm tra đầu ra AI',
  GATEWAY_PROVIDER_ERROR: 'Dịch vụ AI lỗi',
  GATEWAY_MEDIA_FORWARDED: 'Gửi ảnh/âm thanh tới AI',
  RESPONSE_GUARD_DECISION: 'Lọc kết quả trước khi trả về',
  AGENT_PROPOSAL_CREATED: 'Agent đề xuất thao tác',
  AGENT_PROPOSAL_APPROVED: 'Người dùng duyệt đề xuất',
  AGENT_PROPOSAL_REJECTED: 'Người dùng từ chối đề xuất',
  AGENT_PROPOSAL_EXPIRED: 'Đề xuất hết hạn',
  AGENT_ACTION_EXECUTED: 'Thực hiện thao tác nội bộ',
  AGENT_DECISION_DENIED: 'Quyết định bị từ chối',
}
const DENY_LABEL: Record<string, string> = {
  PROPOSAL_NOT_FOUND: 'không tìm thấy đề xuất',
  PROPOSAL_EXPIRED: 'đề xuất đã hết hạn',
  PROPOSAL_ALREADY_DECIDED: 'đã quyết định trước đó',
  TOOL_NOT_ALLOWED: 'công cụ không được phép',
  CASE_CHANGED: 'kết quả gốc đã thay đổi',
}
const eventTitle = (e: SecurityEvent) => EVENT_LABEL[e.event_code] ?? e.summary_vi
const eventDetail = (e: SecurityEvent) =>
  [
    ...e.reasons.filter((r) => r !== 'INJECTION_QUOTED_CONTEXT' || e.reasons.length === 1).map((r) => REASON_LABEL[r] ?? r),
    e.error_code ?? '',
    e.deny_reason ? DENY_LABEL[e.deny_reason] ?? e.deny_reason : '',
  ]
    .filter(Boolean)
    .join(' · ')
const eventText = (e: SecurityEvent) => `${eventTitle(e)} ${eventDetail(e)}`
const shortId = (id: string | null) => (id ? (id.length > 14 ? `${id.slice(0, 13)}…` : id) : '—')

export default function Logs({ params }: { params?: NavParams }) {
  const { toast } = useApp()
  const [source, setSource] = useState<'all' | keyof typeof SOURCE>('all')
  const [sev, setSev] = useState<'all' | Severity>('all')
  const [query, setQuery] = useState(params?.query ?? '')
  useEffect(() => {
    if (params?.query) setQuery(params.query)
  }, [params?.query])

  const remote = useRemote((signal) => aiDefense.events({ source: source === 'all' ? undefined : source, limit: 200 }, signal), 10_000)
  useOnAiDefenseChange(() => void remote.reload())
  useEffect(() => {
    void remote.reload()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [source])

  const rows = useMemo(() => {
    const f = fold(query.trim())
    return (remote.data?.items ?? []).filter(
      (l) =>
        (sev === 'all' || l.severity === sev) &&
        (!f || fold(`${eventText(l)} ${l.event_code} ${l.correlation_id ?? ''} ${l.proposal_id ?? ''} ${STATUS_VI[l.status] ?? ''}`).includes(f)),
    )
  }, [remote.data, sev, query])

  const exportCsv = () => {
    const esc = (v: string) => `"${v.replace(/"/g, '""')}"`
    const csv = [
      ['Thời gian (UTC)', 'Mức độ', 'Nguồn', 'Mã sự kiện', 'Trạng thái', 'Lý do', 'Correlation ID', 'Proposal ID', 'Dữ liệu'].join(','),
      ...rows.map((l) =>
        [l.occurred_at, SEV[l.severity].label, SOURCE[l.source], l.event_code, l.status, l.reasons.join(' '), l.correlation_id ?? '', l.proposal_id ?? '', l.data_origin]
          .map(esc)
          .join(','),
      ),
    ].join('\n')
    const url = URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' }))
    const a = document.createElement('a')
    a.href = url
    a.download = 'security-logs.csv'
    a.click()
    URL.revokeObjectURL(url)
    toast('Đã xuất CSV')
  }

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center gap-3">
        <SearchField value={query} onChange={setQuery} label="Tìm nhật ký" placeholder="Tìm sự kiện, mã liên kết…" className="w-full sm:w-[280px]" />
        <Segmented<'all' | keyof typeof SOURCE>
          label="Nguồn"
          value={source}
          onChange={setSource}
          size="sm"
          options={[
            { value: 'all', label: 'Tất cả' },
            { value: 'LLM_GATEWAY', label: 'Gateway' },
            { value: 'AI_AGENT', label: 'Agent' },
          ]}
        />
        <Segmented<'all' | Severity>
          label="Mức độ"
          value={sev}
          onChange={setSev}
          size="sm"
          options={[
            { value: 'all', label: 'Tất cả' },
            { value: 'high', label: 'Cao' },
            { value: 'medium', label: 'Trung bình' },
            { value: 'low', label: 'Thấp' },
          ]}
        />
        <div className="ml-auto flex gap-2">
          <button type="button" onClick={() => void remote.reload()} disabled={remote.loading} className="btn btn-glass h-10">
            <I.ArrowCounterclockwise className="size-4" />
            Làm mới
          </button>
          <button type="button" onClick={exportCsv} disabled={!rows.length} className="btn btn-glass h-10">
            <I.ArrowDownDoc className="size-4" />
            Xuất CSV
          </button>
        </div>
      </div>
      {query && (
        <p className="mb-3 text-[14px] text-muted">
          Đang lọc theo “{query}”.{' '}
          <button type="button" className="font-medium text-navy underline" onClick={() => setQuery('')}>
            Bỏ lọc
          </button>
        </p>
      )}

      <section className="card overflow-hidden p-2 sm:p-3">
        {!remote.data && remote.error ? (
          <div role="alert">
            <EmptyState
              icon={I.WifiSlash}
              title={`Chưa tải được nhật ký: ${remote.error.messageVi}`}
              action={
                <button type="button" className="btn btn-glass h-10 px-5" onClick={() => void remote.reload()}>
                  Thử lại
                </button>
              }
            />
          </div>
        ) : !remote.data ? (
          <p className="px-3 py-10 text-center text-muted">Đang tải…</p>
        ) : rows.length === 0 ? (
          <EmptyState icon={I.DocTextFill} title={remote.data.items.length ? 'Không có sự kiện phù hợp' : 'Chưa có sự kiện bảo mật nào'} />
        ) : (
          <>
          <ul className="divide-y divide-line md:hidden">
            {rows.map((l) => (
              <li key={l.id} className="px-3 py-3.5" data-testid="log-card">
                <div className="flex items-center justify-between gap-2">
                  <span className={`chip ${SEV[l.severity].cls}`}>
                    <span className={`size-1.5 rounded-full ${SEV[l.severity].dot}`} />
                    {SEV[l.severity].label}
                  </span>
                  <span className="text-[13px] text-muted tabular-nums">
                    {dayLabel(Date.parse(l.occurred_at))}, {clock(Date.parse(l.occurred_at))}
                  </span>
                </div>
                <p className="mt-2 text-[16px] font-medium text-ink">{eventTitle(l)}</p>
                <p className="text-[14px] text-muted">
                  {[SOURCE[l.source], STATUS_VI[l.status] ?? l.status, eventDetail(l), ORIGIN_LABEL[l.data_origin]].filter(Boolean).join(' · ')}
                </p>
                {l.correlation_id && (
                  <button type="button" className="mt-1 font-mono text-[13px] text-navy" onClick={() => setQuery(l.correlation_id!)}>
                    {shortId(l.correlation_id)}
                  </button>
                )}
              </li>
            ))}
          </ul>
          <div className="hidden overflow-x-auto md:block">
            <table className="w-full min-w-[880px] text-left">
              <thead>
                <tr className="eyebrow whitespace-nowrap">
                  <th className="px-4 py-2.5 font-medium">Thời gian</th>
                  <th className="px-4 py-2.5 font-medium">Mức độ</th>
                  <th className="px-4 py-2.5 font-medium">Sự kiện</th>
                  <th className="px-4 py-2.5 font-medium">Nguồn</th>
                  <th className="px-4 py-2.5 font-medium">Trạng thái</th>
                  <th className="px-4 py-2.5 font-medium">Mã liên kết</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((l) => (
                  <tr key={l.id} className="border-t border-line text-[15px] transition-colors hover:bg-hover" data-testid="log-row">
                    <td className="px-4 py-3.5 text-[15px] whitespace-nowrap text-muted tabular-nums">
                      {dayLabel(Date.parse(l.occurred_at))}, {clock(Date.parse(l.occurred_at))}
                    </td>
                    <td className="px-4 py-3.5">
                      <span className={`chip ${SEV[l.severity].cls}`}>
                        <span className={`size-1.5 rounded-full ${SEV[l.severity].dot}`} />
                        {SEV[l.severity].label}
                      </span>
                    </td>
                    <td className="min-w-[300px] px-4 py-3.5 text-ink">
                      <span className="block">{eventTitle(l)}</span>
                      <span className="block text-[13px] text-muted">
                        {[eventDetail(l), ORIGIN_LABEL[l.data_origin]].filter(Boolean).join(' · ')}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 whitespace-nowrap text-muted">{SOURCE[l.source]}</td>
                    <td className="px-4 py-3.5 whitespace-nowrap text-ink">{STATUS_VI[l.status] ?? l.status}</td>
                    <td className="px-4 py-3.5 whitespace-nowrap">
                      {l.correlation_id ? (
                        <button
                          type="button"
                          title={l.correlation_id}
                          className="font-mono text-[13px] text-navy underline-offset-2 hover:underline"
                          onClick={() => setQuery(l.correlation_id!)}
                        >
                          {shortId(l.correlation_id)}
                        </button>
                      ) : (
                        <span className="text-muted">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          </>
        )}
      </section>
      {remote.data && (
        <p className="mt-3 text-[13px] text-muted">
          {rows.length}/{remote.data.total_matched} sự kiện
        </p>
      )}
    </div>
  )
}
