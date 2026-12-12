import { View } from 'react-native';
import { router } from 'expo-router';
import { ModuleHeader } from '@/components/tab-stack';
import { Label, Row, Screen, Section } from '@/components/ui';
import { CHECKS } from '@/lib/analysis';
import { checkRoute } from '@/lib/routes';

export default function Scan() {
  return <Screen testID="scan-screen" style={{ gap: 16 }}><ModuleHeader title="Kiểm tra" branded />
    <View><Section title="Chọn nội dung" />{CHECKS.map((item, index) => <Row key={item.id} title={item.title} subtitle={item.detail}
      icon={item.icon} last={index === CHECKS.length - 1} onPress={() => router.navigate(checkRoute(item.id))} />)}</View>
    <Label size={14} muted>Nội dung được gửi khi bạn bấm Kiểm tra. Bản nháp được giữ riêng cho từng loại trong phiên này.</Label>
    <Row title="Lịch sử phân tích" icon="clock" onPress={() => router.push('/recent')} last />
    <Row title="Hướng dẫn sử dụng" icon="guide" onPress={() => router.push('/guide')} last />
  </Screen>;
}
