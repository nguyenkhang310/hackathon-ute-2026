import { TabStack } from '@/components/tab-stack';

export const unstable_settings = { anchor: 'scan' };

export default function Layout() {
  return <TabStack title="Kiểm tra" route="scan" branded />;
}
