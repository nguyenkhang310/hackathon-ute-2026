import type { BottomTabBarProps } from 'expo-router/js-tabs';
import { Pressable, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useApp } from '@/state/app-state';
import { Glass, Label } from './ui';
import { Icon, type IconName } from './icon';

const items: { title: string; icon: IconName }[] = [
  { title: 'Tổng quan', icon: 'home' }, { title: 'Kiểm tra', icon: 'qr' },
  { title: 'Cộng đồng', icon: 'people' }, { title: 'Thư viện', icon: 'grid' },
];
export function WebDock({ state, emitter, navigateToTab }: BottomTabBarProps) {
  const { colors, haptic } = useApp();
  const insets = useSafeAreaInsets();
  return <View pointerEvents="box-none" testID="module-dock" style={{ position: 'absolute', left: 16, right: 16, bottom: Math.max(16, insets.bottom), alignItems: 'center' }}>
    <Glass style={{ flexDirection: 'row', padding: 5, borderRadius: 40, maxWidth: 470, width: '100%' }}>
      {state.routes.map((route, index) => {
        const item = items[index]; const active = state.index === index;
        if (!item) return null;
        return <Pressable key={route.key} accessibilityRole="tab" accessibilityLabel={item.title} accessibilityState={{ selected: active }}
          testID={`tab-${['home', 'scan', 'community', 'library'][index]}`}
          onPress={() => { const event = emitter.emit({ type: 'tabPress', target: route.key, canPreventDefault: true });
            if (!event.defaultPrevented && !active) { haptic(); navigateToTab(route.key); } }}
          style={({ pressed }) => ({ flex: 1, minHeight: 62, alignItems: 'center', justifyContent: 'center', gap: 4, borderRadius: 34,
            backgroundColor: active ? colors.raised : 'transparent', opacity: pressed ? 0.5 : 1 })}>
          <Icon name={item.icon} size={26} selected={active} />
          <Label size={11} weight={active ? '600' : '500'}>{item.title}</Label>
        </Pressable>;
      })}
    </Glass>
  </View>;
}
