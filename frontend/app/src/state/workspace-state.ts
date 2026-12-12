import { useState } from 'react';
import { SEED_REPORTS, SEED_CONTACTS, SEED_SHARE, SEED_NOTIFICATIONS, SEED_APPROVALS, SEED_LOGS, SEED_AGENTS } from '@/lib/workspace-data';
import type { Contact, LogEntry, Profile, Report, ReportDraft, ShareSettings } from '@/lib/workspace-models';
import { maskPhone } from '@/lib/workspace';

let sequence = 0;
const uid = () => `local-${Date.now()}-${++sequence}`;
export function useWorkspaceState() {
  const [reports, setReports] = useState(SEED_REPORTS);
  const [contacts, setContacts] = useState(SEED_CONTACTS);
  const [share, setShare] = useState<ShareSettings>(SEED_SHARE);
  const [notifications, setNotifications] = useState(SEED_NOTIFICATIONS);
  const [approvals, setApprovals] = useState(SEED_APPROVALS);
  const [logs, setLogs] = useState(SEED_LOGS);
  const [agents, setAgents] = useState(SEED_AGENTS);
  const [profile, setProfile] = useState<Profile>({ name: 'Bạn', email: '', phone: '' });
  const [preferences, setPreferences] = useState({ notifyHighRisk: true, notifyCommunity: true, weeklyDigest: false, saveHistory: true, twoFactor: false });
  const [policies, setPolicies] = useState([
    { id: 'inject', label: 'Chống Prompt Injection', on: true }, { id: 'pii', label: 'Che dữ liệu cá nhân', on: true },
    { id: 'output', label: 'Kiểm tra đầu ra', on: true }, { id: 'rate', label: 'Giới hạn tần suất', on: false },
  ]);
  function addLog(entry: Omit<LogEntry, 'id' | 'createdAt'>) { setLogs(all => [{ ...entry, id: uid(), createdAt: Date.now() }, ...all].slice(0, 200)); }
  function addReport(draft: ReportDraft) {
    const raw = draft.entity.trim();
    const entity = raw ? (/^[\d\s.+•-]+$/.test(raw) ? maskPhone(raw) : raw.slice(0, 200)) : null;
    const report: Report = { id: uid(), type: draft.type, title: draft.title.trim(), entity,
      detail: draft.detail.trim().slice(0, 2000), anonymous: draft.anonymous, count: 1, createdAt: Date.now(), helpful: 0, helpfulByMe: false, mine: true, status: 'pending' };
    setReports(all => [report, ...all].slice(0, 100));
    setNotifications(all => [{ id: uid(), title: 'Đã lưu bản báo cáo trong phiên', createdAt: Date.now(), unread: true,
      kind: 'community' as const, target: { page: 'community' as const } }, ...all].slice(0, 100));
  }
  function toggleHelpful(id: string) { setReports(all => all.map(row => row.id === id ? { ...row, helpfulByMe: !row.helpfulByMe, helpful: row.helpful + (row.helpfulByMe ? -1 : 1) } : row)); }
  function addContact(name: string, phone: string, relation: string) { setContacts(all => [...all, { id: uid(), name: name.trim(), phone: maskPhone(phone), relation, status: 'pending', alerts: false }]); }
  function updateContact(id: string, patch: Partial<Pick<Contact, 'alerts'>>) { setContacts(all => all.map(row => row.id === id ? { ...row, ...patch } : row)); }
  function removeContact(id: string) { setContacts(all => all.filter(row => row.id !== id)); }
  function resolveApproval(id: string, approved: boolean) {
    const item = approvals.find(row => row.id === id); if (!item) return;
    setApprovals(all => all.filter(row => row.id !== id));
    addLog({ severity: approved ? 'low' : 'medium', event: `${approved ? 'Phê duyệt' : 'Từ chối'} mô phỏng: ${item.action}`, source: item.agent, action: approved ? 'Đã duyệt' : 'Đã từ chối' });
  }
  function readNotification(id?: string) { setNotifications(all => all.map(row => !id || row.id === id ? { ...row, unread: false } : row)); }
  return { reports, addReport, toggleHelpful, contacts, addContact, updateContact, removeContact, share, setShare,
    notifications, readNotification, approvals, resolveApproval, logs, addLog, agents, setAgents, policies, setPolicies,
    profile, setProfile, preferences, setPreferences };
}
