import { chromium } from "playwright";
import { mkdirSync, writeFileSync } from "node:fs";
const OUT = process.argv[2]; mkdirSync(OUT, { recursive: true });
const PAGES = ["overview","message","link","job","voice","history","community","graph","contacts","gateway","agents","logs","guide","settings"];
const VIEWS = [
  ["desktop", { width: 1440, height: 900 }, 1],
  ["zoom125", { width: 1152, height: 720 }, 1.25],
  ["zoom150", { width: 960, height: 600 }, 1.5],
  ["zoom200", { width: 720, height: 450 }, 2],
  ["tablet", { width: 768, height: 1024 }, 1],
  ["mobile", { width: 390, height: 844 }, 3],
  ["mobile360", { width: 360, height: 740 }, 3],
];
const only = process.argv[3] ? process.argv[3].split(",") : null;
const b = await chromium.launch();
const report = { overflow: [], texts: {} , errors: []};
for (const [vname, vp, dsf] of VIEWS) {
  if (only && !only.includes(vname)) continue;
  const ctx = await b.newContext({ viewport: vp, deviceScaleFactor: dsf, reducedMotion: "reduce", isMobile: vp.width < 500, hasTouch: vp.width < 500 });
  const p = await ctx.newPage();
  p.on("pageerror", (e) => report.errors.push(`${vname}: ${e.message}`));
  for (const id of PAGES) {
    await p.goto(`http://127.0.0.1:5173/#/${id}`);
    await p.waitForLoadState("networkidle").catch(() => {});
    await p.waitForTimeout(500);
    const res = await p.evaluate(() => {
      const vw = window.innerWidth;
      const doc = document.documentElement.scrollWidth - vw;
      const clipped = (el) => { for (let a = el.parentElement; a; a = a.parentElement) { const s = getComputedStyle(a); if (["auto","scroll","hidden","clip"].includes(s.overflowX)) return true; } return false; };
      const bad = [];
      for (const el of document.querySelectorAll("body *")) {
        if (el.closest("[hidden]") || el.closest("dialog:not([open])")) continue;
        const r = el.getBoundingClientRect(); if (!r.width || !r.height) continue;
        const st = getComputedStyle(el); if (st.visibility === "hidden" || st.display === "none" || st.position === "fixed") continue;
        if ((r.right > vw + 1 || r.left < -1) && !clipped(el)) bad.push(`${el.tagName.toLowerCase()}.${(el.className?.toString?.() || "").slice(0,40)} [${(el.innerText||"").trim().slice(0,40)}] right=${Math.round(r.right)}`);
      }
      const texts = [];
      for (const el of document.querySelectorAll("main p, main li, main span, main div, main td, main label, main h2, main h3, main button")) {
        if (el.closest("[hidden]")) continue;
        const own = [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join("").trim();
        if (own.length >= 70 && el.getBoundingClientRect().width) texts.push(own.replace(/\s+/g," "));
      }
      const h1 = document.querySelector("main h1")?.textContent?.trim() || "";
      return { doc, bad: bad.slice(0, 8), texts, h1 };
    });
    if (!res.h1) report.errors.push(`${vname}/${id}: page did not render`);
    if (res.doc > 1 || res.bad.length) report.overflow.push({ view: vname, page: id, doc: res.doc, bad: res.bad });
    if (vname === "desktop") report.texts[id] = [...new Set(res.texts)];
    if (["desktop","zoom150","zoom200","mobile360"].includes(vname)) await p.screenshot({ path: `${OUT}/${vname}-${id}.png` });
  }
  await ctx.close();
}
await b.close();
writeFileSync(`${OUT}/report.json`, JSON.stringify(report, null, 1));
console.log("OVERFLOW ISSUES:", report.overflow.length);
for (const o of report.overflow) console.log(` ${o.view}/${o.page} doc+${o.doc}px`, o.bad.slice(0,4).join(" | "));
console.log("JS ERRORS:", report.errors.length, report.errors.slice(0,5).join(" | "));
