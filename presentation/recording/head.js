async (page) => {
const VW = __VW__, VH = __VH__;
const CURSOR = `(() => { const install = () => { if (document.getElementById('__cur')) return;
 const c = document.createElement('div'); c.id='__cur';
 c.innerHTML = '<svg width="30" height="30" viewBox="0 0 24 24"><path d="M4 2.5l6.8 18.2 2.5-7.5 7.6-2.6z" fill="#121212" stroke="#fff" stroke-width="1.7" stroke-linejoin="round"/></svg>';
 Object.assign(c.style,{position:'fixed',left:'0',top:'0',zIndex:'2147483647',pointerEvents:'none',transform:'translate(-200px,-200px)',filter:'drop-shadow(0 3px 5px rgba(0,0,0,.35))'});
 document.documentElement.appendChild(c);
 addEventListener('mousemove', e => { c.style.transform = 'translate(' + (e.clientX-4) + 'px,' + (e.clientY-3) + 'px)'; }, true);
 addEventListener('mousedown', e => { const r = document.createElement('div');
  Object.assign(r.style,{position:'fixed',left:(e.clientX-26)+'px',top:(e.clientY-26)+'px',width:'52px',height:'52px',borderRadius:'50%',background:'rgba(244,122,18,.28)',border:'2.5px solid rgba(244,122,18,.95)',zIndex:'2147483646',pointerEvents:'none',transform:'scale(.25)',opacity:'1',transition:'transform .5s cubic-bezier(.2,.75,.2,1), opacity .65s ease'});
  document.documentElement.appendChild(r); requestAnimationFrame(() => requestAnimationFrame(() => { r.style.transform='scale(1.35)'; r.style.opacity='0'; })); setTimeout(() => r.remove(), 800); }, true);
 }; if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', install); else install(); })();`;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ctx = __CTX__;
await ctx.addInitScript(CURSOR);
const p = ctx.pages()[0] || await ctx.newPage();
const t0 = Date.now(); const marks = {}; const mark = k => { marks[k] = +((Date.now() - t0) / 1000).toFixed(2); };
const vis = sel => p.locator(sel).filter({ visible: true }).first();
async function reveal(loc) { for (let i = 0; i < 40; i++) { const b = await loc.boundingBox(); if (!b) { await sleep(100); continue; } if (b.y + Math.min(b.height, VH * 0.5) > VH - 60) await wheel(Math.min(160, b.y + b.height - VH + 120)); else if (b.y < 80) await wheel(Math.max(-160, b.y - 140)); else return b; } return await loc.boundingBox(); }
async function moveTo(loc, o = {}) { const b = await reveal(loc); const x = b.x + b.width * (o.fx ?? 0.5), y = b.y + b.height * (o.fy ?? 0.5); await p.mouse.move(x, y, { steps: o.steps ?? 30 }); await sleep(120); }
async function click(loc, o) { await moveTo(loc, o); await sleep(160); await p.mouse.down(); await sleep(80); await p.mouse.up(); await sleep(300); }
async function typeIn(loc, text, delay = 38) { await click(loc); await p.keyboard.type(text, { delay }); }
async function wheel(dy, step = 30, ms = 18) { const n = Math.ceil(Math.abs(dy) / step); for (let i = 0; i < n; i++) { await p.mouse.wheel(0, Math.sign(dy) * step); await sleep(ms); } }
async function upload(btn, file) { await moveTo(btn); await sleep(150); const [fc] = await Promise.all([p.waitForEvent('filechooser'), (async () => { await p.mouse.down(); await sleep(80); await p.mouse.up(); })()]); await sleep(500); await fc.setFiles(file); await sleep(500); }
async function waitText(re, timeout = 90000) { await p.waitForFunction(src => new RegExp(src).test(document.querySelector('main')?.innerText || document.body.innerText), re.source, { timeout }); }
async function finish(extra = {}) { await sleep(900); const v = p.video(); await ctx.close(); return { path: v ? await v.path() : null, marks, ...extra }; }
await p.mouse.move(VW * 0.62, VH * 0.55);
