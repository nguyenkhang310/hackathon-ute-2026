import { View } from 'react-native';
import { router } from 'expo-router';
import { ModuleHeader } from '@/components/tab-stack';
import { Group, Row, Screen } from '@/components/ui';
import { CHECKS } from '@/lib/analysis';
import { checkRoute } from '@/lib/routes';
import { space } from '@/theme/tokens';

export default function Scan() {
  return <Screen testID="scan-screen" style={{ gap: space.lg }}>
    <ModuleHeader title="Kiểm tra" branded />
    <Group><View>{CHECKS.map((item, index) => <Row key={item.id} title={item.title}
      subtitle={item.detail} icon={item.icon} testID={`start-${item.id}`}
      last={index === CHECKS.length - 1} onPress={() => router.navigate(checkRoute(item.id))} />)}</View></Group>
  </Screen>;
}
