import { useState } from 'react'
import I from '../components/icons'
import CardHeader from '../components/ui/CardHeader'
import EmptyState from '../components/ui/EmptyState'
import Segmented from '../components/ui/Segmented'
import Sheet from '../components/ui/Sheet'
import Switch from '../components/ui/Switch'
import { useApp } from '../lib/app'
import { initials } from '../lib/format'

const maskPhone = (v: string) => {
  const d = v.replace(/\D/g, '')
  return `${d.slice(0, 2)}•• ••• ${d.slice(-3)}`
}
import type { Contact } from '../lib/models'
import { useStore } from '../lib/store'

const RELATIONS = ['Cha mẹ', 'Con', 'Vợ/chồng', 'Anh chị em', 'Khác'] as const
type Relation = (typeof RELATIONS)[number]

export default function Contacts() {
  const { contacts, addContact, updateContact, removeContact, share, setShare } = useStore()
  const { toast } = useApp()
  const [adding, setAdding] = useState(false)
  const [removing, setRemoving] = useState<Contact | null>(null)
  const [form, setForm] = useState<{ name: string; relation: Relation; phone: string }>({
    name: '',
    relation: 'Cha mẹ',
    phone: '',
  })
  const valid = form.name.trim() && form.phone.replace(/\D/g, '').length >= 9

  const field = 'well block h-12 w-full rounded-[16px] px-4 text-[17px] text-ink placeholder:text-[#9aa2b4]'

  return (
    <div className="grid gap-5 lg:grid-cols-12">
      <section className="card p-4 sm:p-5 lg:col-span-7">
        <div className="px-2 pt-1">
          <CardHeader
            title="Danh sách"
            action={
              <button type="button" onClick={() => setAdding(true)} className="btn btn-primary h-10 px-4">
                <I.PersonBadgePlusFill className="size-4" />
                Thêm người thân
              </button>
            }
          />
        </div>
        {contacts.length === 0 ? (
          <EmptyState icon={I.Person2Fill} title="Chưa có người thân nào" />
        ) : (
          <ul className="divide-y divide-line">
            {contacts.map((c) => (
              <li key={c.id} className="flex items-center gap-3.5 px-2 py-3.5">
                <span className="grid size-12 shrink-0 place-items-center rounded-full bg-active text-[16px] font-medium text-subtle">
                  {initials(c.name)}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="flex flex-wrap items-center gap-2 text-[17px] font-medium text-ink">
                    {c.name}
                    {c.status === 'pending' && <span className="chip text-warn-ink">Chờ xác nhận</span>}
                  </p>
                  <p className="text-[14px] text-muted">
                    {c.relation} · <span className="font-mono">{c.phone}</span>
                  </p>
                </div>
                {c.status === 'pending' ? (
                  <button type="button" onClick={() => toast(`Đã gửi lại lời mời tới ${c.relation}`)} className="btn btn-plain">
                    Gửi lại
                  </button>
                ) : (
                  <Switch checked={c.alerts} onChange={(alerts) => updateContact(c.id, { alerts })} label={`Gửi cảnh báo cho ${c.name}`} />
                )}
                <button
                  type="button"
                  onClick={() => setRemoving(c)}
                  aria-label={`Xóa ${c.name}`}
                  className="grid size-11 shrink-0 place-items-center rounded-full text-muted transition-colors hover:bg-danger-bg hover:text-danger-ink"
                >
                  <I.TrashFill className="size-4" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card p-5 sm:p-6 lg:col-span-5 lg:self-start">
        <CardHeader title="Chia sẻ cảnh báo" />
        <ul className="overflow-hidden rounded-[20px] border border-line bg-white">
          {(
            [
              ['highRisk', 'Khi có nguy cơ cao'],
              ['moneyRequest', 'Khi bị yêu cầu chuyển tiền'],
              ['labelsOnly', 'Chỉ gửi nhãn và lời khuyên'],
            ] as const
          ).map(([k, label]) => (
            <li key={k} className="flex min-h-14 items-center justify-between gap-4 border-b border-line px-4 py-2 last:border-0">
              <span className="text-[16px] font-medium text-ink">{label}</span>
              <Switch checked={share[k]} onChange={(v) => setShare({ [k]: v })} label={label} />
            </li>
          ))}
        </ul>
        <p className="mt-3 flex items-center gap-2 px-1 text-[14px] text-muted">
          <I.LockFill className="size-3.5" />
          Chỉ người đã đồng ý mới nhận được cảnh báo.
        </p>
      </section>

      <Sheet
        open={adding}
        onClose={() => setAdding(false)}
        title="Thêm người thân"
        footer={
          <>
            <button type="button" onClick={() => setAdding(false)} className="btn btn-glass h-10 px-5">
              Hủy
            </button>
            <button
              type="button"
              disabled={!valid}
              onClick={() => {
                addContact({
                  name: form.name.trim(),
                  relation: form.relation,
                  phone: maskPhone(form.phone),
                })
                toast('Đã gửi lời mời')
                setForm({ name: '', relation: 'Cha mẹ', phone: '' })
                setAdding(false)
              }}
              className="btn btn-primary"
            >
              Gửi lời mời
            </button>
          </>
        }
      >
        <div className="space-y-4">
          <label className="block">
            <span className="mb-1.5 block px-1 text-[14px] font-medium text-muted">Họ tên</span>
            <input className={field} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} autoComplete="name" />
          </label>
          <div>
            <span className="mb-1.5 block px-1 text-[14px] font-medium text-muted">Mối quan hệ</span>
            <div className="no-scrollbar -mx-1 overflow-x-auto px-1">
              <Segmented<Relation>
                label="Mối quan hệ"
                size="sm"
                value={form.relation}
                onChange={(relation) => setForm({ ...form, relation })}
                options={RELATIONS.map((r) => ({ value: r, label: r }))}
              />
            </div>
          </div>
          <label className="block">
            <span className="mb-1.5 block px-1 text-[14px] font-medium text-muted">Số điện thoại</span>
            <input
              className={`${field} font-mono`}
              type="tel"
              inputMode="tel"
              value={form.phone}
              onChange={(e) => setForm({ ...form, phone: e.target.value })}
              placeholder="09xx xxx xxx"
              autoComplete="tel"
            />
          </label>
        </div>
      </Sheet>

      <Sheet
        open={!!removing}
        onClose={() => setRemoving(null)}
        title="Xóa người thân?"
        width={420}
        footer={
          <>
            <button type="button" onClick={() => setRemoving(null)} className="btn btn-glass h-10 px-5">
              Hủy
            </button>
            <button
              type="button"
              onClick={() => {
                if (removing) removeContact(removing.id)
                toast('Đã xóa')
                setRemoving(null)
              }}
              className="btn h-10 bg-danger-ink px-5 text-white hover:bg-[#9b1c13]"
            >
              Xóa
            </button>
          </>
        }
      >
        <p className="text-[16px] text-ink">{removing?.name} sẽ không nhận cảnh báo nữa.</p>
      </Sheet>
    </div>
  )
}
