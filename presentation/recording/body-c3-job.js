await p.goto('http://127.0.0.1:5173/#/job'); await p.waitForLoadState('networkidle'); await sleep(1200); mark('start');
await typeIn(vis('#job-field'), 'Bạn rủ qua Campuchia việc nhẹ lương cao, đóng 500k phí giữ suất.', 40); mark('typed');
await sleep(700);
await click(vis('main button:has-text("Kiểm tra")')); mark('submit');
await waitText(/Đã có kết quả/, 90000); mark('result');
await sleep(1800);
await p.mouse.move(980, 520, { steps: 20 });
for (const [d, k] of [[280, 'r1'], [320, 'r2'], [320, 'r3'], [340, 'r4'], [380, 'r5'], [400, 'r6']]) { await wheel(d); mark(k); await sleep(2100); }
const txt = await p.locator('main').innerText();
return await finish({ snippet: txt.slice(txt.indexOf('Kết quả'), txt.indexOf('Kết quả') + 1500) });
