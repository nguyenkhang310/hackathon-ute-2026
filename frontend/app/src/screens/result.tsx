import { Linking, Platform, Pressable, Share, View } from 'react-native';
import { Stack, router, useLocalSearchParams } from 'expo-router';
import * as Clipboard from 'expo-clipboard';
import { Icon, type IconName } from '@/components/icon';
import { Button, Disclosure, Empty, IconButton, Label, Note, Panel, Screen, Section } from '@/components/ui';
import { MODULE_LABEL, RISK_LABEL, shareText, type Analysis } from '@/lib/analysis';
import knowledge from '@/lib/scam-knowledge.json';
import { useApp } from '@/state/app-state';
import { radius } from '@/theme/tokens';

const STATUS_LABEL = { SUCCEEDED: 'Đã kiểm tra', PARTIAL: 'Chưa hoàn tất', FAILED: 'Chưa kiểm tra được', NOT_SUPPORTED: 'Chưa hỗ trợ' };
type Rule = (typeof knowledge.rules)[keyof typeof knowledge.rules];
function ruleFor(code: string): Rule | undefined { return (knowledge.rules as Record<string, Rule>)[code]; }

function PhishingEvidence({ details }: { details: NonNullable<Analysis['phishing_details']> }) {
  const { colors } = useApp();
  const tiLabels = { MATCH: 'Có trong nguồn cảnh báo', NO_MATCH: 'Chưa thấy trong nguồn cảnh báo', UNAVAILABLE: 'Chưa tra cứu được',
    SKIPPED_SENSITIVE: 'Không gửi liên kết có dữ liệu nhạy cảm', NOT_CONFIGURED: 'Chưa cấu hình nguồn tra cứu' };
  return <Disclosure title="Chi tiết liên kết">
    <Label size={15} weight="500">{tiLabels[details.threat_intelligence.status]}</Label>
    {details.threat_intelligence.provider && <Label size={13} muted>Nguồn: {details.threat_intelligence.provider}</Label>}
    <Label size={14} muted>Chưa có trong nguồn cảnh báo không có nghĩa là an toàn.</Label>
    <View style={{ height: 1, backgroundColor: colors.line }} />
    <Label size={14}>Quy tắc kỹ thuật: {details.rules.status === 'unavailable' ? 'Chưa khả dụng' : `${details.rules.signal_count} dấu hiệu`}</Label>
    <Label size={14}>Ước lượng ML: {details.ml.status === 'ok' && details.ml.probability_phishing !== null
      ? `${(details.ml.probability_phishing * 100).toLocaleString('vi-VN', { maximumFractionDigits: 1 })}%` : 'Chưa có kết quả'}</Label>
    <Label size={13} muted>Ước lượng chưa hiệu chuẩn, không phải điểm rủi ro cuối cùng.</Label>
    {details.explanation_vi && <Label size={15} selectable>{details.explanation_vi}</Label>}
    {details.threat_intelligence.limitations_vi.map((line, index) => <Note key={index} text={line} />)}
  </Disclosure>;
}
export default function Result() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const { colors, results, notify } = useApp();
  const item = results.find(result => result.analysis.case_id === id);
  if (!item) return <Screen footer={false}><Empty icon="clock" title="Kết quả không còn trong phiên này" detail="Thực hiện kiểm tra mới để xem kết quả."><Button title="Kiểm tra nội dung" onPress={() => router.replace('/check')} /></Empty></Screen>;
  const result = item.analysis;
  const risk = result.risk_level;
  const color = risk === 'DANGEROUS' ? colors.danger : risk === 'SUSPICIOUS' ? colors.warning : risk === 'SAFE' ? colors.blue : colors.secondary;
  const bg = risk === 'DANGEROUS' ? colors.dangerBg : risk === 'SUSPICIOUS' ? colors.warningBg : risk === 'SAFE' ? colors.blueBg : colors.raised;
  const icon: IconName = risk === 'DANGEROUS' ? 'danger' : risk === 'SUSPICIOUS' ? 'alert' : risk === 'SAFE' ? 'shield' : 'question';
  const seen = new Set<string>();
  const signals = result.signals.filter(signal => {
    if (!signal.evidence.trim() || seen.has(signal.evidence)) return false;
    seen.add(signal.evidence); return true;
  }).slice(0, 3);
  const externalSources = [...new Map(signals.flatMap(signal => (ruleFor(signal.code)?.source_ids ?? []).map(key =>
    (knowledge.sources as Record<string, (typeof knowledge.sources)[keyof typeof knowledge.sources]>)[key])).filter(Boolean).map(source => [source.url, source])).values()];
  async function copy() {
    try { await Clipboard.setStringAsync(shareText(result)); notify('Đã sao chép kết quả.'); }
    catch { notify('Chưa sao chép được. Hãy thử lại.'); }
  }
  async function share() {
    try {
      if (Platform.OS === 'web' && !navigator.share) { await copy(); return; }
      await Share.share({ title: 'Kết quả kiểm tra · SENTINAL', message: shareText(result) });
    } catch { notify('Chưa chia sẻ được. Bạn có thể sao chép kết quả.'); }
  }
  return <Screen footer={false} testID="result-screen" style={{ gap: 24 }}>
    <Stack.Screen options={{ headerRight: () => <IconButton name="close" label="Đóng kết quả" onPress={() => router.canGoBack() ? router.back() : router.replace('/')} /> }} />
    <View style={{ borderRadius: radius.hero, padding: 24, gap: 18, backgroundColor: bg }}>
      <View style={{ width: 64, height: 64, borderRadius: 22, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' }}><Icon name={icon} size={32} color={color} /></View>
      <View style={{ gap: 7 }}><Label size={13} weight="600" style={{ color }}>{result.analysis_mode === 'MOCK' ? 'DỮ LIỆU GIẢ LẬP' : 'KẾT QUẢ KIỂM TRA'}</Label>
        <Label size={30} weight="700" style={{ color }} selectable>{RISK_LABEL[risk]}</Label>
      </View>
      {result.status === 'PARTIAL' && <Note tone="warning" text="Một phần nội dung chưa được kiểm tra." />}
      {result.status === 'NEED_REVIEW' && <Note text="Cần thêm thông tin hoặc xác minh qua kênh khác." />}
      {result.status === 'ERROR' && <Note tone="danger" text="Chưa kiểm tra được nội dung này. Hãy thử lại sau." />}
    </View>
    {result.reasons_vi.length > 0 && <View style={{ gap: 12 }}><Section title={signals.length ? 'Vì sao có kết quả này?' : 'Nhận xét'} />
      <Panel>{result.reasons_vi.map((reason, index) => <View key={index} style={{ flexDirection: 'row', gap: 10, alignItems: 'flex-start' }}><Icon name="info" size={17} color={color} /><Label size={16} selectable style={{ flex: 1 }}>{reason}</Label></View>)}</Panel>
    </View>}
    {signals.length > 0 && <View style={{ gap: 12 }}><Section title="Dấu hiệu trong nội dung" />
      {signals.map((signal, index) => {
        const reference = ruleFor(signal.code);
        return <Panel key={`${signal.code}-${index}`} style={{ gap: 13 }}>
          <Label size={17} weight="600">{reference?.title_vi ?? signal.message_vi}</Label>
          <View style={{ backgroundColor: colors.raised, borderRadius: 14, padding: 15, borderLeftWidth: 3, borderLeftColor: color }}><Label size={16} selectable>“{signal.evidence}”</Label></View>
          {reference ? <><Label size={15} selectable muted>{reference.why_vi}</Label><Disclosure title="Cách đối chiếu">
            <Label size={14} weight="500">Điều kiện nhận diện</Label><Label size={14} selectable muted>{reference.condition_vi}</Label>
            <Label size={14} weight="500">Chưa đủ để kết luận khi</Label><Label size={14} selectable muted>{reference.insufficient_alone_vi}</Label>
            <Label size={14} selectable muted>{reference.unverified_vi}</Label>
          </Disclosure></> : <Label size={15} selectable muted>{signal.message_vi}</Label>}
        </Panel>;
      })}
    </View>}
    {result.recommendations_vi.length > 0 && <View style={{ gap: 12 }}><Section title="Nên làm gì?" />
      <Panel>{result.recommendations_vi.map((action, index) => <View key={index} style={{ flexDirection: 'row', gap: 12 }}>
        <View style={{ width: 26, height: 26, backgroundColor: colors.tint, borderRadius: 9, alignItems: 'center', justifyContent: 'center' }}><Label size={13} weight="600" style={{ color: colors.onTint }}>{index + 1}</Label></View>
        <Label size={16} selectable style={{ flex: 1 }}>{action}</Label>
      </View>)}</Panel>
    </View>}
    {result.voice_assessment && <Panel style={{ backgroundColor: colors.tealBg }}>
      <View style={{ flexDirection: 'row', gap: 9, alignItems: 'center' }}><Icon name="wave" color={colors.teal} /><Label size={17} weight="600">Âm thanh · Thử nghiệm</Label></View>
      <Label size={15}>{result.voice_assessment.error_code ? 'Chưa phân tích được âm thanh.' : `Đã xử lý ${result.voice_assessment.duration_seconds.toLocaleString('vi-VN', { maximumFractionDigits: 1 })} giây bằng ${result.voice_assessment.model}.`}</Label>
      <Note text="Chưa xác thực giọng thật/giả. Chưa kiểm chứng chất lượng tiếng Việt." />
      {result.voice_assessment.limitations_vi.map((line, index) => <Label key={index} size={14} muted selectable>{line}</Label>)}
    </Panel>}
    {result.transcript_masked_vi && <Disclosure title="Nội dung lời nói"><Label size={15} selectable>{result.transcript_masked_vi}</Label></Disclosure>}
    {result.phishing_details && <PhishingEvidence details={result.phishing_details} />}
    {externalSources.length > 0 && <Disclosure title="Nguồn tham khảo">
      <Label size={13} muted>Hướng dẫn phòng tránh, không phải kết quả xác minh người gửi.</Label>
      {externalSources.map(source => <Pressable key={source.url} accessibilityRole="link" onPress={() => { void Linking.openURL(source.url).catch(() => notify('Chưa mở được nguồn.')); }} style={{ minHeight: 48, paddingVertical: 6, gap: 3 }}>
        <Label size={14} weight="500" style={{ color: colors.blue }}>{source.publisher}</Label><Label size={13} muted>{source.title}</Label>
      </Pressable>)}
    </Disclosure>}
    <Disclosure title="Phạm vi kiểm tra">
      <Label size={14} weight="500">{result.analysis_mode === 'REAL' ? 'Có sử dụng AI' : result.analysis_mode === 'RULES_ONLY' ? 'Kiểm tra bằng quy tắc' : 'Dữ liệu giả lập'}</Label>
      {result.module_statuses.map(module => <View key={module.module} style={{ flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', gap: 5 }}>
        <Label size={14}>{MODULE_LABEL[module.module]}</Label><Label size={14} muted>{STATUS_LABEL[module.status]}</Label>
      </View>)}
      {result.entities.urls.length > 0 && <Label size={14} selectable>Tên miền: {result.entities.urls.join(', ')}</Label>}
      {result.entities.phones_masked.length > 0 && <Label size={14} selectable>Số điện thoại: {result.entities.phones_masked.join(', ')}</Label>}
      {result.entities.bank_accounts_masked.length > 0 && <Label size={14} selectable>Tài khoản: {result.entities.bank_accounts_masked.join(', ')}</Label>}
      {result.limitations_vi.map((line, index) => <Note key={index} text={line} />)}
    </Disclosure>
    <View style={{ flexDirection: 'row', gap: 10 }}><Button title="Sao chép" icon="copy" secondary onPress={copy} style={{ flex: 1 }} /><Button title="Chia sẻ" icon="share" secondary onPress={share} style={{ flex: 1 }} /></View>
    <Button title={result.status === 'ERROR' ? 'Quay lại nội dung' : 'Kiểm tra nội dung khác'} icon={result.status === 'ERROR' ? 'back' : 'plus'}
      onPress={() => {
        if (result.status === 'ERROR' && router.canGoBack()) router.back();
        else { router.dismissAll(); router.navigate('/check'); }
      }} />
    <Label size={12} muted style={{ textAlign: 'center' }}>Luôn xác minh trước khi chuyển tiền hoặc chia sẻ thông tin.</Label>
  </Screen>;
}
