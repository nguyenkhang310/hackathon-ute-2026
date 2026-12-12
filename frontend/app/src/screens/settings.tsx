import { Pressable, View } from 'react-native';
import { Host, Picker } from '@expo/ui';
import { Stack, router } from 'expo-router';
import { useApp } from '@/state/app-state';
import { Brand, Disclosure, IconButton, Label, Note, Panel, Row, Screen } from '@/components/ui';
import { Toggle } from '@/components/toggle';
import { Icon } from '@/components/icon';

export default function Settings() {
  const { colors, theme, setTheme, isDark, haptics, setHaptics, results, clearResults, notify } = useApp();
  return <Screen footer={false} testID="settings-screen">
    <Stack.Screen options={{ headerRight: () => <IconButton name="close" label="Đóng cài đặt" onPress={() => router.canGoBack() ? router.back() : router.replace('/')} /> }} />
    <View style={{ alignItems: 'center', gap: 9, paddingVertical: 24 }}><Brand /><Label size={13} muted>Phiên bản 1.0.0</Label></View>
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
      <Pressable accessibilityRole="button" disabled={!results.length} accessibilityState={{ disabled: !results.length }} onPress={() => { clearResults(); notify('Đã xóa kết quả trong phiên.'); }}
        style={({ pressed }) => ({ minHeight: 52, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 9, borderRadius: 18,
          backgroundColor: colors.surface, padding: 15, opacity: !results.length ? 0.4 : pressed ? 0.65 : 1 })}>
        <Icon name="trash" size={19} color={colors.danger} /><Label size={15} weight="500" style={{ color: colors.danger }}>Xóa kết quả trong phiên</Label>
      </Pressable>
    </View>
    <Disclosure title="Về ứng dụng">
      <Label size={16}>ShipCODE SENTINAL · 1.0.0</Label>
      <Note text="Kết quả là thông tin hỗ trợ. Hãy xác minh qua kênh chính thức trước khi chuyển tiền hoặc chia sẻ dữ liệu." />
    </Disclosure>
  </Screen>;
}
