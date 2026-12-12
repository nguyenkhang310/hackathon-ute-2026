import { useState, type PropsWithChildren } from 'react';
import { ActivityIndicator, Platform, Pressable, ScrollView, StyleSheet, Text, View,
  useWindowDimensions, type StyleProp, type TextStyle, type ViewStyle } from 'react-native';
import { GlassView, isGlassEffectAPIAvailable, isLiquidGlassAvailable } from 'expo-glass-effect';
import { BlurView } from 'expo-blur';
import { Image } from 'expo-image';
import { LinearGradient } from 'expo-linear-gradient';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useApp } from '@/state/app-state';
import { brand, radius, shadow, space } from '@/theme/tokens';
import { Icon, type IconName } from './icon';

export function Label({ children, size = 16, weight = '400', muted, style, selectable = false, lines }: PropsWithChildren<{
  size?: number; weight?: TextStyle['fontWeight']; muted?: boolean; style?: StyleProp<TextStyle>; selectable?: boolean; lines?: number;
}>) {
  const { colors } = useApp();
  return <Text selectable={selectable} numberOfLines={lines} style={[{ fontSize: size, lineHeight: Math.ceil(size * 1.42),
    fontWeight: weight, color: muted ? colors.secondary : colors.text, letterSpacing: size >= 24 ? -0.8 : -0.2, flexShrink: 1 }, style]}>{children}</Text>;
}
export function Wordmark({ size = 28 }: { size?: number }) {
  const { colors } = useApp();
  return <Text accessibilityLabel="ShipCODE SENTINAL" style={{ fontFamily: 'BarlowCondensed-ExtraBoldItalic', fontSize: size,
    lineHeight: size * 1.12, letterSpacing: 1.2, color: colors.tint }}>SENTI<Text style={{ color: brand.orange }}>NAL</Text></Text>;
}
export function Brand({ compact = false }: { compact?: boolean }) {
  return <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
    <Image source={require('../../assets/brand/shipcode-logo.png')} contentFit="contain" style={{ width: compact ? 32 : 42, height: compact ? 34 : 45 }} accessibilityLabel="ShipCODE" />
    <Wordmark size={compact ? 24 : 30} />
  </View>;
}
export function Glass({ children, style, interactive = false }: PropsWithChildren<{ style?: StyleProp<ViewStyle>; interactive?: boolean }>) {
  const { colors, isDark, reduceTransparency } = useApp();
  const shape: ViewStyle = { borderRadius: radius.large, borderCurve: 'continuous' };
  const canGlass = Platform.OS === 'ios' && !reduceTransparency && isLiquidGlassAvailable() && isGlassEffectAPIAvailable();
  if (canGlass) return <GlassView isInteractive={interactive} glassEffectStyle="regular" colorScheme={isDark ? 'dark' : 'light'} style={[shape, style]}>{children}</GlassView>;
  return <View style={[shape, { backgroundColor: reduceTransparency ? colors.surface : colors.glass, borderWidth: 1, borderColor: colors.glassLine,
    overflow: 'hidden', boxShadow: shadow.glass }, style]}>
    {!reduceTransparency && Platform.OS !== 'android' && <BlurView pointerEvents="none" intensity={65} tint={isDark ? 'systemMaterialDark' : 'systemMaterialLight'} style={StyleSheet.absoluteFill} />}
    {children}
  </View>;
}
export function IconButton({ name, label, onPress, disabled = false, size = 46 }: {
  name: IconName; label: string; onPress: () => void; disabled?: boolean; size?: number;
}) {
  return <Glass interactive style={{ width: size, height: size, borderRadius: radius.pill, flexShrink: 0 }}>
    <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ disabled }} disabled={disabled}
      onPress={onPress} style={({ pressed }) => ({ width: '100%', height: '100%', alignItems: 'center', justifyContent: 'center',
        opacity: disabled ? 0.35 : pressed ? 0.6 : 1 })}><Icon name={name} size={21} /></Pressable>
  </Glass>;
}
export function Button({ title, onPress, icon, secondary = false, loading = false, disabled = false, style, testID }: {
  title: string; onPress: () => void; icon?: IconName; secondary?: boolean; loading?: boolean; disabled?: boolean; style?: StyleProp<ViewStyle>; testID?: string;
}) {
  const { colors, haptic } = useApp();
  return <Pressable accessibilityRole="button" accessibilityLabel={title} accessibilityState={{ disabled: disabled || loading, busy: loading }}
    testID={testID} disabled={disabled || loading} onPress={() => { haptic(); onPress(); }}
    style={({ pressed }) => [{ minHeight: 54, borderRadius: radius.pill, paddingVertical: 14, paddingHorizontal: 20,
      backgroundColor: secondary ? colors.raised : colors.tint, flexDirection: 'row', gap: 10, alignItems: 'center', justifyContent: 'center',
      opacity: disabled ? 0.4 : pressed ? 0.78 : 1 }, style]}>
    {loading ? <ActivityIndicator color={secondary ? colors.text : colors.onTint} /> : icon && <Icon name={icon} size={20} color={secondary ? colors.text : colors.onTint} />}
    <Label weight="600" style={{ color: secondary ? colors.text : colors.onTint, textAlign: 'center' }}>{title}</Label>
  </Pressable>;
}
export function Screen({ children, footer = true, style, testID }: PropsWithChildren<{ footer?: boolean; style?: StyleProp<ViewStyle>; testID?: string }>) {
  const { colors } = useApp();
  const { width } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  return <ScrollView testID={testID} style={{ flex: 1, backgroundColor: colors.bg }} contentInsetAdjustmentBehavior="automatic"
    automaticallyAdjustKeyboardInsets keyboardShouldPersistTaps="handled" keyboardDismissMode="on-drag"
    contentContainerStyle={[{ gap: space.xl, paddingTop: 12, paddingHorizontal: width < 360 ? 16 : 24,
      paddingBottom: footer ? 110 + insets.bottom : 32 + insets.bottom, width: '100%', maxWidth: 860, alignSelf: 'center' }, style]}>{children}</ScrollView>;
}
export function Section({ title, action, onPress }: { title: string; action?: string; onPress?: () => void }) {
  return <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12, minHeight: 32 }}>
    <Label size={21} weight="600" style={{ flex: 1 }}>{title}</Label>
    {action && onPress && <Pressable accessibilityRole="button" onPress={onPress} style={{ minHeight: 44, justifyContent: 'center', paddingHorizontal: 4 }}><Label size={14} muted>{action}</Label></Pressable>}
  </View>;
}
export function Panel({ children, style }: PropsWithChildren<{ style?: StyleProp<ViewStyle> }>) {
  const { colors } = useApp();
  return <View style={[{ backgroundColor: colors.surface, borderRadius: radius.large, borderCurve: 'continuous', padding: 20, gap: 16,
    borderWidth: 1, borderColor: colors.line, boxShadow: shadow.card }, style]}>{children}</View>;
}
export function Row({ title, subtitle, icon, onPress, color, trailing, last = false }: {
  title: string; subtitle?: string; icon?: IconName; onPress?: () => void; color?: string; trailing?: React.ReactNode; last?: boolean;
}) {
  const { colors } = useApp();
  const content = <>
    {icon && <View style={{ width: 40, height: 40, borderRadius: radius.small, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.raised }}><Icon name={icon} size={21} color={color} /></View>}
    <View style={{ flex: 1, minWidth: 0, gap: 2 }}><Label weight="500" style={{ color: color ?? colors.text }}>{title}</Label>{subtitle && <Label size={14} muted>{subtitle}</Label>}</View>
    {trailing ?? (onPress ? <Icon name="next" size={15} color={colors.faint} /> : null)}
  </>;
  const style: ViewStyle = { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 15, paddingHorizontal: 18, minHeight: 64,
    borderBottomWidth: last ? 0 : StyleSheet.hairlineWidth, borderBottomColor: colors.line };
  return onPress ? <Pressable accessibilityRole="button" onPress={onPress} style={({ pressed }) => [style, { backgroundColor: pressed ? colors.raised : undefined }]}>{content}</Pressable> : <View style={style}>{content}</View>;
}
export function Disclosure({ title, children, defaultOpen = false }: PropsWithChildren<{ title: string; defaultOpen?: boolean }>) {
  const [open, setOpen] = useState(defaultOpen);
  const { colors } = useApp();
  return <View style={{ borderRadius: radius.medium, borderWidth: 1, borderColor: colors.line, backgroundColor: colors.surface }}>
    <Pressable accessibilityRole="button" accessibilityLabel={title} accessibilityState={{ expanded: open }} onPress={() => setOpen(v => !v)}
      style={{ padding: 18, minHeight: 56, flexDirection: 'row', gap: 12, alignItems: 'center' }}>
      <Label weight="500" style={{ flex: 1 }}>{title}</Label><Icon name="down" size={16} color={colors.secondary} />
    </Pressable>
    {open && <View style={{ gap: 12, paddingHorizontal: 18, paddingBottom: 18 }}>{children}</View>}
  </View>;
}
export function Note({ text, tone = 'info' }: { text: string; tone?: 'info' | 'warning' | 'danger' }) {
  const { colors } = useApp();
  const color = tone === 'warning' ? colors.warning : tone === 'danger' ? colors.danger : colors.secondary;
  return <View accessibilityRole={tone === 'danger' ? 'alert' : undefined} style={{ flexDirection: 'row', gap: 9, alignItems: 'flex-start' }}>
    <Icon name={tone === 'info' ? 'info' : 'alert'} size={17} color={color} /><Label selectable size={14} style={{ flex: 1, color }}>{text}</Label>
  </View>;
}
export function Empty({ icon = 'clock', title, detail, children }: PropsWithChildren<{ icon?: IconName; title: string; detail: string }>) {
  const { colors } = useApp();
  return <View style={{ alignItems: 'center', paddingHorizontal: 24, paddingVertical: 32, gap: 12 }}>
    <View style={{ width: 64, height: 64, alignItems: 'center', justifyContent: 'center', borderRadius: 22, backgroundColor: colors.raised }}><Icon name={icon} size={27} color={colors.secondary} /></View>
    <Label size={18} weight="600" style={{ textAlign: 'center' }}>{title}</Label><Label size={15} muted style={{ textAlign: 'center', maxWidth: 340 }}>{detail}</Label>{children}
  </View>;
}
export function BrandRule() {
  return <LinearGradient colors={[brand.sky, brand.navy, brand.orange, brand.yellow]} start={{ x: 0, y: 0 }} end={{ x: 1, y: 0 }} style={{ height: 3, borderRadius: 2, width: 48 }} />;
}
