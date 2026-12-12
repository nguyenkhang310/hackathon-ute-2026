import assert from 'node:assert/strict';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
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
  const logo = page.getByRole('button', { name: 'ShipCODE SENTINAL · Tổng quan', exact: true }).locator('img');
  assert.equal(await logo.count(), 1);
  await logo.evaluate(image => { if (!image.complete || image.naturalWidth === 0) throw new Error('Brand logo did not load'); });
  await page.getByRole('combobox', { name: 'Nguồn thống kê', exact: true }).selectOption('sample');
  await page.getByText('14', { exact: true }).waitFor();
  await page.getByRole('combobox', { name: 'Khoảng thời gian', exact: true }).selectOption('14');
  await page.getByText('16', { exact: true }).waitFor();
  const bars = page.getByTestId('overview-screen').getByRole('button', { name: /\d+\/\d+\/\d+, \d+ lượt, \d+ cảnh báo/ });
  assert.equal(await bars.count(), 14);
  const selectedLabel = await bars.last().getAttribute('aria-label');
  await bars.last().click();
  await page.getByText(selectedLabel.replace(', ', ': ').replace(', ', ' · '), { exact: true }).waitFor();
  await shot('overview-sample');
  checks.push('logo-and-explicit-sample-summary-7-and-14-days');
  await button('Lịch sử').click();
  await page.getByTestId('recent-screen').waitFor();
  await page.getByRole('combobox', { name: 'Loại kiểm tra', exact: true }).selectOption('message');
  await page.getByRole('combobox', { name: 'Mức nguy cơ', exact: true }).selectOption('DANGEROUS');
  await page.getByRole('textbox', { name: 'Tìm trong lịch sử', exact: true }).fill('OTP');
  await page.getByRole('button', { name: 'Tin nhắn & ảnh, Nguy cơ cao', exact: true }).first().click();
  await page.getByTestId('result-screen').waitFor();
  await page.getByTestId('result-screen').getByText('Dữ liệu giả lập', { exact: true }).waitFor();
  checks.push('history-filter-search-and-open-label-preserving-result');

  await visit('/community', 'community');
  await page.getByRole('combobox', { name: 'Sắp xếp cảnh báo', exact: true }).selectOption('mine');
  await page.getByText('Không có cảnh báo phù hợp', { exact: true }).waitFor();
  await button('Tạo báo cáo').click();
  await page.getByTestId('report-screen').waitFor();
  assert.equal(await button('Lưu báo cáo trong phiên').isEnabled(), false);
  await page.getByRole('textbox', { name: 'Tiêu đề', exact: true }).fill('Cảnh báo thử, không phải dữ liệu thật');
  await page.getByRole('textbox', { name: 'Đối tượng liên quan', exact: true }).fill('0901234567');
  await page.getByRole('textbox', { name: 'Chi tiết', exact: true }).fill('Nội dung tự soạn để kiểm tra bản báo cáo.');
  await button('Lưu báo cáo trong phiên').click();
  await page.getByText('Cảnh báo thử, không phải dữ liệu thật', { exact: true }).waitFor();
  await page.getByText('09•• ••• 567', { exact: true }).waitFor();
  assert.equal((await page.locator('body').innerText()).includes('0901234567'), false);
  await button('Chi tiết báo cáo').click();
  await page.getByText('Nội dung tự soạn để kiểm tra bản báo cáo.', { exact: true }).waitFor();
  await button('Hữu ích, 0').click(); await button('Hữu ích, 1').waitFor();
  await button('Hữu ích, 1').click(); await button('Hữu ích, 0').waitFor();
  await shot('community-own-report');
  checks.push('report-validates-masks-keeps-detail-and-helpful-can-be-undone');

  await visit('/graph?node=p1', 'graph');
  await page.getByText('09•• ••• 812', { exact: true }).waitFor();
  await page.getByRole('textbox', { name: 'Tra cứu đối tượng', exact: true }).fill('bank-login');
  await button('bank-login.invalid').first().click();
  await page.getByText('bank-login.invalid', { exact: true }).waitFor();
  await shot('graph');
  await button('Kiểm tra liên kết bằng API').click();
  await page.getByTestId('link-screen').waitFor();
  assert.equal(await page.getByTestId('link-screen').getByTestId('analysis-input').inputValue(), 'https://bank-login.invalid');
  assert.equal(analysisRequests, 0);
  checks.push('graph-focus-search-neighbors-and-prefill-without-auto-submission');

  await visit('/contacts', 'contacts');
  await button('Thêm người thân').click();
  await page.getByTestId('contact-edit-screen').waitFor();
  assert.equal(await button('Thêm vào danh sách').isEnabled(), false);
  await page.getByRole('textbox', { name: 'Họ tên', exact: true }).fill('Người thân thử');
  await page.getByRole('textbox', { name: 'Số điện thoại', exact: true }).fill('0912345678');
  await button('Thêm vào danh sách').click();
  await page.getByText('Người thân thử', { exact: true }).waitFor();
  assert.equal((await page.locator('body').innerText()).includes('0912345678'), false);
  await button('Xóa Người thân thử').click(); await button('Giữ lại').click();
  await button('Xóa Người thân thử').click(); await button('Xác nhận xóa').click();
  assert.equal(await page.getByText('Người thân thử', { exact: true }).count(), 0);
  checks.push('contact-add-validation-mask-cancel-and-confirm-removal');

  await visit('/agents', 'agents');
  await button('Tạm dừng tất cả').click();
  assert.equal(await page.getByRole('switch', { name: 'Đọc hội thoại · Trợ lý CSKH', exact: true }).isEnabled(), false);
  await button('Bật lại tất cả').click();
  assert.equal(await page.getByRole('switch', { name: 'Đọc hội thoại · Trợ lý CSKH', exact: true }).isEnabled(), true);
  await button('Phê duyệt Trợ lý thanh toán').click();
  assert.equal(await button('Phê duyệt Trợ lý thanh toán').count(), 0);
  await button('Mở nhật ký bảo mật').click();
  await page.getByTestId('logs-screen').waitFor();
  await page.getByRole('textbox', { name: 'Tìm nhật ký', exact: true }).fill('Phê duyệt mô phỏng');
  await page.getByText('Phê duyệt mô phỏng: Chuyển 2.000.000đ tới •••• 4521', { exact: true }).waitFor();
  const downloadPromise = page.waitForEvent('download'); await button('Xuất CSV').click(); const download = await downloadPromise;
  const csv = await readFile(await download.path(), 'utf8');
  assert.ok(csv.includes('Phê duyệt mô phỏng')); assert.equal(csv.includes('Prompt injection trong tài liệu tải lên'), false);
  checks.push('agents-pause-disables-tools-approval-writes-filterable-exportable-log');

  await visit('/library', 'library');
  await button('LLM Gateway').click(); await page.getByTestId('gateway-screen').waitFor();
  const policy = page.getByRole('switch', { name: 'Chống Prompt Injection', exact: true });
  assert.equal(await policy.isChecked(), true); await page.getByText('Chống Prompt Injection', { exact: true }).click(); assert.equal(await policy.isChecked(), false);
  await page.goBack(); await page.getByTestId('library-screen').waitFor();
  await button('Security Logs').click();
  await page.getByText('Tắt mô phỏng: Chống Prompt Injection', { exact: true }).waitFor();
  checks.push('gateway-policy-state-creates-session-log');

  await visit('/settings', 'settings');
  await button('Bạn').click(); await page.getByTestId('profile-screen').waitFor();
  await page.getByRole('textbox', { name: 'Tên hiển thị', exact: true }).fill('Khang thử');
  await page.getByRole('textbox', { name: 'Email', exact: true }).fill('bad');
  assert.equal(await button('Lưu hồ sơ').isEnabled(), false);
  await page.getByRole('textbox', { name: 'Email', exact: true }).fill('synthetic@example.invalid');
  await button('Lưu hồ sơ').click(); await page.getByText('Khang thử', { exact: true }).waitFor();
  await button('Bảo mật tài khoản').click();
  await page.getByText('Chưa có dịch vụ tài khoản; chưa thể bật xác thực hai lớp', { exact: true }).waitFor();
  checks.push('profile-edit-validation-and-no-false-two-factor-claim');

  await visit('/notifications', 'notifications');
  await button('Đánh dấu tất cả đã đọc').click();
  assert.equal(await button('Đánh dấu tất cả đã đọc').isEnabled(), false);
  await button('Trợ lý thanh toán cần phê duyệt').click(); await page.getByTestId('agents-screen').waitFor();
  checks.push('notifications-read-all-and-route-to-destination');

  for (const [path, title, filename] of [['/message', 'Ảnh tin nhắn OTP', 'tin-nhan-otp-mau.png'], ['/link', 'Ảnh QR .invalid', 'qr-mau.invalid.png'], ['/voice', 'WAV im lặng 2,5 giây', 'im-lang-2.5-giay.wav']]) {
    await visit(path); await button('Thử với ví dụ').click(); await button(title).click(); await page.getByText(filename, { exact: true }).waitFor();
    if (path === '/message') await page.getByText('Đồng ý xử lý ảnh', { exact: true }).waitFor();
    if (path === '/link') assert.equal(await page.getByText('Đồng ý xử lý ảnh', { exact: true }).count(), 0);
  }
  assert.equal(analysisRequests, 0);
  checks.push('bundled-synthetic-image-qr-wav-load-and-preserve-consent-boundary');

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
  await visit('/job', 'job');
  await page.getByTestId('analysis-input').fill('Nội dung tự soạn cho kiểm thử tiêu chí.'); await page.getByTestId('submit-analysis').click();
  await page.getByTestId('result-screen').getByText('Nguy cơ cao', { exact: true }).waitFor();
  await button('Các tiêu chí đã xét').click(); await page.getByText('Lý do theo tiêu chí mẫu.', { exact: true }).waitFor();
  await button('Mức lương và giả định').click(); await page.getByText('Quy đổi thử với giả định số giờ được ghi rõ.', { exact: true }).waitFor();
  await button('Đóng kết quả').click();
  await page.getByTestId('job-screen').getByRole('button', { name: 'Hồ sơ và cài đặt', exact: true }).click();
  await page.getByText('Giữ lịch sử trong phiên', { exact: true }).click();
  await button('Đóng cài đặt').click();
  await page.getByTestId('job-screen').getByTestId('analysis-input').fill('Lần kiểm tra không ghi thêm lịch sử.');
  await page.getByTestId('job-screen').getByTestId('submit-analysis').click(); await page.getByTestId('result-screen').waitFor();
  await button('Đóng kết quả').click();
  await page.getByTestId('job-screen').getByRole('button', { name: 'ShipCODE SENTINAL · Tổng quan', exact: true }).click();
  await page.getByTestId('overview-screen').getByText('Lượt kiểm tra', { exact: true }).locator('..').getByText('1', { exact: true }).waitFor();
  assert.equal(cases, 2);
  checks.push('job-criteria-and-wage-render-without-lowering-verdict-and-history-toggle-stops-new-records');

  await visit('/settings', 'settings'); await page.getByRole('combobox', { name: 'Chế độ hiển thị', exact: true }).selectOption('dark');
  for (const [path, id] of [['/', 'overview'], ['/scan', 'scan'], ['/community', 'community'], ['/library', 'library'], ['/graph', 'graph'], ['/agents', 'agents'], ['/gateway', 'gateway'], ['/logs', 'logs']]) {
    await visit(path, id);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
    await shot(id + '-dark');
  }
  const storage = await page.evaluate(() => ({ ...localStorage }));
  assert.deepEqual(Object.keys(storage), ['sentinal.preferences.v1']);
  assert.deepEqual(Object.keys(JSON.parse(storage['sentinal.preferences.v1'])).sort(), ['haptics', 'theme']);
  checks.push('new-pages-dark-no-overflow-and-no-profile-report-or-contact-persistence');
  assert.deepEqual(errors, []);
  await writeFile('artifacts/features-report.json', JSON.stringify({ checks, total: checks.length, errors, nativeTested: false }, null, 2));
  console.log(JSON.stringify({ status: 'PASS', checks: checks.length, runtimeErrors: errors.length }));
} catch (error) {
  await page.screenshot({ path: 'artifacts/features-failure.png' }).catch(() => {});
  await writeFile('artifacts/features-failure.json', JSON.stringify({ checks, errors, url: page.url(), message: String(error), body: (await page.locator('body').innerText().catch(() => '')).slice(0, 4000) }, null, 2));
  throw error;
} finally { await browser.close(); }
