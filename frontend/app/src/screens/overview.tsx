import { View } from 'react-native';
import { router } from 'expo-router';
import { Label, Row, Screen, Section } from '@/components/ui';
import { ModuleHeader } from '@/components/tab-stack';
import { RecentRow } from '@/components/recent-row';
import { useApp } from '@/state/app-state';
import { CHECKS } from '@/lib/analysis';
import { checkRoute } from '@/lib/routes';
import { radius, space } from '@/theme/tokens';

const transferArticle = { pathname: '/article', params: { id: 'transfer' } } as const;

export default function Overview() {
  const { colors, history } = useApp();
  const recent = history.slice(0, 2);

  return (
    <Screen testID="overview-screen">
      <ModuleHeader title="Kiểm tra" branded />

      <View style={{ backgroundColor: colors.grouped, borderRadius: radius.large, borderCurve: 'continuous', paddingHorizontal: space.lg }}>
        {CHECKS.map((item, index) => (
          <Row
            key={item.id}
            title={item.title}
            subtitle={item.detail}
            icon={item.icon}
            testID={`start-${item.id}`}
            last={index === CHECKS.length - 1}
            onPress={() => router.navigate(checkRoute(item.id))}
          />
        ))}
      </View>

      {recent.length > 0 && (
        <View style={{ gap: space.sm }}>
          <Section title="Gần đây" action="Xem tất cả" onPress={() => router.navigate('/recent')} />
          {recent.map((item, index) => <RecentRow key={item.analysis.case_id} item={item} last={index === recent.length - 1} />)}
        </View>
      )}

      <View style={{ gap: space.xs }}>
        <Label size={13} muted style={{ paddingHorizontal: space.lg }}>Hỗ trợ</Label>
        <View style={{ paddingHorizontal: space.lg }}>
          <Row title="Đã lỡ chuyển tiền?" icon="shield" onPress={() => router.push(transferArticle)} last />
        </View>
      </View>
    </Screen>
  );
}
