import { useEffect, useState } from 'react'
import I from '../components/icons'
import CardHeader from '../components/ui/CardHeader'
import EmptyState from '../components/ui/EmptyState'
import Glyph from '../components/ui/Glyph'
import { useApp } from '../lib/app'
import { AIDefenseError, ORIGIN_LABEL, aiDefense, type Proposal } from '../lib/aiDefenseClient'
import { isLiveCaseId, refreshPending, useOnAiDefenseChange, useRemote } from '../lib/aiDefenseStore'
import { timeAgo } from '../lib/format'
import { useStore } from '../lib/store'

const STATUS: Record<Proposal['status'], { label: string; cls: string }> = {
  PROPOSED: { label: 'Chờ duyệt', cls: 'text-warn-ink' },
  APPROVED: { label: 'Đã duyệt', cls: 'text-safe-ink' },
  REJECTED: { label: 'Đã từ chối', cls: 'text-subtle' },
  EXPIRED: { label: 'Hết hạn', cls: 'text-subtle' },
}
const RISK: Record<string, string> = { DANGEROUS: 'Nguy hiểm', SUSPICIOUS: 'Đáng ngờ', UNKNOWN: 'Chưa rõ', SAFE: 'An toàn' }
const FIXTURES = [
  { id: 'fixture-otp-bank', label: 'Mẫu: giả danh ngân hàng đòi OTP' },
  { id: 'fixture-job-deposit', label: 'Mẫu: tuyển dụng đòi nạp tiền' },
] as const
const BLOCKED_TOOLS = ['Gửi tin Zalo/Telegram', 'Gọi URL bất kỳ', 'Chạy lệnh hệ thống', 'Chuyển tiền', 'Xóa dữ liệu', 'Báo cáo người khác']

function minutesLeft(iso: string, now: number) {
  return Math.max(0, Math.ceil((Date.parse(iso) - now) / 60_000))
}

function ProposalCard({ p, onDecide, busy }: { p: Proposal; onDecide?: (p: Proposal, d: 'APPROVE' | 'REJECT') => void; busy: boolean }) {
  const { copy, navigate } = useApp()
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (p.status !== 'PROPOSED') return
    const t = window.setInterval(() => setNow(Date.now()), 30_000)
    return () => window.clearInterval(t)
  }, [p.status])
  const draft = p.result?.draft_vi ?? p.preview.body_vi
  return (
    <li className="rise-in px-2 py-4" data-testid="proposal" data-status={p.status}>
      <div className="flex items-start gap-3.5">
        <Glyph kind="agent" />
        <div className="min-w-0 flex-1">
          <p className="flex flex-wrap items-center gap-2 text-[16px] font-medium text-ink">
            {p.tool_label_vi}
            <span className={`chip ${STATUS[p.status].cls}`}>{STATUS[p.status].label}</span>
            <span className="chip text-subtle">{ORIGIN_LABEL[p.data_origin]}</span>
          </p>
          <p className="mt-0.5 text-[14px] text-muted">
            Trợ lý an toàn · {timeAgo(Date.parse(p.created_at))} · kết quả {RISK[p.rationale.risk_level] ?? p.rationale.risk_level}
            {p.status === 'PROPOSED' && ` · hết hạn sau ${minutesLeft(p.expires_at, now)} phút`}
          </p>
          <p className="mt-1 flex items-center gap-1.5 text-[14px] font-medium text-warn-ink">
            <I.InfoCircleFill className="size-3.5 text-amber" />
            {p.consequences_vi}
          </p>

          <div className="mt-3 rounded-[16px] border border-line bg-white p-3.5">
            <p className="text-[14px] font-medium text-subtle">{p.preview.title_vi} — xem trước</p>
            {p.preview.items_vi.length > 0 && (
              <ul className="mt-2 list-disc space-y-1 pl-5 text-[15px] text-ink">
                {p.preview.items_vi.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            )}
            {draft && <p className="mt-2 text-[15px] whitespace-pre-wrap text-ink">{draft}</p>}
            {p.rationale.signal_codes.length > 0 && (
              <p className="mt-2 text-[13px] text-muted">Căn cứ (rule): {p.rationale.signal_codes.join(', ')}</p>
            )}
          </div>

          {p.result && (
            <p className="mt-2 flex flex-wrap items-center gap-2 text-[14px] text-safe-ink" data-testid="proposal-result">
              <I.CheckmarkCircleFill className="size-4" />
              {p.result.delivery === 'USER_COPY_ONLY'
                ? 'Đã tạo bản nháp — hệ thống không gửi tin, bạn tự sao chép.'
                : 'Đã hiển thị danh sách kiểm tra trong ứng dụng.'}
              {p.result.draft_vi && (
                <button type="button" className="btn btn-glass h-8 px-3 text-[13px]" onClick={() => copy(p.result!.draft_vi!)}>
                  <I.DocOnDoc className="size-3.5" />
                  Sao chép
                </button>
              )}
            </p>
          )}

          <div className="mt-3 flex flex-wrap gap-2">
            {onDecide && p.status === 'PROPOSED' && (
              <>
                <button type="button" disabled={busy} onClick={() => onDecide(p, 'REJECT')} className="btn btn-glass h-10 px-4">
                  Từ chối
                </button>
                <button type="button" disabled={busy} onClick={() => onDecide(p, 'APPROVE')} className="btn btn-primary h-10 px-4">
                  Phê duyệt
                </button>
              </>
            )}
            <button type="button" className="btn btn-glass h-10 px-4" onClick={() => navigate('logs', { query: p.correlation_id })}>
              <I.DocTextFill className="size-4" />
              Xem nhật ký
            </button>
          </div>
        </div>
      </div>
    </li>
  )
}

