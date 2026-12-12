await p.goto('http://127.0.0.1:5173/#/'); await p.waitForLoadState('networkidle'); await sleep(600);
await p.evaluate(() => { const c = document.getElementById('__cur'); if (c) c.innerHTML = '<div style="width:34px;height:34px;margin:-14px 0 0 -14px;border-radius:50%;background:rgba(18,18,18,.18);border:2px solid rgba(255,255,255,.9);box-shadow:0 2px 8px rgba(0,0,0,.25)"></div>'; });
await p.mouse.move(250, 600, { steps: 5 }); await sleep(1200); mark('start');
await wheel(420, 30, 16); await sleep(1300); await wheel(-420, 40, 12); await sleep(500);
const menu = vis('button:has-text("menu")'); await click(menu); mark('menu'); await sleep(900);
await click(vis('text=Tin nhắn & hình ảnh')); mark('nav'); await sleep(1200);
await typeIn(vis('#message-field'), 'Gửi mã OTP cho tôi để xác minh, tài khoản sẽ bị khóa sau 10 phút.', 30); mark('typed');
await sleep(500);
await click(vis('main button:has-text("Kiểm tra")')); mark('submit');
await waitText(/Đã có kết quả/, 90000); mark('result');
await sleep(1600);
await p.mouse.move(250, 560, { steps: 10 });
for (const [d, k] of [[300, 'r1'], [320, 'r2'], [340, 'r3']]) { await wheel(d); mark(k); await sleep(1900); }
return await finish();
