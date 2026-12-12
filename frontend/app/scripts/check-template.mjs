import assert from 'node:assert/strict';
import { chromium } from 'playwright-core';
import { mkdir, writeFile } from 'node:fs/promises';
const browser = await chromium.launch({ executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true });
const page = await browser.newPage({ viewport: { width: 390, height: 844 }, reducedMotion: 'reduce' });
const errors = []; const checks = []; page.on('pageerror', error => errors.push(error.message));
const base = process.env.APP_TEST_URL || 'http://127.0.0.1:8082';
await mkdir('artifacts', { recursive: true });
try {
  await page.goto(base, { waitUntil: 'networkidle' });
  for (const width of [320, 360, 390, 430, 768, 1024]) {
    await page.setViewportSize({ width, height: 900 });
    for (const name of ['Tổng quan', 'Kiểm tra', 'Trợ lý', 'Lịch sử', 'Cài đặt']) {
      await page.getByRole('tab', { name, exact: true }).click();
      await page.waitForFunction(() => document.documentElement.scrollWidth <= innerWidth + 1);
      assert.equal(await page.getByRole('tab').count(), 5);
      checks.push(`${name}-${width}`);
      if (width === 390) await page.screenshot({ path: `artifacts/template-${name}.png` });
    }
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole('tab', { name: 'Kiểm tra', exact: true }).click();
  await page.getByRole('textbox', { name: 'Tìm kiếm' }).fill('Tuyển dụng');
  await page.getByRole('button', { name: 'Tuyển dụng', exact: true }).click();
  await page.getByTestId('job-screen').waitFor();
  await page.getByRole('button', { name: 'Đóng kiểm tra', exact: true }).click();
  checks.push('filtered-check-opens-correct-form-and-closes');
  await page.getByRole('tab', { name: 'Trợ lý', exact: true }).click();
  const composer = await page.getByTestId('chat-composer').boundingBox();
  const dock = await page.getByTestId('bottom-dock').boundingBox();
  assert.ok(composer && dock && composer.y < dock.y);
  await page.getByRole('textbox', { name: 'Nhắn cho SENTINAL' }).fill('Nội dung tự soạn xin OTP.');
  let hits = 0;
  await page.route('**/api/v1/analyze', async route => { hits++; await route.fulfill({ status: 503, contentType: 'application/json', body: '{}' }); });
  await page.getByRole('button', { name: 'Gửi tin nhắn', exact: true }).click();
  await page.getByRole('button', { name: 'Thử lại', exact: true }).waitFor();
  assert.equal(hits, 1); checks.push('original-chat-composer-and-error-recovery');
  await page.getByRole('tab', { name: 'Cài đặt', exact: true }).click();
  await page.getByRole('switch', { name: 'Giao diện tối', exact: true }).click();
  await page.getByRole('tab', { name: 'Trợ lý', exact: true }).click();
  await page.screenshot({ path: 'artifacts/template-assistant-dark.png' });
  assert.deepEqual(errors, []);
  await writeFile('artifacts/template-report.json', JSON.stringify({ checks, errors, total: checks.length, nativeTested: false }, null, 2));
  console.log(JSON.stringify({ status: 'PASS', checks: checks.length, errors }));
} finally { await browser.close(); }
