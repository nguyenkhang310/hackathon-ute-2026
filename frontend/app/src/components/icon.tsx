import { Platform } from 'react-native';
import Ionicons from '@expo/vector-icons/Ionicons';
import { SymbolView, type SymbolViewProps } from 'expo-symbols';
import { useApp } from '@/state/app-state';

const names = {
  home: ['house', 'home-outline'], check: ['checkmark.shield', 'shield-checkmark-outline'],
  guide: ['book.closed', 'book-outline'], settings: ['slider.horizontal.3', 'options-outline'],
  message: ['bubble.left.and.text.bubble.right', 'chatbubbles-outline'], link: ['link', 'link-outline'],
  briefcase: ['briefcase', 'briefcase-outline'], wave: ['waveform', 'pulse-outline'],
  arrow: ['arrow.up.right', 'arrow-up-outline'], next: ['chevron.right', 'chevron-forward'],
  down: ['chevron.down', 'chevron-down'], close: ['xmark', 'close'], back: ['chevron.left', 'chevron-back'],
  photo: ['photo', 'image-outline'], camera: ['camera', 'camera-outline'], qr: ['qrcode.viewfinder', 'scan-outline'],
  paste: ['document.on.clipboard', 'clipboard-outline'], plus: ['plus', 'add'], file: ['doc', 'document-outline'],
  shield: ['checkmark.shield.fill', 'shield-checkmark'], lock: ['lock', 'lock-closed-outline'],
  alert: ['exclamationmark.triangle', 'warning-outline'], danger: ['exclamationmark.octagon.fill', 'alert-circle'],
  info: ['info.circle', 'information-circle-outline'], question: ['questionmark.circle', 'help-circle-outline'],
  clock: ['clock', 'time-outline'], trash: ['trash', 'trash-outline'], copy: ['doc.on.doc', 'copy-outline'],
  share: ['square.and.arrow.up', 'share-outline'], retry: ['arrow.clockwise', 'refresh-outline'],
  search: ['magnifyingglass', 'search-outline'], sun: ['sun.max', 'sunny-outline'], moon: ['moon', 'moon-outline'],
  system: ['circle.lefthalf.filled', 'contrast-outline'], tick: ['checkmark', 'checkmark'],
  globe: ['globe', 'globe-outline'], phone: ['phone', 'call-outline'], eye: ['eye.slash', 'eye-off-outline'],
} as const;
export type IconName = keyof typeof names;
export function Icon({ name, size = 22, color }: { name: IconName; size?: number; color?: string }) {
  const { colors } = useApp();
  const [sf, other] = names[name];
  if (Platform.OS === 'ios') return <SymbolView name={sf as SymbolViewProps['name']} tintColor={color ?? colors.text}
    size={size} style={{ width: size, height: size }} resizeMode="scaleAspectFit" accessibilityElementsHidden />;
  return <Ionicons name={other} size={size} color={color ?? colors.text} accessible={false} aria-hidden
    style={name === 'arrow' ? { transform: [{ rotate: '45deg' }] } : undefined} />;
}
