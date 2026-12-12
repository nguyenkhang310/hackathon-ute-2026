import { TabStack } from '@/components/tab-stack';

export const unstable_settings = { anchor: 'index' };

export default function Layout() {
  return <TabStack title="Tổng quan" route="index" branded />;
}
