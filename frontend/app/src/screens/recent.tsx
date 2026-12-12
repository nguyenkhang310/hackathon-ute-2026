import { useState } from 'react';
import { Pressable, View } from 'react-native';
import { router } from 'expo-router';
import { useApp } from '@/state/app-state';
import { RISK_LABEL, type Risk } from '@/lib/analysis';
import { Button, Empty, Label, Note, Panel, Screen } from '@/components/ui';
import { RecentRow } from '@/components/recent-row';

export default function Recent() {
  const { colors, results } = useApp();
  const [filter, setFilter] = useState<Risk | 'ALL'>('ALL');
  const visible = results.filter(item => filter === 'ALL' || item.analysis.risk_level === filter);
  return <Screen footer={false} testID="recent-screen">
    <Note text="Tối đa 10 kết quả trong phiên đang mở. Không lưu lịch sử sau khi đóng app." />
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
      {(['ALL', 'DANGEROUS', 'SUSPICIOUS', 'SAFE', 'UNKNOWN'] as const).map(risk => <Pressable key={risk} accessibilityRole="button" accessibilityState={{ selected: filter === risk }}
        onPress={() => setFilter(risk)} style={{ minHeight: 44, borderRadius: 22, paddingHorizontal: 15, paddingVertical: 12, justifyContent: 'center', backgroundColor: filter === risk ? colors.tint : colors.raised }}>
        <Label size={13} weight="500" style={{ color: filter === risk ? colors.onTint : colors.text }}>{risk === 'ALL' ? 'Tất cả' : RISK_LABEL[risk]}</Label>
      </Pressable>)}
    </View>
    {visible.length ? <Panel style={{ padding: 0, gap: 0, overflow: 'hidden' }}>{visible.map((item, index) => <RecentRow key={item.analysis.case_id} item={item} last={index === visible.length - 1} />)}</Panel>
      : <Empty title={results.length ? 'Chưa có kết quả phù hợp' : 'Chưa có lần kiểm tra nào'} detail={results.length ? 'Chọn bộ lọc khác để xem kết quả.' : 'Bắt đầu với tin nhắn hoặc ảnh bạn muốn kiểm tra.'}>
        <Button title={results.length ? 'Xem tất cả' : 'Bắt đầu kiểm tra'} onPress={() => results.length ? setFilter('ALL') : router.navigate('/check')} />
      </Empty>}
  </Screen>;
}
