import { Pressable, View } from 'react-native';
import { useState } from 'react';
import { Host, Picker } from '@expo/ui';
import { Stack, router } from 'expo-router';
import { useApp } from '@/state/app-state';
import { Brand, Button, Disclosure, IconButton, Label, Note, Panel, Row, Screen } from '@/components/ui';
import { Toggle } from '@/components/toggle';
import { Icon } from '@/components/icon';
import { Group } from '@/components/workspace-ui';

export default function Settings() {
  const { colors, theme, setTheme, isDark, haptics, setHaptics, results, clearResults, notify, profile, preferences, setPreferences, sampleHistory, showSamples } = useApp();
  const [confirmClear, setConfirmClear] = useState(false);
  const canClear = results.length > 0 || (showSamples && sampleHistory.length > 0);
  return <Screen footer={false} testID="settings-screen">
    <Stack.Screen options={{ headerRight: () => <IconButton name="close" label="Đóng cài đặt" onPress={() => router.canGoBack() ? router.back() : router.replace('/')} /> }} />
    <View style={{ alignItems: 'center', gap: 9, paddingVertical: 24 }}><Brand /><Label size={13} muted>Phiên bản 1.0.0</Label></View>
    <Group><Row title={profile.name} subtitle={profile.email || 'Hồ sơ trong phiên'} icon="person" onPress={() => router.push('/profile')} last /></Group>
    <View style={{ gap: 10 }}><Label size={13} muted>GIAO DIỆN</Label>
      <Panel style={{ padding: 0, gap: 0 }}>
        <Row title="Chế độ hiển thị" icon="system" trailing={<Host matchContents colorScheme={isDark ? 'dark' : 'light'} style={{ minWidth: 100, minHeight: 44 }}>
          <Picker accessibilityLabel="Chế độ hiển thị" testID="theme-picker" selectedValue={theme} onValueChange={value => setTheme(value)}>
            <Picker.Item label="Hệ thống" value="system" /><Picker.Item label="Sáng" value="light" /><Picker.Item label="Tối" value="dark" />
          </Picker>
        </Host>} last />
      </Panel>
      <Panel style={{ paddingVertical: 10 }}><Toggle label="Phản hồi rung" value={haptics} onChange={setHaptics} /></Panel>
    </View>
    <View style={{ gap: 10 }}><Label size={13} muted>DỮ LIỆU</Label>
      <Panel style={{ padding: 0, gap: 0 }}>
        <Row title="Kết quả trong phiên" subtitle={`${results.length} kết quả · Không lưu sau khi đóng app`} icon="clock" />
        <Row title="Xử lý âm thanh" subtitle="Local mặc định; bạn chọn khi cần gửi Google" icon="wave" last />
      </Panel>
      <Note text="Không lưu nội dung vào lịch sử trên thiết bị. Ảnh và bản ghi chỉ gửi khi bạn bấm kiểm tra và chọn cách xử lý." />
      <Toggle label="Giữ lịch sử trong phiên" value={preferences.saveHistory} onChange={saveHistory => setPreferences(all => ({ ...all, saveHistory }))} />
      <Pressable accessibilityRole="button" disabled={!canClear} accessibilityState={{ disabled: !canClear }} onPress={() => setConfirmClear(true)}
        style={({ pressed }) => ({ minHeight: 52, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 9, borderRadius: 18,
          backgroundColor: colors.surface, padding: 15, opacity: !canClear ? 0.4 : pressed ? 0.65 : 1 })}>
        <Icon name="trash" size={19} color={colors.danger} /><Label size={15} weight="500" style={{ color: colors.danger }}>Xóa kết quả trong phiên</Label>
      </Pressable>
      {confirmClear && <Group><Label size={16}>Xóa toàn bộ kết quả đang mở? Thao tác này cũng xóa các kết quả mẫu đã nạp.</Label><Button title="Xác nhận xóa toàn bộ" secondary onPress={() => { clearResults(); setConfirmClear(false); notify('Đã xóa kết quả trong phiên.'); }} /><Button title="Giữ lại kết quả" secondary onPress={() => setConfirmClear(false)} /></Group>}
    </View>
    <Disclosure title="Lựa chọn thông báo"><Note text="Các lựa chọn chỉ lưu trong phiên; chưa gửi push notification hoặc email." />
      {([['notifyHighRisk', 'Cảnh báo nguy cơ cao'], ['notifyCommunity', 'Cảnh báo cộng đồng mới'], ['weeklyDigest', 'Email tóm tắt hằng tuần']] as const).map(([key, label]) => <Toggle key={key} label={label} value={preferences[key]} onChange={value => setPreferences(all => ({ ...all, [key]: value }))} />)}
    </Disclosure>
    <Disclosure title="Bảo mật tài khoản"><Row title="Xác thực hai lớp" subtitle="Chưa có dịch vụ tài khoản; chưa thể bật xác thực hai lớp" icon="lock" last /><Row title="Thiết bị đang dùng" subtitle="Phiên app hiện tại" icon="phone" last /></Disclosure>
    <Disclosure title="Về ứng dụng">
      <Label size={16}>ShipCODE SENTINAL · 1.0.0</Label>
      <Note text="Kết quả là thông tin hỗ trợ. Hãy xác minh qua kênh chính thức trước khi chuyển tiền hoặc chia sẻ dữ liệu." />
    </Disclosure>
  </Screen>;
}
