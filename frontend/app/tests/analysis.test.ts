import { checkRoute } from '../src/lib/routes';
import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { analysisSchema, buildRequest, LIMITS, shareText, validateSubmission, type Analysis, type Media, type Submission } from '../src/lib/analysis';
import { createAnalysisClient, ApiError } from '../src/lib/api';
import { ARTICLES, searchArticles, sourcesForArticle } from '../src/lib/guide-data';

const draft = (props: Partial<Submission> = {}): Submission => ({ kind: 'message', text: 'Nội dung tự soạn để kiểm thử.', linkMode: 'url', media: null, externalAudio: false, ...props });
const image = (): Media => ({ uri: 'blob:test', name: 'test.png', mime: 'image/png', size: 4, file: new File(['test'], 'test.png', { type: 'image/png' }) });
const audio = (): Media => ({ uri: 'blob:test', name: 'test.wav', mime: 'audio/wav', size: 4, file: new File(['test'], 'test.wav', { type: 'audio/wav' }) });
const fixture = (props: Partial<Analysis> = {}): Analysis => ({
  case_id: 'unit-fixture', status: 'NEED_REVIEW', category: 'UNKNOWN', risk_level: 'UNKNOWN', risk_score: null,
  analysis_mode: 'MOCK', signals: [], reasons_vi: ['Dữ liệu tự soạn để kiểm thử.'], recommendations_vi: ['Xác minh qua kênh chính thức.'],
  entities: { urls: [], phones_masked: [], bank_accounts_masked: [] }, modules_run: [], module_statuses: [], limitations_vi: ['Fixture test.'], ...props,
});
test('requires text or media and rejects content beyond the contract', () => {
  assert.ok(validateSubmission(draft({ text: '  ' })));
  assert.equal(validateSubmission(draft({ text: 'a'.repeat(LIMITS.text) })), null);
  assert.ok(validateSubmission(draft({ text: 'a'.repeat(LIMITS.text + 1) })));
  assert.equal(validateSubmission(draft({ text: '', media: image() })), null);
});
test('URL validation rejects schemes, credentials and oversized values', () => {
  for (const text of ['', 'bank.invalid', 'javascript:alert(1)', 'file:///test', 'https://user:password@test.invalid', 'https://test.invalid/' + 'a'.repeat(2048)]) {
    assert.ok(validateSubmission(draft({ kind: 'link', text })), text);
  }
  assert.equal(validateSubmission(draft({ kind: 'link', text: 'https://example.invalid/verify' })), null);
});
test('validates media sizes and MIME independently of filename', () => {
  for (const size of [0, -1, Number.NaN, LIMITS.bytes + 1]) assert.ok(validateSubmission(draft({ media: { ...image(), size } })));
  assert.equal(validateSubmission(draft({ media: { ...image(), size: LIMITS.bytes } })), null);
  assert.ok(validateSubmission(draft({ media: { ...image(), mime: 'image/svg+xml', name: 'fake.png' } })));
  assert.ok(validateSubmission(draft({ kind: 'voice', media: image() })));
  assert.ok(validateSubmission(draft({ kind: 'voice', media: { ...audio(), mime: 'audio/mp4', name: 'fake.wav' } })));
  assert.ok(validateSubmission(draft({ kind: 'voice', media: null })));
});
test('JSON transport has the exact public fields and uses the correct hint', () => {
  const json = JSON.parse(buildRequest(draft({ kind: 'job', text: '  Tin tuyển dụng  ' }), false).body as string);
  assert.deepEqual(json, { input_type: 'job', text: 'Tin tuyển dụng', module_hint: 'job_scam', source: 'manual', language: 'vi' });
  assert.equal(JSON.parse(buildRequest(draft({ kind: 'message' }), false).body as string).module_hint, undefined);
});
test('URL mode never sends a stale QR attachment', () => {
  const result = buildRequest(draft({ kind: 'link', text: 'https://example.invalid/', media: image() }), false);
  assert.equal(JSON.parse(result.body as string).input_type, 'url');
});
test('image and QR use multipart without a manually set Content-Type', () => {
  const imageRequest = buildRequest(draft({ media: image(), kind: 'job' }), false);
  assert.equal(imageRequest.headers, undefined);
  assert.equal((imageRequest.body as FormData).get('module_hint'), 'job_scam');
  assert.equal((imageRequest.body as FormData).get('input_type'), 'image');
  const qr = buildRequest(draft({ kind: 'link', text: '', linkMode: 'qr', media: image() }), false).body as FormData;
  assert.equal(qr.get('input_type'), 'qr'); assert.equal(qr.get('module_hint'), 'phishing');
  assert.ok(qr.get('file') instanceof File);
});
test('audio defaults to local_only; external processing requires explicit consent; no transcript text is sent', () => {
  const base = draft({ kind: 'voice', text: 'Never transmit this text.', media: audio() });
  const local = buildRequest(base, false).body as FormData;
  assert.equal(local.get('audio_processing'), 'local_only'); assert.equal(local.get('text'), null);
  assert.equal((buildRequest({ ...base, externalAudio: true }, false).body as FormData).get('audio_processing'), 'external_ai');
});
test('does not invent or downgrade a backend verdict', () => {
  assert.equal(analysisSchema.parse(fixture({ risk_level: 'DANGEROUS', status: 'PARTIAL' })).risk_level, 'DANGEROUS');
  for (const props of [{ risk_level: 'SAFE' as const }, { risk_level: 'SAFE' as const, status: 'ANALYZED' as const }]) assert.throws(() => analysisSchema.parse(fixture(props)));
  assert.equal(analysisSchema.parse(fixture({ risk_level: 'SAFE', status: 'ANALYZED', analysis_mode: 'REAL' })).risk_level, 'SAFE');
  assert.throws(() => analysisSchema.parse({ ...fixture(), risk_score: 99 }));
});
test('rejects malformed output and unauthorized model hard signals', () => {
  assert.throws(() => analysisSchema.parse({ ...fixture(), risk_level: 'TRUSTED' }));
  assert.throws(() => analysisSchema.parse({ ...fixture(), signals: [{ module: 'scam_assistant', code: 'TEST', severity: 'high', hard: true,
    message_vi: 'Test', evidence: 'Test', source: 'model', confidence: 'high', contributors: [] }] }));
});
for (const [status, kind] of [[413, 'too_large'], [415, 'unsupported'], [422, 'invalid'], [429, 'rate_limited'], [503, 'server'], [504, 'timeout']] as const) {
  test(`HTTP ${status} returns a safe ${kind} error without echoing the response body`, async () => {
    const client = createAnalysisClient('/api/v1', false, async () => new Response('private body secret', { status }));
    await assert.rejects(client.analyze(draft(), new AbortController().signal), (error: unknown) => error instanceof ApiError && error.kind === kind && !error.message.includes('secret'));
  });
}
test('validates HTTP 200 and never silently uses a mock', async () => {
  const client = createAnalysisClient('/api/v1', false, async () => Response.json({ unrelated: true }));
  await assert.rejects(client.analyze(draft(), new AbortController().signal), (error: unknown) => error instanceof ApiError && error.kind === 'response');
});
test('sends one request with no-store and preserves response mode', async () => {
  let calls = 0;
  const client = createAnalysisClient('/api/v1/', false, async (url, options) => {
    calls++; assert.equal(url, '/api/v1/analyze'); assert.equal(options?.cache, 'no-store');
    return Response.json(fixture());
  });
  assert.equal((await client.analyze(draft(), new AbortController().signal)).analysis_mode, 'MOCK'); assert.equal(calls, 1);
});
test('a previously cancelled request never reaches the network', async () => {
  const controller = new AbortController(); controller.abort(); let calls = 0;
  const client = createAnalysisClient('/api/v1', false, async () => { calls++; return Response.json(fixture()); });
  await assert.rejects(client.analyze(draft(), controller.signal), (error: unknown) => error instanceof ApiError && error.kind === 'cancelled'); assert.equal(calls, 0);
});
test('timeout aborts transport without retrying', async () => {
  let calls = 0;
  const client = createAnalysisClient('/api/v1', false, async (_url, options) => {
    calls++; return new Promise((_resolve, reject) => options?.signal?.addEventListener('abort', () => reject(new Error('abort'))));
  }, 10);
  await assert.rejects(client.analyze(draft(), new AbortController().signal), (error: unknown) => error instanceof ApiError && error.kind === 'timeout'); assert.equal(calls, 1);
});
test('cancel during response parsing cannot produce a result', async () => {
  const controller = new AbortController();
  const client = createAnalysisClient('/api/v1', false, async () => {
    controller.abort(); return Response.json(fixture());
  });
  await assert.rejects(client.analyze(draft(), controller.signal), (error: unknown) => error instanceof ApiError && error.kind === 'cancelled');
});
test('share text carries mock and partial labels and backend limitations', () => {
  const text = shareText(fixture({ status: 'PARTIAL' }));
  assert.match(text, /Dữ liệu giả lập/); assert.match(text, /chưa hoàn tất/); assert.match(text, /Fixture test/);
});
test('guide search handles Vietnamese without diacritics and empty results', () => {
  assert.ok(searchArticles('lien ket').some(article => article.id === 'link'));
  assert.ok(searchArticles('otp').some(article => article.id === 'otp'));
  assert.equal(searchArticles('zzzz_no_results').length, 0); assert.equal(searchArticles(' ').length, ARTICLES.length);
});
test('app evidence catalog stays identical to web and source links use https', () => {
  const app = JSON.parse(readFileSync(new URL('../src/lib/scam-knowledge.json', import.meta.url), 'utf8'));
  const web = JSON.parse(readFileSync(new URL('../../web/src/lib/scamKnowledge.generated.json', import.meta.url), 'utf8'));
  assert.deepEqual(app, web);
  for (const article of ARTICLES) for (const source of sourcesForArticle(article.id)) assert.ok(source.url.startsWith('https://'));
});

