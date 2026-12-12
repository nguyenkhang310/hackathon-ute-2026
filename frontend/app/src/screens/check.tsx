import { useCallback, useEffect, useRef, useState, type ComponentRef } from 'react';
import { ActivityIndicator, Keyboard, Platform, Pressable, TextInput, View, useWindowDimensions } from 'react-native';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import * as Clipboard from 'expo-clipboard';
import { Image } from 'expo-image';
import { Icon } from '@/components/icon';
import { Button, Glass, IconButton, Label, Note, Panel, Screen } from '@/components/ui';
import { Toggle } from '@/components/toggle';
import { CHECKS, LIMITS, validateSubmission, type CheckKind, type Media, type Submission } from '@/lib/analysis';
import { ApiError, createAnalysisClient } from '@/lib/api';
import { chooseFile, releaseMedia, takePhoto } from '@/lib/media';
import { useApp } from '@/state/app-state';
import { radius } from '@/theme/tokens';

const baseUrl = process.env.EXPO_PUBLIC_API_URL ?? (Platform.OS === 'web' ? '/api/v1' : Platform.OS === 'android' ? 'http://10.0.2.2:8000/api/v1' : 'http://127.0.0.1:8000/api/v1');
const client = createAnalysisClient(baseUrl, Platform.OS !== 'web');
const blank = (kind: CheckKind): Submission => ({ kind, text: '', media: null, linkMode: 'url', externalAudio: false });

export default function Check() {
  const params = useLocalSearchParams<{ kind?: string }>();
  const kind = CHECKS.find(c => c.id === params.kind)?.id ?? 'message';
  return <CheckForm key={kind} initialKind={kind} />;
}

