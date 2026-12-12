import { router } from 'expo-router';
import { Panel, Row, Screen } from '@/components/ui';
export default function More() {
  return <Screen footer={false} testID="more-screen"><Panel style={{ gap: 0 }}>
    <Row title="Gần đây" icon="clock" onPress={() => router.replace('/recent')} />
    <Row title="Cẩm nang" icon="guide" onPress={() => router.replace('/guide')} />
    <Row title="Cài đặt" icon="settings" onPress={() => router.replace('/settings')} last />
  </Panel></Screen>;
}
