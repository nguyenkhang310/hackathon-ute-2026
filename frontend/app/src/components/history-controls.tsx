import { Pressable, TextInput, View } from 'react-native';
import { Host, Picker } from '@expo/ui';
import { Icon } from './icon';
import { useApp } from '@/state/app-state';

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
