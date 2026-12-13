await p.goto('http://127.0.0.1:5173/#/link'); await p.waitForLoadState('networkidle'); await sleep(1200); mark('start');
await click(vis('main button:has-text("Ảnh QR")')); await sleep(700);
await upload(vis('main button:has-text("Chọn ảnh QR")'), 'd:/hackathon/hackathon-ute-2026/docs-nghia/test-fixtures/qr-url.png'); mark('file');
await sleep(1200);
await click(vis('main button:has-text("Kiểm tra")')); mark('submit');
await waitText(/Đã có kết quả/, 90000); mark('result');
await sleep(1800);
await p.mouse.move(980, 520, { steps: 20 });
for (const [d, k] of [[300, 'r1'], [340, 'r2'], [360, 'r3']]) { await wheel(d); mark(k); await sleep(2200); }
const txt = await p.locator('main').innerText();
return await finish({ snippet: txt.slice(txt.indexOf('Kết quả'), txt.indexOf('Kết quả') + 900) });
