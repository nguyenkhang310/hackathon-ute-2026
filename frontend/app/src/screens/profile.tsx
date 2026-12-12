import { useState } from 'react';
import { router } from 'expo-router';
import { Button, Note, Screen } from '@/components/ui';
import { Field } from '@/components/workspace-ui';
import { useApp } from '@/state/app-state';
export default function Profile() {
  const { profile, setProfile, notify } = useApp(); const [draft, setDraft] = useState(profile);
  const validEmail = !draft.email || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(draft.email);
  return <Screen footer={false} testID="profile-screen"><Field label="Tên hiển thị" value={draft.name} onChange={name => setDraft({ ...draft, name })} maxLength={80} />
    <Field label="Email" value={draft.email} onChange={email => setDraft({ ...draft, email })} keyboardType="email-address" maxLength={160} />
    <Note text="Hồ sơ chỉ dùng để hiển thị trong phiên này, chưa tạo tài khoản máy chủ." />
    <Button title="Lưu hồ sơ" disabled={!draft.name.trim() || !validEmail} onPress={() => { setProfile({ ...draft, name: draft.name.trim(), email: draft.email.trim() }); notify('Đã cập nhật hồ sơ trong phiên.'); router.back(); }} />
  </Screen>;
}
