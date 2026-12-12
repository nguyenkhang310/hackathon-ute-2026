import { useState } from 'react';
import { Pressable, View } from 'react-native';
import { router } from 'expo-router';
import { Button, Empty, Label, Row, Screen, Section } from '@/components/ui';
import { ModuleHeader } from '@/components/tab-stack';
import { Group, Metric, PreviewNotice, Select } from '@/components/workspace-ui';
import { RecentRow } from '@/components/recent-row';
import { useApp } from '@/state/app-state';
import { CHECKS } from '@/lib/analysis';
import { checkRoute } from '@/lib/routes';
import { RISK_SHORT, summarize } from '@/lib/workspace';

export default function Overview() {
  const { history, colors, approvals, showSamples, setShowSamples } = useApp();
  const [period, setPeriod] = useState('7');
  const [selectedDay, setSelectedDay] = useState<number | null>(null);
  const stats = summarize(history, Number(period));
  const day = stats.days.find(item => item.start === selectedDay);
  const max = Math.max(1, ...stats.days.map(item => item.total));
  return <Screen testID="overview-screen" style={{ gap: 16 }}><ModuleHeader title="Tổng quan" branded />
    <View style={{ gap: 16 }}><Section title="Hoạt động" action="Lịch sử" onPress={() => router.push('/recent')} />
      <View style={{ flexDirection: 'row', gap: 8 }}><Select label="Nguồn thống kê" value={showSamples ? 'sample' : 'session'} onChange={value => setShowSamples(value === 'sample')} options={[{ value: 'session', label: 'Phiên này' }, { value: 'sample', label: 'Dữ liệu mẫu' }]} />
      <Select label="Khoảng thời gian" value={period} onChange={value => { setPeriod(value); setSelectedDay(null); }} options={['7', '14', '30'].map(value => ({ value, label: `${value} ngày` }))} /></View>
      {showSamples && <PreviewNotice text="Thống kê mẫu, không phải các lần phân tích API của bạn." />}
      <Group><View style={{ flexDirection: 'row', flexWrap: 'wrap', columnGap: 20 }}><Metric label="Lượt kiểm tra" value={stats.total} /><Metric label="Nguy cơ cao" value={stats.totals.DANGEROUS} danger={stats.totals.DANGEROUS > 0} />
        <Metric label="Cần kiểm tra thêm" value={stats.totals.SUSPICIOUS} /><Metric label="Tỷ lệ cảnh báo" value={`${stats.alertRate}%`} /></View></Group>
    <Group><Section title="Kiểm tra nhanh" />
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>{CHECKS.map(item => <Pressable key={item.id} accessibilityRole="button" accessibilityLabel={`Kiểm tra ${item.short.toLowerCase()}`}
        onPress={() => router.navigate(checkRoute(item.id))} style={({ pressed }) => ({ flexBasis: '47%', flexGrow: 1, minHeight: 64, justifyContent: 'center', backgroundColor: colors.surface, borderRadius: 14, padding: 14, opacity: pressed ? 0.6 : 1 })}>
        <Label size={16} weight="500">{item.short}</Label><Label size={12} muted>{item.id === 'voice' ? 'WAV, MP3' : item.id === 'link' ? 'Website, mã QR' : 'Nội dung, hình ảnh'}</Label>
      </Pressable>)}</View>
    </Group>
      <Group><Section title="Xu hướng kiểm tra" /><Label size={13} muted>{day ? `${new Date(day.start).toLocaleDateString('vi-VN')}: ${day.total} lượt · ${day.alerts} cảnh báo` : `${stats.total} lượt được lưu trong phiên này`}</Label>
        <View style={{ height: 106, flexDirection: 'row', gap: Number(period) > 14 ? 3 : 6, alignItems: 'flex-end' }}>{stats.days.map(item => <Pressable key={item.start} accessibilityRole="button"
          accessibilityLabel={`${new Date(item.start).toLocaleDateString('vi-VN')}, ${item.total} lượt, ${item.alerts} cảnh báo`} onPress={() => setSelectedDay(item.start)}
          style={{ flex: 1, minHeight: 44, height: '100%', justifyContent: 'flex-end', backgroundColor: selectedDay === item.start ? colors.line : undefined, borderRadius: 4 }}>
          <View style={{ height: Math.max(3, item.total / max * 96), backgroundColor: colors.text, borderRadius: 3, overflow: 'hidden' }}>
            {!!item.alerts && <View style={{ height: `${item.alerts / item.total * 100}%`, backgroundColor: colors.accent }} />}
          </View></Pressable>)}</View>
        <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><Label size={11} muted>{new Date(stats.days[0].start).toLocaleDateString('vi-VN')}</Label><Label size={11} muted>Hôm nay</Label></View>
        {!stats.total && <Label size={13} muted>Biểu đồ sẽ cập nhật sau lần kiểm tra đầu tiên.</Label>}
      </Group>
      <View style={{ gap: 16 }}>{Object.entries(stats.totals).map(([risk, count]) => <View key={risk} style={{ gap: 8 }}><View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 12 }}>
        <Label size={14}>{RISK_SHORT[risk as keyof typeof RISK_SHORT]}</Label><Label size={14} muted>{count} · {stats.total ? Math.round(count / stats.total * 100) : 0}%</Label></View>
        <View style={{ height: 4, backgroundColor: colors.raised, borderRadius: 2 }}><View style={{ height: 4, width: `${stats.total ? count / stats.total * 100 : 0}%`, backgroundColor: risk === 'DANGEROUS' ? colors.danger : colors.text, borderRadius: 2 }} /></View>
      </View>)}</View>
    </View>
    <View style={{ gap: 12 }}><Section title="Gần đây" action="Xem tất cả" onPress={() => router.push('/recent')} />
      {history.length ? history.slice(0, 3).map((item, index) => <RecentRow key={item.analysis.case_id} item={item} last={index === 2} />)
        : <Empty title="Chưa có lần kiểm tra nào" detail="Kết quả và thống kê chỉ lưu trong phiên này."><Button title="Kiểm tra nội dung" onPress={() => router.navigate('/scan')} /></Empty>}
    </View>
    <View><Row title="Người thân tin cậy" subtitle="Danh sách và lựa chọn chia sẻ" icon="people" onPress={() => router.push('/contacts')} />
      <Row title="Trung tâm AI Defense" subtitle={`${approvals.length} hành động mẫu chờ duyệt`} icon="shield" onPress={() => router.push('/agents')} last /></View>
  </Screen>;
}
