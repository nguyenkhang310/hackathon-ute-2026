import { useEffect, useRef, useState } from 'react'
import { UrlRelations } from '../components/InvestigationEvidence'
import { investigate, urlGraphSchema } from '../lib/investigations'
import type { NavParams } from '../lib/models'
import type { UrlGraph } from '../lib/types'

export default function ScamGraph({ params }: { params?: NavParams }) {
  const [text, setText] = useState(params?.query ?? '')
  const [graph, setGraph] = useState<UrlGraph | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => controller.current?.abort(), [])
  const run = async () => {
    const urls = text.trim().split(/\s+/).filter(Boolean)
    if (!urls.length || urls.length > 10) { setError('Nhập từ 1 đến 10 URL, mỗi dòng một link.'); return }
    controller.current?.abort()
    const ctrl = new AbortController(); controller.current = ctrl
    setBusy(true); setError(''); setGraph(null)
    try { setGraph(await investigate('graph', { urls }, urlGraphSchema, ctrl.signal)) }
    catch { setError('Chưa nối được dữ liệu. Kiểm tra backend rồi thử lại.') }
    finally { setBusy(false) }
  }
  return <div className="mx-auto max-w-3xl space-y-4">
    <div className="rounded-[20px] border border-line bg-white p-5">
      <h2 className="text-xl font-semibold text-navy">Các liên kết có liên quan?</h2>
      <p className="mt-2 text-[14px] text-muted">Dán tối đa 10 URL để xem link nào cùng tên miền. Không mở website.</p>
      <label className="mt-4 block text-[13px] font-medium" htmlFor="graph-urls">URL cần đối chiếu</label>
      <textarea id="graph-urls" value={text} onChange={e => setText(e.target.value)} maxLength={20500} rows={4} placeholder={'https://shop.example.com/\nhttps://login.example.com/'} className="mt-2 w-full rounded-xl border border-line bg-paper p-3 text-[14px] focus:outline-sky" />
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" onClick={run} disabled={busy} className="rounded-full bg-navy px-5 py-2.5 text-[14px] text-white disabled:opacity-50">{busy ? 'Đang nối…' : 'Xem quan hệ'}</button>
        <button type="button" disabled={busy} onClick={() => { setText('https://shop.example.com/\nhttps://login.example.com/\nhttps://other.example.org/'); setGraph(null) }} className="rounded-full border border-line px-4 py-2 text-[13px]">Điền mẫu giả lập</button>
      </div>
      <p className="mt-3 text-[12px] text-muted">Chỉ dữ liệu vừa gửi. Gộp URL cùng gốc, ẩn đường dẫn/tham số; không đọc lịch sử người khác.</p>
      <div role="status">{error && <p className="mt-3 text-[14px] text-danger-ink">{error}</p>}</div>
    </div>
    {graph && <div className="rounded-[20px] border border-line bg-white p-5"><h3 className="font-medium">{graph.nodes.length} URL gốc · {graph.edges.length} quan hệ cùng tên miền</h3><UrlRelations graph={graph} /></div>}
  </div>
}
