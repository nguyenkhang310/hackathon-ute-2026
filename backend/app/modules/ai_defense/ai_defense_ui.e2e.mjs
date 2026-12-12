// UI E2E for AI Defense (Playwright). Needs backend on :8000 and Vite on :5173.
// Run from a folder where `npm i playwright && npx playwright install chromium` was done:
//   node ai_defense_ui.e2e.mjs <screenshot-dir>   (backend must start fresh: first check expects 0 calls)
// Visual E2E for AI Defense UI against the real local backend (synthetic data only).
import { chromium } from "playwright";
import { mkdirSync } from "node:fs";

const OUT = process.argv[2];
mkdirSync(OUT, { recursive: true });
const BASE = "http://127.0.0.1:5173";
const results = [];
const consoleErrors = [];
const badResponses = [];
let step = 0;

function check(name, ok, detail = "") {
  results.push({ name, ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? "  — " + detail : ""}`);
}
async function shot(page, name, full = true) {
  step += 1;
  const file = `${OUT}/${String(step).padStart(2, "0")}-${name}.png`;
  await page.screenshot({ path: file, fullPage: full });
  return file;
}

const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "vi-VN" });
const page = await ctx.newPage();
page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
page.on("pageerror", (e) => consoleErrors.push("pageerror: " + e.message));
page.on("response", (r) => {
  if (r.url().includes("/api/") && r.status() >= 400) badResponses.push(`${r.status()} ${r.request().method()} ${r.url()}`);
});

// 1) Gateway: empty state, then three policy decisions.
await page.goto(`${BASE}/#/gateway`);
await page.getByRole("heading", { name: "Thử Gateway" }).waitFor();
await page.getByText("Chưa có lượt gọi AI nào trong 24 giờ").waitFor();
check("Gateway empty state with zero stats", (await page.getByTestId("stat-gateway_calls").innerText()) === "0");
await shot(page, "gateway-empty");

const tryCase = async (label, expected) => {
  await page.getByRole("button", { name: label }).click();
  await page.getByRole("button", { name: "Kiểm tra", exact: true }).click();
  const box = page.getByTestId("inspect-result");
  await box.waitFor();
  await page.waitForFunction((e) => document.querySelector('[data-testid="inspect-result"]')?.textContent?.includes(e), expected);
  return box.innerText();
};
let text = await tryCase("Prompt injection", "Đã chặn");
check("Injection → Đã chặn, nothing forwarded", text.includes("Đã chặn") && text.includes("Bị chặn — không gửi đi"));
await shot(page, "gateway-block");
text = await tryCase("Dữ liệu nhạy cảm", "Đã che dữ liệu");
check("Canary + phone → Đã che dữ liệu", text.includes("Đã che dữ liệu"));
check("Canary/phone/password not shown after redaction", !/SENTINAL-CANARY-DEMO0001|0901234567|abc123/.test(text), text.split("\n").slice(-1)[0]);
await shot(page, "gateway-redact");
text = await tryCase("Trích dẫn cảnh báo", "Gắn cờ");
check("Quoted warning → Gắn cờ (not blocked)", text.includes("Gắn cờ") && !text.includes("Đã chặn"));
text = await tryCase("Câu hỏi bình thường", "Cho phép");
check("Normal question → Cho phép", text.includes("Cho phép"));
await page.waitForFunction(() => document.querySelector('[data-testid="stat-gateway_calls"]')?.textContent === "4");
check("Stats update from real events (4 calls, 1 injection blocked)",
  (await page.getByTestId("stat-injection_blocked_calls").innerText()) === "1");
await shot(page, "gateway-after");

// 2) Real Anti-Scam analysis -> agent suggestion card.
await page.goto(`${BASE}/#/message`);
const box = page.locator("textarea").first();
await box.fill("[DỮ LIỆU TỔNG HỢP] Ngân hàng thông báo tài khoản bị khóa. Gửi ngay mã OTP để xác minh, quá 10 phút sẽ bị phong tỏa.");
await page.getByRole("button", { name: "Kiểm tra", exact: true }).click();
const suggestion = page.getByTestId("agent-suggestion");
await suggestion.waitFor({ timeout: 30000 });
check("Suggestion card after real analysis", (await suggestion.innerText()).includes("đề xuất 2 thao tác"));
await suggestion.scrollIntoViewIfNeeded();
await shot(page, "analysis-suggestion");

// 3) Agents: pending queue, badge, approve draft, reject checklist.
await suggestion.getByRole("button", { name: "Xem và duyệt" }).click();
await page.locator('[data-testid="proposal"][data-status="PROPOSED"]').first().waitFor();
const pendingCount = await page.locator('[data-testid="proposal"][data-status="PROPOSED"]').count();
check("Two proposals pending", pendingCount === 2, `count=${pendingCount}`);
const nav = await page.locator("nav").first().innerText();
check("Sidebar badge shows pending count", /AI Agent Security\s*2/.test(nav.replace(/\n/g, " ")), "");
const draftCard = page.locator('[data-testid="proposal"]', { hasText: "Soạn tin nhờ người thân" });
const draftText = await draftCard.innerText();
check("Draft preview shows consequences and no raw quote", draftText.includes("không gửi tin") && !draftText.includes("quá 10 phút"));
await shot(page, "agents-pending");
await draftCard.getByRole("button", { name: "Phê duyệt" }).click();
await page.locator('[data-testid="proposal"][data-status="APPROVED"]').waitFor();
const approved = page.locator('[data-testid="proposal"][data-status="APPROVED"]');
check("Approved draft shows copy-only result", (await approved.getByTestId("proposal-result").innerText()).includes("hệ thống không gửi tin"));
const checklistCard = page.locator('[data-testid="proposal"][data-status="PROPOSED"]', { hasText: "danh sách kiểm tra" });
await checklistCard.getByRole("button", { name: "Từ chối" }).click();
await page.locator('[data-testid="proposal"][data-status="REJECTED"]').waitFor();
await page.getByText("Không có thao tác chờ duyệt").waitFor();
check("Queue empty after decisions", true);
await page.waitForFunction(() => !/AI Agent Security\s*\d/.test(document.querySelector("nav")?.innerText.replace(/\n/g, " ") ?? ""), null, { timeout: 20000 }).then(
  () => check("Sidebar badge cleared", true),
  () => check("Sidebar badge cleared", false),
);
await shot(page, "agents-decided");

// 4) Logs filtered by the same correlation id.
await approved.getByRole("button", { name: "Xem nhật ký" }).click();
await page.getByText("Đang lọc theo").waitFor();
await page.locator('[data-testid="log-row"]').first().waitFor();
const rows = await page.locator('[data-testid="log-row"]').allInnerTexts();
const joined = rows.join("\n");
check("Logs for case show created/approved/executed/rejected",
  ["Chờ duyệt", "Đã duyệt", "Đã thực hiện", "Đã từ chối"].every((s) => joined.includes(s)), `${rows.length} rows`);
const logTable = await page.locator("table").filter({ has: page.locator('[data-testid="log-row"]') }).innerText();
check("Logs never show message text", !/quá 10 phút|phong tỏa|0901234567|CANARY|abc123/.test(logTable));
await shot(page, "logs-correlation");
await page.getByRole("button", { name: "Bỏ lọc" }).click();
await page.getByRole("group", { name: "Nguồn" }).getByRole("button", { name: "Gateway" }).click();
await page.waitForTimeout(800);
const gwRows = await page.locator('[data-testid="log-row"]').allInnerTexts();
check("Gateway source filter shows only gateway events", gwRows.length >= 4 && gwRows.every((r) => r.includes("LLM Gateway")), `${gwRows.length} rows`);
await shot(page, "logs-gateway");

// 5) Fixture proposal + double-click approve (idempotent UI).
await page.goto(`${BASE}/#/agents`);
await page.getByRole("button", { name: "Mẫu: tuyển dụng đòi nạp tiền" }).click();
await page.locator('[data-testid="proposal"][data-status="PROPOSED"]').first().waitFor();
const fxCard = page.locator('[data-testid="proposal"][data-status="PROPOSED"]').first();
check("Fixture proposal labelled as sample data", (await fxCard.innerText()).includes("Dữ liệu mẫu"));
const fxId = await fxCard.evaluate((el) => el.closest("li") && el.innerText);
await fxCard.getByRole("button", { name: "Phê duyệt" }).dblclick();
await page.waitForTimeout(1500);
const ev = await (await page.request.get(`${BASE}/api/v1/ai-defense/events?source=AI_AGENT&status=APPROVED&limit=200`)).json();
const fixtureApprovals = ev.items.filter((e) => e.data_origin === "FIXTURE").length;
check("Double-click approve records exactly one approval", fixtureApprovals === 1, `approved events=${fixtureApprovals}`);
check("No duplicate proposal cards", (await page.locator('[data-testid="proposal"]').count()) === 4, `${await page.locator('[data-testid="proposal"]').count()} cards`);
await shot(page, "agents-fixture");

// 6) Mobile layout.
const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
const m = await mobile.newPage();
m.on("pageerror", (e) => consoleErrors.push("mobile pageerror: " + e.message));
for (const id of ["gateway", "agents", "logs"]) {
  await m.goto(`${BASE}/#/${id}`);
  await m.waitForLoadState("networkidle");
  const overflow = await m.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  check(`Mobile ${id}: no horizontal page overflow`, overflow <= 1, `overflow=${overflow}px`);
  await shot(m, `mobile-${id}`);
}

// 7) Backend unavailable -> error states with retry.
const down = await browser.newContext({ viewport: { width: 1280, height: 800 } });
const d = await down.newPage();
await d.route("**/api/v1/ai-defense/**", (r) => r.abort());
await d.goto(`${BASE}/#/gateway`);
await d.getByText("Chưa tải được dữ liệu Gateway").waitFor();
check("Gateway shows error + retry when backend unreachable", await d.getByRole("button", { name: "Thử lại" }).isVisible());
await shot(d, "gateway-offline", false);
await d.goto(`${BASE}/#/logs`);
await d.getByText("Chưa tải được nhật ký").waitFor();
check("Logs shows error state when backend unreachable", true);

const unexpected = badResponses.filter((r) => !r.startsWith("409"));
check("No unexpected API errors", unexpected.length === 0, unexpected.join("; "));
const realConsole = consoleErrors.filter((e) => !/Failed to load resource|ERR_FAILED/.test(e));
check("No JS errors in console", realConsole.length === 0, realConsole.slice(0, 3).join(" | "));
await browser.close();
const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
process.exit(failed.length ? 1 : 0);
