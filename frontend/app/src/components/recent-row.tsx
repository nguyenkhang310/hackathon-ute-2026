import { router } from 'expo-router';
import { Pressable, View } from 'react-native';
import { useApp, type RecentResult } from '@/state/app-state';
import { CHECKS, RISK_LABEL } from '@/lib/analysis';
import { Icon, type IconName } from './icon';
import { Label } from './ui';

export function RecentRow({ item, last = false }: { item: RecentResult; last?: boolean }) {
  const { colors } = useApp();
  const check = CHECKS.find(c => c.id === item.kind)!;
  const risk = item.analysis.risk_level;
  const color = risk === 'DANGEROUS' ? colors.danger : risk === 'SUSPICIOUS' ? colors.warning : risk === 'SAFE' ? colors.blue : colors.secondary;
  return <Pressable accessibilityRole="button" accessibilityLabel={`${check.title}, ${RISK_LABEL[risk]}`}
    onPress={() => router.push({ pathname: '/result', params: { id: item.analysis.case_id } })}
    style={({ pressed }) => ({ padding: 16, flexDirection: 'row', alignItems: 'center', gap: 12, borderBottomWidth: last ? 0 : 1,
      borderBottomColor: colors.line, backgroundColor: pressed ? colors.raised : colors.surface })}>
    <View style={{ width: 42, height: 42, borderRadius: 14, backgroundColor: colors.raised, alignItems: 'center', justifyContent: 'center' }}><Icon name={check.icon as IconName} color={colors.secondary} size={21} /></View>
    <View style={{ flex: 1, gap: 3 }}><Label size={15} weight="500">{check.title}</Label><Label size={14} weight="500" style={{ color }}>{RISK_LABEL[risk]}</Label>
      {item.analysis.analysis_mode === 'MOCK' && <Label size={12} muted>Dữ liệu giả lập</Label>}</View>
    <View style={{ alignItems: 'flex-end', gap: 6 }}><Label size={12} muted>{new Date(item.createdAt).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })}</Label><Icon name="next" size={14} color={colors.faint} /></View>
  </Pressable>;
}
