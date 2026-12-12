import { Stack, router } from 'expo-router';
import { Platform, View, useWindowDimensions } from 'react-native';
import { IconButton, Label } from '@/components/ui';
import { useApp } from '@/state/app-state';

function HeaderActions() {
  return <View style={{ flexDirection: 'row', gap: 8 }}>
    <IconButton name="clock" label="Gần đây" onPress={() => router.push('/recent')} />
    <IconButton name="more" label="Thêm" onPress={() => router.push('/more')} />
  </View>;
}
export function ModuleHeader({ title }: { title: string }) {
  const { width } = useWindowDimensions();
  if (Platform.OS === 'ios') return null;
  return <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12, paddingBottom: 4 }}>
    <Label size={width < 360 ? 32 : 34} weight="700" style={{ flex: 1 }}>{title}</Label><HeaderActions />
  </View>;
}
export function TabStack({ title, route }: { title: string; route: string }) {
  const { colors } = useApp();
  return <Stack screenOptions={{ headerShown: Platform.OS === 'ios', headerShadowVisible: false,
    headerLargeTitleEnabled: true, headerLargeTitleShadowVisible: false,
    headerLargeTitleStyle: { color: colors.text, fontWeight: '700', fontSize: 34 },
    headerStyle: { backgroundColor: colors.bg }, headerLargeStyle: { backgroundColor: colors.bg },
    headerTintColor: colors.text, contentStyle: { backgroundColor: colors.bg } }}>
    <Stack.Screen name={route} options={{ title, headerRight: () => <HeaderActions /> }} />
  </Stack>;
}
