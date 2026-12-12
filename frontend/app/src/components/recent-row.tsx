import { router } from 'expo-router';
import { Pressable, StyleSheet, View } from 'react-native';
import { useApp, type RecentResult } from '@/state/app-state';
import { CHECKS, RISK_LABEL } from '@/lib/analysis';
import { Icon } from './icon';
import { Label } from './ui';

export function RecentRow({ item, last = false }: { item: RecentResult; last?: boolean }) {
  const { colors } = useApp();
  const check = CHECKS.find(c => c.id === item.kind)!;
  const risk = item.analysis.risk_level;
  const color = risk === 'DANGEROUS' ? colors.danger : risk === 'SUSPICIOUS' ? colors.warning : risk === 'SAFE' ? colors.text : colors.secondary;
  return <Pressable accessibilityRole="button" accessibilityLabel={`${check.title}, ${RISK_LABEL[risk]}`}
    onPress={() => router.push({ pathname: '/result', params: { id: item.analysis.case_id } })}
    style={({ pressed }) => ({ paddingVertical: 12, paddingHorizontal: 4, flexDirection: 'row', alignItems: 'center', gap: 12, borderBottomWidth: last ? 0 : StyleSheet.hairlineWidth,
      borderBottomColor: colors.line, backgroundColor: pressed ? colors.raised : colors.surface })}>
    <Icon name={check.icon} size={22} />
    <View style={{ flex: 1, minWidth: 0, gap: 3 }}><Label size={16} weight="500" lines={2}>{item.analysis.reasons_vi[0] || check.title}</Label><Label size={13} weight="500" style={{ color }}>{RISK_LABEL[risk]}</Label>
      {item.analysis.analysis_mode === 'MOCK' && <Label size={12} muted>Dữ liệu giả lập</Label>}</View>
    <Icon name="next" size={14} color={colors.faint} />
  </Pressable>;
}
