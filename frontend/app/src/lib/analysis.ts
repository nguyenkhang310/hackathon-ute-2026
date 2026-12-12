import { z } from 'zod';

const moduleName = z.enum(['scam_assistant', 'phishing', 'job_scam', 'voice_scam']);
const line = z.string().max(10000);
const lines = z.array(line).max(200);
const signal = z.object({
  module: moduleName, code: z.string(), severity: z.enum(['low', 'medium', 'high', 'critical']),
  hard: z.boolean(), message_vi: line, evidence: z.string().max(320),
  source: z.enum(['rule', 'model', 'reputation']), confidence: z.enum(['low', 'medium', 'high']),
  contributors: z.array(z.object({ module: moduleName, source: z.enum(['rule', 'model', 'reputation']) })),
});
const voice = z.object({
  model: z.string(), status: z.string(), authenticity: z.literal('UNKNOWN'),
  vietnamese_validated: z.literal(false), duration_seconds: z.number().nonnegative(),
  elapsed_seconds: z.number().nonnegative(), error_code: z.string().nullable(),
  segments: z.array(z.object({ start_seconds: z.number(), end_seconds: z.number(),
    bonafide_logit: z.number().finite(), spoof_logit: z.number().finite(), model_preference: z.string() })),
  limitations_vi: lines,
  acoustic_summary: z.object({ spoof_margin: z.number().finite(), conflicting_segments: z.boolean() }).nullish(),
});
const phishing = z.object({
  url_findings: z.array(z.object({ display_url: line, ascii_hostname: line, unicode_hostname: line,
    observations: z.array(z.object({ code: z.string(), severity: z.string(), start: z.number(), end: z.number(), message_vi: line, example_vi: line })) })).optional(),
  ml: z.object({ status: z.enum(['ok', 'unavailable', 'invalid']), probability_phishing: z.number().min(0).max(1).nullable(),
    threshold: z.number().min(0).max(1).nullable(), predicted_phishing: z.boolean().nullable(), model_id: z.string().nullable() }),
  rules: z.object({ status: z.enum(['ok', 'partial', 'unavailable']), signal_count: z.number().int().nonnegative() }),
  threat_intelligence: z.object({ status: z.enum(['MATCH', 'NO_MATCH', 'UNAVAILABLE', 'SKIPPED_SENSITIVE', 'NOT_CONFIGURED']),
    provider: z.string().nullable(), checked_at: z.string().nullable(), threat_types: lines, limitations_vi: lines }),
  stages: z.array(z.object({ name: z.string(), status: z.string(), detail_vi: line })),
  explanation_vi: line.optional(),
  evaluation: z.object({ model_id: z.string(), dataset: z.string(), status: z.literal('EXPLORATORY_REUSED_TEST_SPLIT'),
    test_urls: z.number().int().nonnegative(), unseen_domains: z.number().int().nonnegative(), threshold: z.number(), feature_names: lines,
    methods: z.array(z.object({ name: z.string(), precision: z.number(), recall: z.number(), f1: z.number(), p95_ms: z.number().nullable(),
      matrix: z.tuple([z.tuple([z.number(), z.number()]), z.tuple([z.number(), z.number()])]) })), limitations_vi: lines }).optional(),
});
const job = z.object({ risk_index: z.number().int().min(0).max(100).nullable(), band: z.enum(['LOW', 'CAUTION', 'HIGH', 'VERY_HIGH', 'INSUFFICIENT']),
  band_vi: line, index_note_vi: line, headline_vi: line,
  criteria: z.array(z.object({ code: z.string(), label_vi: line, status: z.enum(['HIT', 'CLEAR']), points: z.number(), why_vi: line, advice_vi: line,
    evidence: line.nullable(), basis: z.array(z.object({ title: line, url: z.string() })) })).optional(),
  wage: z.object({ explanation_vi: line }).nullish(), floors_vi: lines.optional(), verify_steps_vi: lines.optional(), not_checked_vi: lines.optional() });
