import { useState } from 'react';
import { View } from 'react-native';
import { router } from 'expo-router';
import { useApp } from '@/state/app-state';
import { CHECKS } from '@/lib/analysis';
import { Button, Empty, IconButton, Label, Screen } from '@/components/ui';
import { PreviewNotice, Search, Select } from '@/components/workspace-ui';
import { RecentRow } from '@/components/recent-row';
import { fold, RISK_SHORT } from '@/lib/workspace';

export default function Recent() {
  const { history, removeResult, showSamples, setShowSamples } = useApp();
  const [filter, setFilter] = useState('all'); const [kind, setKind] = useState('all'); const [query, setQuery] = useState('');
  const [removing, setRemoving] = useState<string | null>(null);
  const visible = history.filter(item => (filter === 'all' || item.analysis.risk_level === filter) && (kind === 'all' || item.kind === kind)
    && fold([...item.analysis.reasons_vi, ...item.analysis.entities.urls, ...item.analysis.entities.phones_masked].join(' ')).includes(fold(query)));
  return <Screen footer={false} testID="recent-screen"><Label size={14} muted>Tối đa 100 kết quả trong phiên. Không lưu sau khi đóng app.</Label>
    <Select label="Nguồn lịch sử" value={showSamples ? 'sample' : 'session'} onChange={value => setShowSamples(value === 'sample')} options={[{ value: 'session', label: 'Phiên này' }, { value: 'sample', label: 'Dữ liệu mẫu' }]} />
    {showSamples && <PreviewNotice text="Lịch sử mẫu, không phải các lần phân tích của bạn." />}
    <Search label="Tìm trong lịch sử" value={query} onChange={setQuery} />
    <View style={{ flexDirection: 'row', gap: 8 }}><Select label="Loại kiểm tra" value={kind} onChange={setKind} options={[{ value: 'all', label: 'Mọi loại' }, ...CHECKS.map(item => ({ value: item.id, label: item.short }))]} />
      <Select label="Mức nguy cơ" value={filter} onChange={setFilter} options={[{ value: 'all', label: 'Mọi mức nguy cơ' }, ...Object.entries(RISK_SHORT).map(([value, label]) => ({ value, label }))]} /></View>
    {visible.length ? visible.map((item, index) => <View key={item.analysis.case_id} style={{ gap: 8 }}>
      <View style={{ flexDirection: 'row', alignItems: 'center' }}><View style={{ flex: 1, minWidth: 0 }}><RecentRow item={item} last={index === visible.length - 1} /></View><IconButton name="trash" label={`Xóa kết quả ${index + 1}`} onPress={() => setRemoving(item.analysis.case_id)} /></View>
      {removing === item.analysis.case_id && <View style={{ gap: 8 }}><Label size={15}>Xóa kết quả này khỏi phiên?</Label><Button title="Xác nhận xóa kết quả" secondary onPress={() => { removeResult(item.analysis.case_id); setRemoving(null); }} /><Button title="Giữ lại" secondary onPress={() => setRemoving(null)} /></View>}
    </View>) : <Empty title={history.length ? 'Không có kết quả phù hợp' : 'Chưa có lần kiểm tra nào'} detail="Thực hiện kiểm tra mới hoặc thay đổi bộ lọc.">
      <Button title={history.length ? 'Xóa bộ lọc' : 'Bắt đầu kiểm tra'} onPress={() => history.length ? (setFilter('all'), setKind('all'), setQuery('')) : router.navigate('/scan')} />
    </Empty>}
  </Screen>;
}
