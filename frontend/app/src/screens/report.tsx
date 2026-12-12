import { useState } from 'react';
import { router, useLocalSearchParams } from 'expo-router';
import { Button, Screen } from '@/components/ui';
import { Field, PreviewNotice, Select } from '@/components/workspace-ui';
import { Toggle } from '@/components/toggle';
import { useApp } from '@/state/app-state';
import { REPORT_TYPES } from '@/lib/workspace';
import type { ReportDraft, ReportType } from '@/lib/workspace-models';
export default function Report() {
  const { entity } = useLocalSearchParams<{ entity?: string }>();
  const { addReport, notify } = useApp();
  const [draft, setDraft] = useState<ReportDraft>({ title: '', entity: typeof entity === 'string' ? entity.slice(0, 200) : '', detail: '', type: 'message', anonymous: true });
  return <Screen footer={false} testID="report-screen"><PreviewNotice text="Bản báo cáo được lưu trong phiên này. Chưa có dịch vụ tiếp nhận hoặc kiểm duyệt cộng đồng." />
    <Select label="Loại báo cáo" value={draft.type} onChange={(type: ReportType) => setDraft({ ...draft, type })} options={REPORT_TYPES} />
    <Field label="Tiêu đề" value={draft.title} onChange={title => setDraft({ ...draft, title })} maxLength={160} />
    <Field label="Đối tượng liên quan" value={draft.entity} onChange={entity => setDraft({ ...draft, entity })} placeholder="Tên miền, số điện thoại hoặc tài khoản" maxLength={200} />
    <Field label="Chi tiết" value={draft.detail} onChange={detail => setDraft({ ...draft, detail })} multiline placeholder="Không ghi mật khẩu hoặc mã OTP" maxLength={2000} />
    <Toggle label="Ẩn danh trong bản báo cáo" value={draft.anonymous} onChange={anonymous => setDraft({ ...draft, anonymous })} />
    <Button title="Lưu báo cáo trong phiên" disabled={!draft.title.trim()} onPress={() => { addReport(draft); notify('Đã lưu bản báo cáo trong phiên.'); router.back(); }} />
  </Screen>;
}
