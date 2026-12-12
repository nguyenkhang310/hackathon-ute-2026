import { router } from 'expo-router';
import { Pressable, View, useWindowDimensions } from 'react-native';
import { LinearGradient } from 'expo-linear-gradient';
import { useApp } from '@/state/app-state';
import { CHECKS } from '@/lib/analysis';
import { Icon } from '@/components/icon';
import { BrandRule, Label, Panel, Screen, Section } from '@/components/ui';
import { RecentRow } from '@/components/recent-row';
import { brand, radius, space } from '@/theme/tokens';

export default function Home() {
  const { colors, results, haptic, isDark } = useApp();
  const { width } = useWindowDimensions();
  const compact = width < 360;
  return <Screen testID="home-screen" style={{ gap: 28 }}>
    <View style={{ gap: 9, paddingTop: 10 }}><BrandRule /><Label size={32} weight="700">Bạn cần kiểm tra gì?</Label></View>
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 12 }}>
      {CHECKS.map((check, index) => {
        const tint = colors[check.color]; const bg = colors[`${check.color}Bg`];
        return <Pressable key={check.id} testID={`home-${check.id}`} accessibilityRole="button" accessibilityLabel={`Kiểm tra ${check.title.toLowerCase()}`}
          onPress={() => { haptic(); router.navigate({ pathname: '/check', params: { kind: check.id } }); }}
          style={({ pressed }) => ({ width: '47%', flexGrow: 1, minWidth: 0, borderRadius: radius.large, borderCurve: 'continuous',
            backgroundColor: index === 0 ? bg : colors.surface, borderWidth: 1, borderColor: index === 0 ? bg : colors.line,
            padding: compact ? 16 : 20, minHeight: 172, justifyContent: 'space-between', gap: 18, opacity: pressed ? 0.7 : 1 })}>
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
            <View style={{ width: 44, height: 44, borderRadius: 15, backgroundColor: index === 0 ? colors.surface : bg, alignItems: 'center', justifyContent: 'center' }}><Icon name={check.icon} size={23} color={tint} /></View>
            <Icon name="arrow" size={17} color={colors.faint} />
          </View>
          <View style={{ gap: 4 }}><Label size={compact ? 16 : 17} weight="600">{check.title}</Label>
            <Label size={13} muted>{check.id === 'message' ? 'Dán nội dung hoặc chọn ảnh' : check.id === 'link' ? 'Địa chỉ web, ảnh mã QR' : check.id === 'job' ? 'Tin đăng, lời mời làm việc' : 'WAV, MP3 · Thử nghiệm'}</Label></View>
        </Pressable>;
      })}
    </View>
    <Pressable accessibilityRole="button" accessibilityLabel="Cẩm nang: Bảo vệ mã OTP" onPress={() => router.push({ pathname: '/article', params: { id: 'otp' } })}
      style={({ pressed }) => ({ borderRadius: radius.large, overflow: 'hidden', opacity: pressed ? 0.8 : 1 })}>
      <LinearGradient colors={isDark ? ['#2c2b26', '#272c3a'] : ['#fff7e4', '#fffdf7']} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }} style={{ padding: 20, gap: 12 }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}><Icon name="lock" size={18} color={isDark ? brand.amber : colors.orange} /><Label size={13} weight="600" style={{ color: colors.orange }}>GHI NHỚ</Label></View>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 16 }}><Label size={18} weight="600" style={{ flex: 1 }}>Mã OTP chỉ dành cho bạn.</Label><Icon name="next" size={16} color={colors.orange} /></View>
      </LinearGradient>
    </Pressable>
    <View style={{ gap: space.md }}>
      <Section title="Gần đây" action={results.length ? 'Xem tất cả' : undefined} onPress={() => router.push('/recent')} />
      {results.length ? <Panel style={{ padding: 0, overflow: 'hidden' }}>{results.slice(0, 3).map((item, index) => <RecentRow key={item.analysis.case_id} item={item} last={index === Math.min(results.length, 3) - 1} />)}</Panel>
        : <View style={{ flexDirection: 'row', gap: 14, paddingVertical: 12, alignItems: 'center' }}><Icon name="clock" size={25} color={colors.faint} />
          <View style={{ flex: 1, gap: 2 }}><Label size={15} weight="500">Chưa có lần kiểm tra nào</Label><Label size={14} muted>Kết quả trong phiên này sẽ hiện ở đây.</Label></View></View>}
    </View>
    <View style={{ flexDirection: 'row', gap: 7, alignItems: 'center', justifyContent: 'center', paddingTop: 4 }}><Icon name="eye" size={14} color={colors.faint} /><Label size={12} muted>Kết quả chỉ giữ trong phiên đang mở.</Label></View>
  </Screen>;
}
