import { NativeTabs } from 'expo-router/unstable-native-tabs';
import { useApp } from '@/state/app-state';

export default function TabLayout() {
  const { colors } = useApp();
  return <NativeTabs tintColor={colors.tint}>
    <NativeTabs.Trigger name="(home)"><NativeTabs.Trigger.Icon sf={{ default: 'house', selected: 'house.fill' }} md="home" /><NativeTabs.Trigger.Label>Trang chủ</NativeTabs.Trigger.Label></NativeTabs.Trigger>
    <NativeTabs.Trigger name="(check)"><NativeTabs.Trigger.Icon sf="checkmark.shield" md="shield" /><NativeTabs.Trigger.Label>Kiểm tra</NativeTabs.Trigger.Label></NativeTabs.Trigger>
    <NativeTabs.Trigger name="(guide)"><NativeTabs.Trigger.Icon sf={{ default: 'book.closed', selected: 'book.closed.fill' }} md="menu_book" /><NativeTabs.Trigger.Label>Cẩm nang</NativeTabs.Trigger.Label></NativeTabs.Trigger>
  </NativeTabs>;
}
