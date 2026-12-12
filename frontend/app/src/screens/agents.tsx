import { View } from 'react-native';
import { Button, Empty, Label, Row, Screen, Section } from '@/components/ui';
import { Group, PreviewNotice } from '@/components/workspace-ui';
import { Toggle } from '@/components/toggle';
import { useApp } from '@/state/app-state';
import { router } from 'expo-router';
export default function Agents() {
  const { agents, setAgents, approvals, resolveApproval, addLog } = useApp();
  const running = agents.some(row => row.running);
  return <Screen footer={false} testID="agents-screen"><PreviewNotice text="Agent, quyền công cụ và phê duyệt đều là mô phỏng. Các nút dưới đây không thực thi chuyển tiền, gửi email hoặc truy cập dữ liệu." />
    <Button title={running ? 'Tạm dừng tất cả' : 'Bật lại tất cả'} secondary onPress={() => {
      setAgents(all => all.map(row => ({ ...row, running: !running }))); addLog({ severity: 'medium', event: `${running ? 'Tạm dừng' : 'Bật lại'} tất cả agent mô phỏng`, source: 'Quản trị', action: 'Cập nhật trong phiên' });
    }} /><Section title={`Chờ phê duyệt (${approvals.length})`} />
    {!approvals.length && <Empty title="Không có hành động chờ duyệt" detail="Các quyết định mô phỏng đã được ghi vào nhật ký." />}
    {approvals.map(row => <Group key={row.id}><Label size={18} weight="600">{row.action}</Label><Label size={14} muted>{row.agent}</Label><Label size={15}>{row.reason}</Label>
      <View style={{ flexDirection: 'row', gap: 8 }}><Button title={`Từ chối ${row.agent}`} secondary onPress={() => resolveApproval(row.id, false)} style={{ flex: 1 }} />
        <Button title={`Phê duyệt ${row.agent}`} onPress={() => resolveApproval(row.id, true)} style={{ flex: 1 }} /></View></Group>)}
    <Section title="Agent và quyền công cụ" />{agents.map(agent => <Group key={agent.id}><Toggle label={agent.name} value={agent.running} onChange={running => setAgents(all => all.map(row => row.id === agent.id ? { ...row, running } : row))} />
      <Label size={13} muted>{agent.running ? 'Đang bật trong mô phỏng' : 'Đã tạm dừng'}</Label>
      {agent.tools.map(tool => <View key={tool.id} style={{ gap: 4 }}><Toggle label={`${tool.label} · ${agent.name}`} value={tool.on} disabled={!agent.running}
        onChange={on => setAgents(all => all.map(row => row.id === agent.id ? { ...row, tools: row.tools.map(item => item.id === tool.id ? { ...item, on } : item) } : row))} />
        {tool.approval && <Label size={12} muted>Cần phê duyệt trước khi thực thi trong thiết kế này</Label>}</View>)}
    </Group>)}
    <Row title="Mở nhật ký bảo mật" icon="file" onPress={() => router.push('/logs')} last />
  </Screen>;
}
