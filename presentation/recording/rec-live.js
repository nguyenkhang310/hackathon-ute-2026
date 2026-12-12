async (page) => {
const VW = 393, VH = 793;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const bt = page.context().browser().browserType();
const browser = await bt.launch({ headless: false, args: [
  '--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream',
  '--use-file-for-fake-audio-capture=D:\\hackathon\\hackathon-ute-2026\\.playwright-mcp\\live\\mic.wav%noloop',
  '--autoplay-policy=no-user-gesture-required'] });
const ctx = await browser.newContext({ viewport: { width: VW, height: VH }, deviceScaleFactor: 2, locale: 'vi-VN', acceptDownloads: true,
  permissions: ['microphone'], recordVideo: { dir: 'd:/hackathon/hackathon-ute-2026/.playwright-mcp/vid/c17-live', size: { width: VW * 2, height: VH * 2 } } });
await ctx.addInitScript(() => {
  const A = window.__aud = { events: [], recs: [] };
  const log = (type, extra = {}) => A.events.push({ type, t: Date.now(), ...extra });
  const Orig = window.AudioContext;
  window.AudioContext = class extends Orig {
    constructor(...a) { super(...a);
      try { const tap = this.createMediaStreamDestination(); this.__tap = tap;
        const rec = new MediaRecorder(tap.stream, { mimeType: 'audio/webm;codecs=opus' }); const chunks = [];
        rec.ondataavailable = e => e.data.size && chunks.push(e.data); rec.start(250);
        A.recs.push({ rec, chunks, t: Date.now() }); log('ctx'); } catch (e) { log('tapfail', { e: String(e) }); } } };
  const conn = AudioNode.prototype.connect;
  AudioNode.prototype.connect = function (dest, ...rest) { const r = conn.call(this, dest, ...rest);
    try { if (dest instanceof AudioDestinationNode && this.context.__tap) conn.call(this, this.context.__tap); } catch {} return r; };
  const play = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function () { log('media', { src: this.currentSrc || this.src }); return play.call(this); };
  const gum = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
  navigator.mediaDevices.getUserMedia = (c) => { log('mic'); return gum(c); };
  const install = () => { if (document.getElementById('__cur')) return;
    const c = document.createElement('div'); c.id = '__cur';
    c.innerHTML = '<div style="width:38px;height:38px;margin:-16px 0 0 -16px;border-radius:50%;background:rgba(18,18,18,.16);border:2px solid rgba(255,255,255,.95);box-shadow:0 2px 10px rgba(0,0,0,.25)"></div>';
    Object.assign(c.style, { position: 'fixed', left: '0', top: '0', zIndex: '2147483647', pointerEvents: 'none', transform: 'translate(-200px,-200px)' });
    document.documentElement.appendChild(c);
    addEventListener('mousemove', e => { c.style.transform = 'translate(' + e.clientX + 'px,' + e.clientY + 'px)'; }, true); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', install); else install();
});
const p = await ctx.newPage();
const T0 = Date.now();
const ws = []; let audioBytes = 0;
p.on('websocket', w => { if (!w.url().includes('/assistant/live')) return;
  w.on('framereceived', f => { try { const m = JSON.parse(f.payload); if (m.type === 'audio' && m.data) audioBytes += Math.floor(m.data.length * 3 / 4);
    if (m.type !== 'audio') ws.push({ t: Date.now() - T0, type: m.type, role: m.role, final: m.final, text: m.text, label: m.label, risk: m.check && m.check.result && m.check.result.risk_level, code: m.code, message: m.message }); else if (!ws.length || ws[ws.length - 1].type !== 'audio') ws.push({ t: Date.now() - T0, type: 'audio' }); } catch {} });
  w.on('framesent', f => { try { const m = JSON.parse(f.payload); 
    if (m.type !== 'audio') ws.push({ t: Date.now() - T0, type: 'sent:' + m.type }); } catch {} }); });
await p.goto('http://127.0.0.1:8093/', { timeout: 120000 }); await sleep(9000);
async function tap(bb) { await p.mouse.move(bb.x + bb.width / 2, bb.y + bb.height / 2, { steps: 25 }); await sleep(250); await p.mouse.down(); await sleep(70); await p.mouse.up(); await sleep(300); }
await p.mouse.move(250, 520, { steps: 5 }); await sleep(1200);
const tb = await p.getByText('Trợ lý', { exact: true }).last().boundingBox();
await tap({ x: tb.x, y: tb.y - 30, width: tb.width, height: 30 }); await sleep(2600);
const marks = { assistant: Date.now() - T0 };
const talk = await p.getByText('Nói chuyện', { exact: true }).first().boundingBox();
await tap(talk); marks.talk = Date.now() - T0;
let done = false; const start = Date.now();
while (Date.now() - start < 75000) { await sleep(500);
  const lastEnd = ws.filter(e => e.type === 'turn_end' || e.type === 'turn_saved');
  if (ws.some(e => e.type === 'check_result') && lastEnd.length && lastEnd[lastEnd.length - 1].t > ws.find(e => e.type === 'check_result').t) { done = true; break; }
  if (ws.some(e => e.type === 'error')) break; }
const replySec = audioBytes / 2 / 24000 / 1.04; marks.replySec = +replySec.toFixed(1);
await sleep(Math.round(replySec * 1000) + 3500); marks.end = Date.now() - T0;
await p.screenshot({ path: 'd:/hackathon/hackathon-ute-2026/.playwright-mcp/live/end.png' });
const meta = await p.evaluate(async () => { const A = window.__aud; const out = { events: A.events, recs: [] };
  for (const r of A.recs) { await new Promise(res => { r.rec.onstop = res; r.rec.stop(); }); out.recs.push({ t: r.t, size: r.chunks.reduce((a, c) => a + c.size, 0) }); }
  const big = A.recs.map((r, i) => ({ i, s: r.chunks.reduce((a, c) => a + c.size, 0) })).sort((a, b) => b.s - a.s)[0];
  if (big) { const blob = new Blob(A.recs[big.i].chunks, { type: 'audio/webm' }); const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'assistant.webm'; document.body.appendChild(a); window.__dl = a; out.picked = big.i; }
  return out; });
if (meta.picked !== undefined) { const [dl] = await Promise.all([p.waitForEvent('download'), p.evaluate(() => window.__dl.click())]); await dl.saveAs('d:/hackathon/hackathon-ute-2026/.playwright-mcp/live/assistant.webm'); }
const v = p.video(); await ctx.close(); const path = await v.path(); await browser.close();
const rel = e => ({ ...e, t: e.t - T0 });
return { path, done, marks, audioEvents: meta.events.map(rel), recs: meta.recs.map(r => ({ ...r, t: r.t - T0 })), picked: meta.picked, ws: ws.filter(e => e.type !== 'audio' || true).slice(0, 80) };
}