export const analysisSchema = z.object({
  case_id: z.string().min(1), status: z.enum(['ANALYZED', 'NEED_REVIEW', 'PARTIAL', 'ERROR']),
  category: z.enum(['PHISHING', 'GENERIC_SCAM', 'VOICE_SCAM', 'JOB_SCAM', 'MULTI', 'UNKNOWN']),
  risk_level: z.enum(['SAFE', 'SUSPICIOUS', 'DANGEROUS', 'UNKNOWN']), risk_score: z.null(),
  analysis_mode: z.enum(['REAL', 'RULES_ONLY', 'MOCK']), signals: z.array(signal).max(200),
  reasons_vi: lines.max(3), recommendations_vi: lines.max(3),
  entities: z.object({ urls: lines, phones_masked: lines, bank_accounts_masked: lines }),
  modules_run: z.array(moduleName), module_statuses: z.array(z.object({ module: moduleName,
    status: z.enum(['SUCCEEDED', 'PARTIAL', 'FAILED', 'NOT_SUPPORTED']), error_code: z.string().nullable() })),
  limitations_vi: lines, transcript_masked_vi: line.nullish(),
  voice_assessment: voice.nullish(), phishing_details: phishing.nullish(), job_details: job.nullish(),
}).superRefine((value, ctx) => {
  if (value.risk_level === 'SAFE' && (value.status !== 'ANALYZED' || value.analysis_mode !== 'REAL' || value.signals.length)) {
    ctx.addIssue({ code: 'custom', message: 'Incomplete assessment cannot be SAFE' });
  }
  if (value.signals.some(s => s.hard && (s.source !== 'rule' || !['high', 'critical'].includes(s.severity)))) {
    ctx.addIssue({ code: 'custom', message: 'Invalid hard signal' });
  }
});

export type Analysis = z.infer<typeof analysisSchema>;
export type CheckKind = 'message' | 'link' | 'job' | 'voice';
export type Risk = Analysis['risk_level'];
export type Media = { uri: string; name: string; mime: string; size: number; file?: File; owned?: boolean };
export type Submission = {
  kind: CheckKind; text: string; linkMode: 'url' | 'qr'; media: Media | null; externalAudio: boolean;
};
export const LIMITS = { text: 10000, url: 2048, bytes: 10 * 1024 * 1024 };
export const CHECKS = [
  { id: 'message', title: 'Tin nhắn & ảnh', short: 'Tin nhắn', icon: 'message', detail: 'Tin nhắn, ảnh chụp màn hình' },
  { id: 'link', title: 'Liên kết & QR', short: 'Liên kết', icon: 'link', detail: 'Địa chỉ web, mã QR' },
  { id: 'job', title: 'Tuyển dụng', short: 'Việc làm', icon: 'briefcase', detail: 'Tin tuyển dụng, lời mời làm việc' },
  { id: 'voice', title: 'Giọng nói', short: 'Giọng nói', icon: 'wave', detail: 'Bản ghi WAV hoặc MP3' },
] as const;
export const RISK_LABEL: Record<Risk, string> = {
  SAFE: 'Chưa thấy dấu hiệu rõ ràng', SUSPICIOUS: 'Cần kiểm tra thêm',
  DANGEROUS: 'Nguy cơ cao', UNKNOWN: 'Chưa đủ dữ liệu',
};
export const MODULE_LABEL: Record<string, string> = {
  scam_assistant: 'Nội dung tin nhắn', phishing: 'Liên kết', job_scam: 'Tuyển dụng', voice_scam: 'Giọng nói',
};

