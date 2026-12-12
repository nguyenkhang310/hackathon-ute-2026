import { Stack, router } from 'expo-router';
import { View } from 'react-native';
import { Brand, IconButton } from '@/components/ui';
import { useApp } from '@/state/app-state';

export function TabStack({ title, home = false }: { title: string; home?: boolean }) {
  const { colors } = useApp();
  return <Stack screenOptions={{ headerShadowVisible: false, headerStyle: { backgroundColor: colors.bg }, headerTintColor: colors.tint,
    contentStyle: { backgroundColor: colors.bg } }}>
    <Stack.Screen name={home ? 'index' : title === 'Kiểm tra' ? 'check' : 'guide'} options={{ title,
      ...(home && { headerTitle: () => <Brand compact /> }),
      headerRight: () => <View style={{ paddingRight: 12 }}><IconButton name="settings" label="Mở cài đặt" onPress={() => router.push('/settings')} /></View>,
    }} />
  </Stack>;
}
