import { NativeTabs } from 'expo-router/native-tabs';
import { useApp } from '@/state/app-state';

export default function TabLayout() {
  const { colors } = useApp();
  return (
    <NativeTabs tintColor={colors.text}>
      <NativeTabs.Trigger name="(home)">
        <NativeTabs.Trigger.Icon sf="viewfinder" md="center_focus_strong" />
        <NativeTabs.Trigger.Label>Kiểm tra</NativeTabs.Trigger.Label>
      </NativeTabs.Trigger>
      <NativeTabs.Trigger name="(history)">
        <NativeTabs.Trigger.Icon sf="clock" md="schedule" />
        <NativeTabs.Trigger.Label>Lịch sử</NativeTabs.Trigger.Label>
      </NativeTabs.Trigger>
      <NativeTabs.Trigger name="(guide)">
        <NativeTabs.Trigger.Icon sf={{ default: 'book.closed', selected: 'book.closed.fill' }} md="menu_book" />
        <NativeTabs.Trigger.Label>Cẩm nang</NativeTabs.Trigger.Label>
      </NativeTabs.Trigger>
    </NativeTabs>
  );
}
