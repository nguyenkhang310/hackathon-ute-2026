import type { Analysis as AnalyzeResponse, Risk as RiskLevel, CheckKind as ScreenId } from './analysis'

export type PageId =
  | 'overview'
  | 'message'
  | 'link'
  | 'job'
  | 'voice'
  | 'history'
  | 'community'
  | 'graph'
  | 'contacts'
  | 'gateway'
  | 'agents'
  | 'logs'
  | 'guide'
  | 'settings'

export interface NavParams {
  query?: string
  graphFocus?: string
}

export interface HistoryEntry {
  id: string
  screen: ScreenId
  title: string
  createdAt: number
  response: AnalyzeResponse
}

export type ReportType = 'message' | 'link' | 'job' | 'call' | 'bank'

export interface Report {
  id: string
  type: ReportType
  title: string
  entity: string | null
  graphId?: string
  count: number
  createdAt: number
  helpful: number
  helpfulByMe: boolean
  status: 'trending' | 'new' | 'pending'
  detail?: string
  anonymous?: boolean
  mine: boolean
}

export interface ReportDraft {
  type: ReportType
  title: string
  entity: string
  detail: string
  anonymous: boolean
}

export interface Contact {
  id: string
  name: string
  relation: string
  phone: string
  status: 'accepted' | 'pending'
  alerts: boolean
}

export interface ShareSettings {
  highRisk: boolean
  moneyRequest: boolean
  labelsOnly: boolean
}

export interface AppNotification {
  id: string
  title: string
  createdAt: number
  unread: boolean
  kind: 'community' | 'contacts' | 'agents' | 'history'
  target: { page: PageId; params?: NavParams }
}

export interface Approval {
  id: string
  agent: string
  action: string
  reason: string
  createdAt: number
}

export type Severity = 'high' | 'medium' | 'low'

export interface LogEntry {
  id: string
  createdAt: number
  severity: Severity
  event: string
  source: string
  action: string
}

export interface Profile {
  name: string
  email: string
  phone: string
}

export interface Settings {
  notifyHighRisk: boolean
  notifyCommunity: boolean
  weeklyDigest: boolean
  saveHistory: boolean
  twoFactor: boolean
}

export interface GraphNode {
  id: string
  kind: 'domain' | 'phone' | 'bank'
  value: string
  sub?: string
  risk: RiskLevel
  reports: number
  firstSeen: number
}
