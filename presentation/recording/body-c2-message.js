await p.goto('http://127.0.0.1:5173/#/message'); await p.waitForLoadState('networkidle'); await sleep(1200); mark('start');
await typeIn(vis('#message-field'), 'Tôi đã chuyển tiền rồi nhé. Gửi mã OTP cho tôi để xác minh, tài khoản sẽ bị khóa sau 10 phút.', 32); mark('typed');
await sleep(500);
await upload(vis('main button:has-text("Thêm ảnh")'), 'd:/hackathon/hackathon-ute-2026/docs-nghia/test-fixtures/receipt-synthetic.png'); mark('image');
await sleep(1300);
await click(vis('main button:has-text("Kiểm tra")')); mark('submit');
const consent = p.locator('button').filter({ visible: true }).filter({ hasText: /Đồng ý|Cho phép|Tiếp tục gửi/ }).first();
try { await consent.waitFor({ timeout: 2000 }); await click(consent); mark('consent'); } catch {}
await waitText(/Đã có kết quả/, 90000); mark('result');
await sleep(1800);
await p.mouse.move(980, 520, { steps: 20 });
for (const [d, k, w] of [[300, 'r1', 2300], [340, 'r2', 2300], [340, 'r3', 2300], [360, 'r4', 2300], [400, 'r5', 2300]]) { await wheel(d); mark(k); await sleep(w); }
const txt = await p.locator('main').innerText();
return await finish({ snippet: txt.slice(txt.indexOf('Kết quả'), txt.indexOf('Kết quả') + 1500) });
