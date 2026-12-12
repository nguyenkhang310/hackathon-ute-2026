import { View } from 'react-native';
import { router } from 'expo-router';
import { Button, Empty, Label, Row, Screen } from '@/components/ui';
import { PreviewNotice } from '@/components/workspace-ui';
import { useApp } from '@/state/app-state';
import { PAGE_ROUTES, when } from '@/lib/workspace';
export default function Notifications() {
  const { notifications, readNotification } = useApp();
  return <Screen footer={false} testID="notifications-screen"><PreviewNotice text="Thông báo mẫu và thao tác trong phiên. Chưa bật push notification hoặc gửi email." />
    <Button title="Đánh dấu tất cả đã đọc" secondary disabled={!notifications.some(row => row.unread)} onPress={() => readNotification()} />
    {!notifications.length && <Empty title="Chưa có thông báo" detail="Các cập nhật trong phiên sẽ xuất hiện ở đây." />}
    <View>{notifications.map(row => <Row key={row.id} title={row.title} subtitle={when(row.createdAt)} icon={row.unread ? 'bell' : 'tick'}
      trailing={row.unread ? <Label size={12}>Mới</Label> : undefined} onPress={() => { readNotification(row.id); router.push(row.target.page === 'graph' ? { pathname: '/graph', params: { node: row.target.params?.graphFocus } } : PAGE_ROUTES[row.target.page]); }} />)}</View>
  </Screen>;
}
