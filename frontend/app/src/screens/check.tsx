import { useCallback, useEffect, useRef, useState, type ComponentRef } from 'react';
import { ActivityIndicator, Keyboard, Pressable, ScrollView, TextInput, View, useWindowDimensions } from 'react-native';
import { Stack, router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import * as Clipboard from 'expo-clipboard';
import { Image } from 'expo-image';
import { Icon, type IconName } from '@/components/icon';
import { Button, Disclosure, IconButton, Label, Note, Screen } from '@/components/ui';
import { Toggle } from '@/components/toggle';
import { CHECKS, LIMITS, validateSubmission, type CheckKind, type Media, type Submission } from '@/lib/analysis';
import { ApiError } from '@/lib/api';
import { analysisClient } from '@/lib/client';
import { chooseFile, releaseMedia, takePhoto } from '@/lib/media';
import { useApp } from '@/state/app-state';
import { checkPalette, space } from '@/theme/tokens';
import { ModuleHeader } from '@/components/tab-stack';

const blank = (kind: CheckKind): Submission => ({ kind, text: '', media: null, linkMode: 'url', externalAudio: false });

function CheckAction({ icon, title, label = title, onPress, disabled, testID }: {
  icon: IconName; title: string; label?: string; onPress: () => void; disabled: boolean; testID?: string;
}) {
  const { isDark } = useApp();
  const theme = isDark ? checkPalette.dark : checkPalette.light;
  return <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ disabled }}
    onPress={onPress} disabled={disabled} testID={testID}
    style={({ pressed }) => ({
      minHeight: 44, paddingVertical: 9, paddingHorizontal: 11, borderRadius: 12, gap: 6,
      flexDirection: 'row', alignItems: 'center', justifyContent: 'center',
      backgroundColor: theme.control, opacity: disabled ? 0.5 : pressed ? 0.7 : 1,
    })}>
    <Icon name={icon} size={17} color={theme.accent} />
    <Label size={14} weight="500">{title}</Label>
  </Pressable>;
}

export function CheckScreen({ kind }: { kind: CheckKind }) {
  const { url } = useLocalSearchParams<{ url?: string }>();
  const initialText = kind === 'link' && typeof url === 'string' && /^https?:\/\//i.test(url) ? url.slice(0, LIMITS.url) : undefined;
  const title = CHECKS.find(check => check.id === kind)!.title;
  // Keep navigation options outside the editor's per-keystroke render cycle.
  return <>
    <Stack.Screen options={{ title, headerLargeTitleEnabled: false }} />
    <CheckForm key={`${kind}-${initialText ?? ''}`} initialKind={kind} initialText={initialText} />
  </>;
}