export function validateSubmission(draft: Submission): string | null {
  const text = draft.text.trim();
  if (draft.kind === 'link' && draft.linkMode === 'url') {
    if (!text) return 'Dán liên kết bạn muốn kiểm tra.';
    if (text.length > LIMITS.url) return 'Liên kết vượt quá 2.048 ký tự.';
    try {
      const url = new URL(text);
      if (!['https:', 'http:'].includes(url.protocol) || !url.hostname || url.username || url.password) throw new Error();
    } catch { return 'Nhập liên kết đầy đủ, bắt đầu bằng https:// hoặc http://.'; }
    return null;
  }
  if (text.length > LIMITS.text) return 'Nội dung vượt quá 10.000 ký tự.';
  if (draft.kind === 'voice' || (draft.kind === 'link' && draft.linkMode === 'qr')) {
    if (!draft.media) return draft.kind === 'voice' ? 'Chọn bản ghi WAV hoặc MP3.' : 'Chọn ảnh có mã QR.';
  } else if (!text && !draft.media) return 'Nhập nội dung hoặc chọn ảnh cần kiểm tra.';
  if (draft.media) {
    if (!Number.isFinite(draft.media.size) || draft.media.size <= 0) return 'Tệp trống hoặc không đọc được dung lượng.';
    if (draft.media.size > LIMITS.bytes) return 'Chọn tệp không quá 10 MB.';
    const valid = draft.kind === 'voice'
      ? ['audio/wav', 'audio/x-wav', 'audio/wave', 'audio/mpeg', 'audio/mp3'].includes(draft.media.mime)
      : ['image/png', 'image/jpeg'].includes(draft.media.mime);
    if (!valid) return draft.kind === 'voice' ? 'Chỉ nhận WAV hoặc MP3. Chưa hỗ trợ M4A.' : 'Chỉ nhận ảnh PNG hoặc JPEG.';
  }
  return null;
}

export function buildRequest(draft: Submission, native: boolean): { body: string | FormData; headers?: Record<string, string> } {
  const problem = validateSubmission(draft);
  if (problem) throw new Error(problem);
  const media = draft.kind === 'link' && draft.linkMode === 'url' ? null : draft.media;
  const inputType = draft.kind === 'voice' ? 'audio' : media ? (draft.kind === 'link' ? 'qr' : 'image')
    : draft.kind === 'link' ? 'url' : draft.kind === 'job' ? 'job' : 'text';
  const hint = draft.kind === 'job' ? 'job_scam' : draft.kind === 'voice' ? 'voice_scam' : draft.kind === 'link' ? 'phishing' : undefined;
  if (!media) return { body: JSON.stringify({ input_type: inputType,
    ...(inputType === 'url' ? { url: draft.text.trim() } : { text: draft.text.trim() }),
    ...(hint && { module_hint: hint }), source: 'manual', language: 'vi' }), headers: { 'Content-Type': 'application/json' } };
  const form = new FormData();
  form.append('input_type', inputType);
  form.append('source', 'manual'); form.append('language', 'vi');
  if (hint) form.append('module_hint', hint);
  if (draft.kind === 'voice') form.append('audio_processing', draft.externalAudio ? 'external_ai' : 'local_only');
  else if (draft.text.trim()) form.append('text', draft.text.trim());
  if (native) form.append('file', { uri: media.uri, name: media.name, type: media.mime } as unknown as Blob);
  else {
    if (!media.file) throw new Error('Không đọc được tệp. Hãy chọn lại.');
    form.append('file', media.file, media.name);
  }
  return { body: form };
}

export function shareText(result: Analysis): string {
  return ['ShipCODE SENTINAL', RISK_LABEL[result.risk_level],
    ...(result.analysis_mode === 'MOCK' ? ['Dữ liệu giả lập'] : []),
    ...(result.status !== 'ANALYZED' ? ['Kết quả chưa hoàn tất.'] : []), '',
    ...result.reasons_vi.map(s => `• ${s}`), '', 'Nên làm gì',
    ...result.recommendations_vi.map(s => `• ${s}`),
    ...(result.limitations_vi.length ? ['', 'Lưu ý', ...result.limitations_vi.map(s => `• ${s}`)] : []),
  ].join('\n');
}
