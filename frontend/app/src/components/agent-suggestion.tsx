import { useEffect, useState } from 'react';
import { View } from 'react-native';
import { router } from 'expo-router';
import { Icon } from '@/components/icon';
import { Label } from '@/components/ui';
import { Card, PrimaryButton } from '@/components/defense-ui';
import { defense, isLiveCase, type Proposal } from '@/lib/defense';
import { useApp } from '@/state/app-state';

/** Server-proposed safe actions for a real result; nothing runs until the user approves. */
export function AgentSuggestion({ caseId, risk, mode }: { caseId: string; risk: string; mode: string }) {
  const { isDark } = useApp();
  const [items, setItems] = useState<Proposal[]>([]);
  const eligible = isLiveCase(caseId) && mode !== 'MOCK' && risk !== 'SAFE';
  useEffect(() => {
    if (!eligible) return;
    let alive = true;
    defense.createProposals({ case_id: caseId }).then(r => { if (alive) setItems(r.items); }).catch(() => { if (alive) setItems([]); });
    return () => { alive = false; };
  }, [eligible, caseId]);
  const pending = items.filter(p => p.status === 'PROPOSED');
  if (!eligible || pending.length === 0) return null;
  return <Card testID="app-agent-suggestion" style={{ gap: 12 }}>
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
      <View style={{ width: 36, height: 36, borderRadius: 10, borderCurve: 'continuous', alignItems: 'center', justifyContent: 'center', backgroundColor: isDark ? '#36251D' : '#FFF2E7' }}>
        <Icon name="lock" size={18} color={isDark ? '#FFB27D' : '#B4530A'} />
      </View>
      <View style={{ flex: 1, gap: 2 }}>
        <Label size={16} weight="600">Trợ lý an toàn đề xuất {pending.length} thao tác</Label>
        <Label size={13} muted>{pending.map(p => p.tool_label_vi).join(' · ')}</Label>
      </View>
    </View>
    <View style={{ flexDirection: 'row' }}><PrimaryButton testID="app-open-agents" title="Xem và duyệt" icon="next" onPress={() => router.push('/defense/agents' as never)} /></View>
  </Card>;
}
