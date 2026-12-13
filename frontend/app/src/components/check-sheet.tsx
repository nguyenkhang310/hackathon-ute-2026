import { useRef, useState } from 'react';
import { Keyboard, KeyboardAvoidingView, Modal, Platform, Pressable, StyleSheet, View } from 'react-native';
import { router } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { CHECKS, type CheckKind } from '@/lib/analysis';
import { CheckForm } from '@/screens/check';
import { useApp } from '@/state/app-state';
import { checkPalette } from '@/theme/tokens';
import { Icon } from './icon';
import { Label } from './ui';

/** `onAnalysis` keeps the user where they were (the assistant) instead of opening the result page. */
export function CheckSheet({ kind, onClose, onAnalysis }: { kind: CheckKind; onClose: () => void; onAnalysis?: (id: string) => void }) {
  const { colors, isDark, reduceMotion } = useApp();
  const theme = isDark ? checkPalette.dark : checkPalette.light;
  const insets = useSafeAreaInsets();
  const check = CHECKS.find(item => item.id === kind)!;
  const [visible, setVisible] = useState(true);
  const result = useRef<string | undefined>(undefined);

  function finishDismiss() {
    onClose();
    if (result.current && onAnalysis) onAnalysis(result.current);
    else if (result.current) router.push({ pathname: '/result', params: { id: result.current } });
  }

  function dismiss(id?: string) {
    result.current = id;
    Keyboard.dismiss();
    // UIKit needs to finish dismissing this modal before presenting the result.
    if (Platform.OS === 'ios') setVisible(false);
    else finishDismiss();
  }

  return <Modal transparent visible={visible} animationType={reduceMotion ? 'none' : 'fade'}
    presentationStyle="overFullScreen" statusBarTranslucent navigationBarTranslucent
    onRequestClose={() => dismiss()} onDismiss={Platform.OS === 'ios' ? finishDismiss : undefined}>
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      style={{ flex: 1, backgroundColor: theme.scrim }}>
      <View style={{ flex: 1, justifyContent: 'flex-end', alignItems: 'center', paddingTop: insets.top + 12 }}>
        <Pressable accessible={false} importantForAccessibility="no" onPress={() => dismiss()} style={StyleSheet.absoluteFill} />
        <View testID="check-sheet" accessibilityViewIsModal style={{
          width: '100%', maxWidth: 600, maxHeight: '100%', flexShrink: 1,
          backgroundColor: theme.sheet, borderTopColor: theme.line, borderTopWidth: 1,
          borderTopLeftRadius: 26, borderTopRightRadius: 26, borderCurve: 'continuous',
          paddingBottom: Math.max(12, insets.bottom), overflow: 'hidden',
        }}>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 20, paddingVertical: 14 }}>
            <View style={{ width: 40, height: 40, borderRadius: 12, backgroundColor: theme.accentSurface, alignItems: 'center', justifyContent: 'center' }}>
              <Icon name={check.icon} size={21} color={theme.accent} />
            </View>
            <View accessibilityRole="header" style={{ flex: 1, minWidth: 0 }}>
              <Label size={22} weight="700">{check.title}</Label>
            </View>
            <Pressable accessibilityRole="button" accessibilityLabel="Đóng kiểm tra" onPress={() => dismiss()}
              style={({ pressed }) => ({
                width: 44, height: 44, borderRadius: 22, alignItems: 'center', justifyContent: 'center',
                backgroundColor: theme.control, opacity: pressed ? 0.65 : 1,
              })}>
              <Icon name="close" size={18} color={colors.secondary} />
            </Pressable>
          </View>
          <CheckForm initialKind={kind} embedded onResult={dismiss} />
        </View>
      </View>
    </KeyboardAvoidingView>
  </Modal>;
}
