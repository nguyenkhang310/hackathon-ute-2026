import { createContext, useContext } from 'react'
import type { SelectedFile } from './files'
import type { NavParams, PageId, ReportDraft } from './models'

export interface AppApi {
  navigate: (page: PageId, params?: NavParams) => void
  openReport: (prefill?: Partial<ReportDraft>) => void
  openHistory: (id: string) => void
  toast: (text: string) => void
  copy: (text: string) => void
  viewImage: (f: SelectedFile) => void
}

export const AppContext = createContext<AppApi | null>(null)

export function useApp() {
  const v = useContext(AppContext)
  if (!v) throw new Error('useApp outside AppContext')
  return v
}
