import { Platform, Pressable, Share, View } from 'react-native';
import { Stack, router, useLocalSearchParams } from 'expo-router';
import * as Clipboard from 'expo-clipboard';
import { Icon, type IconName } from '@/components/icon';
import { Button, Disclosure, Empty, IconButton, Label, Note, Panel, Screen, Section } from '@/components/ui';
import { MODULE_LABEL, RISK_LABEL, shareText, type Analysis } from '@/lib/analysis';
import knowledge from '@/lib/scam-knowledge.json';
import { useApp } from '@/state/app-state';
import { checkRoute } from '@/lib/routes';
import { AgentSuggestion } from '@/components/agent-suggestion';
import { openExternal } from '@/lib/open-external';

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
    {details.url_findings?.map((finding, index) => <View key={index} style={{ gap: 8 }}><Label size={16} selectable weight="600">{finding.display_url}</Label>
      <Label size={13} muted selectable>Tên miền ASCII: {finding.ascii_hostname}</Label>
      {finding.observations.map((observation, i) => <View key={i} style={{ gap: 4 }}><Label size={14}>{observation.message_vi}</Label><Label size={13} muted selectable>{observation.example_vi}</Label></View>)}
    </View>)}
    <View style={{ height: 1, backgroundColor: colors.line }} />
    <Label size={14}>Quy tắc kỹ thuật: {details.rules.status === 'unavailable' ? 'Chưa khả dụng' : `${details.rules.signal_count} dấu hiệu`}</Label>
    <Label size={14}>Ước lượng ML: {details.ml.status === 'ok' && details.ml.probability_phishing !== null
      ? `${(details.ml.probability_phishing * 100).toLocaleString('vi-VN', { maximumFractionDigits: 1 })}%` : 'Chưa có kết quả'}</Label>
    <Label size={13} muted>Ước lượng chưa hiệu chuẩn, không phải điểm rủi ro cuối cùng.</Label>
    {details.explanation_vi && <Label size={15} selectable>{details.explanation_vi}</Label>}
    {details.threat_intelligence.limitations_vi.map((line, index) => <Note key={index} text={line} />)}
    {details.evaluation && <Disclosure title="Đánh giá mô hình"><Label size={14}>{details.evaluation.dataset} · {details.evaluation.test_urls.toLocaleString('vi-VN')} URL thử nghiệm</Label>
      <Note text="Kết quả thăm dò trên tập kiểm thử đã được dùng lại. Không phải độ chính xác của liên kết bạn gửi." />
      {details.evaluation.methods.map(method => <View key={method.name} style={{ gap: 4 }}><Label size={15} weight="600">{method.name}</Label>
        <Label size={13}>Precision {(method.precision * 100).toFixed(1)}% · Recall {(method.recall * 100).toFixed(1)}% · F1 {(method.f1 * 100).toFixed(1)}%</Label>
        <Label size={13} selectable>TN {method.matrix[0][0]} · FP {method.matrix[0][1]} · FN {method.matrix[1][0]} · TP {method.matrix[1][1]}</Label>
      </View>)}{details.evaluation.limitations_vi.map((line, index) => <Note key={index} text={line} />)}
    </Disclosure>}
  </Disclosure>;
}
export default function Result() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const { colors, results, notify } = useApp();
  const item = results.find(result => result.analysis.case_id === id);
  if (!item) return <Screen footer={false}><Empty icon="clock" title="Kết quả không còn trong phiên này" detail="Thực hiện kiểm tra mới để xem kết quả."><Button title="Kiểm tra nội dung" onPress={() => router.replace('/check')} /></Empty></Screen>;
  const result = item.analysis;
  const risk = result.risk_level;
  const color = risk === 'DANGEROUS' ? colors.danger : risk === 'SUSPICIOUS' ? colors.warning : risk === 'SAFE' ? colors.text : colors.secondary;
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
    <View style={{ gap: 16, paddingTop: 8, paddingBottom: 24, borderBottomWidth: 0.5, borderBottomColor: colors.line }}>
      {result.analysis_mode === 'MOCK' && <Label size={14} muted>Dữ liệu giả lập</Label>}
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}><Icon name={icon} size={27} color={color} />
        <Label size={28} weight="700" style={{ color, flex: 1 }} selectable>{RISK_LABEL[risk]}</Label>
      </View>
      {result.status === 'PARTIAL' && <Note tone="warning" text="Một phần nội dung chưa được kiểm tra." />}
      {result.status === 'NEED_REVIEW' && <Note text="Cần thêm thông tin hoặc xác minh qua kênh khác." />}
      {result.status === 'ERROR' && <Note tone="danger" text="Chưa kiểm tra được nội dung này. Hãy thử lại sau." />}
    </View>
    {result.recommendations_vi.length > 0 && <View style={{ gap: 16 }}><Section title="Nên làm gì" />
      <Panel>{result.recommendations_vi.map((action, index) => <View key={index} style={{ flexDirection: 'row', gap: 12 }}>
        <Label size={17} muted style={{ width: 20 }}>{index + 1}.</Label>
        <Label size={16} selectable style={{ flex: 1 }}>{action}</Label>
      </View>)}</Panel>
    </View>}
    <AgentSuggestion caseId={result.case_id} risk={risk} mode={result.analysis_mode} />
    {result.job_details && <Panel><Section title="Đánh giá tuyển dụng" />
      <Label size={26} weight="600">{result.job_details.risk_index === null ? 'Chưa đủ nội dung để chấm' : `${result.job_details.band === 'LOW' ? 'Rủi ro thấp' : result.job_details.band_vi} · ${result.job_details.risk_index}/100`}</Label>
      <Note text={result.job_details.index_note_vi} /><Label size={16}>{result.job_details.headline_vi}</Label>
      {result.job_details.wage && <Disclosure title="Mức lương và giả định"><Label size={15} selectable>{result.job_details.wage.explanation_vi}</Label></Disclosure>}
      {!!result.job_details.criteria?.length && <Disclosure title="Các tiêu chí đã xét">{result.job_details.criteria.map(criterion => <View key={criterion.code} style={{ gap: 6, paddingBottom: 12 }}>
        <Label size={16} weight="600">{criterion.label_vi} · {criterion.status === 'HIT' ? `${criterion.points > 0 ? '+' : ''}${criterion.points} điểm` : 'Chưa thấy dấu hiệu'}</Label>
        {criterion.evidence && <Label size={15} selectable>“{criterion.evidence}”</Label>}<Label size={14}>{criterion.why_vi}</Label><Label size={14} muted>{criterion.advice_vi}</Label>
        {criterion.basis.map((source, index) => <Pressable key={index} accessibilityRole="link" onPress={() => { openExternal(source.url).then(ok => { if (!ok) notify('Nguồn này không phải liên kết an toàn.'); }, () => notify('Chưa mở được nguồn.')); }} style={{ minHeight: 44, justifyContent: 'center' }}><Label size={13}>{source.title}</Label></Pressable>)}
      </View>)}</Disclosure>}
      <Disclosure title="Cần tự xác minh">{[...(result.job_details.verify_steps_vi ?? []), ...(result.job_details.not_checked_vi ?? []), ...(result.job_details.floors_vi ?? [])].map((line, index) => <Note key={index} text={line} />)}</Disclosure>
    </Panel>}
    {result.reasons_vi.length > 0 && <View style={{ gap: 12 }}><Section title="Nhận xét" />
      <Panel>{result.reasons_vi.map((reason, index) => <Label key={index} size={17} selectable>{reason}</Label>)}</Panel>
    </View>}
    {signals.length > 0 && <View style={{ gap: 16 }}><Section title="Dấu hiệu" />
      {signals.map((signal, index) => {
        const reference = ruleFor(signal.code);
        return <Panel key={`${signal.code}-${index}`} style={{ gap: 13 }}>
          <Label size={17} weight="600">{reference?.title_vi ?? signal.message_vi}</Label>
          <View style={{ backgroundColor: colors.raised, borderRadius: 10, padding: 15 }}><Label size={17} selectable>“{signal.evidence}”</Label></View>
          {reference ? <><Label size={15} selectable muted>{reference.why_vi}</Label><Disclosure title="Cách đối chiếu">
            <Label size={14} weight="500">Điều kiện nhận diện</Label><Label size={14} selectable muted>{reference.condition_vi}</Label>
            <Label size={14} weight="500">Chưa đủ để kết luận khi</Label><Label size={14} selectable muted>{reference.insufficient_alone_vi}</Label>
            <Label size={14} selectable muted>{reference.unverified_vi}</Label>
          </Disclosure></> : <Label size={15} selectable muted>{signal.message_vi}</Label>}
        </Panel>;
      })}
    </View>}
    {result.voice_assessment && <Panel>
      <Label size={21} weight="600">Âm thanh</Label>
      <Label size={15}>{result.voice_assessment.error_code ? 'Chưa phân tích được âm thanh.' : `Thời lượng ${result.voice_assessment.duration_seconds.toLocaleString('vi-VN', { maximumFractionDigits: 1 })} giây.`}</Label>
      <Note text="Chưa xác thực giọng thật/giả. Chưa kiểm chứng chất lượng tiếng Việt." />
      {result.voice_assessment.acoustic_summary && <Disclosure title="Chi tiết âm học"><Label size={14}>Biên logit: {result.voice_assessment.acoustic_summary.spoof_margin.toFixed(3)}</Label>
        <Note text="Đây là đầu ra mô hình chưa hiệu chuẩn, không phải phần trăm giọng giả." />
        {result.voice_assessment.acoustic_summary.conflicting_segments && <Note text="Các đoạn có xu hướng khác nhau; cần nghe lại và đối chiếu." />}
      </Disclosure>}
      {result.voice_assessment.limitations_vi.map((line, index) => <Label key={index} size={14} muted selectable>{line}</Label>)}
    </Panel>}
    {result.transcript_masked_vi && <Disclosure title="Nội dung lời nói"><Label size={15} selectable>{result.transcript_masked_vi}</Label></Disclosure>}
    {result.phishing_details && <PhishingEvidence details={result.phishing_details} />}
    {externalSources.length > 0 && <Disclosure title="Nguồn tham khảo">
      <Label size={13} muted>Hướng dẫn phòng tránh, không phải kết quả xác minh người gửi.</Label>
      {externalSources.map(source => <Pressable key={source.url} accessibilityRole="link" onPress={() => { openExternal(source.url).then(ok => { if (!ok) notify('Nguồn này không phải liên kết an toàn.'); }, () => notify('Chưa mở được nguồn.')); }} style={{ minHeight: 48, paddingVertical: 6, gap: 3 }}>
        <Label size={14} weight="500" style={{ color: colors.text }}>{source.publisher}</Label><Label size={13} muted>{source.title}</Label>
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
        else { router.dismissAll(); router.navigate(checkRoute(item.kind)); }
      }} />
    <Label size={12} muted style={{ textAlign: 'center' }}>Luôn xác minh trước khi chuyển tiền hoặc chia sẻ thông tin.</Label>
  </Screen>;
}
