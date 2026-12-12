import { Stack, router } from 'expo-router';
import { Platform, View } from 'react-native';
import { Brand, IconButton, Label } from '@/components/ui';
import { useApp } from '@/state/app-state';
import { space } from '@/theme/tokens';

export function ModuleHeader({ title, branded = false, back = false }: {
  title: string;
  branded?: boolean;
  back?: boolean;
}) {
  if (Platform.OS === 'ios' && !branded) return null;

  return (
    <View style={{ gap: space.lg }}>
      {branded && Platform.OS !== 'ios' && (
        <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: space.sm }}>
          <Brand compact />
          <IconButton name="settings" label="Cài đặt" onPress={() => router.push('/settings')} />
        </View>
      )}
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.md }}>
        {back && <IconButton name="back" label="Về trang Kiểm tra" onPress={() => router.dismissTo('/')} />}
        <View accessibilityRole="header" style={{ flex: 1 }}>
          <Label size={34} weight="700">{title}</Label>
        </View>
      </View>
    </View>
  );
}

export function TabStack({ title, route, branded = false }: {
  title: string;
  route: string;
  branded?: boolean;
}) {
  const { colors } = useApp();
  return (
    <Stack screenOptions={{
      headerShown: Platform.OS === 'ios',
      headerShadowVisible: false,
      headerLargeTitleEnabled: true,
      headerLargeTitleShadowVisible: false,
      headerBackButtonDisplayMode: 'minimal',
      headerStyle: { backgroundColor: colors.bg },
      headerLargeStyle: { backgroundColor: colors.bg },
      headerTintColor: colors.text,
      contentStyle: { backgroundColor: colors.bg },
    }}>
      <Stack.Screen name={route} options={branded ? {
        title,
        headerTitle: '',
        headerLargeTitleEnabled: false,
        unstable_headerLeftItems: () => [{
          type: 'custom',
          hidesSharedBackground: true,
          element: <View style={{ width: 150, height: 44, justifyContent: 'center' }}><Brand compact /></View>,
        }],
        unstable_headerRightItems: () => [{
          type: 'button',
          label: 'Cài đặt',
          accessibilityLabel: 'Cài đặt',
          icon: { type: 'sfSymbol', name: 'gearshape' },
          onPress: () => router.push('/settings'),
        }],
      } : { title }} />
    </Stack>
  );
}
