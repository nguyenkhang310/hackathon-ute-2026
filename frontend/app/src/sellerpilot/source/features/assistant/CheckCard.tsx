import { memo, useState } from 'react';
import { Pressable, Text, View } from 'react-native';
import { router } from 'expo-router';
import { RISK_LABEL } from '@/lib/analysis';
import type { AssistantAction, AssistantCheck } from '../../api/types';
import { SystemIcon } from '../../components/ui/SystemIcon';
import { useTheme } from '../../theme/ThemeProvider';

const KIND_LABEL: Record<AssistantCheck['kind'], string> = {
  message: 'Nội dung', link: 'Đường link', job: 'Tin tuyển dụng', voice: 'Bản ghi âm',
};
const ACTION_LABEL: Record<string, { title: string; icon: 'image-outline' | 'qr-code-outline' | 'recording-outline' | 'link-outline' | 'briefcase-outline' | 'chatbubble-ellipses-outline' }> = {
  image: { title: 'Gửi ảnh đáng ngờ để kiểm tra', icon: 'image-outline' },
  qr: { title: 'Gửi ảnh mã QR để kiểm tra', icon: 'qr-code-outline' },
  voice: { title: 'Gửi bản ghi âm để kiểm tra giọng', icon: 'recording-outline' },
  link: { title: 'Mở kiểm tra đường link', icon: 'link-outline' },
  job: { title: 'Mở kiểm tra tin tuyển dụng', icon: 'briefcase-outline' },
  message: { title: 'Mở kiểm tra tin nhắn', icon: 'chatbubble-ellipses-outline' },
};

/** Backend verdict card. The label and reasons come from SENTINAL, not from the chat model. */
export const CheckCard = memo(function CheckCard({ check, compact = false }: { check: AssistantCheck; compact?: boolean }) {
  const { IOS, BRAND, ui } = useTheme();
  const [open, setOpen] = useState(false);
  const result = check.result;
  const tone = !result ? { ink: IOS.secondary, soft: IOS.fill }
    : result.risk_level === 'DANGEROUS' ? { ink: IOS.red, soft: IOS.redSoft }
      : result.risk_level === 'SUSPICIOUS' ? { ink: BRAND.orangeInk, soft: IOS.orangeSoft }
        : result.risk_level === 'SAFE' ? { ink: IOS.green, soft: IOS.greenSoft } : { ink: IOS.secondary, soft: IOS.fill };
  const verdict = result ? RISK_LABEL[result.risk_level] : 'Chưa kiểm tra được';
  const voice = check.kind === 'voice' || Boolean(result?.voice_assessment);
  return <View testID="assistant-check-card" accessible={false} style={{ marginTop: 10, borderRadius: 18, borderWidth: 1,
    borderColor: IOS.separator, backgroundColor: IOS.card, overflow: 'hidden' }}>
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, backgroundColor: tone.soft }}>
      <SystemIcon name="shield-checkmark-outline" size={24} color={tone.ink} />
      <View style={{ flex: 1, minWidth: 0 }} accessible accessibilityRole="summary"
        accessibilityLabel={`Kết quả kiểm tra SENTINAL, ${KIND_LABEL[check.kind]}: ${verdict}`}>
        <Text style={[ui.caption, { color: IOS.secondary, fontSize: 13 }]}>Kết quả kiểm tra SENTINAL · {KIND_LABEL[check.kind]}</Text>
        <Text style={{ color: tone.ink, fontSize: 20, lineHeight: 27, fontWeight: '700' }}>{verdict}</Text>
      </View>
    </View>
    <View style={{ paddingHorizontal: 14, paddingTop: 10, paddingBottom: 12, gap: 8 }}>
      {check.subject ? <Text numberOfLines={2} style={[ui.caption, { color: IOS.secondary }]}>“{check.subject}”</Text> : null}
      {!result ? <Text style={[ui.caption, { color: IOS.label, fontSize: 16, lineHeight: 24 }]}>{check.error_vi || 'Bạn thử lại sau nhé.'}</Text> : null}
      {result && open ? <View style={{ gap: 6 }}>
        {result.reasons_vi.slice(0, 3).map(reason => <Text key={reason} style={{ color: IOS.label, fontSize: 16, lineHeight: 24 }}>• {reason}</Text>)}
        {result.recommendations_vi.slice(0, 3).map(item => <Text key={item} style={{ color: IOS.label, fontSize: 16, lineHeight: 24 }}>→ {item}</Text>)}
        {voice ? <Text style={[ui.caption, { color: IOS.secondary }]}>Lời nói trong bản ghi không chứng minh giọng thật hay giả. Hãy gọi lại số quen thuộc để xác minh.</Text> : null}
        {result.limitations_vi.slice(0, 2).map(item => <Text key={item} style={[ui.caption, { color: IOS.secondary }]}>{item}</Text>)}
      </View> : null}
      {result && !compact ? <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
        <Pressable accessibilityRole="button" accessibilityState={{ expanded: open }} accessibilityLabel={open ? 'Thu gọn chi tiết' : 'Xem chi tiết kết quả'}
          onPress={() => setOpen(value => !value)} style={({ pressed }) => [ui.secondaryButton, { flexGrow: 1, minHeight: 48, opacity: pressed ? .7 : 1 }]}>
          <SystemIcon name={open ? 'chevron-up' : 'chevron-down'} size={18} color={BRAND.navy} />
          <Text style={ui.secondaryText}>{open ? 'Thu gọn' : 'Xem chi tiết'}</Text>
        </Pressable>
        {open ? <Pressable accessibilityRole="link" accessibilityLabel="Mở trang kết quả đầy đủ"
          onPress={() => router.push({ pathname: '/result', params: { id: result.case_id } })}
          style={({ pressed }) => [ui.secondaryButton, { flexGrow: 1, minHeight: 48, opacity: pressed ? .7 : 1 }]}>
          <Text style={ui.secondaryText}>Trang kết quả</Text>
          <SystemIcon name="chevron-forward" size={18} color={BRAND.navy} />
        </Pressable> : null}
      </View> : null}
    </View>
  </View>;
});

/** Suggested in-app screen. Nothing opens or uploads until the user taps. */
export function ActionButton({ action, disabled, onOpen }: { action: AssistantAction; disabled?: boolean; onOpen?: (action: AssistantAction) => void }) {
  const { ui, BRAND } = useTheme();
  const label = ACTION_LABEL[action.variant ?? ''] ?? ACTION_LABEL[action.kind === 'voice' ? 'voice' : action.kind]!;
  return <Pressable accessibilityRole="button" accessibilityLabel={label.title} disabled={disabled || !onOpen}
    onPress={() => onOpen?.(action)} style={({ pressed }) => [ui.primaryButton, { marginTop: 10, minHeight: 52, opacity: disabled ? .5 : pressed ? .8 : 1 }]}>
    <SystemIcon name={label.icon} size={21} color="#FFF" />
    <Text style={[ui.primaryText, { fontSize: 16 }]}>{label.title}</Text>
    <SystemIcon name="chevron-forward" size={18} color={BRAND.orangeSoft} />
  </Pressable>;
}
