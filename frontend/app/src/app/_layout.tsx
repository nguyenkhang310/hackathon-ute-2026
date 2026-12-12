import { useEffect } from 'react';
import { Platform, Pressable, Text, View } from 'react-native';
import { Stack, type ErrorBoundaryProps } from 'expo-router';
import { ThemeProvider, DarkTheme, DefaultTheme } from 'expo-router/react-navigation';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider, useSafeAreaInsets } from 'react-native-safe-area-context';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { AppProvider, useApp } from '@/state/app-state';
import { Label } from '@/components/ui';
import { light } from '@/theme/tokens';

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
      <Stack.Screen name="graph" options={{ title: 'ScamGraph' }} />
      <Stack.Screen name="contacts" options={{ title: 'Người thân tin cậy' }} />
      <Stack.Screen name="gateway" options={{ title: 'LLM Gateway' }} />
      <Stack.Screen name="agents" options={{ title: 'AI Agent Security' }} />
      <Stack.Screen name="logs" options={{ title: 'Security Logs' }} />
      <Stack.Screen name="notifications" options={{ title: 'Thông báo' }} />
      <Stack.Screen name="profile" options={{ title: 'Sửa hồ sơ', presentation: 'formSheet', sheetAllowedDetents: [0.75, 1], sheetGrabberVisible: true }} />
      <Stack.Screen name="contact-edit" options={{ title: 'Thêm người thân', presentation: 'formSheet', sheetAllowedDetents: [0.75, 1], sheetGrabberVisible: true }} />
      <Stack.Screen name="report" options={{ title: 'Báo cáo lừa đảo', presentation: 'modal' }} />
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
  // Root failures can happen before AppProvider mounts; keep recovery independent.
  return <View style={{ flex: 1, backgroundColor: light.bg, justifyContent: 'center', padding: 24 }}>
    <Text style={{ color: light.text, fontSize: 24, fontWeight: '600', marginBottom: 12 }}>Chưa mở được màn hình</Text>
    <Text style={{ color: light.secondary, fontSize: 17, marginBottom: 24 }}>Thử lại để tiếp tục.</Text>
    <Pressable accessibilityRole="button" onPress={retry} style={({ pressed }) => ({ minHeight: 52, alignItems: 'center', justifyContent: 'center',
      backgroundColor: light.raised, borderRadius: 26, opacity: pressed ? 0.6 : 1 })}>
      <Text style={{ color: light.text, fontSize: 17, fontWeight: '600' }}>Thử lại</Text>
    </Pressable>
  </View>;
}
