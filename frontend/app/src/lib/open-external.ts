import { Linking } from 'react-native';
import { safeExternalUrl } from './safe-url';

/** Opens a result link only if it is a plain https URL; returns false otherwise. */
export async function openExternal(raw: unknown): Promise<boolean> {
  const href = safeExternalUrl(raw);
  if (!href) return false;
  await Linking.openURL(href);
  return true;
}
