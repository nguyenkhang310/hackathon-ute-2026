import assert from 'node:assert/strict';
import { mkdir, writeFile } from 'node:fs/promises';
import { chromium } from 'playwright-core';

const base = process.env.APP_TEST_URL || 'http://127.0.0.1:8082';
await mkdir('artifacts', { recursive: true });
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true });
const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
page.setDefaultTimeout(15000);
const errors = []; const checks = []; let analysisRequests = 0;
page.on('request', request => { if (request.url().endsWith('/api/v1/analyze')) analysisRequests++; });
page.on('pageerror', error => errors.push(error.message));
async function visit(path, id) { await page.goto(base + path, { waitUntil: 'networkidle' }); if (id) await page.getByTestId(id + '-screen').waitFor(); }
async function shot(name) { await page.screenshot({ path: `artifacts/studio-${name}-390.png` }); }
const button = name => page.getByRole('button', { name, exact: true });
try {
  await visit('/', 'overview');
  const home = page.getByTestId('overview-screen');
  const logo = home.locator('img[alt="Logo ShipCODE"]');
  await logo.waitFor();
  await logo.evaluate(image => { if (!image.complete || image.naturalWidth === 0) throw new Error('Brand logo did not load'); });
  for (const kind of ['message', 'link', 'job', 'voice']) {
    const action = home.getByTestId(`start-${kind}`);
    const dock = await page.getByTestId('module-dock').boundingBox();
    const item = await action.boundingBox();
    assert.ok(dock && item && item.y + item.height <= dock.y, `${kind} is visible without scrolling`);
    await action.click();
    await page.getByTestId(`${kind}-screen`).waitFor();
    await page.getByTestId('tab-home').click();
    await page.waitForURL(url => url.pathname === '/');
  }
  assert.equal(analysisRequests, 0);
  await shot('focused-home');
  checks.push('all-four-checks-are-visible-and-one-tap-from-home');

  for (const path of ['/community', '/graph', '/agents', '/gateway', '/logs', '/contacts', '/notifications', '/profile']) {
    const response = await page.goto(base + path, { waitUntil: 'networkidle' });
    if (response?.status() !== 404) await page.getByText('Không tìm thấy trang', { exact: true }).waitFor();
  }
  checks.push('retired-preview-routes-cannot-open');

  await visit('/', 'overview');
  await page.getByTestId('tab-history').click();
  await page.getByText('Chưa có kết quả', { exact: true }).waitFor();
  await button('Kiểm tra nội dung').click();
  await page.getByTestId('scan-screen').waitFor();
  await page.waitForURL(url => url.pathname === '/scan');
  await page.getByTestId('tab-home').click();
  checks.push('empty-history-returns-to-the-checks');

  let cases = 0;
  await page.route('**/api/v1/analyze', async route => route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({
    case_id: `features-synthetic-${++cases}`, status: 'NEED_REVIEW', category: 'JOB_SCAM', risk_level: 'DANGEROUS', risk_score: null, analysis_mode: 'MOCK',
    signals: [], reasons_vi: ['Kết quả tự soạn cho kiểm thử UI.'], recommendations_vi: ['Xác minh qua kênh khác.'], entities: { urls: [], phones_masked: [], bank_accounts_masked: [] },
    modules_run: [], module_statuses: [], limitations_vi: ['Fixture, không phải phân tích thật.'], job_details: {
      risk_index: 5, band: 'LOW', band_vi: 'Thấp', index_note_vi: 'Chỉ số tiêu chí, không phải xác suất.', headline_vi: 'Tóm tắt tiêu chí mẫu.',
      criteria: [{ code: 'SYNTHETIC', label_vi: 'Tiêu chí kiểm thử', status: 'HIT', points: 5, evidence: 'Nội dung tự soạn.', why_vi: 'Lý do theo tiêu chí mẫu.', advice_vi: 'Kiểm tra thông tin.', basis: [] }],
      wage: { explanation_vi: 'Quy đổi thử với giả định số giờ được ghi rõ.' }, verify_steps_vi: ['Đối chiếu doanh nghiệp.'], not_checked_vi: ['Chưa xác minh nhà tuyển dụng.'], floors_vi: [],
    },
  }) }));
  await home.getByTestId('start-job').click();
  const job = page.getByTestId('job-screen');
  await job.getByTestId('analysis-input').fill('Nội dung tự soạn cho kiểm thử tiêu chí.');
  await job.getByTestId('submit-analysis').click();
  const result = page.getByTestId('result-screen');
  await result.getByText('Nguy cơ cao', { exact: true }).waitFor();
  await button('Các tiêu chí đã xét').click();
  await page.getByText('Lý do theo tiêu chí mẫu.', { exact: true }).waitFor();
  await button('Mức lương và giả định').click();
  await page.getByText('Quy đổi thử với giả định số giờ được ghi rõ.', { exact: true }).waitFor();
  await button('Đóng kết quả').click();
  await job.getByRole('button', { name: 'Về trang Kiểm tra', exact: true }).click();
  await page.getByTestId('tab-home').click();
  await home.getByText('Gần đây', { exact: true }).waitFor();
  await home.getByRole('button', { name: 'Xem tất cả', exact: true }).click();
  const history = page.getByTestId('recent-screen');
  const entry = history.getByRole('button', { name: 'Tuyển dụng, Nguy cơ cao', exact: true });
  await entry.waitFor();
  assert.equal(await history.getByRole('button', { name: 'Xóa kết quả 1', exact: true }).count(), 0);
  await button('Bộ lọc').click();
  await history.getByRole('combobox', { name: 'Mức nguy cơ' }).selectOption('SAFE');
  await history.getByText('Không có kết quả phù hợp', { exact: true }).waitFor();
  await button('Xóa bộ lọc').click();
  await entry.click();
  await result.getByText('Nguy cơ cao', { exact: true }).waitFor();
  await button('Đóng kết quả').click();
  await history.getByRole('button', { name: 'Sửa', exact: true }).click();
  await history.getByRole('button', { name: 'Xóa kết quả 1', exact: true }).click();
  await history.getByRole('button', { name: 'Xác nhận xóa kết quả', exact: true }).click();
  await history.getByText('Chưa có kết quả', { exact: true }).waitFor();
  checks.push('job-details-and-consistent-history-filter-open-delete');

  await page.getByTestId('tab-home').click();
  await home.getByRole('button', { name: 'Cài đặt', exact: true }).click();
  await page.getByText('Giữ lịch sử trong phiên', { exact: true }).click();
  await button('Đóng cài đặt').click();
  await home.getByTestId('start-job').click();
  await job.getByTestId('analysis-input').fill('Lần kiểm tra không ghi thêm lịch sử.');
  await job.getByTestId('submit-analysis').click();
  await result.getByText('Nguy cơ cao', { exact: true }).waitFor();
  await button('Đóng kết quả').click();
  await page.getByTestId('tab-history').click();
  await history.getByText('Đang tắt lưu lịch sử', { exact: true }).waitFor();
  assert.equal(cases, 2);
  checks.push('disabling-history-keeps-result-available-without-adding-it');

  await visit('/settings', 'settings');
  await page.getByRole('combobox', { name: 'Chế độ hiển thị', exact: true }).selectOption('dark');
  for (const [path, id] of [['/', 'overview'], ['/scan', 'scan'], ['/library', 'library'], ['/recent', 'recent'], ['/guide', 'guide'], ['/settings', 'settings']]) {
    await visit(path, id);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
    await shot(id + '-dark');
  }
  checks.push('focused-navigation-dark-no-overflow');
  assert.deepEqual(errors, []);
  await writeFile('artifacts/features-report.json', JSON.stringify({ checks, total: checks.length, errors, nativeTested: false }, null, 2));
  console.log(JSON.stringify({ status: 'PASS', checks: checks.length, runtimeErrors: errors.length }));
} catch (error) {
  await page.screenshot({ path: 'artifacts/features-failure.png' }).catch(() => {});
  await writeFile('artifacts/features-failure.json', JSON.stringify({ checks, errors, url: page.url(), message: String(error), body: (await page.locator('body').innerText().catch(() => '')).slice(0, 4000) }, null, 2));
  throw error;
} finally { await browser.close(); }
