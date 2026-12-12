import assert from 'node:assert/strict';
import { Buffer } from 'node:buffer';
import { mkdir, writeFile } from 'node:fs/promises';
import { chromium } from 'playwright-core';

const base = process.env.APP_TEST_URL || 'http://127.0.0.1:8081';
await mkdir('artifacts', { recursive: true });
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true });
const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
const page = await context.newPage();
page.setDefaultTimeout(15000);
const errors = [];
page.on('pageerror', error => errors.push(error.message));
const checks = [];
const fixture = { case_id: 'ui-states-fixture', status: 'NEED_REVIEW', category: 'UNKNOWN', risk_level: 'UNKNOWN', risk_score: null,
  analysis_mode: 'MOCK', signals: [], reasons_vi: ['Fixture kiểm thử, không phải phân tích thật.'], recommendations_vi: ['Xác minh qua kênh khác.'],
  entities: { urls: [], phones_masked: [], bank_accounts_masked: [] }, modules_run: [], module_statuses: [], limitations_vi: ['Dữ liệu giả lập.'] };
let hits = 0;
let delay = false;
await page.route('**/api/v1/analyze', async route => {
  hits++;
  if (delay) await new Promise(resolve => setTimeout(resolve, 1500));
  await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(fixture) }).catch(() => {});
});
async function visit(path) { await page.goto(`${base}${path}`, { waitUntil: 'networkidle', timeout: 90000 }); }
async function file(name, mimeType, buffer) {
  const chooser = page.waitForEvent('filechooser');
  await page.getByTestId('choose-file').click();
  await (await chooser).setFiles({ name, mimeType, buffer });
}
try {
  for (const width of [320, 390, 430]) {
    await page.setViewportSize({ width, height: 844 });
    for (const kind of ['message', 'job', 'link']) {
      await visit(`/${kind}`);
      const input = page.getByTestId('analysis-input');
      const action = page.getByTestId('submit-analysis');
      const initial = await input.boundingBox();
      const initialAction = await action.boundingBox();
      const text = kind === 'link' ? 'https://example.invalid/' + 'path/'.repeat(200)
        : 'Một dòng nội dung kiểm tra bố cục và con trỏ.\n'.repeat(150);
      await input.fill(text);
      for (let attempt = 0; attempt < 3; attempt++) {
        await input.blur();
        await input.focus();
        await input.press('ArrowLeft');
        await input.press('ArrowRight');
      }
      const filled = await input.boundingBox();
      const filledAction = await action.boundingBox();
      assert.ok(initial && filled && initialAction && filledAction);
      assert.ok(Math.abs(filled.height - initial.height) <= 1, `${kind}/${width}: editor height stays bounded`);
      assert.ok(Math.abs(filledAction.y - filled.y - (initialAction.y - initial.y)) <= 1, `${kind}/${width}: typing does not reflow the form`);
      assert.equal(await input.inputValue(), text);
      if (kind !== 'link') assert.ok(await input.evaluate(element => element.scrollHeight > element.clientHeight), 'Long text scrolls inside the editor');
      await input.fill('');
      const clearedAction = await action.boundingBox();
      const cleared = await input.boundingBox();
      assert.ok(clearedAction && cleared && Math.abs(clearedAction.y - cleared.y - (initialAction.y - initial.y)) <= 1, 'Clearing text does not shift the action');
      checks.push(`editor-focus-long-text-stable-${kind}-${width}`);
    }
  }
  assert.equal(hits, 0);
  await page.setViewportSize({ width: 390, height: 844 });
  await visit('/message');
  const cta = await page.getByTestId('submit-analysis').boundingBox();
  const dock = await page.getByTestId('module-dock').boundingBox();
  assert.ok(cta && dock && cta.y + cta.height <= dock.y, 'Primary action sits above the dock at 390×844');
  checks.push('primary-action-visible-above-dock');

  await file('not-a-png.png', 'image/svg+xml', Buffer.from('<svg xmlns="http://www.w3.org/2000/svg"/>'));
  await page.getByText('Chỉ nhận ảnh PNG hoặc JPEG.', { exact: true }).waitFor();
  await file('large.png', 'image/png', Buffer.alloc(10 * 1024 * 1024 + 1));
  await page.getByText('Chọn tệp không quá 10 MB.', { exact: true }).waitFor();
  assert.equal(hits, 0);
  checks.push('invalid-and-oversized-files-stay-client-side');

  const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aXioAAAAASUVORK5CYII=', 'base64');
  await file('anh-synthetic-voi-ten-rat-dai-de-kiem-tra-bo-cuc-tren-dien-thoai.png', 'image/png', png);
  await page.getByTestId('submit-analysis').click();
  await page.getByText('Bật đồng ý xử lý ảnh trước khi gửi.', { exact: true }).waitFor();
  assert.equal(hits, 0);
  await page.getByText('Đồng ý xử lý ảnh', { exact: true }).click();
  await page.getByTestId('submit-analysis').click();
  await page.getByTestId('result-screen').waitFor();
  assert.equal(hits, 1);
  checks.push('image-consent-gates-upload-and-long-filename-wraps');

  await page.reload({ waitUntil: 'networkidle' });
  await page.getByText('Kết quả không còn trong phiên này', { exact: true }).waitFor();
  checks.push('results-do-not-survive-reload');

  await visit('/link');
  await page.getByRole('tab', { name: 'Ảnh QR', exact: true }).click();
  await file('qr-test.png', 'image/png', png);
  assert.equal(await page.getByText('Đồng ý xử lý ảnh', { exact: true }).count(), 0);
  await page.getByText('Không tự mở liên kết trong QR.', { exact: true }).waitFor();
  checks.push('qr-does-not-claim-google-image-processing');

  await visit('/voice');
  assert.equal(await page.getByRole('switch').isChecked(), false);
  await page.getByText('Gửi Google để phân tích lời nói', { exact: true }).click();
  assert.equal(await page.getByRole('switch').isChecked(), true);
  await page.getByText('Bản ghi có thể chứa thông tin cá nhân. Chỉ gửi khi bạn có quyền sử dụng.', { exact: true }).waitFor();
  checks.push('audio-external-processing-is-off-by-default');

  await visit('/message');
  await page.getByTestId('analysis-input').fill('Nội dung tự soạn cho bài kiểm tra hủy.');
  delay = true; const before = hits;
  await page.getByTestId('submit-analysis').click();
  await page.getByRole('button', { name: 'Hủy kiểm tra', exact: true }).click();
  await page.getByTestId('submit-analysis').waitFor({ state: 'visible' });
  await page.getByText('Đã hủy kiểm tra.', { exact: true }).waitFor();
  assert.equal(await page.getByTestId('analysis-input').inputValue(), 'Nội dung tự soạn cho bài kiểm tra hủy.');
  assert.ok(hits - before <= 1);
  checks.push('cancel-preserves-draft-without-duplicate-request');

  delay = false;
  fixture.status = 'ERROR';
  await page.getByTestId('submit-analysis').click();
  await page.getByTestId('result-screen').waitFor();
  await page.getByRole('button', { name: 'Quay lại nội dung', exact: true }).click();
  await page.waitForURL(url => url.pathname === '/message');
  await page.waitForFunction(() => { const screen = document.querySelector('[data-testid="message-screen"]'); return screen && getComputedStyle(screen).interactivity !== 'inert'; });
  assert.equal(await page.getByTestId('analysis-input').inputValue(), 'Nội dung tự soạn cho bài kiểm tra hủy.');
  fixture.status = 'NEED_REVIEW';
  checks.push('http-200-error-result-preserves-draft-for-retry');

  await visit('/message');
  const message = page.getByTestId('message-screen');
  await message.getByTestId('analysis-input').fill('Bản nháp tin nhắn.');
  async function openFromHome(from, kind) {
    await page.getByTestId(`${from}-screen`).getByRole('button', { name: 'Về trang Kiểm tra', exact: true }).click();
    await page.getByTestId('scan-screen').getByTestId(`start-${kind}`).click();
  }
  await openFromHome('message', 'job');
  await page.getByTestId('job-screen').getByTestId('analysis-input').fill('Bản nháp tuyển dụng.');
  await openFromHome('job', 'link');
  await page.getByTestId('link-screen').getByTestId('analysis-input').fill('https://example.invalid/');
  await openFromHome('link', 'message');
  assert.equal(await message.getByTestId('analysis-input').inputValue(), 'Bản nháp tin nhắn.');
  await openFromHome('message', 'job');
  assert.equal(await page.getByTestId('job-screen').getByTestId('analysis-input').inputValue(), 'Bản nháp tuyển dụng.');
  checks.push('drafts-stay-with-their-own-module-tab');
  for (const [kind, id] of [['message', 'message-screen'], ['link', 'link-screen'], ['job', 'job-screen'], ['voice', 'voice-screen']]) {
    await visit(`/check?kind=${kind}`);
    await page.getByTestId(id).waitFor();
  }
  for (const query of ['kind=unknown', 'kind=toString', 'kind=__proto__', 'kind=job&kind=link']) {
    await visit(`/check?${query}`);
    assert.equal(new URL(page.url()).pathname, '/');
    await page.getByTestId('management-scroll').waitFor();
  }
  checks.push('legacy-check-deep-links-reach-the-correct-module');

  await visit('/settings');
  await page.getByRole('combobox', { name: 'Chế độ hiển thị' }).selectOption('dark');
  await page.getByText('Phản hồi rung', { exact: true }).click();
  await page.reload({ waitUntil: 'networkidle' });
  assert.equal(await page.getByRole('combobox', { name: 'Chế độ hiển thị' }).inputValue(), 'dark');
  assert.equal(await page.getByRole('switch', { name: 'Phản hồi rung', exact: true }).isChecked(), false);
  const storage = await page.evaluate(() => ({ ...localStorage }));
  assert.deepEqual(Object.keys(storage), ['sentinal.preferences.v1']);
  assert.deepEqual(JSON.parse(storage['sentinal.preferences.v1']), { theme: 'dark', haptics: false });
  checks.push('only-theme-and-haptics-persist');

  for (const [route, id] of [['/message', 'message-screen'], ['/link', 'link-screen'], ['/job', 'job-screen'], ['/voice', 'voice-screen'], ['/guide', 'guide-screen']]) {
    await visit(route); await page.getByTestId(id).waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
    await page.screenshot({ path: `artifacts/${id}-dark-390.png` });
  }
  checks.push('dark-four-modules-and-guide');
  await visit('/message');
  await page.evaluate(() => {
    for (const element of document.querySelectorAll('[dir="auto"],textarea,input[type="text"]')) {
      const style = getComputedStyle(element);
      element.style.fontSize = `${parseFloat(style.fontSize) * 1.5}px`;
      if (style.lineHeight.endsWith('px')) element.style.lineHeight = `${parseFloat(style.lineHeight) * 1.5}px`;
    }
  });
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
  await page.getByTestId('submit-analysis').evaluate(element => element.scrollIntoView({ block: 'center' }));
  const largeAction = await page.getByTestId('submit-analysis').boundingBox();
  const largeDock = await page.getByTestId('module-dock').boundingBox();
  assert.ok(largeAction && largeDock && largeAction.y + largeAction.height <= largeDock.y, 'Large-text action can be scrolled above the dock');
  await page.screenshot({ path: 'artifacts/apple-large-text-390.png' });
  checks.push('large-web-text-keeps-action-reachable');
  assert.deepEqual(errors, []);
  await writeFile('artifacts/states-report.json', JSON.stringify({ checks, total: checks.length, errors, nativeTested: false }, null, 2));
  console.log(JSON.stringify({ status: 'PASS', checks: checks.length, runtimeErrors: errors.length }));
} catch (error) {
  await page.screenshot({ path: 'artifacts/states-failure.png' }).catch(() => {});
  await writeFile('artifacts/states-failure.json', JSON.stringify({ checks, errors, url: page.url(), message: String(error), body: (await page.locator('body').innerText().catch(() => '')).slice(0, 5000) }, null, 2));
  throw error;
} finally { await browser.close(); }
