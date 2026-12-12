import { useState } from 'react';
import { router } from 'expo-router';
import { Button, Note, Screen } from '@/components/ui';
import { Field, Select } from '@/components/workspace-ui';
import { useApp } from '@/state/app-state';
export default function ContactEdit() {
  const { addContact, notify } = useApp();
  const [name, setName] = useState(''); const [phone, setPhone] = useState(''); const [relation, setRelation] = useState('Cha mẹ');
  const digits = phone.replace(/\D/g, '');
  return <Screen footer={false} testID="contact-edit-screen"><Field label="Họ tên" value={name} onChange={setName} maxLength={80} />
    <Select label="Mối quan hệ" value={relation} onChange={setRelation} options={['Cha mẹ', 'Con', 'Vợ/chồng', 'Anh chị em', 'Khác'].map(value => ({ value, label: value }))} />
    <Field label="Số điện thoại" value={phone} onChange={setPhone} keyboardType="phone-pad" maxLength={20} />
    <Note text="Số điện thoại được che khi thêm. Chưa gửi lời mời tới người này." />
    <Button title="Thêm vào danh sách" disabled={!name.trim() || digits.length < 9 || digits.length > 15} onPress={() => { addContact(name, phone, relation); notify('Đã thêm vào danh sách trong phiên.'); router.back(); }} />
  </Screen>;
}
