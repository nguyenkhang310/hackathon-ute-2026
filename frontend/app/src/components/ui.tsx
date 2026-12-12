import { useState, type PropsWithChildren, type ReactNode } from 'react';
import { ActivityIndicator, Platform, Pressable, ScrollView, StyleSheet, Text, View,
  useWindowDimensions, type StyleProp, type TextStyle, type ViewStyle } from 'react-native';
import { GlassView, isGlassEffectAPIAvailable, isLiquidGlassAvailable } from 'expo-glass-effect';
import { BlurView } from 'expo-blur';
import { Image } from 'expo-image';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useApp } from '@/state/app-state';
import { radius, shadow, space } from '@/theme/tokens';
import { Icon, type IconName } from './icon';

export function Label({ children, size = 17, weight = '400', muted, style, selectable = false, lines }: PropsWithChildren<{
  size?: number; weight?: TextStyle['fontWeight']; muted?: boolean; style?: StyleProp<TextStyle>; selectable?: boolean; lines?: number;
}>) {
  const { colors } = useApp();
  return <Text selectable={selectable} numberOfLines={lines} style={[{ fontSize: size, lineHeight: Math.ceil(size * 1.35),
    fontWeight: weight, color: muted ? colors.secondary : colors.text, letterSpacing: size >= 24 ? -0.9 : -0.3,
    fontFamily: Platform.OS === 'web' ? '-apple-system, BlinkMacSystemFont, "SF Pro Text", system-ui, sans-serif' : undefined,
    flexShrink: 1 }, style]}>{children}</Text>;
}
export function Brand({ compact = false }: { compact?: boolean }) {
  const { colors } = useApp();
  return <View style={{ flexDirection: 'row', alignItems: 'center', gap: 9 }}>
    <View style={{ width: compact ? 38 : 54, height: compact ? 38 : 54, borderRadius: 12, backgroundColor: '#ffffff', padding: 2 }}>
      <Image source={require('../../assets/brand/shipcode-logo.png')} contentFit="contain" style={{ width: '100%', height: '100%' }} accessibilityLabel="Logo ShipCODE" />
    </View><View style={{ gap: 0 }}><Label size={compact ? 16 : 24} weight="700">SENTI<Text style={{ color: colors.accent }}>NAL</Text></Label><Label size={compact ? 10 : 13} muted>ShipCODE</Label></View>
  </View>;
}
export function Glass({ children, style, interactive = false }: PropsWithChildren<{ style?: StyleProp<ViewStyle>; interactive?: boolean }>) {
  const { colors, isDark, reduceTransparency } = useApp();
  const shape: ViewStyle = { borderRadius: radius.large, borderCurve: 'continuous' };
  const canGlass = Platform.OS === 'ios' && !reduceTransparency && isLiquidGlassAvailable() && isGlassEffectAPIAvailable();
  if (canGlass) return <GlassView isInteractive={interactive} glassEffectStyle="regular" colorScheme={isDark ? 'dark' : 'light'} style={[shape, style]}>{children}</GlassView>;
  return <View style={[shape, { backgroundColor: reduceTransparency ? colors.surface : colors.glass, borderWidth: 1, borderColor: colors.glassLine,
    overflow: 'hidden', boxShadow: shadow.glass }, style]}>
    {!reduceTransparency && Platform.OS !== 'android' && <BlurView pointerEvents="none" intensity={80} tint={isDark ? 'systemMaterialDark' : 'systemMaterialLight'} style={StyleSheet.absoluteFill} />}
    {children}
  </View>;
}
export function IconButton({ name, label, onPress, disabled = false, size = 44, testID }: {
  name: IconName; label: string; onPress: () => void; disabled?: boolean; size?: number; testID?: string;
}) {
  return <Glass interactive style={{ width: size, height: size, borderRadius: radius.pill, flexShrink: 0 }}>
    <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ disabled }} disabled={disabled} testID={testID}
      onPress={onPress} style={({ pressed }) => ({ width: '100%', height: '100%', alignItems: 'center', justifyContent: 'center',
        opacity: disabled ? 0.35 : pressed ? 0.55 : 1 })}><Icon name={name} size={22} /></Pressable>
  </Glass>;
}
export function Button({ title, onPress, icon, secondary = false, loading = false, disabled = false, style, testID }: {
  title: string; onPress: () => void; icon?: IconName; secondary?: boolean; loading?: boolean; disabled?: boolean; style?: StyleProp<ViewStyle>; testID?: string;
}) {
  const { colors, haptic } = useApp();
  const content = <Pressable accessibilityRole="button" accessibilityLabel={title} accessibilityState={{ disabled: disabled || loading, busy: loading }}
    testID={testID} disabled={disabled || loading} onPress={() => { haptic(); onPress(); }}
    style={({ pressed }) => ({ minHeight: 52, borderRadius: radius.pill, paddingVertical: 13, paddingHorizontal: 18,
      flexDirection: 'row', gap: 9, alignItems: 'center', justifyContent: 'center', opacity: disabled ? 0.35 : pressed ? 0.55 : 1 })}>
    {loading ? <ActivityIndicator color={colors.text} /> : icon && <Icon name={icon} size={20} />}
    <Label weight="600" style={{ textAlign: 'center' }}>{title}</Label>
  </Pressable>;
  return secondary ? <View style={style}>{content}</View> : <Glass interactive style={[{ borderRadius: radius.pill }, style]}>{content}</Glass>;
}
export function Screen({ children, footer = true, style, testID }: PropsWithChildren<{ footer?: boolean; style?: StyleProp<ViewStyle>; testID?: string }>) {
  const { colors } = useApp();
  const { width } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  return <ScrollView testID={testID} style={{ flex: 1, backgroundColor: colors.bg }} contentInsetAdjustmentBehavior="automatic"
    automaticallyAdjustKeyboardInsets keyboardShouldPersistTaps="handled" keyboardDismissMode="on-drag"
    contentContainerStyle={[{ gap: space.xl, paddingTop: Platform.OS === 'ios' ? 12 : 24, paddingHorizontal: width < 360 ? 16 : 20,
      paddingBottom: footer ? (Platform.OS === 'web' ? 120 + insets.bottom : space.xl) : 32 + insets.bottom,
      width: '100%', maxWidth: 780, alignSelf: 'center' }, style]}>{children}</ScrollView>;
}
export function Section({ title, action, onPress }: { title: string; action?: string; onPress?: () => void }) {
  return <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12, minHeight: 30 }}>
    <Label size={21} weight="600" style={{ flex: 1 }}>{title}</Label>
    {action && onPress && <Pressable accessibilityRole="button" onPress={onPress} style={{ minHeight: 44, justifyContent: 'center', paddingHorizontal: 4 }}><Label size={15} muted>{action}</Label></Pressable>}
  </View>;
}
export function Panel({ children, style }: PropsWithChildren<{ style?: StyleProp<ViewStyle> }>) {
  const { colors, isDark } = useApp();
  // Inset card on the canvas, same shape as the web cards (white, soft rim, 20pt continuous corners).
  return <View style={[{ backgroundColor: isDark ? '#1C1D22' : colors.surface, gap: 16, padding: 16, borderRadius: 20, borderCurve: 'continuous',
    borderWidth: isDark ? 0 : 1, borderColor: '#EDEEF0' }, style]}>{children}</View>;
}
export function Group({ children }: PropsWithChildren) {
  const { colors } = useApp();
  return <View style={{ backgroundColor: colors.grouped, borderRadius: 22, borderCurve: 'continuous', padding: 18, gap: 16 }}>{children}</View>;
}
export function Row({ title, subtitle, icon, onPress, color, trailing, last = false, disabled = false, testID }: {
  title: string; subtitle?: string; icon?: IconName; onPress?: () => void; color?: string; trailing?: ReactNode; last?: boolean; disabled?: boolean; testID?: string;
}) {
  const { colors } = useApp();
  const content = <>
    {icon && <View style={{ width: 28, alignItems: 'center', justifyContent: 'center' }}><Icon name={icon} size={24} color={color ?? colors.text} /></View>}
    <View style={{ flex: 1, minWidth: 0, gap: 3 }}><Label style={{ color: color ?? colors.text }}>{title}</Label>{subtitle && <Label size={14} muted>{subtitle}</Label>}</View>
    {trailing ?? (onPress ? <Icon name="next" size={17} color={colors.faint} /> : null)}
    {!last && <View pointerEvents="none" style={{ position: 'absolute', left: icon ? 44 : 0, right: 0, bottom: 0, height: StyleSheet.hairlineWidth, backgroundColor: colors.line }} />}
  </>;
  const style: ViewStyle = { flexDirection: 'row', alignItems: 'center', gap: 16, paddingVertical: 16, minHeight: 58 };
  return onPress ? <Pressable accessibilityRole="button" accessibilityLabel={title} accessibilityState={{ disabled }} disabled={disabled} testID={testID}
    onPress={onPress} style={({ pressed }) => [style, { opacity: disabled ? 0.4 : 1, backgroundColor: pressed ? colors.raised : undefined }]}>{content}</Pressable> : <View style={style}>{content}</View>;
}
export function Disclosure({ title, children, defaultOpen = false }: PropsWithChildren<{ title: string; defaultOpen?: boolean }>) {
  const [open, setOpen] = useState(defaultOpen);
  const { colors } = useApp();
  return <View style={{ borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.line }}>
    <Pressable accessibilityRole="button" accessibilityLabel={title} accessibilityState={{ expanded: open }} onPress={() => setOpen(v => !v)}
      style={{ paddingVertical: 16, minHeight: 56, flexDirection: 'row', gap: 12, alignItems: 'center' }}>
      <Label style={{ flex: 1 }}>{title}</Label><Icon name="down" size={17} color={colors.faint} />
    </Pressable>
    {open && <View style={{ gap: 12, paddingBottom: 18 }}>{children}</View>}
  </View>;
}
export function Note({ text, tone = 'info' }: { text: string; tone?: 'info' | 'warning' | 'danger' }) {
  const { colors } = useApp();
  return <Label selectable size={14} style={{ color: tone === 'danger' ? colors.danger : colors.secondary }} >{text}</Label>;
}
export function Empty({ title, detail, children }: PropsWithChildren<{ icon?: IconName; title: string; detail: string }>) {
  return <View style={{ alignItems: 'center', paddingHorizontal: 24, paddingVertical: 44, gap: 9 }}>
    <Label size={18} weight="600" style={{ textAlign: 'center' }}>{title}</Label><Label size={15} muted style={{ textAlign: 'center', maxWidth: 340 }}>{detail}</Label>{children}
  </View>;
}
export function Divider() {
  const { colors } = useApp();
  return <View style={{ height: StyleSheet.hairlineWidth, backgroundColor: colors.line }} />;
}
