import { useEffect } from 'react';
import { Platform, Pressable, View } from 'react-native';
import { Stack, router, type ErrorBoundaryProps } from 'expo-router';
import { ThemeProvider, DarkTheme, DefaultTheme } from 'expo-router/react-navigation';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider, useSafeAreaInsets } from 'react-native-safe-area-context';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { AppProvider, useApp } from '@/state/app-state';
import { Button, Empty, Label } from '@/components/ui';

function Navigator() {
  const { ready, colors, isDark, reduceMotion, notice, setNotice } = useApp();
  const insets = useSafeAreaInsets();
  useEffect(() => {
    if (Platform.OS === 'web') {
      document.documentElement.style.colorScheme = isDark ? 'dark' : 'light';
      document.documentElement.style.backgroundColor = colors.bg;
    }
  }, [isDark, colors.bg]);
  if (!ready) return null;
  return <ThemeProvider value={{ ...(isDark ? DarkTheme : DefaultTheme), colors: {
    ...(isDark ? DarkTheme.colors : DefaultTheme.colors), background: colors.bg, card: colors.surface,
    text: colors.text, primary: colors.tint, border: colors.line,
  } }}>
    <StatusBar style={isDark ? 'light' : 'dark'} />
    <Stack screenOptions={{ headerBackButtonDisplayMode: 'minimal', headerShadowVisible: false,
      headerStyle: { backgroundColor: colors.bg }, headerTintColor: colors.tint,
      contentStyle: { backgroundColor: colors.bg }, animation: reduceMotion ? 'fade' : 'default' }}>
      <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
      <Stack.Screen name="result" options={{ title: 'Kết quả kiểm tra', presentation: 'modal' }} />
      <Stack.Screen name="settings" options={{ title: 'Cài đặt', presentation: 'modal' }} />
      <Stack.Screen name="more" options={{ title: 'SENTINAL', presentation: 'formSheet', sheetAllowedDetents: [0.5, 1], sheetGrabberVisible: true }} />
      <Stack.Screen name="guide" options={{ title: 'Cẩm nang' }} />
      <Stack.Screen name="check" options={{ headerShown: false }} />
      <Stack.Screen name="recent" options={{ title: 'Lần kiểm tra gần đây' }} />
      <Stack.Screen name="article" options={{ title: 'Cẩm nang' }} />
    </Stack>
    {!!notice && <Pressable accessibilityRole="alert" onPress={() => setNotice('')} accessibilityLabel={`${notice}. Chạm để đóng.`}
      style={{ position: 'absolute', left: 24, right: 24, bottom: insets.bottom + 100, maxWidth: 500, alignSelf: 'center',
        borderRadius: 18, padding: 16, backgroundColor: colors.tint }}><Label size={15} style={{ color: colors.onTint, textAlign: 'center' }}>{notice}</Label></Pressable>}
  </ThemeProvider>;
}
export default function RootLayout() {
  return <GestureHandlerRootView style={{ flex: 1 }}><SafeAreaProvider><AppProvider><Navigator /></AppProvider></SafeAreaProvider></GestureHandlerRootView>;
}
export function ErrorBoundary({ retry }: ErrorBoundaryProps) {
  return <View style={{ flex: 1, backgroundColor: '#ffffff', justifyContent: 'center', padding: 24 }}>
    <Empty icon="alert" title="Chưa mở được màn hình" detail="Thử lại để tiếp tục."><Button title="Thử lại" onPress={retry} />
      <Button title="Về trang chủ" secondary onPress={() => router.replace('/')} /></Empty>
  </View>;
}
