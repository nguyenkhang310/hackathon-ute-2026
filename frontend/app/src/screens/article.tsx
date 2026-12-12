import { Linking, Pressable, View } from 'react-native';
import { Stack, router, useLocalSearchParams } from 'expo-router';
import { Icon } from '@/components/icon';
import { BrandRule, Button, Disclosure, Empty, Label, Note, Screen } from '@/components/ui';
import { ARTICLES, sourcesForArticle } from '@/lib/guide-data';
import { useApp } from '@/state/app-state';

export default function Article() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { colors, notify } = useApp();
  const article = ARTICLES.find(item => item.id === id);
  if (!article) return <Screen footer={false}><Empty title="Không tìm thấy bài viết" detail="Quay lại cẩm nang để chọn chủ đề." icon="guide"><Button title="Mở cẩm nang" onPress={() => router.replace('/guide')} /></Empty></Screen>;
  return <Screen footer={false} testID="article-screen">
    <Stack.Screen options={{ title: 'Cẩm nang' }} />
    <View style={{ gap: 18, paddingTop: 10 }}><View style={{ width: 64, height: 64, borderRadius: 22, backgroundColor: colors[`${article.color}Bg`], alignItems: 'center', justifyContent: 'center' }}><Icon name={article.icon} size={30} color={colors[article.color]} /></View>
      <Label size={31} weight="700">{article.title}</Label><Label size={17} muted selectable>{article.lead}</Label><BrandRule />
    </View>
    {article.steps.map((step, index) => <View key={step.title} style={{ flexDirection: 'row', gap: 15, alignItems: 'flex-start' }}>
      <View style={{ width: 29, height: 29, borderRadius: 10, backgroundColor: colors.raised, alignItems: 'center', justifyContent: 'center', marginTop: 2 }}><Label size={14} weight="600">{index + 1}</Label></View>
      <View style={{ gap: 7, flex: 1 }}><Label size={19} weight="600">{step.title}</Label><Label size={16} selectable muted>{step.body}</Label></View>
    </View>)}
    <View style={{ backgroundColor: colors[`${article.color}Bg`], padding: 18, borderRadius: 18 }}><Note text={article.takeaway} /></View>
    {article.id !== 'privacy' && <Disclosure title="Nguồn tham khảo">
      <Label size={13} muted>Tài liệu phòng tránh chung, không xác minh từng trường hợp.</Label>
      {sourcesForArticle(article.id).map(source => <Pressable key={source.url} accessibilityRole="link" onPress={() => { void Linking.openURL(source.url).catch(() => notify('Chưa mở được nguồn tham khảo.')); }}
        style={{ minHeight: 48, justifyContent: 'center', gap: 2, paddingVertical: 4 }}><Label size={14} weight="500" style={{ color: colors.blue }}>{source.publisher}</Label><Label size={13} muted>{source.title}</Label></Pressable>)}
    </Disclosure>}
    <Button title="Kiểm tra nội dung" icon="check" onPress={() => router.navigate('/check')} />
  </Screen>;
}