export function CheckForm({ initialKind, initialText, embedded = false, onResult }: { initialKind: CheckKind; initialText?: string; embedded?: boolean; onResult?: (id: string) => void }) {
  const { colors, isDark, haptic, addResult, notify, readDraft, saveDraft } = useApp();
  const theme = isDark ? checkPalette.dark : checkPalette.light;
  const { fontScale } = useWindowDimensions();
  const [draft, setDraft] = useState<Submission>(() => initialText ? { ...blank(initialKind), text: initialText } : readDraft(initialKind) ?? blank(initialKind));
  const [pending, setPending] = useState(false);
  const [picking, setPicking] = useState(false);
  const [inputFocused, setInputFocused] = useState(false);
  const [error, setError] = useState('');
  const [imageConsent, setImageConsent] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const request = useRef<AbortController | null>(null);
  const mediaRef = useRef<Media | null>(draft.media);
  const textRef = useRef<ComponentRef<typeof TextInput>>(null);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; request.current?.abort(); }; }, []);
  useEffect(() => saveDraft(draft), [draft, saveDraft]);
  useFocusEffect(useCallback(() => () => request.current?.abort(), []));
  useEffect(() => {
    if (!pending) return;
    const started = Date.now();
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [pending]);
  function removeFile() {
    releaseMedia(mediaRef.current); mediaRef.current = null;
    setDraft(previous => ({ ...previous, media: null })); setImageConsent(false); setError('');
  }
  async function pick(camera = false) {
    if (picking || pending) return;
    setPicking(true); setError('');
    try {
      const selected = camera ? await takePhoto() : await chooseFile(draft.kind === 'voice');
      if (!alive.current) { releaseMedia(selected); return; }
      if (selected) {
        const candidate = { ...draft, media: selected };
        const problem = validateSubmission(candidate);
        if (problem) { releaseMedia(selected); setError(problem); return; }
        releaseMedia(mediaRef.current); mediaRef.current = selected;
        setDraft(candidate); setImageConsent(false);
      }
    } catch (error) {
      if (alive.current) setError(error instanceof Error && error.message.startsWith('Cần cho phép') ? error.message : 'Chưa mở được tệp. Hãy chọn lại.');
    } finally { if (alive.current) setPicking(false); }
  }
  async function paste() {
    try {
      const value = await Clipboard.getStringAsync();
      if (value.trim()) { setDraft(previous => ({ ...previous, text: value })); setError(''); textRef.current?.focus(); }
      else setError('Chưa có nội dung để dán.');
    } catch { setError('Chưa đọc được bộ nhớ tạm. Bạn có thể dán trực tiếp vào ô nhập.'); }
  }
  async function submit() {
    if (request.current) return;
    const problem = validateSubmission(draft);
    if (problem) { setError(problem); return; }
    if (draft.media && draft.kind !== 'voice' && draft.kind !== 'link' && !imageConsent) { setError('Bật đồng ý xử lý ảnh trước khi gửi.'); return; }
    Keyboard.dismiss(); setError(''); setElapsed(0); setPending(true);
    const controller = new AbortController(); request.current = controller;
    try {
      const result = await analysisClient.analyze(draft, controller.signal);
      if (!alive.current || controller.signal.aborted) return;
      addResult(result, draft.kind);
      if (result.status !== 'ERROR') {
        releaseMedia(mediaRef.current); mediaRef.current = null;
        const empty = blank(draft.kind);
        saveDraft(empty); setDraft(empty); setImageConsent(false);
      }
      if (onResult) onResult(result.case_id);
      else router.push({ pathname: '/result', params: { id: result.case_id } });
    } catch (error) {
      if (alive.current) {
        if (error instanceof ApiError && error.kind === 'cancelled') {
          if (embedded) setError('Đã hủy kiểm tra.');
          else notify('Đã hủy kiểm tra.');
        }
        else setError(error instanceof ApiError ? error.message : 'Chưa gửi được nội dung. Hãy thử lại.');
      }
    } finally { request.current = null; if (alive.current) setPending(false); }
  }
  const isUrl = draft.kind === 'link' && draft.linkMode === 'url';
  const isQr = draft.kind === 'link' && draft.linkMode === 'qr';
  const isAudio = draft.kind === 'voice';
  const title = CHECKS.find(check => check.id === draft.kind)!.title;
  const limit = isUrl ? LIMITS.url : LIMITS.text;
  const busy = pending || picking;
  const fieldOutline = { borderWidth: 1, borderColor: theme.line, borderRadius: 16, borderCurve: 'continuous' as const };
  const fields = <>
    {!embedded && <ModuleHeader title={title} back />}
    {draft.kind === 'link' && <View style={{ flexDirection: 'row', padding: 4, backgroundColor: theme.control, borderRadius: 14 }}>
      {(['url', 'qr'] as const).map(mode => <Pressable key={mode} accessibilityRole="tab" accessibilityLabel={mode === 'url' ? 'Liên kết' : 'Ảnh QR'}
        accessibilityState={{ selected: draft.linkMode === mode }} disabled={pending || picking}
        onPress={() => {
          if (mode === draft.linkMode) return;
          removeFile();
          setDraft(previous => ({ ...previous, linkMode: mode, text: '' }));
        }}
        style={{ flex: 1, minHeight: 40, paddingVertical: 9, alignItems: 'center', justifyContent: 'center', borderRadius: 7,
          backgroundColor: draft.linkMode === mode ? theme.field : 'transparent' }}>
        <Label size={15} weight="600" style={{ color: draft.linkMode === mode ? theme.accent : colors.secondary }}>{mode === 'url' ? 'Liên kết' : 'Ảnh QR'}</Label>
      </Pressable>)}
    </View>}
    {!isAudio && !isQr && <View style={{ gap: 10 }}>
      <View style={[fieldOutline, { backgroundColor: theme.field, borderColor: inputFocused ? theme.accent : theme.line }]}>
        <View style={{ flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 6, paddingHorizontal: 14, paddingTop: 12 }}>
          <Label size={14} weight="600" style={{ flexGrow: 1 }}>{isUrl ? 'Địa chỉ web' : 'Nội dung'}</Label>
          <Label size={12} style={{ color: draft.text.length > limit ? colors.danger : colors.secondary, fontVariant: ['tabular-nums'] }}>
            {draft.text.length.toLocaleString('vi-VN')} / {limit.toLocaleString('vi-VN')}
          </Label>
        </View>
        <TextInput ref={textRef} accessibilityLabel={isUrl ? 'Liên kết cần kiểm tra' : 'Nội dung cần kiểm tra'} testID="analysis-input" multiline={!isUrl}
          onFocus={() => setInputFocused(true)} onBlur={() => setInputFocused(false)}
          editable={!pending && !picking} value={draft.text} onChangeText={text => { setDraft(previous => ({ ...previous, text })); setError(''); }}
          placeholder={isUrl ? 'https://…' : draft.kind === 'job' ? 'Nhập nội dung tuyển dụng…' : 'Nhập hoặc dán tin nhắn…'}
          placeholderTextColor={colors.secondary} autoCapitalize={isUrl ? 'none' : 'sentences'} autoCorrect={!isUrl}
          keyboardType={isUrl ? 'url' : 'default'} textAlignVertical={isUrl ? 'center' : 'top'} scrollEnabled={!isUrl}
          // Keep the editor's frame stable as text and the caret move inside it.
          style={{ color: colors.text, fontSize: 16, lineHeight: 23, paddingHorizontal: 14, paddingTop: 9, paddingBottom: 12,
            height: (isUrl ? 50 : embedded ? 122 : 144) * Math.max(1, Math.min(fontScale, 2)) }} />
      </View>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 7 }}>
        <CheckAction icon="paste" title="Dán" label="Dán nội dung" onPress={paste} disabled={busy} />
        {!isUrl && !draft.media && <>
          <CheckAction icon="photo" title={picking ? 'Đang mở…' : 'Thêm ảnh'} testID="choose-file" onPress={() => pick()} disabled={busy} />
          <CheckAction icon="camera" title="Chụp ảnh" onPress={() => pick(true)} disabled={busy} />
        </>}
      </View>
    </View>}
    {(isAudio || isQr) && !draft.media && <View style={{ gap: 10 }}>
      <Pressable accessibilityRole="button" testID="choose-file" disabled={busy} onPress={() => pick()}
        style={({ pressed }) => [fieldOutline, { minHeight: 72, flexDirection: 'row', padding: 12, gap: 12, alignItems: 'center',
          backgroundColor: theme.field, opacity: pressed || busy ? 0.65 : 1 }]}>
        <View style={{ width: 40, height: 40, borderRadius: 12, backgroundColor: theme.accentSurface, alignItems: 'center', justifyContent: 'center' }}>
          <Icon name={isAudio ? 'wave' : 'qr'} size={21} color={theme.accent} />
        </View>
        <View style={{ flex: 1, gap: 3 }}>
          <Label size={16} weight="600">{picking ? 'Đang mở tệp…' : isAudio ? 'Chọn bản ghi' : 'Chọn ảnh QR'}</Label>
          <Label size={13} muted>{isAudio ? 'WAV, MP3 · 2–60 giây · Tối đa 10 MB' : 'PNG, JPEG · Tối đa 10 MB'}</Label>
        </View>
        <Icon name="next" size={17} color={colors.secondary} />
      </Pressable>
      {isQr && <View style={{ alignItems: 'flex-start' }}>
        <CheckAction icon="camera" title="Chụp mã QR" onPress={() => pick(true)} disabled={busy} />
      </View>}
    </View>}
    {draft.media && <View style={[fieldOutline, { gap: 12, padding: 12, backgroundColor: theme.field }]}>
      <View style={{ flexDirection: 'row', gap: 12, alignItems: 'center' }}>
        {isAudio ? <Icon name="wave" size={26} color={theme.accent} />
          : <Image source={{ uri: draft.media.uri }} contentFit="cover" style={{ width: 48, height: 48, borderRadius: 9 }} accessibilityLabel="Ảnh đã chọn" />}
        <View style={{ flex: 1, gap: 3 }}><Label size={16} lines={2}>{draft.media.name}</Label><Label size={13} muted>{(draft.media.size / (1024 * 1024)).toFixed(2)} MB</Label></View>
        <IconButton name="close" label="Bỏ tệp đã chọn" onPress={removeFile} disabled={pending} />
      </View>
      {isQr ? <Note text="Không tự mở liên kết trong QR." /> : !isAudio && <>
        <Note text="Ảnh được gửi đến Google để đọc nội dung. Che thông tin riêng trước khi gửi." />
        <Toggle label="Đồng ý xử lý ảnh" value={imageConsent} onChange={setImageConsent} disabled={pending} />
      </>}
    </View>}
    {isAudio && <View style={{ gap: 12 }}>
      <Toggle label="Gửi Google để phân tích lời nói" value={draft.externalAudio} disabled={pending}
        onChange={value => setDraft(previous => ({ ...previous, externalAudio: value }))} />
      <Disclosure title="Cách xử lý bản ghi">
        <Label size={15} muted>Mặc định bản ghi chỉ xử lý trên máy chủ, không gửi đến Google.</Label>
        <Label size={15} muted>Kết quả đang thử nghiệm, chưa xác thực giọng thật hay giả tiếng Việt.</Label>
      </Disclosure>
      {draft.externalAudio && <Note text="Bản ghi có thể chứa thông tin cá nhân. Chỉ gửi khi bạn có quyền sử dụng." />}
    </View>}
    {!!error && <View accessibilityRole="alert" style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}>
      <Icon name="info" size={16} color={theme.accent} />
      <Label size={14} style={{ color: colors.text }}>{error}</Label>
    </View>}
  </>;
  const controls = <View style={{ gap: 4 }}>
      <Pressable testID="submit-analysis" accessibilityRole="button" accessibilityLabel={pending ? 'Đang kiểm tra…' : 'Kiểm tra'}
        accessibilityState={{ disabled: busy, busy: pending }} disabled={busy} onPress={() => { haptic(); void submit(); }}
        style={({ pressed }) => ({ minHeight: 50, borderRadius: 15, borderCurve: 'continuous', paddingHorizontal: 16, paddingVertical: 10,
          flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: theme.button,
          opacity: pressed || busy ? 0.75 : 1 })}>
        {pending ? <ActivityIndicator size="small" color={theme.buttonText} /> : <Icon name="shield" size={19} color={theme.buttonText} />}
        <Label size={16} weight="700" style={{ color: theme.buttonText, textAlign: 'center' }}>{pending ? 'Đang kiểm tra…' : 'Kiểm tra'}</Label>
      </Pressable>
      {pending && <>
        {elapsed >= 30 && <Label size={14} muted style={{ textAlign: 'center' }}>Bạn có thể hủy và thử lại.</Label>}
        <Button title="Hủy kiểm tra" secondary onPress={() => request.current?.abort()} />
      </>}
  </View>;
  if (!embedded) return <Screen testID={`${draft.kind}-screen`} style={{ gap: space.lg }}>{fields}{controls}</Screen>;
  return <>
    <ScrollView testID={`${draft.kind}-screen`} style={{ flexGrow: 0, flexShrink: 1 }}
      contentContainerStyle={{ paddingHorizontal: 20, paddingTop: 4, paddingBottom: 14, gap: space.lg }}
      contentInsetAdjustmentBehavior="never" keyboardShouldPersistTaps="handled" keyboardDismissMode="on-drag">
      {fields}
    </ScrollView>
    <View style={{ paddingHorizontal: 20, paddingTop: 12, paddingBottom: 4, borderTopWidth: 1, borderTopColor: theme.line }}>
      {controls}
    </View>
  </>;
}
