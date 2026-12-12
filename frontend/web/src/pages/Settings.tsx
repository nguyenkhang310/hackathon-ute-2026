import AccountAvatar from '../components/AccountAvatar'
import { useState, type ReactNode } from 'react'
import I from '../components/icons'
import Sheet from '../components/ui/Sheet'
import Switch from '../components/ui/Switch'
import { useApp } from '../lib/app'
import type { Settings as SettingsT } from '../lib/models'
import { useStore } from '../lib/store'

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h2 className="eyebrow mb-2 px-5">{title}</h2>
      <ul className="card overflow-hidden px-1">{children}</ul>
    </section>
  )
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <li className="flex min-h-14 items-center justify-between gap-4 border-b border-line px-4 py-2 last:border-0">
      <span className="text-[16px] font-medium text-ink">{label}</span>
      {children}
    </li>
  )
}

export default function Settings() {
  const { profile, setProfile, settings, setSettings, clearHistory, history } = useStore()
  const { toast } = useApp()
  const [editing, setEditing] = useState(false)
  const [confirmClear, setConfirmClear] = useState(false)
  const [form, setForm] = useState(profile)

  const toggle = (k: keyof SettingsT, label: string) => (
    <Row label={label}>
      <Switch checked={settings[k]} onChange={(v) => setSettings({ [k]: v })} label={label} />
    </Row>
  )
  const field = 'well block h-12 w-full rounded-[16px] px-4 text-[17px] text-ink'

  return (
    <div className="grid min-w-0 grid-cols-1 items-start gap-6 xl:grid-cols-2">
      <section className="card flex flex-wrap items-center gap-4 p-5 xl:col-span-2">
        <span className="grid size-16 shrink-0 place-items-center rounded-full bg-navy text-[22px] font-medium text-white">
          <AccountAvatar />
        </span>
        <div className="min-w-[180px] flex-1">
          <p className="text-[22px] font-medium tracking-[-0.015em] break-words text-navy">{profile.name}</p>
          <p className="text-[15px] break-words text-muted">
            {profile.email} · <span className="font-mono whitespace-nowrap">{profile.phone}</span>
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setForm(profile)
            setEditing(true)
          }}
          className="btn btn-glass h-10"
        >
          <I.Pencil className="size-3.5" />
          Sửa
        </button>
      </section>

      <Group title="Thông báo">
        {toggle('notifyHighRisk', 'Cảnh báo nguy cơ cao')}
        {toggle('notifyCommunity', 'Cảnh báo cộng đồng mới')}
        {toggle('weeklyDigest', 'Email tóm tắt hằng tuần')}
      </Group>

      <Group title="Quyền riêng tư">
        {toggle('saveHistory', 'Lưu lịch sử phân tích')}
        <Row label="Che thông tin khi sao chép">
          <span className="flex items-center gap-1.5 text-[15px] text-muted">
            <I.LockFill className="size-3.5" />
            Luôn bật
          </span>
        </Row>
        <li className="px-1 py-1">
          <button
            type="button"
            disabled={!history.length}
            onClick={() => setConfirmClear(true)}
            className="flex min-h-12 w-full items-center gap-2 rounded-2xl px-3 text-left text-[16px] font-medium text-danger-ink hover:bg-danger-bg disabled:opacity-40"
          >
            <I.TrashFill className="size-4" />
            Xóa toàn bộ lịch sử
          </button>
        </li>
      </Group>

      <Group title="Bảo mật">
        {toggle('twoFactor', 'Xác thực hai lớp')}
        <Row label="Thiết bị đang dùng">
          <span className="text-[15px] text-muted">Trình duyệt này</span>
        </Row>
      </Group>

      <Group title="Ứng dụng">
        <Row label="Ngôn ngữ">
          <span className="text-[15px] text-muted">Tiếng Việt</span>
        </Row>
        <Row label="Nguồn dữ liệu">
          <span className="text-[15px] text-muted">Minh họa · chưa nối máy chủ</span>
        </Row>
        <Row label="Phiên bản">
          <span className="text-[15px] text-muted tabular-nums">0.2.0</span>
        </Row>
      </Group>

      <Sheet
        open={editing}
        onClose={() => setEditing(false)}
        title="Sửa hồ sơ"
        footer={
          <>
            <button type="button" onClick={() => setEditing(false)} className="btn btn-glass h-10 px-5">
              Hủy
            </button>
            <button
              type="button"
              disabled={!form.name.trim()}
              onClick={() => {
                setProfile({ ...form, name: form.name.trim() })
                setEditing(false)
                toast('Đã lưu')
              }}
              className="btn btn-primary"
            >
              Lưu
            </button>
          </>
        }
      >
        <div className="space-y-4">
          <label className="block">
            <span className="mb-1.5 block px-1 text-[14px] font-medium text-muted">Họ tên</span>
            <input className={field} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} autoComplete="name" />
          </label>
          <label className="block">
            <span className="mb-1.5 block px-1 text-[14px] font-medium text-muted">Email</span>
            <input
              className={field}
              type="email"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              autoComplete="email"
            />
          </label>
        </div>
      </Sheet>

      <Sheet
        open={confirmClear}
        onClose={() => setConfirmClear(false)}
        title="Xóa toàn bộ lịch sử?"
        width={420}
        footer={
          <>
            <button type="button" onClick={() => setConfirmClear(false)} className="btn btn-glass h-10 px-5">
              Hủy
            </button>
            <button
              type="button"
              onClick={() => {
                clearHistory()
                setConfirmClear(false)
                toast('Đã xóa lịch sử')
              }}
              className="btn h-10 bg-danger-ink px-5 text-white hover:bg-[#9b1c13]"
            >
              Xóa
            </button>
          </>
        }
      >
        <p className="text-[16px] text-ink">{history.length} lần kiểm tra sẽ bị xóa khỏi thiết bị này.</p>
      </Sheet>
    </div>
  )
}
