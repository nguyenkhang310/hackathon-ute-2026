await p.goto('http://127.0.0.1:5173/#/link'); await p.waitForLoadState('networkidle'); await sleep(1200); mark('start');
const field = vis('#link-field');
await typeIn(field, 'https://pаypal.invalid/verify-login', 55); mark('typed');
await sleep(900);
const host = vis('text=xn--pypal-4ve.invalid'); if (await host.count()) { await moveTo(host); await sleep(1400); }
await click(vis('main button:has-text("Kiểm tra")')); mark('submit');
await waitText(/Đã có kết quả/); mark('result');
await sleep(1500);
await p.mouse.move(900, 600, { steps: 20 });
await wheel(330); await sleep(700);
const mh = vis('main button:has-text("Máy chủ")'); if (await mh.count()) { await moveTo(mh, { fx: 0.3 }); await sleep(1800); }
await wheel(380); mark('evidence'); await sleep(2200);
await wheel(420); mark('advice'); await sleep(2400);
return await finish();
