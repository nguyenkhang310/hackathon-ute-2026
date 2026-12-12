import { Stack, router, type Href } from 'expo-router';
import { Platform, View } from 'react-native';
import type { ReactNode } from 'react';
import { Brand, IconButton, Label } from '@/components/ui';
import { useApp } from '@/state/app-state';
import { space } from '@/theme/tokens';

export function ModuleHeader({ title, branded = false, back = false, backTo }: {
  title: string;
  branded?: boolean;
  back?: boolean;
  backTo?: Href;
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
        {(back || backTo) && <IconButton name="back" label={backTo ? 'Về Thư viện' : 'Về trang Kiểm tra'} onPress={() => router.dismissTo(backTo ?? '/scan')} />}
        <View accessibilityRole="header" style={{ flex: 1 }}>
          <Label size={34} weight="700">{title}</Label>
        </View>
      </View>
    </View>
  );
}

export function TabStack({ title, route, branded = false, children }: {
  title: string;
  route: string;
  branded?: boolean;
  children?: ReactNode;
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
      {children}
    </Stack>
  );
}
