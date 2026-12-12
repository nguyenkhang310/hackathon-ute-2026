import { useEffect, useState } from 'react';
import { Pressable, View } from 'react-native';
import { useLocalSearchParams } from 'expo-router';
import { Label, Screen } from '@/components/ui';
import { Card, Chip, Pills, StateView, clock, useRemote, type Tone } from '@/components/defense-ui';
import { EVENT_LABEL, ORIGIN_LABEL, REASON_LABEL, STATUS_LABEL, defense, type SecurityEvent } from '@/lib/defense';
import { useApp } from '@/state/app-state';

type Source = 'all' | 'LLM_GATEWAY' | 'AI_AGENT';
const SEVERITY: Record<SecurityEvent['severity'], [string, Tone]> = { high: ['Cao', 'danger'], medium: ['Trung bình', 'warn'], low: ['Thấp', 'neutral'] };
const DENY: Record<string, string> = {
  PROPOSAL_NOT_FOUND: 'không tìm thấy đề xuất', PROPOSAL_EXPIRED: 'đề xuất đã hết hạn',
  PROPOSAL_ALREADY_DECIDED: 'đã quyết định trước đó', TOOL_NOT_ALLOWED: 'công cụ không được phép', CASE_CHANGED: 'kết quả gốc đã thay đổi',
};
const detail = (e: SecurityEvent) => [
  ...e.reasons.map(r => REASON_LABEL[r] ?? r), e.error_code ?? '', e.deny_reason ? DENY[e.deny_reason] ?? e.deny_reason : '',
].filter(Boolean).join(' · ');

export default function DefenseLogs() {
  const { isDark } = useApp();
  const params = useLocalSearchParams<{ correlation?: string }>();
  const [source, setSource] = useState<Source>('all');
  // A tapped row or "Bỏ lọc" overrides the filter that arrived with the route.
  const [override, setCorrelation] = useState<string | null>(null);
  const correlation = override ?? params.correlation ?? '';
  const remote = useRemote(() => defense.events({ source: source === 'all' ? undefined : source, correlation_id: correlation || undefined }));
  useEffect(() => { void remote.reload(); }, [source, correlation]); // eslint-disable-line react-hooks/exhaustive-deps
  const rows = remote.data?.items ?? [];

  return <Screen testID="defense-logs">
    <Pills label="Nguồn" value={source} onChange={setSource} options={[{ value: 'all', label: 'Tất cả' }, { value: 'LLM_GATEWAY', label: 'Gateway' }, { value: 'AI_AGENT', label: 'Agent' }]} />
    {!!correlation && <Pressable accessibilityRole="button" accessibilityLabel="Bỏ lọc theo mã liên kết" onPress={() => setCorrelation('')}
      style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
      <Label size={14} muted lines={1} style={{ flexShrink: 1 }}>Mã liên kết {correlation.slice(0, 13)}…</Label>
      <Label size={14} weight="600" style={{ color: isDark ? '#FFB27D' : '#B4530A' }}>Bỏ lọc</Label>
    </Pressable>}
    {!remote.data ? <StateView loading={remote.loading} error={remote.error} onRetry={() => void remote.reload()} />
      : rows.length === 0 ? <Card style={{ alignItems: 'center', paddingVertical: 26 }}><Label size={16} weight="600">Chưa có sự kiện</Label></Card>
        : <Card style={{ paddingVertical: 4, gap: 0 }}>
          {rows.map((e, index) => {
            const [sev, tone] = SEVERITY[e.severity];
            const info = detail(e);
            return <Pressable key={e.id} testID="app-log-row" accessibilityRole="button" disabled={!e.correlation_id}
              accessibilityLabel={`${EVENT_LABEL[e.event_code] ?? e.summary_vi}, ${STATUS_LABEL[e.status] ?? e.status}`}
              onPress={() => e.correlation_id && setCorrelation(e.correlation_id)}
              style={({ pressed }) => ({ paddingVertical: 13, gap: 5, borderTopWidth: index ? 1 : 0, borderColor: isDark ? '#2C2C2E' : '#F0F1F3', opacity: pressed ? 0.6 : 1 })}>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                <Label size={15} weight="600" lines={2} style={{ flex: 1 }}>{EVENT_LABEL[e.event_code] ?? e.summary_vi}</Label>
                <Chip label={sev} tone={tone} />
              </View>
              <Label size={13} muted lines={3}>{[clock(e.occurred_at), e.source === 'LLM_GATEWAY' ? 'Gateway' : 'Agent', STATUS_LABEL[e.status] ?? e.status, info, ORIGIN_LABEL[e.data_origin]].filter(Boolean).join(' · ')}</Label>
            </Pressable>;
          })}
        </Card>}
    {remote.data && <Label size={12} muted style={{ textAlign: 'center' }}>{rows.length}/{remote.data.total_matched} sự kiện</Label>}
  </Screen>;
}
