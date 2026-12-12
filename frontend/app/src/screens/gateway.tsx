import { View } from 'react-native';
import { Group, Metric, PreviewNotice } from '@/components/workspace-ui';
import { Label, Screen, Section } from '@/components/ui';
import { Toggle } from '@/components/toggle';
import { useApp } from '@/state/app-state';
import { GATEWAY_STATS, GATEWAY_HOURLY, GATEWAY_REQUESTS } from '@/lib/workspace-data';
import { when } from '@/lib/workspace';
export default function Gateway() {
  const { colors, policies, setPolicies, addLog } = useApp();
  return <Screen footer={false} testID="gateway-screen"><PreviewNotice text="Lưu lượng và yêu cầu là dữ liệu mẫu. Thay đổi chính sách ở đây không chặn hoặc sửa lưu lượng thực tế." />
    <Group><View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 16 }}><Metric label="Yêu cầu mẫu · 24 giờ" value={GATEWAY_STATS.requests.toLocaleString('vi-VN')} /><Metric label="Injection đã chặn" value={GATEWAY_STATS.injections} />
      <Metric label="Dữ liệu đã che" value={GATEWAY_STATS.pii} /><Metric label="Đầu ra gắn cờ" value={GATEWAY_STATS.flagged} /></View></Group>
    <Group><Section title="Lưu lượng mẫu · 24 giờ" /><View style={{ height: 110, flexDirection: 'row', alignItems: 'flex-end', gap: 4 }}>
      {GATEWAY_HOURLY.map((item, index) => <View key={index} accessibilityLabel={`Giờ ${index}: ${item.total} yêu cầu, ${item.blocked} bị chặn`} style={{ flex: 1, height: item.total / 700 * 110, borderRadius: 3, backgroundColor: colors.line, overflow: 'hidden' }}>
        <View style={{ height: `${item.blocked / item.total * 100}%`, minHeight: 3, backgroundColor: colors.accent }} /></View>)}
    </View><Label size={12} muted>Cột xám: tổng yêu cầu · Vạch màu: số bị chặn trong mẫu</Label></Group>
    <Section title="Chính sách mô phỏng" /><Group>{policies.map(policy => <Toggle key={policy.id} label={policy.label} value={policy.on}
      onChange={on => { setPolicies(all => all.map(row => row.id === policy.id ? { ...row, on } : row)); addLog({ severity: 'low', event: `${on ? 'Bật' : 'Tắt'} mô phỏng: ${policy.label}`, source: 'LLM Gateway', action: 'Cập nhật trong phiên' }); }} />)}</Group>
    <Section title="Yêu cầu gần đây" />{GATEWAY_REQUESTS.map(row => <View key={row.id} style={{ gap: 7, paddingBottom: 18, borderBottomWidth: 0.5, borderBottomColor: colors.line }}>
      <Label size={16} weight="500">{row.app}</Label><Label size={15} selectable>{row.text}</Label>
      <Label size={13} muted>{({ blocked: 'Đã chặn', redacted: 'Đã che dữ liệu', allowed: 'Cho phép', flagged: 'Gắn cờ' })[row.result]} · {row.ms} ms · {when(row.at)}</Label>
    </View>)}
  </Screen>;
}
