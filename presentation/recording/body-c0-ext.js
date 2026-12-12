await ctx.route('http://127.0.0.1:8000/api/**', async route => { const req = route.request(); const h = { ...req.headers(), origin: 'http://localhost:5173' }; const resp = await route.fetch({ headers: h }); await route.fulfill({ response: resp, headers: { ...resp.headers(), 'access-control-allow-origin': '*' } }); });
for (const extra of ctx.pages().slice(1)) await extra.close();
await p.goto('chrome-extension://lnpabmknjemppofligpagjnpkkpmccbh/popup.html'); await sleep(1500); mark('start');
await p.mouse.move(200, 380, { steps: 10 });
await typeIn(vis('#url'), 'https://p\u0430ypal.invalid/verify-login', 55); mark('typed');
await sleep(700);
await click(vis('#analyze')); mark('submit');
await p.locator('#result').waitFor({ state: 'visible', timeout: 60000 }); mark('result');
await sleep(2200);
await p.mouse.move(200, 500, { steps: 15 });
for (const [d, k] of [[240, 'r1'], [260, 'r2'], [280, 'r3'], [300, 'r4']]) { await wheel(d); mark(k); await sleep(2000); }
const txt = await p.locator('main').innerText();
return await finish({ snippet: txt.slice(0, 1500) });
