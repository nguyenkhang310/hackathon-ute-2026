import { NativeTabs } from 'expo-router/unstable-native-tabs';
import { useApp } from '@/state/app-state';

export default function TabLayout() {
  const { colors } = useApp();
  return <NativeTabs tintColor={colors.text}>
    <NativeTabs.Trigger name="(message)"><NativeTabs.Trigger.Icon sf={{ default: 'message', selected: 'message.fill' }} md="chat_bubble" /><NativeTabs.Trigger.Label>Tin nhắn</NativeTabs.Trigger.Label></NativeTabs.Trigger>
    <NativeTabs.Trigger name="(link)"><NativeTabs.Trigger.Icon sf="link" md="link" /><NativeTabs.Trigger.Label>Liên kết</NativeTabs.Trigger.Label></NativeTabs.Trigger>
    <NativeTabs.Trigger name="(job)"><NativeTabs.Trigger.Icon sf={{ default: 'briefcase', selected: 'briefcase.fill' }} md="work" /><NativeTabs.Trigger.Label>Tuyển dụng</NativeTabs.Trigger.Label></NativeTabs.Trigger>
    <NativeTabs.Trigger name="(voice)"><NativeTabs.Trigger.Icon sf="waveform" md="graphic_eq" /><NativeTabs.Trigger.Label>Giọng nói</NativeTabs.Trigger.Label></NativeTabs.Trigger>
  </NativeTabs>;
}
