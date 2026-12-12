/**
 * Links shown to the user come from API data (sources, references). The page only
 * turns them into clickable links when they are plain https URLs without embedded
 * credentials; anything else (javascript:, data:, http:, user:pass@host) stays text.
 */
export function safeExternalUrl(raw: unknown): string | null {
  if (typeof raw !== 'string' || raw.length > 2048) return null
  let url: URL
  try {
    url = new URL(raw)
  } catch {
    return null
  }
  if (url.protocol !== 'https:' || url.username || url.password || !url.hostname) return null
  return url.href
}
