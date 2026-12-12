import { useState } from 'react';
import { View } from 'react-native';
import { router } from 'expo-router';
import { Button, Empty, IconButton, Label, Row, Screen, Section } from '@/components/ui';
import { Group, PreviewNotice } from '@/components/workspace-ui';
import { Toggle } from '@/components/toggle';
import { useApp } from '@/state/app-state';
export default function Contacts() {
  const { contacts, updateContact, removeContact, share, setShare } = useApp();
  const [removing, setRemoving] = useState<string | null>(null);
  return <Screen footer={false} testID="contacts-screen"><PreviewNotice text="Danh sách mẫu và người thân bạn thêm chỉ nằm trong phiên. Chưa gửi lời mời, SMS hay cảnh báo tự động." />
    <Button title="Thêm người thân" icon="plus" onPress={() => router.push('/contact-edit')} />
    <Section title="Danh sách" />{!contacts.length && <Empty title="Chưa có người thân" detail="Thêm người bạn muốn chia sẻ kết quả." />}
    {contacts.map(contact => <Group key={contact.id}><View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}><View style={{ flex: 1, gap: 4 }}><Label size={18} weight="600">{contact.name}</Label>
      <Label size={14} muted>{contact.relation} · {contact.phone}</Label><Label size={12} muted>{contact.id.startsWith('local') ? 'Chỉ trong phiên' : 'Dữ liệu mẫu'}</Label></View>
      <IconButton name="trash" label={`Xóa ${contact.name}`} onPress={() => setRemoving(contact.id)} /></View>
      {contact.status === 'accepted' && <Toggle label={`Chia sẻ với ${contact.name}`} value={contact.alerts} onChange={alerts => updateContact(contact.id, { alerts })} />}
      {contact.status === 'pending' && <Label size={13} muted>Chưa có xác nhận từ người nhận.</Label>}
      {removing === contact.id && <View style={{ gap: 8 }}><Label size={15}>Xóa người này khỏi danh sách?</Label><Button title="Xác nhận xóa" secondary onPress={() => { removeContact(contact.id); setRemoving(null); }} /><Button title="Giữ lại" secondary onPress={() => setRemoving(null)} /></View>}
    </Group>)}
    <Section title="Lựa chọn chia sẻ" /><Group>{([['highRisk', 'Khi có nguy cơ cao'], ['moneyRequest', 'Khi bị yêu cầu chuyển tiền'], ['labelsOnly', 'Chỉ nhãn và lời khuyên']] as const).map(([key, label]) =>
      <Toggle key={key} label={label} value={share[key]} onChange={value => setShare(all => ({ ...all, [key]: value }))} />)}</Group>
    <Row title="Mở lịch sử để chia sẻ kết quả" subtitle="Bạn chủ động chọn người nhận ở màn chia sẻ" icon="share" onPress={() => router.push('/recent')} last />
  </Screen>;
}
