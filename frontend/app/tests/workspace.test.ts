import assert from 'node:assert/strict';
import test from 'node:test';
import { readFile } from 'node:fs/promises';
import { PAGE_ROUTES, logsCsv, summarize, maskPhone } from '../src/lib/workspace';
import { analysisSchema } from '../src/lib/analysis';
import { makeSampleHistory } from '../src/lib/sample-history';
import { checkRoute } from '../src/lib/routes';

test('every destination exposed by the current web has an app destination', async () => {
  const web = await readFile(new URL('../../web/src/lib/pages.ts', import.meta.url), 'utf8');
  const ids = [...web.split('export const NAV_GROUPS')[0].matchAll(/id: '([^']+)', label:/g)].map(match => match[1]);
  assert.equal(ids.length, 14);
  assert.deepEqual(Object.keys(PAGE_ROUTES).sort(), ids.sort());
});
test('invalid, repeated or prototype-named deep-link input never resolves to executable values', () => {
  for (const input of [undefined, '', 'toString', '__proto__', 'constructor', 'https://evil.invalid', ['job', 'link']]) {
    assert.equal(checkRoute(input as string), '/scan');
  }
  assert.equal(checkRoute('message'), '/message');
});
test('summary counts only the selected local days, excludes future rows and keeps UNKNOWN separate', () => {
  const now = new Date(2026, 11, 12, 15).getTime();
  const sample = makeSampleHistory()[0];
  const entries = [
    { ...sample, createdAt: now - 60000, analysis: { ...sample.analysis, risk_level: 'UNKNOWN' as const } },
    { ...sample, createdAt: now - 86400000 }, { ...sample, createdAt: now - 8 * 86400000 }, { ...sample, createdAt: now + 60000 },
  ];
  const summary = summarize(entries, 7, now);
  assert.equal(summary.total, 2); assert.equal(summary.totals.UNKNOWN, 1); assert.equal(summary.totals.SAFE, 0); assert.equal(summary.alertRate, 50);
  assert.equal(summarize([], 30, now).alertRate, 0);
});
test('all sample history remains clearly MOCK and passes the real response safety policy', () => {
  for (const sample of makeSampleHistory()) {
    assert.equal(sample.analysis.analysis_mode, 'MOCK');
    assert.notEqual(sample.analysis.risk_level, 'SAFE');
    assert.ok(analysisSchema.safeParse(sample.analysis).success);
  }
});
test('CSV export quotes line breaks and neutralizes spreadsheet formulas; contacts retain only masked phone', () => {
  const csv = logsCsv([{ id: 'synthetic', createdAt: 0, severity: 'low', event: '  =HYPERLINK("bad")\nline', source: '+value', action: '@SUM(1)' }]);
  assert.ok(csv.startsWith('\ufeff')); assert.ok(csv.includes('"\'  =HYPERLINK(""bad"")\nline"')); assert.ok(csv.includes('"\'+value"')); assert.ok(csv.includes('"\'@SUM(1)"'));
  assert.equal(maskPhone('0901234567'), '09•• ••• 567');
});
test('new Job criteria and masked URL observations survive validation without changing the backend verdict', () => {
  const response = makeSampleHistory()[0].analysis;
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
