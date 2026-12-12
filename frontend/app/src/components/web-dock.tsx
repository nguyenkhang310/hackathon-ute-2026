import type { BottomTabBarProps } from 'expo-router/js-tabs';
import { Pressable, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useApp } from '@/state/app-state';
import { Glass, Label } from './ui';
import { Icon, type IconName } from './icon';

const items: { title: string; icon: IconName }[] = [
  { title: 'Trang chủ', icon: 'home' }, { title: 'Kiểm tra', icon: 'check' }, { title: 'Cẩm nang', icon: 'guide' },
];
export function WebDock({ state, emitter, navigateToTab }: BottomTabBarProps) {
  const { colors, haptic } = useApp();
  const insets = useSafeAreaInsets();
  return <View pointerEvents="box-none" style={{ position: 'absolute', left: 24, right: 24, bottom: Math.max(16, insets.bottom), alignItems: 'center' }}>
    <Glass style={{ flexDirection: 'row', padding: 6, borderRadius: 38, maxWidth: 430, width: '100%' }}>
      {state.routes.map((route, index) => {
        const item = items[index]; const active = state.index === index;
        if (!item) return null;
        return <Pressable key={route.key} accessibilityRole="tab" accessibilityLabel={item.title} accessibilityState={{ selected: active }}
          onPress={() => { const event = emitter.emit({ type: 'tabPress', target: route.key, canPreventDefault: true });
            if (!event.defaultPrevented && !active) { haptic(); navigateToTab(route.key); } }}
          style={({ pressed }) => ({ flex: 1, minHeight: 58, alignItems: 'center', justifyContent: 'center', gap: 3, borderRadius: 30,
            backgroundColor: active ? colors.raised : 'transparent', opacity: pressed ? 0.65 : 1 })}>
          <Icon name={item.icon} size={22} color={active ? colors.tint : colors.secondary} />
          <Label size={11} weight={active ? '600' : '500'} style={{ color: active ? colors.tint : colors.secondary }}>{item.title}</Label>
        </Pressable>;
      })}
    </Glass>
  </View>;
}
