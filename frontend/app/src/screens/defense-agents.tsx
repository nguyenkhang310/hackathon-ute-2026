import { useState } from 'react';
import { View } from 'react-native';
import { router } from 'expo-router';
import * as Clipboard from 'expo-clipboard';
import { Label, Screen, Section } from '@/components/ui';
import { Card, Chip, PrimaryButton, StateView, useRemote, type Tone } from '@/components/defense-ui';
import { DefenseError, ORIGIN_LABEL, defense, type Proposal } from '@/lib/defense';
import { useApp } from '@/state/app-state';

const STATUS: Record<Proposal['status'], [string, Tone]> = {
  PROPOSED: ['Chờ duyệt', 'warn'], APPROVED: ['Đã duyệt', 'safe'], REJECTED: ['Đã từ chối', 'neutral'], EXPIRED: ['Hết hạn', 'neutral'],
};
const RISK: Record<string, string> = { DANGEROUS: 'Nguy hiểm', SUSPICIOUS: 'Đáng ngờ', UNKNOWN: 'Chưa rõ', SAFE: 'An toàn' };
const FIXTURES = [
  { id: 'fixture-otp-bank', label: 'Mẫu: đòi OTP' },
  { id: 'fixture-job-deposit', label: 'Mẫu: tuyển dụng nạp tiền' },
];
const minutesLeft = (iso: string) => Math.max(0, Math.ceil((Date.parse(iso) - Date.now()) / 60000));

function ProposalCard({ p, busy, onDecide }: { p: Proposal; busy: boolean; onDecide?: (p: Proposal, d: 'APPROVE' | 'REJECT') => void }) {
  const { colors, isDark, notify } = useApp();
  const [label, tone] = STATUS[p.status];
  const draft = p.result?.draft_vi ?? p.preview.body_vi;
  return <Card testID="app-proposal">
    <View style={{ gap: 6 }}>
      <Label size={17} weight="600">{p.tool_label_vi}</Label>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}><Chip label={label} tone={tone} /><Chip label={ORIGIN_LABEL[p.data_origin]} /></View>
      <Label size={13} muted>{RISK[p.rationale.risk_level] ?? p.rationale.risk_level}{p.status === 'PROPOSED' ? ` · hết hạn sau ${minutesLeft(p.expires_at)} phút` : ''}</Label>
    </View>
    <Label size={14} style={{ color: isDark ? '#FFB27D' : '#9A4310' }}>{p.consequences_vi}</Label>
    <View style={{ borderRadius: 14, borderCurve: 'continuous', backgroundColor: isDark ? '#15161A' : '#F8F9FA', padding: 13, gap: 6 }}>
      <Label size={13} weight="600" muted>{p.preview.title_vi}</Label>
      {p.preview.items_vi.map(item => <View key={item} style={{ flexDirection: 'row', gap: 8 }}><Label size={15} muted>•</Label><Label size={15} style={{ flex: 1 }}>{item}</Label></View>)}
      {draft && <Label size={15} selectable>{draft}</Label>}
    </View>
    {p.result && <Label size={14} style={{ color: isDark ? '#7CC4F5' : '#075985' }}>{p.result.draft_vi ? 'Bản nháp đã sẵn sàng để sao chép.' : 'Đã mở danh sách kiểm tra.'}</Label>}
    <View style={{ flexDirection: 'row', gap: 10 }}>
      {onDecide && p.status === 'PROPOSED' ? <>
        <PrimaryButton testID="app-reject" title="Từ chối" tone="quiet" disabled={busy} onPress={() => onDecide(p, 'REJECT')} />
        <PrimaryButton testID="app-approve" title="Phê duyệt" icon="check" disabled={busy} onPress={() => onDecide(p, 'APPROVE')} />
      </> : <>
        {p.result?.draft_vi && <PrimaryButton title="Sao chép" icon="copy" tone="quiet" onPress={() => { void Clipboard.setStringAsync(p.result!.draft_vi!).then(() => notify('Đã sao chép bản nháp.')); }} />}
        <PrimaryButton title="Nhật ký" icon="file" tone="quiet" onPress={() => router.push({ pathname: '/defense/logs' as never, params: { correlation: p.correlation_id } })} />
      </>}
    </View>
    {p.status === 'PROPOSED' && <Label size={13} style={{ color: colors.secondary, textAlign: 'center' }} >Chỉ thực hiện khi bạn duyệt</Label>}
  </Card>;
}

export default function DefenseAgents() {
  const { notify } = useApp();
  const list = useRemote(() => defense.proposals());
  const [busy, setBusy] = useState(false);
  const all = list.data?.items ?? [];
  const pending = all.filter(p => p.status === 'PROPOSED');
  const done = all.filter(p => p.status !== 'PROPOSED').slice(0, 8);

  async function run(action: () => Promise<string>) {
    setBusy(true);
    try { notify(await action()); }
    catch (e) { notify(e instanceof DefenseError ? e.messageVi : 'Chưa thực hiện được.'); }
    finally { setBusy(false); void list.reload(); }
  }
  const decide = (p: Proposal, d: 'APPROVE' | 'REJECT') => void run(async () => {
    const r = await defense.decide(p.id, d);
    return r.replayed ? 'Quyết định đã được ghi trước đó.' : d === 'APPROVE' ? 'Đã phê duyệt.' : 'Đã từ chối.';
  });

  return <Screen testID="defense-agents">
    {!list.data ? <StateView loading={list.loading} error={list.error} onRetry={() => void list.reload()} /> : <>
      <Section title={pending.length ? `Chờ phê duyệt (${pending.length})` : 'Chờ phê duyệt'} />
      {pending.length === 0 ? <Card style={{ alignItems: 'center', paddingVertical: 26 }}><Label size={16} weight="600">Không có thao tác chờ duyệt</Label></Card>
        : pending.map(p => <ProposalCard key={p.id} p={p} busy={busy} onDecide={decide} />)}
    </>}

    <Section title="Tạo đề xuất mẫu" />
    <View style={{ flexDirection: 'row', gap: 10 }}>
      {FIXTURES.map(f => <PrimaryButton key={f.id} title={f.label} icon="plus" tone="quiet" disabled={busy} onPress={() => void run(async () => {
        const r = await defense.createProposals({ fixture_id: f.id });
        return r.items.length ? `Agent đề xuất ${r.items.length} thao tác.` : 'Không cần thao tác thêm.';
      })} />)}
    </View>

    {done.length > 0 && <><Section title="Đã xử lý" />{done.map(p => <ProposalCard key={p.id} p={p} busy={busy} />)}</>}

    <Section title="Công cụ" />
    <Card style={{ gap: 10 }}>
      {['Hiện danh sách kiểm tra an toàn', 'Soạn tin nhờ người thân kiểm tra'].map(t => <View key={t} style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}><Label size={15} style={{ flex: 1 }}>{t}</Label><Chip label="Cần duyệt" icon="lock" /></View>)}
      <View style={{ height: 1, backgroundColor: '#F0F1F3' }} />
      {['Gửi tin Zalo/Telegram', 'Gọi URL bất kỳ', 'Chuyển tiền', 'Xóa dữ liệu'].map(t => <View key={t} style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}><Label size={15} style={{ flex: 1 }}>{t}</Label><Chip label="Luôn chặn" tone="danger" /></View>)}
    </Card>
  </Screen>;
}
