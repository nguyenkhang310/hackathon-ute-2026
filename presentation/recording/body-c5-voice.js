await p.goto('http://127.0.0.1:5173/#/voice'); await p.waitForLoadState('networkidle'); await sleep(1200); mark('start');
await upload(vis('main button:has-text("Chọn bản ghi âm")'), 'd:/hackathon/hackathon-ute-2026/docs-nghia/voice-data/demo/voice_conversion_01.wav'); mark('file');
await sleep(1200);
const cb = vis('main input[type=checkbox]'); const checked = await cb.isChecked();
if (checked) { await click(cb); }
await moveTo(cb, { steps: 18 }); await sleep(900);
await click(vis('main button:has-text("Kiểm tra giọng nói")')); mark('submit');
await waitText(/Kết quả bản ghi/, 120000); mark('result');
await sleep(2200);
await click(vis("main :text(\"Chi tiết kết quả\")")); mark('details');
await sleep(1200);
await p.mouse.move(980, 520, { steps: 20 });
for (const [d, k] of [[260, 'r1'], [300, 'r2'], [320, 'r3'], [340, 'r4']]) { await wheel(d); mark(k); await sleep(2200); }
const txt = await p.locator('main').innerText();
return await finish({ consentWasChecked: checked, snippet: txt.slice(0, 2200) });
