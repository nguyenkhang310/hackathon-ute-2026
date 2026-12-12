import { Pressable, View } from 'react-native';
import { useState } from 'react';
import { Host, Picker } from '@expo/ui';
import { Stack, router } from 'expo-router';
import { useApp } from '@/state/app-state';
import { Button, Divider, IconButton, Label, Note, Row, Screen } from '@/components/ui';
import { Toggle } from '@/components/toggle';
import { radius, space } from '@/theme/tokens';

export default function Settings() {
  const { colors, theme, setTheme, isDark, haptics, setHaptics, results, clearResults, notify, saveHistory, setSaveHistory } = useApp();
  const [confirmClear, setConfirmClear] = useState(false);
  const group = { backgroundColor: colors.grouped, borderRadius: radius.large, paddingHorizontal: space.lg, borderCurve: 'continuous' } as const;

  return (
    <Screen footer={false} testID="settings-screen">
      <Stack.Screen options={{
        headerRight: () => <IconButton name="close" label="Đóng cài đặt" onPress={() => router.canGoBack() ? router.back() : router.replace('/')} />,
      }} />
      <View style={{ gap: space.sm }}>
        <Label size={13} muted style={{ paddingHorizontal: space.lg }}>Giao diện</Label>
        <View style={group}>
          <Row title="Chế độ hiển thị" icon="system" trailing={
            <Host matchContents colorScheme={isDark ? 'dark' : 'light'} style={{ minWidth: 96, minHeight: 44 }}>
              <Picker accessibilityLabel="Chế độ hiển thị" testID="theme-picker" selectedValue={theme} onValueChange={setTheme}>
                <Picker.Item label="Hệ thống" value="system" />
                <Picker.Item label="Sáng" value="light" />
                <Picker.Item label="Tối" value="dark" />
              </Picker>
            </Host>
          } last />
          <Divider />
          <View style={{ paddingVertical: space.xs }}><Toggle label="Phản hồi rung" value={haptics} onChange={setHaptics} /></View>
        </View>
      </View>

      <View style={{ gap: space.sm }}>
        <Label size={13} muted style={{ paddingHorizontal: space.lg }}>Dữ liệu</Label>
        <View style={group}>
          <View style={{ paddingVertical: space.xs }}><Toggle label="Giữ lịch sử trong phiên" value={saveHistory} onChange={setSaveHistory} /></View>
          <Divider />
          <Pressable
            accessibilityRole="button"
            disabled={!results.length}
            accessibilityState={{ disabled: !results.length }}
            onPress={() => setConfirmClear(true)}
            style={({ pressed }) => ({ minHeight: 48, justifyContent: 'center', opacity: !results.length ? 0.4 : pressed ? 0.65 : 1 })}
          >
            <Label size={16} style={{ color: colors.danger }}>Xóa kết quả trong phiên</Label>
          </Pressable>
          {confirmClear && (
            <View style={{ gap: space.xs }}>
              <Divider />
              <Label size={15}>Xóa toàn bộ kết quả đang mở?</Label>
              <Button title="Xác nhận xóa toàn bộ" secondary onPress={() => {
                clearResults();
                setConfirmClear(false);
                notify('Đã xóa kết quả trong phiên.');
              }} />
              <Button title="Giữ lại kết quả" secondary onPress={() => setConfirmClear(false)} />
            </View>
          )}
        </View>
        <View style={{ paddingHorizontal: space.lg }}>
          <Note text={`${results.length} kết quả · Không lưu sau khi đóng app`} />
        </View>
      </View>

      <Label size={13} muted style={{ paddingHorizontal: space.lg }}>ShipCODE SENTINAL · 1.0.0</Label>
    </Screen>
  );
}