export default function Agents() {
  const { toast } = useApp()
  const { history } = useStore()
  const list = useRemote((signal) => aiDefense.proposals(undefined, signal), 15_000)
  useOnAiDefenseChange(() => void list.reload())
  const [busy, setBusy] = useState(false)

  const all = list.data?.items ?? []
  const pending = all.filter((p) => p.status === 'PROPOSED')
  const done = all.filter((p) => p.status !== 'PROPOSED').slice(0, 10)
  const liveCases = history.filter((h) => isLiveCaseId(h.response.case_id) && h.response.analysis_mode !== 'MOCK').slice(0, 5)

  const fail = (e: unknown) => {
    const err = e instanceof AIDefenseError ? e : null
    toast(err ? err.messageVi : 'Chưa thực hiện được.')
    if (err && [404, 409].includes(err.status)) void refreshPending()
  }

  const decide = async (p: Proposal, decision: 'APPROVE' | 'REJECT') => {
    setBusy(true)
    try {
      const r = await aiDefense.decide(p.id, decision)
      toast(r.replayed ? 'Quyết định đã được ghi trước đó' : decision === 'APPROVE' ? 'Đã phê duyệt' : 'Đã từ chối')
    } catch (e) {
      fail(e)
    } finally {
      setBusy(false)
      await refreshPending()
    }
  }

  const create = async (from: { case_id: string } | { fixture_id: (typeof FIXTURES)[number]['id'] }) => {
    setBusy(true)
    try {
      const r = await aiDefense.createProposals(from)
      toast(r.items.length ? `Agent đề xuất ${r.items.length} thao tác, chờ bạn duyệt` : 'Kết quả này không cần thao tác thêm')
    } catch (e) {
      fail(e)
    } finally {
      setBusy(false)
      await refreshPending()
    }
  }

  return (
    <div className="space-y-5">
      <section className="card p-4 sm:p-5">
        <div className="px-2 pt-1">
          <CardHeader
            title={`Chờ phê duyệt${pending.length ? ` (${pending.length})` : ''}`}
            action={
              <button type="button" className="btn btn-glass h-10" onClick={() => void list.reload()} disabled={list.loading}>
                <I.ArrowCounterclockwise className="size-4" />
                Làm mới
              </button>
            }
          />
        </div>
        {!list.data && list.error ? (
          <div role="alert">
            <EmptyState
              icon={I.WifiSlash}
              title={`Chưa tải được đề xuất: ${list.error.messageVi}`}
              action={
                <button type="button" className="btn btn-glass h-10 px-5" onClick={() => void list.reload()}>
                  Thử lại
                </button>
              }
            />
          </div>
        ) : !list.data ? (
          <p className="px-3 py-8 text-center text-muted">Đang tải…</p>
        ) : pending.length === 0 ? (
          <EmptyState icon={I.CheckmarkSealFill} title="Không có thao tác chờ duyệt" />
        ) : (
          <ul className="divide-y divide-line">
            {pending.map((p) => (
              <ProposalCard key={p.id} p={p} busy={busy} onDecide={(x, d) => void decide(x, d)} />
            ))}
          </ul>
        )}
      </section>

      <section className="card p-5">
        <CardHeader title="Tạo đề xuất từ kết quả phân tích" />
        <p className="mb-3 text-[15px] text-muted">
          Agent chỉ đề xuất dựa trên kết quả backend đã lưu (không nhận rủi ro từ trình duyệt). Mọi thao tác đều cần bạn duyệt.
        </p>
        {liveCases.length > 0 ? (
          <ul className="mb-4 overflow-hidden rounded-[18px] border border-line bg-white">
            {liveCases.map((h) => (
              <li key={h.id} className="flex min-h-13 items-center gap-3 border-b border-line px-4 py-2 last:border-0">
                <span className="min-w-0 flex-1 truncate text-[15px] text-ink">{h.title}</span>
                <span className="text-[13px] text-muted">{RISK[h.response.risk_level] ?? h.response.risk_level}</span>
                <button type="button" disabled={busy} className="btn btn-glass h-9 px-3 text-[14px]" onClick={() => void create({ case_id: h.response.case_id })}>
                  Tạo đề xuất
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mb-4 text-[14px] text-muted">Chưa có phân tích thật trong phiên này — hãy kiểm tra một tin nhắn ở màn hình chính, hoặc dùng mẫu tổng hợp.</p>
        )}
        <div className="flex flex-wrap gap-2">
          {FIXTURES.map((f) => (
            <button key={f.id} type="button" disabled={busy} className="btn btn-glass h-10 px-4" onClick={() => void create({ fixture_id: f.id })}>
              <I.Plus className="size-4" />
              {f.label}
            </button>
          ))}
        </div>
      </section>

      {done.length > 0 && (
        <section className="card p-4 sm:p-5">
          <div className="px-2 pt-1">
            <CardHeader title="Đã xử lý" />
          </div>
          <ul className="divide-y divide-line">
            {done.map((p) => (
              <ProposalCard key={p.id} p={p} busy={busy} />
            ))}
          </ul>
        </section>
      )}

      <div className="grid gap-5 md:grid-cols-2">
        <section className="card p-5">
          <div className="flex items-center gap-3">
            <Glyph kind="agent" />
            <div className="min-w-0 flex-1">
              <h2 className="text-[17px] font-medium text-ink">Trợ lý an toàn</h2>
              <p className="text-[14px] text-muted">Công cụ được phép · danh sách cố định ở máy chủ</p>
            </div>
          </div>
          <ul className="mt-4 overflow-hidden rounded-[18px] border border-line bg-white">
            {['Hiện danh sách kiểm tra an toàn', 'Soạn tin nhờ người thân kiểm tra'].map((t) => (
              <li key={t} className="flex min-h-13 items-center gap-3 border-b border-line px-4 py-2 last:border-0">
                <span className="flex-1 text-[16px] font-medium text-ink">{t}</span>
                <span className="chip h-6 bg-hover px-2 text-[13px] text-subtle">
                  <I.LockFill className="size-3" />
                  Cần duyệt
                </span>
              </li>
            ))}
          </ul>
        </section>
        <section className="card p-5">
          <div className="flex items-center gap-3">
            <Glyph kind="shield" />
            <div className="min-w-0 flex-1">
              <h2 className="text-[17px] font-medium text-ink">Ngoài danh sách cho phép</h2>
              <p className="text-[14px] text-muted">Máy chủ từ chối mọi đề xuất dùng các công cụ này</p>
            </div>
          </div>
          <ul className="mt-4 overflow-hidden rounded-[18px] border border-line bg-white">
            {BLOCKED_TOOLS.map((t) => (
              <li key={t} className="flex min-h-11 items-center gap-3 border-b border-line px-4 py-2 last:border-0">
                <span className="flex-1 text-[15px] text-ink">{t}</span>
                <span className="chip text-danger-ink">
                  <I.Nosign className="size-3" />
                  Không cho phép
                </span>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  )
}
