import { chromium } from "playwright";
import { mkdirSync } from "node:fs";
const OUT = process.argv[2]; mkdirSync(OUT, { recursive: true });
const APP = "http://127.0.0.1:8081", WEB = "http://127.0.0.1:5173";
const results = [], errors = [];
const b = await chromium.launch({ headless: process.env.HEADED !== "1", slowMo: process.env.HEADED === "1" ? 300 : 0 });
const ctx = await b.newContext({ viewport: { width: 393, height: 852 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true, reducedMotion: "reduce", locale: "vi-VN" });
const p = await ctx.newPage();
p.on("pageerror", (e) => errors.push(e.message)); p.on("console", (m) => m.type() === "error" && !/Failed to load resource/.test(m.text()) && errors.push(m.text()));
const shot = (n) => p.screenshot({ path: `${OUT}/${n}.png` });
async function test(name, fn) {
  try { await fn(); results.push([name, true]); console.log("PASS ", name); }
  catch (e) { results.push([name, false]); console.log("FAIL ", name, "—", e.message.split("\n")[0]); await shot("fail-" + name.replace(/[^a-z0-9]+/gi, "_")).catch(() => {}); }
}
const expect = (c, m) => { if (!c) throw new Error(m); };
const overflow = () => p.evaluate(() => document.documentElement.scrollWidth - innerWidth);
await p.goto(APP + "/", { waitUntil: "networkidle", timeout: 120000 }); await p.waitForTimeout(1500);

await test("Tổng quan: khối AI Defense có số liệu thật", async () => {
  const t = await p.getByTestId("defense-summary").innerText();
  expect(/lượt/.test(t), "no gateway numbers: " + t);
  expect(await overflow() <= 1, "overflow");
});
for (const tab of ["Kiểm tra", "Lịch sử", "Cài đặt"]) {
  await test(`Tab ${tab} mở được, không tràn`, async () => {
    await p.getByRole("tab", { name: tab }).click(); await p.waitForTimeout(900);
    expect(await overflow() <= 1, "overflow"); await shot("tab-" + tab);
  });
}
let caseId = "";
await test("Kiểm tra: phân tích tin OTP thật → màn Kết quả", async () => {
  await p.getByRole("tab", { name: "Kiểm tra" }).click(); await p.waitForTimeout(600);
  await p.getByText("Tin nhắn & ảnh").locator("visible=true").first().click(); await p.waitForTimeout(900);
  await shot("check-sheet");
  const responsePromise = p.waitForResponse((r) => r.url().includes("/api/v1/analyze") && r.request().method() === "POST", { timeout: 60000 });
  await p.getByTestId("analysis-input").fill("[DỮ LIỆU TỔNG HỢP] Ngân hàng yêu cầu gửi mã OTP ngay để mở khóa tài khoản, quá 10 phút sẽ bị phong tỏa.");
  await p.getByTestId("submit-analysis").click();
  const res = await responsePromise; const body = await res.json(); caseId = body.case_id;
  expect(body.risk_level === "DANGEROUS", "risk " + body.risk_level);
  await p.getByTestId("result-screen").waitFor({ timeout: 30000 }); await p.waitForTimeout(800);
  await shot("result");
});
await test("Kết quả: thẻ gợi ý Agent → mở Phê duyệt", async () => {
  const card = p.getByTestId("app-agent-suggestion"); await card.waitFor({ timeout: 15000 });
  await card.scrollIntoViewIfNeeded(); await shot("result-suggestion");
  await p.getByTestId("app-open-agents").click();
  await p.getByTestId("defense-agents").waitFor({ timeout: 15000 }); await p.waitForTimeout(1200);
});
await test("Phê duyệt trên app → web thấy ngay (đồng bộ)", async () => {
  const card = p.getByTestId("app-proposal").filter({ hasText: "Soạn tin nhờ người thân" }).filter({ hasText: "Chờ duyệt" }).first();
  await card.getByTestId("app-approve").click(); await p.waitForTimeout(1500); await shot("agents-after-approve");
  const web = await (await p.request.get(`${WEB}/api/v1/ai-defense/events?correlation_id=${caseId}`)).json();
  const statuses = web.items.map((e) => e.status);
  expect(statuses.includes("APPROVED") && statuses.includes("EXECUTED"), "web events: " + statuses.join(","));
});
await test("Nhật ký: lọc theo mã liên kết của ca vừa duyệt", async () => {
  expect(/^[0-9a-f-]{36}$/.test(caseId), "no real case id from the analysis step");
  await p.goto(`${APP}/defense/logs?correlation=${caseId}`, { waitUntil: "networkidle" }); await p.waitForTimeout(1500);
  const rows = await p.getByTestId("app-log-row").allInnerTexts();
  expect(rows.some((r) => r.includes("Người dùng duyệt đề xuất")), "rows: " + rows.length);
  expect(rows.every((r) => !r.includes("Dữ liệu mẫu")), "filter did not narrow to this case");
  expect(!/quá 10 phút|phong tỏa/.test(rows.join(" ")), "message text leaked into logs");
  await shot("logs-correlation");
});
await test("Gateway: mẫu prompt injection → Đã chặn", async () => {
  await p.goto(APP + "/defense/gateway", { waitUntil: "networkidle" }); await p.waitForTimeout(1200);
  await p.getByRole("button", { name: "Mẫu: Prompt injection" }).click();
  await p.getByTestId("gateway-submit").click();
  const r = p.getByTestId("gateway-result"); await r.waitFor({ timeout: 15000 });
  expect((await r.innerText()).includes("Đã chặn"), "not blocked");
  await r.scrollIntoViewIfNeeded(); await shot("gateway-blocked");
});
await test("Gateway: dữ liệu nhạy cảm được che", async () => {
  await p.getByRole("button", { name: "Mẫu: Dữ liệu nhạy cảm" }).click();
  await p.getByRole("radio", { name: "Nội dung cần phân tích" }).click();
  await p.getByTestId("gateway-submit").click(); await p.waitForTimeout(1200);
  const t = await p.getByTestId("gateway-result").innerText();
  expect(t.includes("Đã che dữ liệu") && !t.includes("0901234567") && !t.includes("CANARY-DEMO"), t);
});
await test("Lịch sử, Trợ lý, Cẩm nang hiển thị sau khi phân tích", async () => {
  await p.goto(APP + "/", { waitUntil: "networkidle" }); await p.waitForTimeout(1200);
  await p.getByRole("tab", { name: "Lịch sử" }).click(); await p.waitForTimeout(900); await shot("history");
  await p.getByRole("tab", { name: "Trợ lý" }).click(); await p.waitForTimeout(1200); await shot("assistant");
  expect(await overflow() <= 1, "overflow");
  await p.goto(APP + "/guide", { waitUntil: "networkidle" }).catch(() => {}); await p.waitForTimeout(1200); await shot("guide");
});
await test("Không lỗi JS / không tràn ngang", async () => { expect(errors.length === 0, errors.slice(0, 3).join(" | ")); expect(await overflow() <= 1, "overflow"); });
await b.close();
console.log(`\n${results.filter((r) => r[1]).length}/${results.length} passed`);
