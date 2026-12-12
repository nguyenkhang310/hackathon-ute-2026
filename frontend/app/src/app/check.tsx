import { Redirect, useLocalSearchParams } from 'expo-router';
import { checkRoute } from '@/lib/routes';
export default function LegacyCheck() {
  const { kind } = useLocalSearchParams<{ kind?: string }>();
  return <Redirect href={checkRoute(kind)} />;
}
