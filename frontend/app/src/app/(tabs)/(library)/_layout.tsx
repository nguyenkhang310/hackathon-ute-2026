import { TabStack } from '@/components/tab-stack';
import { Stack } from 'expo-router';

export const unstable_settings = { anchor: 'library' };

export default function Layout() {
  return <TabStack title="Thư viện" route="library" branded>
    <Stack.Screen name="guide" options={{ title: 'Cẩm nang' }} />
  </TabStack>;
}
