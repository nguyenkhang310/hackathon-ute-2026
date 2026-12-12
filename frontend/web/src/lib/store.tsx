import { createContext, useContext, useMemo, useState, type ReactNode } from 'react'
import {
  SEED_APPROVALS,
  SEED_CONTACTS,
  SEED_HISTORY,
  SEED_LOGS,
  SEED_NOTIFICATIONS,
  SEED_PROFILE,
  SEED_REPORTS,
  SEED_SETTINGS,
  SEED_SHARE,
} from './demoData'
import type {
  Approval,
  AppNotification,
  Contact,
  HistoryEntry,
  LogEntry,
  Profile,
  Report,
  Settings,
  ShareSettings,
} from './models'

const uid = () => Math.random().toString(36).slice(2, 10)

/** In-memory app state. Intentionally not persisted (no localStorage). */
function useAppState() {
  const [history, setHistory] = useState(SEED_HISTORY)
  const [reports, setReports] = useState(SEED_REPORTS)
  const [contacts, setContacts] = useState(SEED_CONTACTS)
  const [share, setShareState] = useState(SEED_SHARE)
  const [notifications, setNotifications] = useState(SEED_NOTIFICATIONS)
  const [approvals, setApprovals] = useState(SEED_APPROVALS)
  const [logs, setLogs] = useState(SEED_LOGS)
  const [profile, setProfile] = useState(SEED_PROFILE)
  const [settings, setSettingsState] = useState(SEED_SETTINGS)

  return useMemo(() => {
    const addLog = (l: Omit<LogEntry, 'id' | 'createdAt'>) =>
      setLogs((all) => [{ ...l, id: uid(), createdAt: Date.now() }, ...all])
    return {
      history,
      addHistory: (e: Omit<HistoryEntry, 'id' | 'createdAt'>) => {
        const entry = { ...e, id: uid(), createdAt: Date.now() }
        setHistory((h) => [entry, ...h])
        return entry.id
      },
      removeHistory: (id: string) => setHistory((h) => h.filter((x) => x.id !== id)),
      clearHistory: () => setHistory([]),

      reports,
      addReport: (r: Omit<Report, 'id' | 'createdAt' | 'helpful' | 'helpfulByMe' | 'count' | 'mine' | 'status'>) =>
        setReports((all) => [
          { ...r, id: uid(), createdAt: Date.now(), helpful: 0, helpfulByMe: false, count: 1, mine: true, status: 'pending' },
          ...all,
        ]),
      toggleHelpful: (id: string) =>
        setReports((all) =>
          all.map((r) =>
            r.id === id ? { ...r, helpfulByMe: !r.helpfulByMe, helpful: r.helpful + (r.helpfulByMe ? -1 : 1) } : r,
          ),
        ),

      contacts,
      addContact: (c: Omit<Contact, 'id' | 'status' | 'alerts'>) =>
        setContacts((all) => [...all, { ...c, id: uid(), status: 'pending', alerts: false }]),
      updateContact: (id: string, patch: Partial<Contact>) =>
        setContacts((all) => all.map((c) => (c.id === id ? { ...c, ...patch } : c))),
      removeContact: (id: string) => setContacts((all) => all.filter((c) => c.id !== id)),

      share,
      setShare: (patch: Partial<ShareSettings>) => setShareState((s) => ({ ...s, ...patch })),

      notifications,
      readNotification: (id: string) =>
        setNotifications((all) => all.map((n) => (n.id === id ? { ...n, unread: false } : n))),
      readAllNotifications: () => setNotifications((all) => all.map((n) => ({ ...n, unread: false }))),
      addNotification: (n: Omit<AppNotification, 'id' | 'createdAt' | 'unread'>) =>
        setNotifications((all) => [{ ...n, id: uid(), createdAt: Date.now(), unread: true }, ...all]),

      approvals,
      resolveApproval: (a: Approval, approved: boolean) => {
        setApprovals((all) => all.filter((x) => x.id !== a.id))
        addLog({
          severity: approved ? 'low' : 'medium',
          event: `${approved ? 'Phê duyệt' : 'Từ chối'}: ${a.action}`,
          source: a.agent,
          action: approved ? 'Đã duyệt' : 'Đã từ chối',
        })
      },

      logs,
      addLog,

      profile,
      setProfile,

      settings,
      setSettings: (patch: Partial<Settings>) => setSettingsState((s) => ({ ...s, ...patch })),
    }
  }, [history, reports, contacts, share, notifications, approvals, logs, profile, settings])
}

export type AppStore = ReturnType<typeof useAppState>

const StoreContext = createContext<AppStore | null>(null)

export default function StoreProvider({ children }: { children: ReactNode }) {
  const value = useAppState()
  return <StoreContext.Provider value={value}>{children}</StoreContext.Provider>
}

export function useStore() {
  const v = useContext(StoreContext)
  if (!v) throw new Error('useStore outside StoreProvider')
  return v
}
