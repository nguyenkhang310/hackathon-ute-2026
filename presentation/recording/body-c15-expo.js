async function topmost(loc) { return await loc.evaluateAll((els) => { let best = null; for (const e of els) { const r = e.getBoundingClientRect(); if (!r.width || !r.height) continue; const cx = r.x + r.width / 2, cy = r.y + r.height / 2; const hit = document.elementFromPoint(cx, cy); if (!hit || !(hit === e || e.contains(hit) || hit.contains(e))) continue; if (!best || r.y > best.y) best = { x: r.x, y: r.y, width: r.width, height: r.height }; } return best; }); }
async function tapBox(bb) { await p.mouse.move(bb.x + bb.width / 2, bb.y + bb.height / 2, { steps: 25 }); await sleep(220); await p.mouse.down(); await sleep(70); await p.mouse.up(); await sleep(300); }
await p.goto('http://127.0.0.1:8081/', { timeout: 120000 }); await sleep(9000);
await p.evaluate(() => { const c = document.getElementById('__cur'); if (c) c.innerHTML = '<div style="width:38px;height:38px;margin:-16px 0 0 -16px;border-radius:50%;background:rgba(18,18,18,.16);border:2px solid rgba(255,255,255,.95);box-shadow:0 2px 10px rgba(0,0,0,.25)"></div>'; });
await p.mouse.move(250, 520, { steps: 5 }); await sleep(800); mark('start');
await wheel(360, 30, 16); await sleep(1400); await wheel(-360, 40, 12); await sleep(700); mark('home');
await click(p.getByText('Kiểm tra', { exact: true }).filter({ visible: true }).last()); mark('scan'); await sleep(2600);
await tapBox(await topmost(p.getByText('Liên kết & QR', { exact: true }))); mark('linkform'); await sleep(2200);
const ib = await topmost(p.getByPlaceholder('https://…')); if (!ib) throw new Error('no input on top');
await tapBox(ib); await p.keyboard.type('https://p\u0430ypal.invalid/verify-login', { delay: 55 }); mark('typed');
await sleep(900);
const kb = await topmost(p.getByText('Kiểm tra', { exact: true })); if (!kb) throw new Error('no button'); await tapBox(kb); mark('submit');
await p.waitForFunction(() => /xn--pypal|Punycode/.test(document.body.innerText), null, { timeout: 90000 }); mark('result');
await sleep(2200);
await p.mouse.move(200, 500, { steps: 10 });
for (const [d, k] of [[280, 'r1'], [300, 'r2'], [320, 'r3']]) { await wheel(d); mark(k); await sleep(2100); }
const txt = await p.locator('body').innerText();
return await finish({ snippet: txt.slice(0, 1200) });
