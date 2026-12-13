async function topmost(loc) { return await loc.evaluateAll((els) => { let best = null; for (const e of els) { const r = e.getBoundingClientRect(); if (!r.width || !r.height || r.y < 0 || r.y + r.height > innerHeight + 2) continue; const hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); if (!hit || !(hit === e || e.contains(hit) || hit.contains(e))) continue; if (!best || r.y > best.y) best = { x: r.x, y: r.y, width: r.width, height: r.height }; } return best; }); }
async function tapBox(bb, dy = 0) { await p.mouse.move(bb.x + bb.width / 2, bb.y + bb.height / 2 + dy, { steps: 25 }); await sleep(220); await p.mouse.down(); await sleep(70); await p.mouse.up(); await sleep(300); }
async function tapText(t, dy = 0) { const bb = await topmost(p.getByText(t, { exact: true })); if (!bb) throw new Error('no ' + t); await tapBox(bb, dy); }
await p.goto('http://127.0.0.1:8093/', { timeout: 120000 }); await sleep(9000);
await p.evaluate(() => { const c = document.getElementById('__cur'); if (c) c.innerHTML = '<div style="width:38px;height:38px;margin:-16px 0 0 -16px;border-radius:50%;background:rgba(18,18,18,.16);border:2px solid rgba(255,255,255,.95);box-shadow:0 2px 10px rgba(0,0,0,.25)"></div>'; });
await p.mouse.move(250, 480, { steps: 5 }); await sleep(900); mark('start');
await wheel(380, 30, 16); await sleep(1300); await wheel(-380, 40, 12); await sleep(600); mark('home');
const tl = await p.getByText('Trợ lý', { exact: true }).evaluateAll(els => { const e = els.find(x => x.getBoundingClientRect().width > 0); const r = e.getBoundingClientRect(); return { x: r.x, y: r.y, width: r.width, height: r.height }; });
await tapBox(tl, -24); mark('assistant'); await sleep(2200);
await tapText('Nhắn tin'); await sleep(900);
await p.keyboard.type('Có người nhắn mình: Bạn trúng thưởng iPhone 16, bấm link https://qua-tang-vcb.invalid/nhan-qua để nhận. Có phải lừa đảo không?', { delay: 22 }); mark('msg'); await sleep(800);
const send = await topmost(p.locator('[aria-label="Gửi tin nhắn"]'));
if (!send) throw new Error('no send'); await tapBox(send); mark('sent');
await p.waitForFunction(() => /Kết quả kiểm tra SENTINAL/.test(document.body.innerText), null, { timeout: 90000 }); mark('reply');
await sleep(3000); await p.mouse.move(200, 420, { steps: 10 }); await wheel(240); await sleep(2600);
const kt = await p.getByText('Kiểm tra', { exact: true }).evaluateAll(els => { let best = null; for (const e of els) { const r = e.getBoundingClientRect(); if (!r.width || r.y < 600) continue; best = { x: r.x, y: r.y, width: r.width, height: r.height }; } return best; });
await tapBox(kt, -14); mark('scan'); await sleep(1800);
await tapText('Liên kết & QR'); mark('linkform'); await sleep(1800);
const ib = await topmost(p.getByPlaceholder('https://…')); await tapBox(ib);
await p.keyboard.type('https://p\u0430ypal.invalid/verify-login', { delay: 50 }); mark('typed'); await sleep(700);
await tapText('Kiểm tra'); mark('submit');
await p.waitForFunction(() => /xn--pypal/.test(document.body.innerText), null, { timeout: 90000 }); mark('result');
await sleep(2200); await p.mouse.move(200, 460, { steps: 10 }); await wheel(300); await sleep(2400);
const txt = await p.locator('body').innerText();
return await finish({ txt: txt.slice(0, 1200) });
