import { useCallback, useEffect, useRef, useState, type PropsWithChildren } from 'react';
import { ActivityIndicator, Pressable, View, type StyleProp, type ViewStyle } from 'react-native';
import { useFocusEffect } from 'expo-router';
import { Icon, type IconName } from '@/components/icon';
import { Label } from '@/components/ui';
import { DefenseError, type Decision } from '@/lib/defense';
import { checkPalette } from '@/theme/tokens';
import { useApp } from '@/state/app-state';

/** Web-matched tones: danger/warn/safe/neutral chips like the web `chip` class. */
export function useTones() {
  const { isDark } = useApp();
  return isDark
    ? { danger: ['#FF8A80', '#3A1A18'], warn: ['#FFB27D', '#36251D'], safe: ['#7CC4F5', '#132A3A'], neutral: ['#C7C9CF', '#26282E'], navy: ['#C2D6EE', '#1B2433'] }
    : { danger: ['#B42318', '#FDECEB'], warn: ['#9A4310', '#FFF3EA'], safe: ['#075985', '#EBF5FD'], neutral: ['#444746', '#F1F3F4'], navy: ['#01072E', '#EEF0F6'] };
}
export type Tone = keyof ReturnType<typeof useTones>;
export const DECISION_TONE: Record<Decision, Tone> = { BLOCK: 'danger', FLAG: 'warn', REDACT: 'safe', ALLOW: 'neutral' };

export function Card({ children, style, testID }: PropsWithChildren<{ style?: StyleProp<ViewStyle>; testID?: string }>) {
  const { colors, isDark } = useApp();
  return <View testID={testID} style={[{ backgroundColor: isDark ? '#1C1D22' : colors.surface, borderRadius: 22, borderCurve: 'continuous', padding: 18, gap: 12,
    borderWidth: isDark ? 0 : 1, borderColor: '#EDEEF0', boxShadow: isDark ? undefined : '0 6px 24px -18px rgba(1,7,46,0.28)' }, style]}>{children}</View>;
}

export function Chip({ label, tone = 'neutral', icon }: { label: string; tone?: Tone; icon?: IconName }) {
  const [fg, bg] = useTones()[tone];
  return <View style={{ flexDirection: 'row', alignItems: 'center', gap: 5, alignSelf: 'flex-start', backgroundColor: bg,
    borderRadius: 999, paddingHorizontal: 10, paddingVertical: 4 }}>
    {icon && <Icon name={icon} size={12} color={fg} />}
    <Label size={13} weight="600" style={{ color: fg }}>{label}</Label>
  </View>;
}

/** Same pill toggle as the web `Segmented`: soft track, selected option floats white. */
export function Pills<T extends string>({ value, options, onChange, label }: { value: T; options: { value: T; label: string }[]; onChange: (v: T) => void; label: string }) {
  const { colors, isDark, haptic } = useApp();
  return <View accessibilityRole="radiogroup" accessibilityLabel={label} style={{ flexDirection: 'row', alignSelf: 'flex-start', maxWidth: '100%', padding: 3, gap: 2,
    borderRadius: 999, backgroundColor: isDark ? '#26282E' : '#F1F3F4' }}>
    {options.map(option => {
      const on = option.value === value;
      return <Pressable key={option.value} accessibilityRole="radio" accessibilityState={{ selected: on }} accessibilityLabel={option.label}
        onPress={() => { if (!on) { haptic(); onChange(option.value); } }}
        style={({ pressed }) => ({ minHeight: 34, paddingHorizontal: 14, borderRadius: 999, justifyContent: 'center', flexShrink: 1,
          backgroundColor: on ? (isDark ? '#3A3D45' : '#FFFFFF') : 'transparent', opacity: pressed && !on ? 0.6 : 1,
          boxShadow: on && !isDark ? '0 1px 3px rgba(16,24,40,0.14)' : undefined })}>
        <Label size={14} weight={on ? '600' : '500'} lines={1} style={{ color: on ? (isDark ? '#FFFFFF' : '#01072E') : colors.secondary }}>{option.label}</Label>
      </Pressable>;
    })}
  </View>;
}

export function PrimaryButton({ title, onPress, icon, busy = false, disabled = false, tone = 'primary', testID }: {
  title: string; onPress: () => void; icon?: IconName; busy?: boolean; disabled?: boolean; tone?: 'primary' | 'quiet'; testID?: string;
}) {
  const { colors, isDark, haptic } = useApp();
  const palette = checkPalette[isDark ? 'dark' : 'light'];
  const primary = tone === 'primary';
  const fg = primary ? palette.buttonText : colors.text;
  return <Pressable testID={testID} accessibilityRole="button" accessibilityLabel={title} accessibilityState={{ disabled: disabled || busy, busy }}
    disabled={disabled || busy} onPress={() => { haptic(); onPress(); }}
    style={({ pressed }) => ({ minHeight: 46, paddingHorizontal: 18, borderRadius: 999, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 7,
      flexGrow: 1, flexBasis: 0, backgroundColor: primary ? palette.button : (isDark ? '#26282E' : '#F1F3F4'), opacity: disabled ? 0.4 : pressed ? 0.75 : 1 })}>
    {busy ? <ActivityIndicator size="small" color={fg} /> : icon && <Icon name={icon} size={17} color={fg} />}
    <Label size={15} weight="700" lines={1} style={{ color: fg }}>{title}</Label>
  </Pressable>;
}

export function StateView({ loading, error, onRetry }: { loading: boolean; error: DefenseError | null; onRetry: () => void }) {
  if (loading && !error) return <View style={{ paddingVertical: 48, alignItems: 'center' }}><ActivityIndicator /></View>;
  if (!error) return null;
  return <Card style={{ alignItems: 'center', paddingVertical: 28 }}>
    <Icon name="danger" size={26} />
    <Label size={16} weight="600" style={{ textAlign: 'center' }}>{error.messageVi}</Label>
    <View style={{ flexDirection: 'row', width: 180 }}><PrimaryButton title="Thử lại" icon="retry" tone="quiet" onPress={onRetry} /></View>
  </Card>;
}

/** Load on focus, refresh while focused; keeps the last good data on transient errors. */
export function useRemote<T>(load: () => Promise<T>, pollMs = 10000) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<DefenseError | null>(null);
  const [loading, setLoading] = useState(true);
  const loadRef = useRef(load);
  useEffect(() => { loadRef.current = load; });
  const alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);
  const reload = useCallback(async () => {
    try {
      const value = await loadRef.current();
      if (alive.current) { setData(value); setError(null); }
    } catch (e) {
      if (alive.current) setError(e instanceof DefenseError ? e : new DefenseError(0, 'NETWORK', 'Chưa kết nối được dịch vụ.'));
    } finally {
      if (alive.current) setLoading(false);
    }
  }, []);
  useFocusEffect(useCallback(() => {
    void reload();
    const timer = setInterval(() => void reload(), pollMs);
    return () => clearInterval(timer);
  }, [reload, pollMs]));
  return { data, error, loading, reload };
}

export const clock = (iso: string) => new Date(iso).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Ho_Chi_Minh' });
