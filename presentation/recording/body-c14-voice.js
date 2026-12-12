await p.goto('http://127.0.0.1:5173/#/voice'); await p.waitForLoadState('networkidle'); await sleep(1200); mark('start');
await upload(vis('main button:has-text("Chọn bản ghi âm")'), 'd:/hackathon/hackathon-ute-2026/docs-nghia/voice-data/scenarios/bao_tai_nan.wav'); mark('file');
await sleep(900);
const play = vis('main button:has-text("play_arrow")');
await click(play); mark('audio');
await sleep(7400);
const cb = vis('main input[type=checkbox]');
if (await cb.isChecked()) { await click(cb); } await moveTo(cb, { steps: 18 }); mark('consent');
await sleep(900);
await click(vis('main button:has-text("Kiểm tra giọng nói")')); mark('submit');
await waitText(/Kết quả bản ghi/, 120000); mark('result');
await sleep(2200);
const det = vis("main :text(\"Chi tiết kết quả\")"); if (await det.count()) { await click(det); mark('details'); }
await sleep(1000);
await p.mouse.move(980, 520, { steps: 20 });
for (const [d, k] of [[260, 'r1'], [300, 'r2'], [320, 'r3'], [340, 'r4'], [360, 'r5']]) { await wheel(d); mark(k); await sleep(2200); }
const txt = await p.locator('main').innerText();
return await finish({ snippet: txt.slice(txt.indexOf('Kết quả'), txt.indexOf('Kết quả') + 1800) });
