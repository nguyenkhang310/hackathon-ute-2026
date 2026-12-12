import { useState } from 'react';
import { Platform, View } from 'react-native';
import { File, Paths } from 'expo-file-system';
import * as Sharing from 'expo-sharing';
import { Button, Empty, Label, Screen } from '@/components/ui';
import { PreviewNotice, Search, Select } from '@/components/workspace-ui';
import { useApp } from '@/state/app-state';
import { fold, logsCsv, when } from '@/lib/workspace';
export default function Logs() {
  const { logs, colors, notify } = useApp(); const [query, setQuery] = useState(''); const [severity, setSeverity] = useState('all'); const [exporting, setExporting] = useState(false);
  const rows = logs.filter(row => (severity === 'all' || row.severity === severity) && fold(`${row.event} ${row.source} ${row.action}`).includes(fold(query)));
  async function exportRows() {
    if (exporting) return; setExporting(true);
    let file: File | undefined;
    try {
      const csv = logsCsv(rows);
      if (Platform.OS === 'web') {
        const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
        const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'sentinal-security-logs.csv'; anchor.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      } else {
        if (!await Sharing.isAvailableAsync()) { notify('Thiết bị chưa hỗ trợ chia sẻ tệp.'); return; }
        file = new File(Paths.cache, `sentinal-logs-${Date.now()}.csv`); file.write(csv);
        await Sharing.shareAsync(file.uri, { mimeType: 'text/csv', UTI: 'public.comma-separated-values-text', dialogTitle: 'Xuất Security Logs' });
      }
    } catch { notify('Chưa xuất được nhật ký. Hãy thử lại.'); }
    finally { if (file?.exists) file.delete(); setExporting(false); }
  }
  return <Screen footer={false} testID="logs-screen"><PreviewNotice text="Nhật ký mẫu và các thao tác mô phỏng trong phiên. Chưa thu thập nhật ký máy chủ." />
    <Search label="Tìm nhật ký" value={query} onChange={setQuery} /><Select label="Mức độ nhật ký" value={severity} onChange={setSeverity} options={[{ value: 'all', label: 'Mọi mức độ' }, { value: 'high', label: 'Cao' }, { value: 'medium', label: 'Trung bình' }, { value: 'low', label: 'Thấp' }]} />
    <Button title="Xuất CSV" icon="share" disabled={!rows.length} loading={exporting} onPress={exportRows} />
    {!rows.length && <Empty title="Không có sự kiện phù hợp" detail="Thử từ khóa hoặc mức độ khác." />}
    {rows.map(row => <View key={row.id} style={{ gap: 7, borderBottomWidth: 0.5, borderBottomColor: colors.line, paddingBottom: 18 }}>
      <Label size={12} muted>{when(row.createdAt)} · {({ high: 'Cao', medium: 'Trung bình', low: 'Thấp' })[row.severity]}</Label>
      <Label size={17} weight="500">{row.event}</Label><Label size={14} muted>{row.source} · {row.action}</Label>
    </View>)}
  </Screen>;
}
