import { createContext, use, useCallback, useEffect, useRef, useState, type PropsWithChildren } from 'react';
import { AccessibilityInfo, Platform, useColorScheme } from 'react-native';
import * as Haptics from 'expo-haptics';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { dark, light } from '@/theme/tokens';
import type { Analysis, CheckKind } from '@/lib/analysis';

export type RecentResult = { analysis: Analysis; kind: CheckKind; createdAt: number };
type ThemeMode = 'system' | 'light' | 'dark';
function useAppValue() {
  const systemTheme = useColorScheme();
  const [theme, setTheme] = useState<ThemeMode>('system');
  const isDark = theme === 'dark' || (theme === 'system' && systemTheme === 'dark');
  const colors = isDark ? dark : light;
  const [reduceMotion, setReduceMotion] = useState(false);
  const [reduceTransparency, setReduceTransparency] = useState(false);
  const [haptics, setHaptics] = useState(true);
  const [ready, setReady] = useState(false);
  const [results, setResults] = useState<RecentResult[]>([]);
  const [notice, setNotice] = useState('');
  const noticeTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    let mounted = true;
    AsyncStorage.getItem('sentinal.preferences.v1').then(raw => {
      if (!mounted || !raw) return;
      const saved: unknown = JSON.parse(raw);
      if (!saved || typeof saved !== 'object') return;
      const value = saved as Record<string, unknown>;
      if (value.theme === 'system' || value.theme === 'light' || value.theme === 'dark') setTheme(value.theme);
      if (typeof value.haptics === 'boolean') setHaptics(value.haptics);
    }).catch(() => {}).finally(() => { if (mounted) setReady(true); });
    return () => { mounted = false; };
  }, []);
  useEffect(() => {
    if (ready) void AsyncStorage.setItem('sentinal.preferences.v1', JSON.stringify({ theme, haptics })).catch(() => {});
  }, [ready, theme, haptics]);
  useEffect(() => {
    let mounted = true;
    AccessibilityInfo.isReduceMotionEnabled().then(value => { if (mounted) setReduceMotion(value); });
    const motion = AccessibilityInfo.addEventListener('reduceMotionChanged', setReduceMotion);
    let transparency: ReturnType<typeof AccessibilityInfo.addEventListener> | undefined;
    if (Platform.OS === 'ios') {
      AccessibilityInfo.isReduceTransparencyEnabled().then(value => { if (mounted) setReduceTransparency(value); });
      transparency = AccessibilityInfo.addEventListener('reduceTransparencyChanged', setReduceTransparency);
    }
    return () => { mounted = false; motion.remove(); transparency?.remove(); if (noticeTimer.current) clearTimeout(noticeTimer.current); };
  }, []);
  const notify = useCallback((text: string) => {
    if (noticeTimer.current) clearTimeout(noticeTimer.current);
    setNotice(text);
    noticeTimer.current = setTimeout(() => setNotice(''), 3500);
  }, []);
  const haptic = useCallback(() => {
    if (haptics && Platform.OS === 'ios') void Haptics.selectionAsync().catch(() => {});
  }, [haptics]);
  const addResult = useCallback((analysis: Analysis, kind: CheckKind) => {
    setResults(previous => [{ analysis, kind, createdAt: Date.now() }, ...previous.filter(item => item.analysis.case_id !== analysis.case_id)].slice(0, 10));
  }, []);
  const clearResults = useCallback(() => setResults([]), []);
  return { ready, theme, setTheme, isDark, colors, reduceMotion, reduceTransparency, haptics, setHaptics,
    results, addResult, clearResults, notice, setNotice, notify, haptic };
}
const AppContext = createContext<ReturnType<typeof useAppValue> | null>(null);
export function AppProvider({ children }: PropsWithChildren) {
  const value = useAppValue();
  return <AppContext value={value}>{children}</AppContext>;
}
export function useApp() {
  const app = use(AppContext);
  if (!app) throw new Error('AppProvider is missing');
  return app;
}