function CheckForm({ initialKind }: { initialKind: CheckKind }) {
  const { colors, addResult, haptic, notify } = useApp();
  const { width } = useWindowDimensions();
  const [draft, setDraft] = useState<Submission>(() => blank(initialKind));
  const [pending, setPending] = useState(false);
  const [picking, setPicking] = useState(false);
  const [error, setError] = useState('');
  const [imageConsent, setImageConsent] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const request = useRef<AbortController | null>(null);
  const mediaRef = useRef<Media | null>(null);
  const textRef = useRef<ComponentRef<typeof TextInput>>(null);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; request.current?.abort(); releaseMedia(mediaRef.current); }; }, []);
  useFocusEffect(useCallback(() => () => request.current?.abort(), []));
  useEffect(() => {
    if (!pending) return;
    const started = Date.now();
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [pending]);
  function changeKind(kind: CheckKind) {
    if (pending || picking || kind === draft.kind) return;
    haptic();
    router.setParams({ kind });
  }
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
      else notify('Chưa có nội dung để dán.');
    } catch { notify('Chưa đọc được bộ nhớ tạm. Bạn có thể dán trực tiếp vào ô nhập.'); }
  }
  async function submit() {
    if (request.current) return;
    const problem = validateSubmission(draft);
    if (problem) { setError(problem); return; }
    if (draft.media && draft.kind !== 'voice' && draft.kind !== 'link' && !imageConsent) { setError('Bật đồng ý xử lý ảnh trước khi gửi.'); return; }
    Keyboard.dismiss(); setError(''); setElapsed(0); setPending(true);
    const controller = new AbortController(); request.current = controller;
    try {
      const result = await client.analyze(draft, controller.signal);
      if (!alive.current || controller.signal.aborted) return;
      addResult(result, draft.kind);
      if (result.status !== 'ERROR') {
        releaseMedia(mediaRef.current); mediaRef.current = null;
        setDraft(blank(draft.kind)); setImageConsent(false);
      }
      router.push({ pathname: '/result', params: { id: result.case_id } });
    } catch (error) {
      if (alive.current) {
        if (error instanceof ApiError && error.kind === 'cancelled') notify('Đã hủy kiểm tra.');
        else setError(error instanceof ApiError ? error.message : 'Chưa gửi được nội dung. Hãy thử lại.');
      }
    } finally { request.current = null; if (alive.current) setPending(false); }
  }
  const chosen = CHECKS.find(c => c.id === draft.kind)!;
  const isUrl = draft.kind === 'link' && draft.linkMode === 'url';
  const isQr = draft.kind === 'link' && draft.linkMode === 'qr';
  const isAudio = draft.kind === 'voice';
  return <Screen testID="check-screen" style={{ gap: 16 }}>
    <View style={{ flexDirection: 'row', gap: 7 }}>
      {CHECKS.map(check => <Pressable key={check.id} accessibilityRole="tab" accessibilityLabel={check.title} accessibilityState={{ selected: draft.kind === check.id, disabled: pending || picking }}
        disabled={pending || picking} onPress={() => changeKind(check.id)} testID={`kind-${check.id}`}
        style={({ pressed }) => ({ flex: 1, gap: 7, paddingVertical: 13, alignItems: 'center', borderRadius: 19,
          backgroundColor: draft.kind === check.id ? colors.tint : colors.surface, borderWidth: 1, borderColor: draft.kind === check.id ? colors.tint : colors.line, opacity: pressed ? 0.7 : 1 })}>
        <Icon name={check.icon} size={22} color={draft.kind === check.id ? colors.onTint : colors.secondary} />
        <Label size={width < 360 ? 11 : 12} weight="500" style={{ color: draft.kind === check.id ? colors.onTint : colors.secondary }}>{check.short}</Label>
      </Pressable>)}
    </View>
    <View style={{ gap: 5 }}><Label size={27} weight="700">{chosen.title}</Label>
      {isAudio ? <Label size={15} muted>WAV hoặc MP3 · 2–60 giây · Tối đa 10 MB</Label>
        : <Label size={15} muted>{isUrl ? 'Dán liên kết cần kiểm tra.' : isQr ? 'Chọn hoặc chụp ảnh mã QR.' : draft.kind === 'job' ? 'Dán tin tuyển dụng hoặc chọn ảnh.' : 'Dán tin nhắn hoặc chọn ảnh chụp màn hình.'}</Label>}
    </View>
    {draft.kind === 'link' && <Glass style={{ flexDirection: 'row', padding: 4, borderRadius: radius.pill, boxShadow: 'none' }}>
      {(['url', 'qr'] as const).map(mode => <Pressable key={mode} accessibilityRole="tab" accessibilityState={{ selected: draft.linkMode === mode }} disabled={pending || picking}
        onPress={() => { removeFile(); setDraft(previous => ({ ...previous, linkMode: mode, text: '' })); }}
        style={{ flex: 1, minHeight: 44, paddingVertical: 10, justifyContent: 'center', alignItems: 'center', borderRadius: radius.pill, backgroundColor: draft.linkMode === mode ? colors.surface : 'transparent' }}>
        <Label size={15} weight="500">{mode === 'url' ? 'Liên kết' : 'Ảnh QR'}</Label>
      </Pressable>)}
    </Glass>}
    {!isAudio && !isQr && <Panel style={{ padding: 0, gap: 0 }}>
      <TextInput ref={textRef} accessibilityLabel={isUrl ? 'Liên kết cần kiểm tra' : 'Nội dung cần kiểm tra'} testID="analysis-input" multiline={!isUrl}
        editable={!pending && !picking} value={draft.text} onChangeText={text => { setDraft(previous => ({ ...previous, text })); setError(''); }}
        placeholder={isUrl ? 'https://…' : draft.kind === 'job' ? 'Dán nội dung tuyển dụng tại đây…' : 'Dán tin nhắn tại đây…'}
        placeholderTextColor={colors.faint} autoCapitalize={isUrl ? 'none' : 'sentences'} autoCorrect={!isUrl}
        keyboardType={isUrl ? 'url' : 'default'} textAlignVertical="top" scrollEnabled={false}
        style={{ color: colors.text, fontSize: 17, lineHeight: 26, padding: 20, minHeight: isUrl ? 88 : 160,
          borderRadius: radius.large }} />
      <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8, paddingHorizontal: 14, paddingBottom: 10 }}>
        <Pressable accessibilityRole="button" accessibilityLabel="Dán từ bộ nhớ tạm" disabled={pending || picking} onPress={paste}
          style={({ pressed }) => ({ minHeight: 44, flexDirection: 'row', alignItems: 'center', gap: 7, paddingHorizontal: 7, opacity: pressed ? 0.55 : 1 })}>
          <Icon name="paste" size={17} color={colors.blue} /><Label size={14} weight="500" style={{ color: colors.blue }}>Dán nội dung</Label>
        </Pressable>
        <Label size={12} style={{ color: draft.text.length > (isUrl ? LIMITS.url : LIMITS.text) ? colors.danger : colors.faint }}>
          {draft.text.length.toLocaleString('vi-VN')} / {(isUrl ? LIMITS.url : LIMITS.text).toLocaleString('vi-VN')}
        </Label>
      </View>
    </Panel>}
    {!isUrl && (draft.media ? <Panel style={{ padding: 14 }}>
      <View style={{ flexDirection: 'row', gap: 12, alignItems: 'center' }}>
        {isAudio ? <View style={{ width: 58, height: 58, borderRadius: 16, backgroundColor: colors.tealBg, justifyContent: 'center', alignItems: 'center' }}><Icon name="wave" color={colors.teal} size={27} /></View>
          : <Image source={{ uri: draft.media.uri }} contentFit="cover" style={{ width: 66, height: 66, borderRadius: 13 }} accessibilityLabel="Ảnh đã chọn" />}
        <View style={{ flex: 1, gap: 3 }}><Label size={15} weight="500" lines={2}>{draft.media.name}</Label><Label size={13} muted>{(draft.media.size / (1024 * 1024)).toFixed(2)} MB</Label></View>
        <IconButton name="close" label="Bỏ tệp đã chọn" onPress={removeFile} disabled={pending} />
      </View>
      {isQr ? <Note text="Giải mã ảnh trên backend. Không tự mở liên kết trong QR." />
        : !isAudio && <><Note text="Ảnh được gửi đến Google để đọc nội dung. Che thông tin riêng trước khi gửi." /><Toggle label="Đồng ý xử lý ảnh" value={imageConsent} onChange={setImageConsent} disabled={pending} /></>}
    </Panel> : <Pressable accessibilityRole="button" accessibilityLabel={isAudio ? 'Chọn bản ghi WAV hoặc MP3' : isQr ? 'Chọn ảnh QR' : 'Chọn ảnh cần kiểm tra'}
      disabled={pending || picking} onPress={() => pick()} testID="choose-file"
      style={({ pressed }) => ({ borderWidth: 1.5, borderStyle: 'dashed', borderColor: colors.line, borderRadius: radius.large,
        minHeight: isAudio || isQr ? 180 : 100, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center', padding: 20, gap: 10, opacity: pressed ? 0.6 : 1 })}>
      {picking ? <ActivityIndicator color={colors.blue} /> : <Icon name={isAudio ? 'wave' : isQr ? 'qr' : 'photo'} size={isAudio || isQr ? 35 : 25} color={colors.blue} />}
      <Label size={16} weight="500">{picking ? 'Đang mở tệp…' : isAudio ? 'Chọn bản ghi' : isQr ? 'Chọn ảnh QR' : 'Thêm ảnh chụp màn hình'}</Label>
      {(isAudio || isQr) && <Label size={13} muted>{isAudio ? 'WAV, MP3 · Tối đa 10 MB' : 'PNG, JPEG · Tối đa 10 MB'}</Label>}
    </Pressable>)}
    {!isAudio && !isUrl && !draft.media && <Button secondary icon="camera" title={isQr ? 'Chụp mã QR' : 'Chụp ảnh'} onPress={() => pick(true)} disabled={pending || picking} />}
    {isAudio && <Panel style={{ gap: 14 }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}><Icon name="lock" color={colors.teal} size={19} /><Label size={15} weight="600">Xử lý âm thanh local</Label></View>
      <Label size={14} muted>Mặc định bản ghi không được gửi đến Google. Kết quả âm thanh đang thử nghiệm, chưa xác thực giọng Việt.</Label>
      <View style={{ height: 1, backgroundColor: colors.line }} />
      <Toggle label="Gửi Google để phân tích lời nói" value={draft.externalAudio} disabled={pending}
        onChange={value => setDraft(previous => ({ ...previous, externalAudio: value }))} />
      {draft.externalAudio && <Note tone="warning" text="Bản ghi có thể chứa thông tin cá nhân. Chỉ gửi khi bạn có quyền sử dụng." />}
    </Panel>}
    {!!error && <Note text={error} tone="danger" />}
    <View style={{ gap: 12 }}>
      <Button title={pending ? 'Đang kiểm tra…' : 'Kiểm tra ngay'} icon="check" onPress={submit} loading={pending} disabled={picking} testID="submit-analysis" />
      {pending && <>
        <Label size={14} muted style={{ textAlign: 'center' }}>{elapsed >= 30 ? 'Dịch vụ vẫn đang xử lý. Bạn có thể hủy và thử lại.' : 'Đang đọc nội dung và đối chiếu dấu hiệu.'}</Label>
        <Button title="Hủy kiểm tra" secondary onPress={() => request.current?.abort()} />
      </>}
      {!pending && !isAudio && <Label size={12} muted style={{ textAlign: 'center' }}>{isUrl ? 'Không tự mở liên kết bạn gửi.' : 'Không gửi mật khẩu hoặc mã OTP đang sử dụng.'}</Label>}
    </View>
  </Screen>;
}
