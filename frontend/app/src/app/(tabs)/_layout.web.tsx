import { Tabs } from 'expo-router';
import { WebDock } from '@/components/web-dock';
import { useApp } from '@/state/app-state';

export default function TabLayout() {
  const { colors } = useApp();
  return <Tabs screenOptions={{ headerShown: false, sceneStyle: { backgroundColor: colors.bg }, animation: 'none' }} tabBar={props => <WebDock {...props} />}>
    <Tabs.Screen name="(message)" options={{ title: 'Tin nhắn' }} />
    <Tabs.Screen name="(link)" options={{ title: 'Liên kết' }} />
    <Tabs.Screen name="(job)" options={{ title: 'Tuyển dụng' }} />
    <Tabs.Screen name="(voice)" options={{ title: 'Giọng nói' }} />
  </Tabs>;
}
