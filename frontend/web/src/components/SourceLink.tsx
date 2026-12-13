import type { ReactNode } from 'react'
import { safeExternalUrl } from '../lib/safeUrl'

/** A reference link from API data: clickable only when it is a plain https URL. */
export default function SourceLink({ url, className, children }: { url: unknown; className?: string; children: ReactNode }) {
  const href = safeExternalUrl(url)
  if (!href) return <span className={className}>{children}</span>
  return (
    <a className={className} href={href} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">
      {children}
    </a>
  )
}
