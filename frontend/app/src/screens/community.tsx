import { useState } from 'react';
import { Pressable, View } from 'react-native';
import { router } from 'expo-router';
import { ModuleHeader } from '@/components/tab-stack';
import { Button, Disclosure, Empty, Label, Row, Screen } from '@/components/ui';
import { Group, PreviewNotice, Search, Select } from '@/components/workspace-ui';
import { Icon } from '@/components/icon';
import { useApp } from '@/state/app-state';
import { fold, REPORT_TYPES, when } from '@/lib/workspace';

export default function Community() {
  const { reports, toggleHelpful, colors } = useApp();
  const [query, setQuery] = useState(''); const [sort, setSort] = useState('top'); const [type, setType] = useState('all');
  const rows = reports.filter(row => (sort !== 'mine' || row.mine) && (type === 'all' || row.type === type) && fold(`${row.title} ${row.entity ?? ''}`).includes(fold(query)))
    .sort((a, b) => sort === 'top' ? b.count - a.count : b.createdAt - a.createdAt);
  return <Screen testID="community-screen" style={{ gap: 16 }}><ModuleHeader title="Cộng đồng" branded /><PreviewNotice text="Các cảnh báo dưới đây là dữ liệu mẫu. Báo cáo mới chỉ lưu trong phiên, chưa gửi tới cộng đồng." />
    <Button title="Tạo báo cáo" icon="plus" onPress={() => router.push('/report')} testID="create-report" />
    <Search label="Tìm cảnh báo" value={query} onChange={setQuery} />
    <View style={{ flexDirection: 'row', gap: 8 }}><Select label="Sắp xếp cảnh báo" value={sort} onChange={setSort} options={[{ value: 'top', label: 'Nổi bật' }, { value: 'new', label: 'Mới nhất' }, { value: 'mine', label: 'Của tôi' }]} />
      <Select label="Loại cảnh báo" value={type} onChange={setType} options={[{ value: 'all', label: 'Mọi loại' }, ...REPORT_TYPES]} /></View>
    {!rows.length && <Empty title="Không có cảnh báo phù hợp" detail="Thử từ khóa hoặc bộ lọc khác."><Button title="Xóa bộ lọc" secondary onPress={() => { setQuery(''); setType('all'); setSort('top'); }} /></Empty>}
    {rows.map(row => <Group key={row.id}><View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 16 }}><Label size={12} muted>{REPORT_TYPES.find(type => type.value === row.type)?.label}</Label>
      <Label size={12} muted>{row.mine ? 'Chỉ trong phiên' : row.status === 'trending' ? 'Đang lan rộng · mẫu' : 'Dữ liệu mẫu'}</Label></View>
      <Label size={19} weight="600">{row.title}</Label>{row.entity && <Label selectable size={15} muted>{row.entity}</Label>}
      {row.detail && <Disclosure title="Chi tiết báo cáo"><Label size={15} selectable>{row.detail}</Label><Label size={12} muted>{row.anonymous ? 'Ẩn danh' : 'Hồ sơ trong phiên'}</Label></Disclosure>}
      <Label size={12} muted>{when(row.createdAt)} · {row.count} báo cáo{!row.mine ? ' mẫu' : ''}</Label>
      <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
        {row.graphId ? <Button title="ScamGraph" secondary onPress={() => router.push({ pathname: '/graph', params: { node: row.graphId } })} /> : <View />}
        <Pressable accessibilityRole="button" accessibilityLabel={`Hữu ích, ${row.helpful}`} accessibilityState={{ selected: row.helpfulByMe }} onPress={() => toggleHelpful(row.id)}
          style={{ minHeight: 44, paddingHorizontal: 12, flexDirection: 'row', gap: 8, alignItems: 'center', borderRadius: 22, backgroundColor: row.helpfulByMe ? colors.line : colors.surface }}>
          <Icon name="thumb" size={18} /><Label size={14}>{row.helpful}</Label></Pressable>
      </View></Group>)}
    <Row title="Tra cứu ScamGraph" icon="graph" onPress={() => router.push('/graph')} last />
  </Screen>;
}
