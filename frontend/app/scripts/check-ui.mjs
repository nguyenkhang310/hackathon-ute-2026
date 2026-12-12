import assert from 'node:assert/strict';
import { mkdir, writeFile } from 'node:fs/promises';
import { chromium } from 'playwright-core';

// Synthetic API responses are intercepted only in this test process.
// They are never bundled into the app and do not establish backend correctness.
const fixture = {
  case_id: 'ui-synthetic-fixture', status: 'PARTIAL', category: 'GENERIC_SCAM', risk_level: 'DANGEROUS', risk_score: null,
  analysis_mode: 'MOCK', signals: [{ module: 'scam_assistant', code: 'SA_OTP_REQUEST', severity: 'critical', hard: true,
    message_vi: 'Có yêu cầu cung cấp mã OTP.', evidence: 'Hãy gửi mã OTP cho tôi.', source: 'rule', confidence: 'high', contributors: [] }],
  reasons_vi: ['Có yêu cầu cung cấp mã OTP.'], recommendations_vi: ['Không gửi mã OTP.', 'Liên hệ qua kênh chính thức.'],
  entities: { urls: [], phones_masked: [], bank_accounts_masked: [] }, modules_run: ['scam_assistant'],
  module_statuses: [{ module: 'scam_assistant', status: 'PARTIAL', error_code: null }], limitations_vi: ['Dữ liệu tự soạn dành riêng cho kiểm thử giao diện.'],
};
const base = process.env.APP_TEST_URL || 'http://127.0.0.1:8081';
const output = 'artifacts';
await mkdir(output, { recursive: true });
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true });
const context = await browser.newContext({ viewport: { width: 390, height: 844 }, reducedMotion: 'reduce' });
const page = await context.newPage();
page.setDefaultTimeout(15000);
const errors = [];
page.on('pageerror', error => errors.push(error.message));
const checks = [];
async function visit(path, testID) {
  await page.goto(`${base}${path}`, { waitUntil: 'networkidle', timeout: 90000 });
  if (testID) await page.getByTestId(testID).waitFor();
}
async function layout(label) {
  const metrics = await page.evaluate(() => {
    const rootOverflow = document.documentElement.scrollWidth > innerWidth + 1;
    const overflowing = [...document.querySelectorAll('body *')].filter(element => {
      const r = element.getBoundingClientRect(); const css = getComputedStyle(element);
      return r.width > 0 && r.height > 0 && css.visibility !== 'hidden' && r.left >= -1 && r.right > innerWidth + 1;
    }).slice(0, 8).map(element => ({ tag: element.tagName, testID: element.getAttribute('data-testid'), text: element.textContent?.slice(0, 60) }));
    return { rootOverflow, overflowing };
  });
  assert.equal(metrics.rootOverflow, false, `${label}: horizontal root overflow`);
  assert.equal(metrics.overflowing.length, 0, `${label}: ${JSON.stringify(metrics.overflowing)}`);
  checks.push(label);
}
try {
  const routes = [['/', 'overview-screen'], ['/scan', 'scan-screen'], ['/message', 'message-screen'], ['/community', 'community-screen'], ['/library', 'library-screen'], ['/graph', 'graph-screen'], ['/contacts', 'contacts-screen'], ['/gateway', 'gateway-screen'], ['/agents', 'agents-screen'], ['/logs', 'logs-screen'], ['/notifications', 'notifications-screen'], ['/profile', 'profile-screen'], ['/report', 'report-screen'], ['/contact-edit', 'contact-edit-screen'], ['/link', 'link-screen'], ['/job', 'job-screen'], ['/voice', 'voice-screen'],
    ['/guide', 'guide-screen'], ['/settings', 'settings-screen'], ['/recent', 'recent-screen'], ['/article?id=otp', 'article-screen']];
  for (const width of [320, 360, 390, 430, 768, 1024]) {
    await page.setViewportSize({ width, height: 900 });
    for (const [path, testID] of routes) {
      await visit(path, testID);
      await layout(`${testID}-${width}`);
      if ([390, 768].includes(width)) await page.screenshot({ path: `${output}/apple-${testID}-${width}.png` });
    }
    await visit('/', 'overview-screen');
    const dock = page.getByTestId('module-dock');
    assert.equal(await dock.getByRole('tab').count(), 4);
    assert.deepEqual(await dock.getByRole('tab').allTextContents().then(texts => texts.map(text => text.replace(/[^\p{L}\p{N} &]/gu, '').trim())),
      ['Tổng quan', 'Kiểm tra', 'Cộng đồng', 'Thư viện']);
    assert.equal(await page.locator('[data-testid^="kind-"]').count(), 0);
    checks.push(`four-bottom-tabs-only-${width}`);
    for (const [kind, screenId] of [['scan', 'scan-screen'], ['community', 'community-screen'], ['library', 'library-screen'], ['home', 'overview-screen']]) {
      await page.getByTestId(`tab-${kind}`).click();
      await page.getByTestId(screenId).waitFor();
      await page.waitForFunction(id => {
        const screen = document.querySelector(`[data-testid="${id}"]`);
        return screen && getComputedStyle(screen).interactivity !== 'inert';
      }, screenId);
      await layout(`tab-${kind}-${width}`);
    }
    console.log(`Layout ${width}px: PASS`);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await visit('/guide', 'guide-screen');
  await page.getByTestId('guide-search').fill('zzzz_no_results');
  await page.getByText('Chưa tìm thấy chủ đề', { exact: true }).waitFor();
  await page.getByTestId('guide-search').fill('lien ket');
  await page.getByText('Nhìn kỹ trước khi bấm', { exact: true }).waitFor();
  checks.push('guide-search-empty-and-vietnamese');

  await visit('/message', 'message-screen');
  await page.getByTestId('submit-analysis').click();
  await page.getByText('Nhập nội dung hoặc chọn ảnh cần kiểm tra.', { exact: true }).waitFor();
  await page.getByTestId('analysis-input').fill('Nội dung tự soạn dành cho kiểm thử.');
  let hits = 0;
  let responseStatus = 503;
  await page.route('**/api/v1/analyze', async route => {
    hits++;
    await route.fulfill({ status: responseStatus, contentType: 'application/json', body: JSON.stringify(responseStatus === 200 ? fixture : { error: { code: 'TEST_ONLY' } }) });
  });
  await page.getByTestId('submit-analysis').click();
  await page.getByText('Dịch vụ đang gián đoạn. Nội dung của bạn vẫn được giữ để thử lại.', { exact: true }).waitFor();
  assert.equal(await page.getByTestId('analysis-input').inputValue(), 'Nội dung tự soạn dành cho kiểm thử.');
  responseStatus = 200;
  await page.getByTestId('submit-analysis').click();
  await page.getByTestId('result-screen').waitFor();
  assert.equal(hits, 2);
  await page.getByText('Dữ liệu giả lập', { exact: true }).waitFor();
  await page.getByText('Một phần nội dung chưa được kiểm tra.', { exact: true }).waitFor();
  for (const width of [320, 390, 430, 768]) {
    await page.setViewportSize({ width, height: 900 });
    await layout(`result-${width}`);
    if (width === 390) await page.screenshot({ path: `${output}/result-synthetic-390.png` });
  }
  checks.push('submit-validation-error-preserve-draft-retry-partial-result');
  await page.getByRole('button', { name: 'Cách đối chiếu', exact: true }).click();
  await page.getByText('Điều kiện nhận diện', { exact: true }).waitFor();
  await layout('expanded-evidence');
  await page.getByRole('button', { name: 'Phạm vi kiểm tra', exact: true }).click();
  await page.getByText('Dữ liệu tự soạn dành riêng cho kiểm thử giao diện.', { exact: true }).waitFor();
  await page.getByRole('button', { name: 'Đóng kết quả', exact: true }).click();
  await page.getByTestId('message-screen').waitFor();
  await page.getByTestId('message-screen').getByRole('button', { name: 'Hồ sơ và cài đặt', exact: true }).click();
  await page.getByTestId('settings-screen').waitFor();
  const picker = page.getByRole('combobox', { name: 'Chế độ hiển thị' });
  await picker.selectOption('dark');
  await layout('settings-dark');
  await page.screenshot({ path: `${output}/settings-dark.png` });
  await page.getByRole('button', { name: 'Xóa kết quả trong phiên', exact: true }).click();
  await page.getByRole('button', { name: 'Xác nhận xóa toàn bộ', exact: true }).click();
  await page.getByText('0 kết quả · Không lưu sau khi đóng app', { exact: true }).waitFor();
  checks.push('theme-change-and-clear-session');
  assert.deepEqual(errors, [], 'Runtime errors');
  await writeFile(`${output}/ui-report.json`, JSON.stringify({ checks, errors, total: checks.length, nativeTested: false }, null, 2));
  console.log(JSON.stringify({ status: 'PASS', checks: checks.length, runtimeErrors: errors.length, output }));
} catch (error) {
  await page.screenshot({ path: `${output}/ui-failure.png` }).catch(() => {});
  await writeFile(`${output}/ui-failure.json`, JSON.stringify({ url: page.url(), completed: checks, errors, message: String(error),
    body: (await page.locator('body').innerText().catch(() => '')).slice(0, 5000) }, null, 2));
  throw error;
} finally { await browser.close(); }
