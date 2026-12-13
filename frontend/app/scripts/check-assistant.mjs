// End-to-end UI check of the SENTINAL assistant: text chat, result card and SENTINAL Live.
// Needs the backend and `npm run web` (or APP_TEST_URL). Live uses Chrome's fake microphone
// fed from FAKE_MIC_WAV; without it only the chat part runs. Screenshots go to SHOT_DIR.
import { chromium } from 'playwright-core';
import { existsSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';

const base = process.env.APP_TEST_URL || 'http://localhost:8081';
const shots = process.env.SHOT_DIR || 'assistant-shots';
const fakeMic = process.env.FAKE_MIC_WAV;
const executablePath = process.env.CHROME_PATH || (process.platform === 'win32'
  ? 'C:/Program Files/Google/Chrome/Application/chrome.exe'
  : '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
mkdirSync(shots, { recursive: true });
const args = ['--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required'];
if (fakeMic && existsSync(fakeMic)) args.push('--use-fake-device-for-media-stream', `--use-file-for-fake-audio-capture=${fakeMic}`);

const browser = await chromium.launch({ executablePath, headless: true, args });
const context = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, permissions: ['microphone'] });
const page = await context.newPage();
const failures = [];
const step = async (name, run) => {
  try { await run(); console.log('PASS', name); }
  catch (error) { failures.push(name); console.log('FAIL', name, '-', error.message.split('\n')[0]); }
  await page.screenshot({ path: join(shots, name.replace(/\W+/g, '-') + '.png') });
};

await page.goto(`${base}/?tab=assistant`, { waitUntil: 'networkidle', timeout: 120_000 });
await step('empty state shows two modes and suggestions', async () => {
  await page.getByTestId('mode-text').waitFor({ timeout: 60_000 });
  await page.getByTestId('mode-live').waitFor();
  for (const label of ['Kiểm tra đường link', 'Xem ảnh đáng ngờ', 'Kiểm tra bản ghi âm']) await page.getByRole('button', { name: label }).waitFor();
});

await step('text chat runs a real check and shows the backend verdict', async () => {
  await page.getByTestId('mode-text').click();
  await page.getByLabel('Nhắn cho SENTINAL').fill('Kiểm tra giúp tôi tin này: "Chúc mừng bạn trúng iPhone. Chuyển 500.000đ phí ship và gửi mã OTP để nhận quà."');
  await page.getByRole('button', { name: 'Gửi tin nhắn' }).click();
  await page.getByTestId('assistant-check-card').first().waitFor({ timeout: 90_000 });
  const card = await page.getByTestId('assistant-check-card').first().innerText();
  if (!/Nguy cơ cao|Cần kiểm tra thêm/.test(card)) throw new Error('unexpected verdict: ' + card);
});

await step('details expand with reasons and advice', async () => {
  await page.getByRole('button', { name: 'Xem chi tiết kết quả' }).first().click();
  await page.getByRole('button', { name: 'Thu gọn chi tiết' }).first().waitFor();
});

await step('attach menu offers image, QR and recording', async () => {
  await page.getByRole('button', { name: 'Gửi ảnh, mã QR hoặc bản ghi âm' }).click();
  await page.getByTestId('attach-menu').waitFor();
  await page.getByRole('button', { name: 'Đóng lựa chọn gửi tệp' }).click();
});

const testImage = process.env.TEST_IMAGE;
if (testImage && existsSync(testImage)) {
  await step('image check opens the existing form and returns to chat', async () => {
    const before = await page.getByTestId('assistant-check-card').count();
    await page.getByRole('button', { name: 'Gửi ảnh, mã QR hoặc bản ghi âm' }).click();
    await page.getByRole('menuitem', { name: /ảnh tin nhắn/i }).click();
    await page.getByTestId('check-sheet').waitFor({ timeout: 15_000 });
    const chooser = page.waitForEvent('filechooser');
    await page.getByTestId('choose-file').click();
    await (await chooser).setFiles(testImage);
    const consent = page.getByRole('switch', { name: 'Đồng ý xử lý ảnh' }).or(page.getByRole('checkbox', { name: 'Đồng ý xử lý ảnh' }));
    if (await consent.count()) await consent.first().click(); else await page.getByText('Đồng ý xử lý ảnh').click();
    await page.getByTestId('submit-analysis').click();
    await page.getByTestId('check-sheet').waitFor({ state: 'detached', timeout: 90_000 });
    await page.getByTestId('assistant-check-card').nth(before).waitFor({ timeout: 15_000 });
    if (!page.url().includes('tab=assistant') && (await page.getByTestId('chat-composer').count()) === 0) throw new Error('left the assistant');
  });
}

if (args.some(arg => arg.startsWith('--use-file-for-fake-audio-capture'))) {
  await step('SENTINAL Live opens, hears speech and returns a checked result', async () => {
    await page.getByRole('button', { name: 'Nói chuyện với SENTINAL Live' }).first().click();
    await page.getByTestId('live-composer').waitFor({ timeout: 15_000 });
    await page.getByTestId('live-status').filter({ hasText: /Đang nghe|Bạn đang nói/ }).waitFor({ timeout: 30_000 });
    await page.screenshot({ path: join(shots, 'live-listening.png') });
    await page.getByTestId('assistant-check-card').nth(1).waitFor({ timeout: 90_000 });
    const text = await page.getByTestId('assistant-check-card').nth(1).innerText();
    if (!/Nguy cơ cao|Cần kiểm tra thêm|Chưa đủ dữ liệu/.test(text)) throw new Error('unexpected Live verdict: ' + text);
  });
  await step('ending Live returns to the text composer', async () => {
    await page.getByRole('button', { name: 'Kết thúc' }).click();
    await page.getByTestId('live-composer').waitFor({ state: 'detached', timeout: 10_000 });
  });
}

await browser.close();
console.log(failures.length ? `\n${failures.length} step(s) failed` : '\nAll assistant steps passed');
process.exit(failures.length ? 1 : 0);
