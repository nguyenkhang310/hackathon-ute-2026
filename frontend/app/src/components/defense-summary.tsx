import { Pressable, StyleSheet, Text, View, type StyleProp, type ViewStyle } from 'react-native';
import { router } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { defense } from '@/lib/defense';
import { useRemote } from '@/components/defense-ui';

/** AI Defense entry on the overview: live numbers from the same backend as the web. */
export function DefenseSummary({ ink, muted, line, accent, block }: { ink: string; muted: string; line: string; accent: string; block: StyleProp<ViewStyle> }) {
  const remote = useRemote(async () => {
    const [overview, proposals] = await Promise.all([defense.overview(), defense.proposals()]);
    return { calls: overview.stats.gateway_calls, blocked: overview.stats.blocked_calls,
      pending: proposals.items.filter(p => p.status === 'PROPOSED').length };
  }, 15000);
  const summary = remote.data;
  const offline = Boolean(remote.error);

  const rows = [
    { key: 'gateway', icon: 'shield-half-outline', title: 'LLM Gateway', detail: summary ? `${summary.calls} lượt · ${summary.blocked} chặn` : '', badge: 0 },
    { key: 'agents', icon: 'lock-closed-outline', title: 'Phê duyệt', detail: summary ? (summary.pending ? `${summary.pending} đang chờ` : 'Không có thao tác chờ') : '', badge: summary?.pending ?? 0 },
    { key: 'logs', icon: 'document-text-outline', title: 'Nhật ký bảo mật', detail: '', badge: 0 },
  ] as const;
  return <View testID="defense-summary" style={[s.card, block]}>
    {rows.map((row, index) => <Pressable key={row.key} testID={`defense-row-${row.key}`} accessibilityRole="button"
      accessibilityLabel={[row.title, row.detail].filter(Boolean).join(', ')}
      onPress={() => router.push(`/defense/${row.key}` as never)}
      style={({ pressed }) => [s.row, index > 0 && { borderTopWidth: StyleSheet.hairlineWidth, borderColor: line }, pressed && { opacity: 0.6 }]}>
      <View style={[s.mark, { backgroundColor: '#FFF2E7' }]}><Ionicons name={row.icon} size={18} color={accent} /></View>
      <View style={{ flex: 1, minWidth: 0 }}>
        <Text numberOfLines={1} style={[s.title, { color: ink }]}>{row.title}</Text>
        {!!row.detail && <Text numberOfLines={1} style={[s.detail, { color: muted }]}>{row.detail}</Text>}
      </View>
      {row.badge > 0 && <View style={s.badge}><Text style={s.badgeText}>{row.badge}</Text></View>}
      <Ionicons name="chevron-forward" size={15} color={muted} />
    </Pressable>)}
    {offline && <Text style={[s.detail, { color: muted, paddingHorizontal: 14, paddingBottom: 12 }]}>Chưa kết nối được dịch vụ AI Defense</Text>}
  </View>;
}

const s = StyleSheet.create({
  card: { borderWidth: StyleSheet.hairlineWidth, borderRadius: 19, borderCurve: 'continuous', overflow: 'hidden' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 11, minHeight: 60, paddingHorizontal: 13, paddingVertical: 10 },
  mark: { width: 36, height: 36, borderRadius: 10, borderCurve: 'continuous', alignItems: 'center', justifyContent: 'center' },
  title: { fontSize: 15, fontWeight: '600', letterSpacing: -0.2 },
  detail: { fontSize: 13, lineHeight: 18, marginTop: 2 },
  badge: { minWidth: 22, height: 22, borderRadius: 11, paddingHorizontal: 6, backgroundColor: '#B42318', alignItems: 'center', justifyContent: 'center' },
  badgeText: { color: '#FFFFFF', fontSize: 12, fontWeight: '700' },
});
