import { Host, Switch } from '@expo/ui';
import { useApp } from '@/state/app-state';

export function Toggle({ label, value, onChange, disabled = false }: { label: string; value: boolean; onChange: (value: boolean) => void; disabled?: boolean }) {
  const { isDark } = useApp();
  return <Host matchContents={{ vertical: true }} colorScheme={isDark ? 'dark' : 'light'} style={{ width: '100%', minHeight: 44, justifyContent: 'center' }}>
    <Switch label={label} value={value} onValueChange={onChange} disabled={disabled} />
  </Host>;
}
