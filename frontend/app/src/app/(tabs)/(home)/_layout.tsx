import { TabStack } from '@/components/tab-stack';

export const unstable_settings = { anchor: 'overview' };

export default function Layout() {
  return <TabStack title="Tổng quan" route="overview" branded />;
}
