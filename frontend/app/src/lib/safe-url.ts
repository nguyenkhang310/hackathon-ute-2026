/**
 * Links in results come from API data. The app opens only plain https URLs without
 * embedded credentials, so a crafted value cannot launch javascript:, tel:, sms:,
 * intent: or another app's custom scheme from a tap.
 */
export function safeExternalUrl(raw: unknown): string | null {
  if (typeof raw !== 'string' || raw.length > 2048) return null;
  let url: URL;
  try { url = new URL(raw); } catch { return null; }
  if (url.protocol !== 'https:' || url.username || url.password || !url.hostname) return null;
  return url.href;
}
