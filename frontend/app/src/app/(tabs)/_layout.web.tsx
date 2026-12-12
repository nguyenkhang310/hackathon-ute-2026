import { Tabs } from 'expo-router';
import { WebDock } from '@/components/web-dock';
import { useApp } from '@/state/app-state';

export default function TabLayout() {
  const { colors } = useApp();
  return (
    <Tabs
      screenOptions={{ headerShown: false, sceneStyle: { backgroundColor: colors.bg }, animation: 'none' }}
      tabBar={props => <WebDock {...props} />}
    >
      <Tabs.Screen name="(home)" options={{ title: 'Tổng quan' }} />
      <Tabs.Screen name="(scan)" options={{ title: 'Kiểm tra' }} />
      <Tabs.Screen name="(history)" options={{ title: 'Lịch sử' }} />
      <Tabs.Screen name="(library)" options={{ title: 'Thư viện' }} />
    </Tabs>
  );
}
