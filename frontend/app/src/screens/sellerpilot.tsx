import { useApp } from '@/state/app-state';
import { AppShell } from '@/sellerpilot/source/app/AppShell';
import { ThemeProvider } from '@/sellerpilot/source/theme/ThemeProvider';
import { LivePreferencesProvider } from '@/sellerpilot/source/features/assistant/live/preferences';

export default function SellerPilotLayout() {
  const { isDark, setTheme } = useApp();
  return <ThemeProvider darkMode={isDark}>
    <LivePreferencesProvider>
      <AppShell darkMode={isDark} onDarkModeChange={value => setTheme(value ? 'dark' : 'light')} />
    </LivePreferencesProvider>
  </ThemeProvider>;
}
