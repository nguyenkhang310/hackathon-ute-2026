import { useState } from 'react';
import { Pressable, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { Button, Empty, Label, Row, Screen, Section } from '@/components/ui';
import { Group, PreviewNotice, Search } from '@/components/workspace-ui';
import { Icon } from '@/components/icon';
import { GRAPH_EDGES, GRAPH_NODES } from '@/lib/workspace-data';
import { fold, RISK_SHORT, when } from '@/lib/workspace';
import { useApp } from '@/state/app-state';

export default function Graph() {
  const { node: nodeId } = useLocalSearchParams<{ node?: string }>();
  const { colors } = useApp();
  const [selected, setSelected] = useState(GRAPH_NODES.find(row => row.id === nodeId)?.id ?? 'd1');
  const [query, setQuery] = useState(''); const [width, setWidth] = useState(300);
  const node = GRAPH_NODES.find(row => row.id === selected)!;
  const neighbors = GRAPH_EDGES.flatMap(([a, b]) => a === selected ? [b] : b === selected ? [a] : []).map(id => GRAPH_NODES.find(row => row.id === id)!);
  const clean = (text: string) => fold(text).replace(/[•\s]/g, '');
  const matches = query ? GRAPH_NODES.filter(row => clean(row.value).includes(clean(query))) : [];
  const center = { x: width / 2, y: 116 };
  const dots = neighbors.map((row, index) => ({ row, x: width / 2 + Math.cos(index / neighbors.length * Math.PI * 2 - Math.PI / 2) * (width / 2 - 38), y: 116 + Math.sin(index / neighbors.length * Math.PI * 2 - Math.PI / 2) * 82 }));
  const focus = (id: string) => { setSelected(id); setQuery(''); };
  return <Screen footer={false} testID="graph-screen"><PreviewNotice text="Mạng liên hệ dùng dữ liệu mẫu của web, chưa phải tra cứu danh tính hoặc nguồn cảnh báo trực tiếp." />
    <Search label="Tra cứu đối tượng" value={query} onChange={setQuery} />
    {!!query && <View>{matches.map(row => <Row key={row.id} title={row.value} subtitle={row.sub} onPress={() => focus(row.id)} />)}{!matches.length && <Empty title="Không có trong dữ liệu mẫu" detail="Thử bank-login.invalid hoặc 812." />}</View>}
    <Group><Section title="Mối liên hệ" /><View onLayout={event => setWidth(event.nativeEvent.layout.width)} style={{ height: 240, width: '100%', position: 'relative' }}>
      {dots.map(dot => {
        const dx = dot.x - center.x, dy = dot.y - center.y, length = Math.sqrt(dx * dx + dy * dy);
        return <View key={`line-${dot.row.id}`} pointerEvents="none" style={{ position: 'absolute', left: (center.x + dot.x - length) / 2, top: (center.y + dot.y) / 2, width: length, height: 1, backgroundColor: colors.faint, transform: [{ rotate: `${Math.atan2(dy, dx)}rad` }] }} />;
      })}
      {[{ row: node, ...center }, ...dots].map(dot => <Pressable key={dot.row.id} accessibilityRole="button" accessibilityLabel={`Xem ${dot.row.value}`} onPress={() => focus(dot.row.id)}
        style={({ pressed }) => ({ position: 'absolute', left: dot.x - 26, top: dot.y - 26, width: 52, minHeight: 52, borderRadius: 26, backgroundColor: dot.row.id === selected ? colors.text : colors.surface,
          borderWidth: 1, borderColor: colors.line, alignItems: 'center', justifyContent: 'center', opacity: pressed ? 0.6 : 1 })}>
        <Icon name={dot.row.kind === 'domain' ? 'globe' : dot.row.kind === 'phone' ? 'phone' : 'file'} size={23} color={dot.row.id === selected ? colors.onTint : colors.text} />
      </Pressable>)}
    </View><Label size={13} muted>Chạm một nút để xem các kết nối của đối tượng đó.</Label></Group>
    <View style={{ gap: 10 }}><Label size={24} weight="600" selectable>{node.value}</Label><Label size={15} muted>{node.sub ?? (node.kind === 'domain' ? 'Website' : node.kind === 'phone' ? 'Số điện thoại' : 'Tài khoản')}</Label>
      <Label size={16} style={{ color: node.risk === 'DANGEROUS' ? colors.danger : colors.text }}>{RISK_SHORT[node.risk]} · dữ liệu mẫu</Label><Label size={14} muted>{node.reports} báo cáo mẫu · Xuất hiện {when(node.firstSeen)}</Label></View>
    <View><Section title={`Liên quan (${neighbors.length})`} />{neighbors.map(row => <Row key={row.id} title={row.value} subtitle={RISK_SHORT[row.risk]} onPress={() => focus(row.id)} />)}</View>
    <Button title="Tạo báo cáo về đối tượng" onPress={() => router.push({ pathname: '/report', params: { entity: node.value } })} />
    {node.kind === 'domain' && <Button title="Kiểm tra liên kết bằng API" secondary onPress={() => router.navigate({ pathname: '/link', params: { url: `https://${node.value}` } })} />}
  </Screen>;
}
