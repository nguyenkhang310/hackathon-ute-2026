import { useCallback, useEffect, useRef, useState, type ComponentRef } from 'react';
import { Keyboard, Platform, Pressable, TextInput, View } from 'react-native';
import { Stack, router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import * as Clipboard from 'expo-clipboard';
import { Image } from 'expo-image';
import { Icon } from '@/components/icon';
import { Button, Disclosure, IconButton, Label, Note, Panel, Row, Screen } from '@/components/ui';
import { Toggle } from '@/components/toggle';
import { LIMITS, validateSubmission, type CheckKind, type Media, type Submission } from '@/lib/analysis';
import { ApiError, createAnalysisClient } from '@/lib/api';
import { chooseFile, releaseMedia, takePhoto } from '@/lib/media';
import { useApp } from '@/state/app-state';
import { radius } from '@/theme/tokens';
import { ModuleHeader } from '@/components/tab-stack';
import { sampleMedia } from '@/lib/samples';

const baseUrl = (Platform.OS === 'web' && __DEV__ ? '/api/v1' : process.env.EXPO_PUBLIC_API_URL) ?? (Platform.OS === 'web' ? '/api/v1' : Platform.OS === 'android' ? 'http://10.0.2.2:8000/api/v1' : 'http://127.0.0.1:8000/api/v1');
const client = createAnalysisClient(baseUrl, Platform.OS !== 'web');
const blank = (kind: CheckKind): Submission => ({ kind, text: '', media: null, linkMode: 'url', externalAudio: false });

export function CheckScreen({ kind }: { kind: CheckKind }) {
  const { url } = useLocalSearchParams<{ url?: string }>();
  const initialText = kind === 'link' && typeof url === 'string' && /^https?:\/\//i.test(url) ? url.slice(0, LIMITS.url) : undefined;
  return <CheckForm key={`${kind}-${initialText ?? ''}`} initialKind={kind} initialText={initialText} />;
}

function CheckForm({ initialKind, initialText }: { initialKind: CheckKind; initialText?: string }) {
  const { colors, addResult, notify, readDraft, saveDraft } = useApp();
  const [draft, setDraft] = useState<Submission>(() => initialText ? { ...blank(initialKind), text: initialText } : readDraft(initialKind) ?? blank(initialKind));
  const [pending, setPending] = useState(false);
  const [picking, setPicking] = useState(false);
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
      else notify('Chưa có nội dung để dán.');
    } catch { notify('Chưa đọc được bộ nhớ tạm. Bạn có thể dán trực tiếp vào ô nhập.'); }
  }
  async function loadSample(kind: 'image' | 'qr' | 'audio') {
    if (picking || pending) return; setPicking(true); setError('');
    try { const media = await sampleMedia(kind); if (!alive.current) return;
      releaseMedia(mediaRef.current); mediaRef.current = media; setImageConsent(false);
      setDraft(previous => ({ ...previous, media, text: '', linkMode: kind === 'qr' ? 'qr' : previous.linkMode }));
    } catch { if (alive.current) setError('Chưa mở được tệp mẫu. Bạn có thể chọn tệp của mình.'); }
    finally { if (alive.current) setPicking(false); }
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
  const isUrl = draft.kind === 'link' && draft.linkMode === 'url';
  const isQr = draft.kind === 'link' && draft.linkMode === 'qr';
  const isAudio = draft.kind === 'voice';
  return <Screen testID={`${draft.kind}-screen`} style={{ gap: 24 }}>
    <Stack.Screen options={{ title: { message: 'Tin nhắn', link: 'Liên kết', job: 'Tuyển dụng', voice: 'Giọng nói' }[draft.kind] }} />
    <ModuleHeader title={{ message: 'Tin nhắn', link: 'Liên kết', job: 'Tuyển dụng', voice: 'Giọng nói' }[draft.kind]} />
    {draft.kind === 'link' && <View style={{ flexDirection: 'row', padding: 3, backgroundColor: colors.raised, borderRadius: 9 }}>
      {(['url', 'qr'] as const).map(mode => <Pressable key={mode} accessibilityRole="tab" accessibilityLabel={mode === 'url' ? 'Liên kết' : 'Ảnh QR'}
        accessibilityState={{ selected: draft.linkMode === mode }} disabled={pending || picking}
        onPress={() => { removeFile(); setDraft(previous => ({ ...previous, linkMode: mode, text: '' })); }}
        style={{ flex: 1, minHeight: 40, paddingVertical: 9, alignItems: 'center', justifyContent: 'center', borderRadius: 7,
          backgroundColor: draft.linkMode === mode ? colors.surface : 'transparent' }}>
        <Label size={15} weight="500">{mode === 'url' ? 'Liên kết' : 'Ảnh QR'}</Label>
      </Pressable>)}
    </View>}
    {!isAudio && !isQr && <View style={{ gap: 8 }}>
      <View style={{ backgroundColor: colors.raised, borderRadius: radius.medium }}>
        <TextInput ref={textRef} accessibilityLabel={isUrl ? 'Liên kết cần kiểm tra' : 'Nội dung cần kiểm tra'} testID="analysis-input" multiline={!isUrl}
          editable={!pending && !picking} value={draft.text} onChangeText={text => { setDraft(previous => ({ ...previous, text })); setError(''); }}
          placeholder={isUrl ? 'https://…' : draft.kind === 'job' ? 'Nhập nội dung tuyển dụng…' : 'Nhập hoặc dán tin nhắn…'}
          placeholderTextColor={colors.faint} autoCapitalize={isUrl ? 'none' : 'sentences'} autoCorrect={!isUrl}
          keyboardType={isUrl ? 'url' : 'default'} textAlignVertical="top" scrollEnabled={false}
          style={{ color: colors.text, fontSize: 17, lineHeight: 25, padding: 16, minHeight: isUrl ? 62 : 176, borderRadius: radius.medium }} />
      </View>
      {draft.text.length > 0 && <Label size={13} style={{ textAlign: 'right', color: draft.text.length > (isUrl ? LIMITS.url : LIMITS.text) ? colors.danger : colors.faint }}>
        {draft.text.length.toLocaleString('vi-VN')} / {(isUrl ? LIMITS.url : LIMITS.text).toLocaleString('vi-VN')}
      </Label>}
    </View>}
    <Panel style={{ gap: 0 }}>
      {!isAudio && !isQr && <Row title="Dán nội dung" icon="paste" onPress={paste} disabled={pending || picking} last={isUrl} />}
      {!isUrl && !draft.media && <>
        <Row title={picking ? 'Đang mở tệp…' : isAudio ? 'Chọn bản ghi' : isQr ? 'Chọn ảnh QR' : 'Thêm ảnh'}
          icon={isAudio ? 'wave' : isQr ? 'qr' : 'photo'} onPress={() => pick()} disabled={pending || picking} testID="choose-file" last={isAudio} />
        {!isAudio && <Row title={isQr ? 'Chụp mã QR' : 'Chụp ảnh'} icon="camera" onPress={() => pick(true)} disabled={pending || picking} last />}
      </>}
    </Panel>
    {draft.media && <View style={{ gap: 16 }}>
      <View style={{ flexDirection: 'row', gap: 14, alignItems: 'center', paddingVertical: 8 }}>
        {isAudio ? <Icon name="wave" size={32} />
          : <Image source={{ uri: draft.media.uri }} contentFit="cover" style={{ width: 64, height: 64, borderRadius: 8 }} accessibilityLabel="Ảnh đã chọn" />}
        <View style={{ flex: 1, gap: 3 }}><Label size={16} lines={2}>{draft.media.name}</Label><Label size={13} muted>{(draft.media.size / (1024 * 1024)).toFixed(2)} MB</Label></View>
        <IconButton name="close" label="Bỏ tệp đã chọn" onPress={removeFile} disabled={pending} />
      </View>
      {isQr ? <Note text="Không tự mở liên kết trong QR." /> : !isAudio && <>
        <Note text="Ảnh được gửi đến Google để đọc nội dung. Che thông tin riêng trước khi gửi." />
        <Toggle label="Đồng ý xử lý ảnh" value={imageConsent} onChange={setImageConsent} disabled={pending} />
      </>}
    </View>}
    {isAudio && <View style={{ gap: 12 }}>
      <Label size={14} muted>WAV, MP3 · 2–60 giây · Tối đa 10 MB</Label>
      <Toggle label="Gửi Google để phân tích lời nói" value={draft.externalAudio} disabled={pending}
        onChange={value => setDraft(previous => ({ ...previous, externalAudio: value }))} />
      <Disclosure title="Cách xử lý bản ghi">
        <Label size={15} muted>Mặc định bản ghi chỉ xử lý trên máy chủ, không gửi đến Google.</Label>
        <Label size={15} muted>Kết quả đang thử nghiệm, chưa xác thực giọng thật hay giả tiếng Việt.</Label>
      </Disclosure>
      {draft.externalAudio && <Note text="Bản ghi có thể chứa thông tin cá nhân. Chỉ gửi khi bạn có quyền sử dụng." />}
    </View>}
    {!!error && <View accessibilityRole="alert"><Note text={error} tone="danger" /></View>}
    <View style={{ gap: 12, paddingTop: 4 }}>
      <Button title={pending ? 'Đang kiểm tra…' : 'Kiểm tra'} onPress={submit} loading={pending} disabled={picking} testID="submit-analysis" />
      {pending && <>
        {elapsed >= 30 && <Label size={14} muted style={{ textAlign: 'center' }}>Bạn có thể hủy và thử lại.</Label>}
        <Button title="Hủy kiểm tra" secondary onPress={() => request.current?.abort()} />
      </>}
    </View>
    <Disclosure title="Thử với ví dụ">
      <Label size={13} muted>Nội dung tự soạn để thử. Chỉ gửi tới API khi bạn bấm Kiểm tra.</Label>
      {!isAudio && <Row title={draft.kind === 'link' ? 'Liên kết .invalid' : draft.kind === 'job' ? 'Tin yêu cầu phí kích hoạt' : 'Tin yêu cầu mã OTP'} disabled={picking || pending}
        onPress={() => { removeFile(); setDraft(previous => ({ ...previous, text: draft.kind === 'link' ? 'https://sentinal-sample.invalid/' : draft.kind === 'job' ? 'Tuyển cộng tác viên online. Chuyển phí kích hoạt 500.000 đồng trước khi nhận việc.' : 'Tài khoản sắp bị khóa. Hãy gửi mã OTP để xác minh ngay.', linkMode: 'url' })); }} last />}
      <Row title={isAudio ? 'WAV im lặng 2,5 giây' : draft.kind === 'link' ? 'Ảnh QR .invalid' : 'Ảnh tin nhắn OTP'} disabled={picking || pending}
        onPress={() => loadSample(isAudio ? 'audio' : draft.kind === 'link' ? 'qr' : 'image')} last />
      {isAudio && <Note text="Bản ghi mẫu không có lời nói; dùng để xem cách xử lý dữ liệu chưa đủ, không đánh giá chất lượng nhận diện giọng giả." />}
    </Disclosure>
  </Screen>;
}
