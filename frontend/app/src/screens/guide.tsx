import { useState } from 'react';
import { TextInput, View } from 'react-native';
import { router } from 'expo-router';
import { Icon } from '@/components/icon';
import { Empty, IconButton, Panel, Row, Screen, Section } from '@/components/ui';
import { searchArticles } from '@/lib/guide-data';
import { useApp } from '@/state/app-state';
import { radius } from '@/theme/tokens';
import { ModuleHeader } from '@/components/tab-stack';

export default function Guide() {
  const { colors } = useApp();
  const [query, setQuery] = useState('');
  const articles = searchArticles(query);
  return <Screen testID="guide-screen">
    <ModuleHeader title="Cẩm nang" backTo="/library" />
    <View style={{ minHeight: 48, borderRadius: radius.medium, backgroundColor: colors.raised,
      flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16, gap: 10 }}>
      <Icon name="search" size={20} color={colors.faint} />
      <TextInput accessibilityLabel="Tìm trong cẩm nang" testID="guide-search" value={query} onChangeText={setQuery} placeholder="Tìm chủ đề" placeholderTextColor={colors.faint}
        returnKeyType="search" style={{ flex: 1, minWidth: 0, color: colors.text, fontSize: 16, paddingVertical: 15 }} />
      {!!query && <IconButton name="close" label="Xóa tìm kiếm" onPress={() => setQuery('')} />}
    </View>
    {!query.trim() && <Row title="Đã lỡ chuyển tiền?" icon="alert" onPress={() => router.push({ pathname: '/article', params: { id: 'transfer' } })} />}
    <View style={{ gap: 12 }}><Section title={query.trim() ? `Kết quả tìm kiếm (${articles.length})` : 'Dấu hiệu thường gặp'} />
      {articles.length ? <Panel style={{ paddingVertical: 0, paddingHorizontal: 16, gap: 0, overflow: 'hidden' }}>{articles.map((article, index) => <Row key={article.id} title={article.title} subtitle={article.detail}
        icon={article.icon} last={index === articles.length - 1} onPress={() => router.push({ pathname: '/article', params: { id: article.id } })} />)}</Panel>
        : <Empty icon="search" title="Chưa tìm thấy chủ đề" detail="Thử từ khóa khác như OTP, liên kết hoặc việc làm." />}
    </View>
  </Screen>;
}
