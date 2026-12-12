import { SymbolView } from 'expo-symbols';
import { useApp } from '@/state/app-state';

// iOS uses Apple's SF Symbols. Expo supplies system-symbol fallbacks elsewhere.
const names = {
  home: ['house', 'home'],
  scan: ['viewfinder', 'center_focus_strong'], check: ['checkmark', 'check'], guide: ['book.closed', 'menu_book'],
  settings: ['gearshape', 'settings'], more: ['ellipsis', 'more_horiz'], people: ['person.2', 'people_outline'],
  graph: ['point.3.connected.trianglepath.dotted', 'hub'], bell: ['bell', 'notifications_none'], person: ['person.crop.circle', 'account_circle'],
  chart: ['chart.xyaxis.line', 'show_chart'], grid: ['square.grid.2x2', 'grid_view'], thumb: ['hand.thumbsup', 'thumb_up_off_alt'],
  message: ['message', 'chat_bubble_outline'], link: ['link', 'link'], briefcase: ['briefcase', 'work_outline'], wave: ['waveform', 'graphic_eq'],
  arrow: ['arrow.up.right', 'north_east'], next: ['chevron.right', 'chevron_right'], down: ['chevron.down', 'keyboard_arrow_down'],
  close: ['xmark', 'close'], back: ['chevron.left', 'chevron_left'], photo: ['photo', 'image'], camera: ['camera', 'photo_camera'],
  qr: ['qrcode', 'qr_code_2'], paste: ['document.on.clipboard', 'content_paste'], plus: ['plus', 'add'], file: ['doc', 'description'],
  shield: ['checkmark.shield', 'verified_user'], lock: ['lock', 'lock_outline'], alert: ['exclamationmark.triangle', 'warning_amber'],
  danger: ['exclamationmark.circle', 'error_outline'], info: ['info.circle', 'info'], question: ['questionmark.circle', 'help_outline'],
  clock: ['clock', 'schedule'], trash: ['trash', 'delete_outline'], copy: ['doc.on.doc', 'content_copy'], share: ['square.and.arrow.up', 'ios_share'],
  retry: ['arrow.clockwise', 'refresh'], search: ['magnifyingglass', 'search'], sun: ['sun.max', 'light_mode'], moon: ['moon', 'dark_mode'],
  system: ['circle.lefthalf.filled', 'contrast'], tick: ['checkmark', 'check'], globe: ['globe', 'language'], phone: ['phone', 'call'], eye: ['eye.slash', 'visibility_off'],
} as const;
const filled = { home: 'house.fill', grid: 'square.grid.2x2.fill', message: 'message.fill', briefcase: 'briefcase.fill', guide: 'book.closed.fill' } as const;
export type IconName = keyof typeof names;
export function Icon({ name, size = 22, color, selected = false }: { name: IconName; size?: number; color?: string; selected?: boolean }) {
  const { colors } = useApp();
  const [symbol, fallback] = names[name];
  const ios = selected && name in filled ? filled[name as keyof typeof filled] : symbol;
  return <SymbolView name={{ ios, android: fallback, web: fallback }} type="monochrome" weight="regular"
    tintColor={color ?? colors.text} size={size} style={{ width: size, height: size }} resizeMode="scaleAspectFit"
    accessible={false} aria-hidden accessibilityElementsHidden importantForAccessibility="no-hide-descendants" />;
}
