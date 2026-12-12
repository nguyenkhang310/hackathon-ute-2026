import { router } from 'expo-router';
import { Button, Empty, Screen } from '@/components/ui';
export default function NotFound() { return <Screen><Empty title="Không tìm thấy trang" detail="Quay về trang chủ để tiếp tục." icon="search"><Button title="Về trang chủ" onPress={() => router.replace('/')} /></Empty></Screen>; }
