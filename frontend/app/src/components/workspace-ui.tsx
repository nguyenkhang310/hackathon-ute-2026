import type { PropsWithChildren } from 'react';
import { Pressable, TextInput, View, type KeyboardTypeOptions } from 'react-native';
import { Host, Picker } from '@expo/ui';
import { Label } from './ui';
import { Icon } from './icon';
import { useApp } from '@/state/app-state';

export function Group({ children }: PropsWithChildren) {
  const { colors } = useApp();
  return <View style={{ backgroundColor: colors.grouped, borderRadius: 22, borderCurve: 'continuous', padding: 18, gap: 16 }}>{children}</View>;
}
export function PreviewNotice({ text = 'Dữ liệu mẫu từ bản web. Thao tác chỉ có hiệu lực trong phiên, chưa kết nối dịch vụ.' }: { text?: string }) {
  const { colors } = useApp();
  return <View style={{ gap: 6, borderLeftWidth: 2, borderLeftColor: colors.accent, paddingLeft: 12 }}>
    <Label size={12} weight="600" style={{ color: colors.accent }}>BẢN XEM TRƯỚC</Label><Label size={13} muted>{text}</Label>
  </View>;
}
export function Field({ label, value, onChange, placeholder, multiline = false, keyboardType, testID, maxLength = 500 }: {
  label: string; value: string; onChange: (value: string) => void; placeholder?: string; multiline?: boolean;
  keyboardType?: KeyboardTypeOptions; testID?: string; maxLength?: number;
}) {
  const { colors } = useApp();
  return <View style={{ gap: 8 }}><Label size={14} muted>{label}</Label><TextInput accessibilityLabel={label} value={value} onChangeText={onChange}
    placeholder={placeholder} placeholderTextColor={colors.faint} multiline={multiline} keyboardType={keyboardType} testID={testID} maxLength={maxLength}
    autoCapitalize={keyboardType === 'email-address' || keyboardType === 'url' ? 'none' : 'sentences'} textAlignVertical={multiline ? 'top' : 'center'}
    style={{ minHeight: multiline ? 112 : 50, padding: 14, fontSize: 17, color: colors.text, backgroundColor: colors.raised, borderRadius: 12 }} /></View>;
}
export function Search({ value, onChange, label }: { value: string; onChange: (text: string) => void; label: string }) {
  const { colors } = useApp();
  return <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: colors.raised, borderRadius: 12, paddingHorizontal: 14 }}>
    <Icon name="search" size={19} color={colors.faint} /><TextInput accessibilityLabel={label} placeholder={label} placeholderTextColor={colors.faint}
      value={value} onChangeText={onChange} style={{ minWidth: 0, flex: 1, minHeight: 48, fontSize: 17, color: colors.text }} />
    {!!value && <Pressable accessibilityRole="button" accessibilityLabel={`Xóa ${label.toLowerCase()}`} onPress={() => onChange('')} style={{ minHeight: 44, minWidth: 32, alignItems: 'center', justifyContent: 'center' }}><Icon name="close" size={16} /></Pressable>}
  </View>;
}
export function Select<T extends string>({ label, value, onChange, options }: { label: string; value: T; onChange: (value: T) => void; options: readonly { value: T; label: string }[] }) {
  const { isDark } = useApp();
  return <View style={{ flex: 1, minWidth: 0 }}><Host matchContents={{ vertical: true }} colorScheme={isDark ? 'dark' : 'light'} style={{ minHeight: 44, width: '100%' }}>
    <Picker accessibilityLabel={label} selectedValue={value} onValueChange={value => onChange(value)}>{options.map(option => <Picker.Item key={option.value} value={option.value} label={option.label} />)}</Picker>
  </Host></View>;
}
export function Metric({ label, value, danger = false }: { label: string; value: string | number; danger?: boolean }) {
  const { colors } = useApp();
  return <View style={{ flexGrow: 1, flexBasis: '40%', minWidth: 100, gap: 5, paddingVertical: 8 }}><Label size={13} muted>{label}</Label>
    <Label size={32} weight="600" style={{ color: danger ? colors.danger : colors.text, fontVariant: ['tabular-nums'] }}>{value}</Label></View>;
}
