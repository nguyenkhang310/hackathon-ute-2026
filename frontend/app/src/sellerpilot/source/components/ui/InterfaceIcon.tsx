import Svg, { Path, Rect } from 'react-native-svg';
import { Platform } from 'react-native';
import type { SymbolViewProps } from 'expo-symbols';
import { NativeSymbol } from './NativeSymbol';

// One optical size and stroke weight for navigation and task shortcuts.
// Functional controls such as close/send retain their platform glyphs.
export type InterfaceIconName = 'overview' | 'products' | 'assistant' | 'orders' | 'shop' | 'trend' | 'inventory' | 'search' | 'plan' | 'message' | 'job' | 'link' | 'alert' | 'image' | 'voice';
const SYMBOLS = {
  overview: 'square.grid.2x2', products: 'checkmark.shield', assistant: 'bubble.left.and.bubble.right',
  orders: 'clock.arrow.circlepath', shop: 'gearshape', trend: 'chart.xyaxis.line', inventory: 'archivebox',
  search: 'magnifyingglass', plan: 'calendar',
  message: 'message', job: 'briefcase', link: 'link', alert: 'exclamationmark.triangle',
  image: 'photo', voice: 'waveform',
} as const satisfies Record<InterfaceIconName, SymbolViewProps['name']>;
export function InterfaceIcon({ name, size = 24, color }: { name: InterfaceIconName; size?: number; color: string }) {
  const drawing = {
    overview: <><Rect x={3.5} y={3.5} width={6} height={7} rx={1.2} /><Rect x={14.5} y={3.5} width={6} height={7} rx={1.2} /><Rect x={3.5} y={15} width={6} height={5.5} rx={1.2} /><Rect x={14.5} y={15} width={6} height={5.5} rx={1.2} /></>,
    products: <><Path d="M12 3 19.5 6v5.6c0 4.4-3.1 8.2-7.5 9.4-4.4-1.2-7.5-5-7.5-9.4V6L12 3Z" /><Path d="m8.6 12.1 2.4 2.4 4.6-4.8" /></>,
    assistant: <Path d="M8 20.5H5a1.5 1.5 0 0 1-1.5-1.5V5A1.5 1.5 0 0 1 5 3.5h14A1.5 1.5 0 0 1 20.5 5v10a1.5 1.5 0 0 1-1.5 1.5h-7L8 20.5ZM8 8h8M8 12h5" />,
    orders: <><Path d="M3.8 12a8.2 8.2 0 1 0 2.4-5.8" /><Path d="M3.5 4.5v3.8h3.8M12 7.8V12l3 2" /></>,
    shop: <><Path d="M12 15.2a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4Z" /><Path d="M19.4 13.5a7.6 7.6 0 0 0 0-3l2-1.6-2-3.4-2.4.9a7.5 7.5 0 0 0-2.6-1.5L14 2.5h-4l-.4 2.4A7.5 7.5 0 0 0 7 6.4l-2.4-.9-2 3.4 2 1.6a7.6 7.6 0 0 0 0 3l-2 1.6 2 3.4 2.4-.9a7.5 7.5 0 0 0 2.6 1.5l.4 2.4h4l.4-2.4a7.5 7.5 0 0 0 2.6-1.5l2.4.9 2-3.4-2-1.6Z" /></>,
    trend: <><Path d="M4 4v16h16M7.5 14l4-4 3 2 5-6M16 6h3.5v3.5" /></>,
    inventory: <><Rect x={3.5} y={4} width={17} height={4.5} rx={1} /><Path d="M5 8.5V20h14V8.5M9 12h6" /></>,
    search: <><Path d="M16.5 16.5 21 21" /><Path d="M18.5 10.5a8 8 0 1 1-16 0 8 8 0 0 1 16 0Z" /></>,
    plan: <><Rect x={4} y={5.5} width={16} height={15} rx={2} /><Path d="M8 3v5M16 3v5M4 10.5h16M8 14h3M8 17h6" /></>,
    message: <Path d="M12 4c4.7 0 8.5 3.1 8.5 7s-3.8 7-8.5 7c-1 0-2-.1-2.9-.4L5 19.5l1.1-3.4C4.5 14.8 3.5 13 3.5 11c0-3.9 3.8-7 8.5-7Z" />,
    job: <><Rect x={3.5} y={7} width={17} height={12.5} rx={2} /><Path d="M9 7V5.5A1.5 1.5 0 0 1 10.5 4h3A1.5 1.5 0 0 1 15 5.5V7M3.5 12.5h17" /></>,
    link: <Path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1.2 1.2M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1.2-1.2" />,
    alert: <><Path d="M10.3 4.3 2.9 17.5A2 2 0 0 0 4.6 20.5h14.8a2 2 0 0 0 1.7-3L13.7 4.3a2 2 0 0 0-3.4 0Z" /><Path d="M12 9.5v4.5M12 17.2v.1" /></>,
    image: <><Rect x={3.5} y={4.5} width={17} height={15} rx={2} /><Path d="m4 17 4.5-4.5 3.5 3.5 2.5-2.5L20 19M15.5 9.2v.1" /></>,
    voice: <Path d="M4 10v4M8 6.5v11M12 4v16M16 7.5v9M20 10.5v3" />,
  }[name];
  const accessibility = Platform.OS === 'web'
    ? { 'aria-hidden': true as const, focusable: false }
    : { accessible: false, accessibilityElementsHidden: true, importantForAccessibility: 'no' as const };
  return <NativeSymbol name={SYMBOLS[name]} size={size} color={color} fallback={<Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.65} strokeLinecap="round" strokeLinejoin="round" {...accessibility}>{drawing}</Svg>} />;
}
