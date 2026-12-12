import { SLIDES } from '../slides'

export const mainCount = () => SLIDES.filter((s) => !s.backup).length

/** "01".."13" for main slides, "B1".."B3" for backup Q&A slides. */
export function pageLabel(index: number): string {
  const def = SLIDES[index]
  if (!def) return ''
  if (def.backup) return `B${SLIDES.slice(0, index + 1).filter((s) => s.backup).length}`
  return String(SLIDES.slice(0, index + 1).filter((s) => !s.backup).length).padStart(2, '0')
}