test('invalid, repeated or prototype-named deep-link input never resolves to executable values', () => {
  for (const input of [undefined, '', 'toString', '__proto__', 'constructor', 'https://evil.invalid', ['job', 'link']]) {
    assert.equal(checkRoute(input as string), '/');
  }
  assert.equal(checkRoute('message'), '/message');
});
test('new Job criteria and masked URL observations survive validation without changing the backend verdict', () => {
  const response = fixture();
  const result = analysisSchema.parse({ ...response, risk_level: 'DANGEROUS', job_details: { risk_index: 5, band: 'LOW', band_vi: 'Thấp', headline_vi: 'Mẫu', index_note_vi: 'Không phải xác suất.' } });
  assert.equal(result.risk_level, 'DANGEROUS'); assert.equal(result.job_details?.risk_index, 5);
  assert.equal(analysisSchema.safeParse({ ...result, job_details: { ...result.job_details, risk_index: 101 } }).success, false);
  const phishing = analysisSchema.parse({ ...response, phishing_details: {
    ml: { status: 'unavailable', probability_phishing: null, threshold: null, predicted_phishing: null, model_id: null },
    rules: { status: 'ok', signal_count: 1 }, threat_intelligence: { status: 'SKIPPED_SENSITIVE', provider: null, checked_at: null, threat_types: [], limitations_vi: [] }, stages: [],
    url_findings: [{ display_url: 'https://bank-login.invalid', ascii_hostname: 'bank-login.invalid', unicode_hostname: 'bank-login.invalid',
      observations: [{ code: 'SYNTHETIC', severity: 'low', start: 8, end: 18, message_vi: 'Mẫu đã che query.', example_vi: 'bank-login.invalid' }] }],
  } });
  assert.equal(phishing.phishing_details?.url_findings?.[0].observations[0].example_vi, 'bank-login.invalid');
});
