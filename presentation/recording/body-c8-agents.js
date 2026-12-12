await p.goto('http://127.0.0.1:5173/#/agents'); await p.waitForLoadState('networkidle'); await sleep(1600); mark('start');
await p.mouse.move(980, 420, { steps: 20 }); await sleep(800);
await click(vis('main button:has-text("Phê duyệt")')); mark('approve');
await sleep(2400);
await click(vis('main button:has-text("Từ chối")')); mark('reject');
await sleep(2400);
await click(vis('main button:has-text("Làm mới")')); mark('refresh');
await sleep(2200);
await p.mouse.move(980, 520, { steps: 15 }); await wheel(420); await sleep(1800); await wheel(-420); await sleep(600);
const logs = vis('main button:has-text("Xem nhật ký")');
if (await logs.count()) { await click(logs); } else { await p.goto('http://127.0.0.1:5173/#/logs'); }
mark('logs'); await sleep(2600);
await p.mouse.move(980, 520, { steps: 15 }); await wheel(300); await sleep(2400);
const txt = await p.locator('main').innerText();
return await finish({ snippet: txt.slice(0, 1600) });
