import { Pressable, View } from 'react-native';
import { router } from 'expo-router';
import { Group, Label, Row, Screen, Section } from '@/components/ui';
import { ModuleHeader } from '@/components/tab-stack';
import { RecentRow } from '@/components/recent-row';
import { useApp } from '@/state/app-state';
import { CHECKS } from '@/lib/analysis';
import { checkRoute } from '@/lib/routes';
import { space } from '@/theme/tokens';

export default function Overview() {
  const { colors, history } = useApp();
  const dangerous = history.filter(item => item.analysis.risk_level === 'DANGEROUS').length;
  const suspicious = history.filter(item => item.analysis.risk_level === 'SUSPICIOUS').length;

  return <Screen testID="overview-screen" style={{ gap: space.lg }}>
    <ModuleHeader title="Tổng quan" branded />
    <Group>
      <Section title="Kiểm tra nhanh" />
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
        {CHECKS.map(item => <Pressable key={item.id} testID={`start-${item.id}`}
          accessibilityRole="button" accessibilityLabel={`Kiểm tra ${item.short.toLowerCase()}`}
          onPress={() => router.navigate(checkRoute(item.id))}
          style={({ pressed }) => ({ flexBasis: '47%', flexGrow: 1, minHeight: 76,
            justifyContent: 'center', gap: 3, backgroundColor: colors.surface, borderRadius: 14,
            borderCurve: 'continuous', padding: 14, opacity: pressed ? 0.6 : 1 })}>
          <Label size={16} weight="500">{item.short}</Label>
          <Label size={12} muted>{item.id === 'voice' ? 'WAV, MP3' : item.id === 'link' ? 'Website, mã QR' : 'Nội dung, hình ảnh'}</Label>
        </Pressable>)}
      </View>
    </Group>
    <Group>
      <Section title="Hoạt động" action="Lịch sử" onPress={() => router.navigate('/recent')} />
      <View style={{ flexDirection: 'row', gap: space.lg }}>
        <View style={{ flex: 1, gap: space.xs }}>
          <Label size={13} muted>Lượt kiểm tra</Label>
          <Label size={32} weight="600" style={{ fontVariant: ['tabular-nums'] }}>{history.length}</Label>
        </View>
        <View style={{ flex: 1, gap: space.xs }}>
          <Label size={13} muted>Nguy cơ cao</Label>
          <Label size={32} weight="600" style={{ color: dangerous ? colors.danger : colors.text, fontVariant: ['tabular-nums'] }}>{dangerous}</Label>
        </View>
      </View>
      {suspicious > 0 && <Label size={13} muted>{suspicious} kết quả cần kiểm tra thêm</Label>}
    </Group>
    {history.length > 0 && <View style={{ gap: space.sm }}>
      <Section title="Gần đây" action="Xem tất cả" onPress={() => router.navigate('/recent')} />
      {history.slice(0, 2).map((item, index) => <RecentRow key={item.analysis.case_id} item={item} last={index === Math.min(history.length, 2) - 1} />)}
    </View>}
    <Row title="Đã lỡ chuyển tiền?" icon="shield" onPress={() => router.push({ pathname: '/article', params: { id: 'transfer' } })} last />
  </Screen>;
}
