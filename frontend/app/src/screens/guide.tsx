import { useState } from 'react';
import { Pressable, TextInput, View } from 'react-native';
import { router } from 'expo-router';
import { Icon } from '@/components/icon';
import { Empty, IconButton, Label, Panel, Row, Screen, Section } from '@/components/ui';
import { searchArticles } from '@/lib/guide-data';
import { useApp } from '@/state/app-state';
import { radius } from '@/theme/tokens';

export default function Guide() {
  const { colors } = useApp();
  const [query, setQuery] = useState('');
  const articles = searchArticles(query);
  return <Screen testID="guide-screen">
    <View style={{ gap: 6 }}><Label size={30} weight="700">Biết để phòng tránh</Label><Label size={15} muted>Nhận diện dấu hiệu. Chọn cách xử lý.</Label></View>
    <View style={{ minHeight: 54, borderRadius: radius.pill, backgroundColor: colors.surface, borderColor: colors.line, borderWidth: 1,
      flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16, gap: 10 }}>
      <Icon name="search" size={20} color={colors.faint} />
      <TextInput accessibilityLabel="Tìm trong cẩm nang" testID="guide-search" value={query} onChangeText={setQuery} placeholder="Tìm chủ đề" placeholderTextColor={colors.faint}
        returnKeyType="search" style={{ flex: 1, minWidth: 0, color: colors.text, fontSize: 16, paddingVertical: 15 }} />
      {!!query && <IconButton name="close" label="Xóa tìm kiếm" onPress={() => setQuery('')} />}
    </View>
    {!query.trim() && <Pressable accessibilityRole="button" onPress={() => router.push({ pathname: '/article', params: { id: 'transfer' } })}
      style={({ pressed }) => ({ padding: 22, gap: 12, borderRadius: radius.large, backgroundColor: colors.orangeBg, opacity: pressed ? 0.75 : 1 })}>
      <View style={{ flexDirection: 'row', gap: 9, alignItems: 'center' }}><Icon name="alert" color={colors.orange} size={19} /><Label size={13} weight="600" style={{ color: colors.orange }}>CẦN XỬ LÝ NGAY</Label></View>
      <Label size={22} weight="600">Đã lỡ chuyển tiền?</Label><Label size={15} style={{ color: colors.orange }}>Liên hệ ngân hàng. Lưu lại bằng chứng.</Label>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}><Label size={14} weight="600">Xem các bước cần làm</Label><Icon name="arrow" size={15} /></View>
    </Pressable>}
    <View style={{ gap: 12 }}><Section title={query.trim() ? `Kết quả tìm kiếm (${articles.length})` : 'Dấu hiệu thường gặp'} />
      {articles.length ? <Panel style={{ padding: 0, gap: 0, overflow: 'hidden' }}>{articles.map((article, index) => <Row key={article.id} title={article.title} subtitle={article.detail}
        icon={article.icon} color={colors[article.color]} last={index === articles.length - 1} onPress={() => router.push({ pathname: '/article', params: { id: article.id } })} />)}</Panel>
        : <Empty icon="search" title="Chưa tìm thấy chủ đề" detail="Thử từ khóa khác như OTP, liên kết hoặc việc làm." />}
    </View>
  </Screen>;
}
