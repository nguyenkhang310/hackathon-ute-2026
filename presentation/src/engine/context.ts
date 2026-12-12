import { createContext, useContext, type ReactNode } from 'react'

export type Theme = 'light' | 'soft' | 'dark' | 'orange'

export interface SlideDef {
  id: string
  /** Short label for the overview grid and aria-label. */
  title: string
  /** Section label in the top-right corner. */
  section: string
  theme?: Theme
  presenter: string
  /** Planned speaking time, from docs/PRESENTATION_OUTLINE.md. */
  seconds: number
  /** Speaker script (one paragraph per entry). */
  notes: string[]
  /** Extra presenter-only reminders, never rendered on the slide. */
  hints?: string[]
  backup?: boolean
  /** Use pill logos (for dark/orange frames). */
  pillLogos?: boolean
  hideChrome?: boolean
  render: () => ReactNode
}

export interface SlideState {
  def: SlideDef
  index: number
  active: boolean
  /** Static render (overview thumbnails, presenter preview, PDF). No video, no animation. */
  still: boolean
}

export const SlideContext = createContext<SlideState | null>(null)

export function useSlide(): SlideState {
  const value = useContext(SlideContext)
  if (!value) throw new Error('useSlide outside slide')
  return value
}
