import { View } from 'react-native';
import { router } from 'expo-router';
import { ModuleHeader } from '@/components/tab-stack';
import { Row, Screen, Section } from '@/components/ui';
import { useApp } from '@/state/app-state';

export default function Library() {
  const { history, showSamples } = useApp();
  return <Screen testID="library-screen" style={{ gap: 16 }}><ModuleHeader title="Thư viện" branded />
    <View><Section title="Quản lý an toàn" /><Row title="Lịch sử phân tích" subtitle={`${history.length} kết quả ${showSamples ? 'mẫu' : 'trong phiên'}`} icon="clock" onPress={() => router.push('/recent')} />
      <Row title="ScamGraph" subtitle="Tra cứu các mối liên hệ mẫu" icon="graph" onPress={() => router.push('/graph')} />
      <Row title="Người thân tin cậy" subtitle="Quản lý danh sách và chia sẻ" icon="people" onPress={() => router.push('/contacts')} last /></View>
    <View><Section title="AI Defense" /><Row title="LLM Gateway" subtitle="Lưu lượng và chính sách · bản xem trước" icon="shield" onPress={() => router.push('/gateway')} />
      <Row title="AI Agent Security" subtitle="Quyền công cụ và phê duyệt · bản xem trước" icon="lock" onPress={() => router.push('/agents')} />
      <Row title="Security Logs" subtitle="Tra cứu và xuất nhật ký mẫu" icon="file" onPress={() => router.push('/logs')} last /></View>
    <View><Section title="Cá nhân" /><Row title="Hướng dẫn sử dụng" icon="guide" onPress={() => router.push('/guide')} />
      <Row title="Hồ sơ & cài đặt" icon="settings" onPress={() => router.push('/settings')} last /></View>
  </Screen>;
}
