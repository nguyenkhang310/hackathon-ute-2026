import { Stack, router } from 'expo-router';
import { Platform, Pressable, View } from 'react-native';
import { Brand, IconButton, Label } from '@/components/ui';
import { useApp } from '@/state/app-state';

export function BrandLink() {
  return <Pressable accessibilityRole="button" accessibilityLabel="ShipCODE SENTINAL · Tổng quan" onPress={() => router.navigate('/')} style={{ minHeight: 44, justifyContent: 'center' }}><Brand compact /></Pressable>;
}
function HeaderActions() {
  const { notifications, colors } = useApp();
  const count = notifications.filter(item => item.unread).length;
  return <View style={{ flexDirection: 'row', gap: 8 }}><View>
    <IconButton name="bell" label="Thông báo" onPress={() => router.push('/notifications')} />
    {!!count && <View pointerEvents="none" style={{ position: 'absolute', top: 5, right: 5, backgroundColor: colors.accent, width: 6, height: 6, borderRadius: 3 }} />}
  </View><IconButton name="person" label="Hồ sơ và cài đặt" onPress={() => router.push('/settings')} /></View>;
}
export function ModuleHeader({ title, branded = false }: { title: string; branded?: boolean }) {
  // Branded roots use a compact native toolbar; their title belongs to the content.
  // Pushed forms retain the stack's native large title instead.
  if (Platform.OS === 'ios' && !branded) return null;
  return <View style={{ gap: 16 }}>
    {Platform.OS !== 'ios' && <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}><BrandLink /><HeaderActions /></View>}
    <View accessibilityRole="header"><Label size={34} weight="700">{title}</Label></View>
  </View>;
}
export function TabStack({ title, route }: { title: string; route: string }) {
  const { colors, notifications } = useApp();
  const unread = notifications.filter(item => item.unread).length;
  return <Stack screenOptions={{ headerShown: Platform.OS === 'ios', headerShadowVisible: false,
    headerLargeTitleEnabled: true, headerLargeTitleShadowVisible: false, headerBackButtonDisplayMode: 'minimal',
    headerLargeTitleStyle: { color: colors.text, fontWeight: '700', fontSize: 34 },
    headerStyle: { backgroundColor: colors.bg }, headerLargeStyle: { backgroundColor: colors.bg },
    headerTintColor: colors.text, contentStyle: { backgroundColor: colors.bg } }}>
    <Stack.Screen name={route} options={{ title, headerTitle: '', headerLargeTitleEnabled: false,
      unstable_headerLeftItems: () => [{ type: 'custom', hidesSharedBackground: true,
        element: <View style={{ width: 150, height: 44, justifyContent: 'center' }}><BrandLink /></View> }],
      unstable_headerRightItems: () => [
        { type: 'button', label: 'Thông báo', accessibilityLabel: 'Thông báo', icon: { type: 'sfSymbol', name: 'bell' },
          sharesBackground: false, tintColor: colors.text, onPress: () => router.push('/notifications'),
          badge: unread ? { value: unread, style: { backgroundColor: colors.accent, color: colors.onTint } } : undefined },
        { type: 'button', label: 'Hồ sơ và cài đặt', accessibilityLabel: 'Hồ sơ và cài đặt', icon: { type: 'sfSymbol', name: 'person.crop.circle' },
          sharesBackground: false, tintColor: colors.text, onPress: () => router.push('/settings') },
      ],
    }} />
  </Stack>;
}
