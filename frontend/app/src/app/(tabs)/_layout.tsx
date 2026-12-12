import { NativeTabs } from 'expo-router/native-tabs';
import { useApp } from '@/state/app-state';

export default function TabLayout() {
  const { colors } = useApp();
  return <NativeTabs tintColor={colors.text}>
    <NativeTabs.Trigger name="(home)"><NativeTabs.Trigger.Icon sf={{ default: 'house', selected: 'house.fill' }} md="home" /><NativeTabs.Trigger.Label>Tổng quan</NativeTabs.Trigger.Label></NativeTabs.Trigger>
    <NativeTabs.Trigger name="(scan)"><NativeTabs.Trigger.Icon sf="viewfinder" md="center_focus_strong" /><NativeTabs.Trigger.Label>Kiểm tra</NativeTabs.Trigger.Label></NativeTabs.Trigger>
    <NativeTabs.Trigger name="(community)"><NativeTabs.Trigger.Icon sf="person.2" md="people" /><NativeTabs.Trigger.Label>Cộng đồng</NativeTabs.Trigger.Label></NativeTabs.Trigger>
    <NativeTabs.Trigger name="(library)"><NativeTabs.Trigger.Icon sf="square.grid.2x2" md="grid_view" /><NativeTabs.Trigger.Label>Thư viện</NativeTabs.Trigger.Label></NativeTabs.Trigger>
  </NativeTabs>;
}
