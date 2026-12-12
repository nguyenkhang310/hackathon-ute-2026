import { useState } from 'react';
import { View } from 'react-native';
import { router } from 'expo-router';
import { useApp } from '@/state/app-state';
import { CHECKS, RISK_LABEL } from '@/lib/analysis';
import { Button, Disclosure, Empty, IconButton, Label, Screen, Section } from '@/components/ui';
import { Search, Select } from '@/components/history-controls';
import { RecentRow } from '@/components/recent-row';
import { ModuleHeader } from '@/components/tab-stack';
import { space } from '@/theme/tokens';

function normalize(text: string) {
  return text.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd');
}

export default function Recent() {
  const { history, removeResult, saveHistory } = useApp();
  const [risk, setRisk] = useState('all');
  const [kind, setKind] = useState('all');
  const [query, setQuery] = useState('');
  const [editing, setEditing] = useState(false);
  const [removing, setRemoving] = useState<string | null>(null);
  const term = normalize(query.trim());
  const visible = history.filter(({ analysis, kind: itemKind }) => {
    if (risk !== 'all' && analysis.risk_level !== risk) return false;
    if (kind !== 'all' && itemKind !== kind) return false;
    const title = CHECKS.find(item => item.id === itemKind)?.title ?? '';
    return normalize([title, ...analysis.reasons_vi, ...analysis.entities.urls, ...analysis.entities.phones_masked].join(' ')).includes(term);
  });
  const filtered = risk !== 'all' || kind !== 'all';

  function resetFilters() {
    setQuery('');
    setKind('all');
    setRisk('all');
  }

  return (
    <Screen testID="recent-screen" style={{ gap: space.lg }}>
      <ModuleHeader title="Lịch sử" />
      {history.length === 0 ? (
        <Empty
          title={saveHistory ? 'Chưa có kết quả' : 'Đang tắt lưu lịch sử'}
          detail={saveHistory ? 'Các kết quả của phiên này sẽ xuất hiện ở đây.' : 'Bạn có thể bật lại trong Cài đặt.'}
        >
          <Button
            title={saveHistory ? 'Kiểm tra nội dung' : 'Mở cài đặt'}
            onPress={() => saveHistory ? router.navigate('/scan') : router.push('/settings')}
          />
        </Empty>
      ) : (
        <>
          <Search label="Tìm trong lịch sử" value={query} onChange={setQuery} />
          <Disclosure title={filtered ? 'Bộ lọc đang áp dụng' : 'Bộ lọc'}>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
              <Select label="Loại kiểm tra" value={kind} onChange={setKind}
                options={[{ value: 'all', label: 'Mọi loại' }, ...CHECKS.map(item => ({ value: item.id, label: item.short }))]} />
              <Select label="Mức nguy cơ" value={risk} onChange={setRisk}
                options={[{ value: 'all', label: 'Mọi mức nguy cơ' }, ...Object.entries(RISK_LABEL).map(([value, label]) => ({ value, label }))]} />
            </View>
          </Disclosure>
          {visible.length > 0 ? (
            <View>
              <Section title="Trong phiên này" action={editing ? 'Xong' : 'Sửa'}
                onPress={() => { setEditing(current => !current); setRemoving(null); }} />
              {visible.map((item, index) => {
                const id = item.analysis.case_id;
                return (
                  <View key={id}>
                    <View style={{ flexDirection: 'row', alignItems: 'center' }}>
                      <View style={{ flex: 1, minWidth: 0 }}>
                        <RecentRow item={item} last={index === visible.length - 1} />
                      </View>
                      {editing && <IconButton name="trash" label={`Xóa kết quả ${index + 1}`} onPress={() => setRemoving(id)} />}
                    </View>
                    {removing === id && (
                      <View style={{ paddingHorizontal: space.lg }}>
                        <Label size={15}>Xóa kết quả này?</Label>
                        <View style={{ flexDirection: 'row', flexWrap: 'wrap' }}>
                          <Button title="Xác nhận xóa kết quả" secondary onPress={() => { removeResult(id); setRemoving(null); if (history.length === 1) setEditing(false); }} />
                          <Button title="Giữ lại" secondary onPress={() => setRemoving(null)} />
                        </View>
                      </View>
                    )}
                  </View>
                );
              })}
            </View>
          ) : (
            <Empty title="Không có kết quả phù hợp" detail="Thử tìm với từ khác hoặc xóa bộ lọc.">
              <Button title="Xóa bộ lọc" onPress={resetFilters} />
            </Empty>
          )}
        </>
      )}
    </Screen>
  );
}
