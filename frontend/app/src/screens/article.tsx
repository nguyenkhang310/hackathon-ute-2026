import { Pressable, View } from 'react-native';
import { Stack, router, useLocalSearchParams } from 'expo-router';
import { Divider, Button, Disclosure, Empty, Label, Note, Screen } from '@/components/ui';
import { ARTICLES, sourcesForArticle } from '@/lib/guide-data';
import { openExternal } from '@/lib/open-external';
import { useApp } from '@/state/app-state';

export default function Article() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { colors, notify } = useApp();
  const article = ARTICLES.find(item => item.id === id);
  if (!article) return <Screen footer={false}><Empty title="Không tìm thấy bài viết" detail="Quay lại cẩm nang để chọn chủ đề." icon="guide"><Button title="Mở cẩm nang" onPress={() => router.replace('/guide')} /></Empty></Screen>;
  return <Screen footer={false} testID="article-screen">
    <Stack.Screen options={{ title: 'Cẩm nang' }} />
    <View style={{ gap: 18, paddingTop: 10 }}>
      <Label size={31} weight="700">{article.title}</Label><Label size={17} muted selectable>{article.lead}</Label><Divider />
    </View>
    {article.steps.map((step, index) => <View key={step.title} style={{ flexDirection: 'row', gap: 15, alignItems: 'flex-start' }}>
      <Label size={17} muted style={{ width: 22 }}>{index + 1}.</Label>
      <View style={{ gap: 7, flex: 1 }}><Label size={19} weight="600">{step.title}</Label><Label size={16} selectable muted>{step.body}</Label></View>
    </View>)}
    <Note text={article.takeaway} />
    {article.id !== 'privacy' && <Disclosure title="Nguồn tham khảo">
      <Label size={13} muted>Tài liệu phòng tránh chung, không xác minh từng trường hợp.</Label>
      {sourcesForArticle(article.id).map(source => <Pressable key={source.url} accessibilityRole="link" onPress={() => { openExternal(source.url).then(ok => { if (!ok) notify('Nguồn này không phải liên kết an toàn.'); }, () => notify('Chưa mở được nguồn tham khảo.')); }}
        style={{ minHeight: 48, justifyContent: 'center', gap: 2, paddingVertical: 4 }}><Label size={14} weight="500" style={{ color: colors.text }}>{source.publisher}</Label><Label size={13} muted>{source.title}</Label></Pressable>)}
    </Disclosure>}
    <Button title="Kiểm tra nội dung" icon="check" onPress={() => router.navigate('/check')} />
  </Screen>;
}
