import { View } from 'react-native';
import { router } from 'expo-router';
import { ModuleHeader } from '@/components/tab-stack';
import { Group, Row, Screen, Section } from '@/components/ui';
import { space } from '@/theme/tokens';

export default function Library() {
  return <Screen testID="library-screen" style={{ gap: space.lg }}>
    <ModuleHeader title="Thư viện" branded />
    <Group>
      <Section title="Cẩm nang an toàn" />
      <View>
        <Row title="Dấu hiệu lừa đảo" subtitle="Tin nhắn, liên kết và tuyển dụng" icon="guide" onPress={() => router.push('/guide')} />
        <Row title="Đã lỡ chuyển tiền?" icon="shield" onPress={() => router.push({ pathname: '/article', params: { id: 'transfer' } })} last />
      </View>
    </Group>
    <Group>
      <Section title="Ứng dụng" />
      <View>
        <Row title="Lịch sử phân tích" icon="clock" onPress={() => router.navigate('/recent')} />
        <Row title="Cài đặt" subtitle="Giao diện và dữ liệu trong phiên" icon="settings" onPress={() => router.push('/settings')} last />
      </View>
    </Group>
  </Screen>;
}
