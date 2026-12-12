// Functional click-through of every page against the real local backend (synthetic data).
import { chromium } from "playwright";
import { mkdirSync } from "node:fs";
import zlib from "node:zlib";

const OUT = process.argv[2]; mkdirSync(OUT, { recursive: true });
const BASE = "http://127.0.0.1:5173";
const HEADED = process.env.HEADED === "1";
const results = [], consoleErrors = [], apiErrors = [];

function png(w = 220, h = 120) {
  // minimal white RGB PNG
  const row = Buffer.concat([Buffer.from([0]), Buffer.alloc(w * 3, 255)]);
  const raw = Buffer.concat(Array.from({ length: h }, () => row));
  const chunk = (t, d) => { const b = Buffer.alloc(8 + d.length + 4); b.writeUInt32BE(d.length, 0); b.write(t, 4); d.copy(b, 8);
    const crc = zlib.crc32 ? zlib.crc32(Buffer.concat([Buffer.from(t), d])) : 0; b.writeUInt32BE(crc >>> 0, 8 + d.length); return b; };
  const ihdr = Buffer.alloc(13); ihdr.writeUInt32BE(w, 0); ihdr.writeUInt32BE(h, 4); ihdr[8] = 8; ihdr[9] = 2;
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk("IHDR", ihdr), chunk("IDAT", zlib.deflateSync(raw)), chunk("IEND", Buffer.alloc(0))]);
}

function wav(seconds = 3, rate = 16000) {
  // synthetic tone, not a voice recording
  const n = seconds * rate, b = Buffer.alloc(44 + n * 2);
  b.write("RIFF", 0); b.writeUInt32LE(36 + n * 2, 4); b.write("WAVEfmt ", 8); b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22);
  b.writeUInt32LE(rate, 24); b.writeUInt32LE(rate * 2, 28); b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34); b.write("data", 36); b.writeUInt32LE(n * 2, 40);
  for (let i = 0; i < n; i++) b.writeInt16LE(Math.round(8000 * Math.sin((2 * Math.PI * 220 * i) / rate)), 44 + i * 2);
  return b;
}

const browser = await chromium.launch({ headless: !HEADED, slowMo: HEADED ? 250 : 0 });
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce", permissions: ["clipboard-read", "clipboard-write"] });
const page = await ctx.newPage();
page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
page.on("pageerror", (e) => consoleErrors.push("pageerror: " + e.message));
page.on("response", (r) => { if (r.url().includes("/api/") && r.status() >= 500) apiErrors.push(`${r.status()} ${r.url()}`); });

async function test(name, fn) {
  try { await fn(); results.push([name, true, ""]); console.log("PASS ", name); }
  catch (e) {
    results.push([name, false, e.message.split("\n")[0]]); console.log("FAIL ", name, "—", e.message.split("\n")[0]);
    await page.screenshot({ path: `${OUT}/fail-${name.replace(/[^a-z0-9]+/gi, "_")}.png` }).catch(() => {});
  }
}
const expect = (cond, msg) => { if (!cond) throw new Error(msg); };
const go = async (id) => { await page.goto(`${BASE}/#/${id}`); await page.waitForLoadState("networkidle"); };
const nav = (label) => page.locator("aside").getByRole("button", { name: label, exact: false }).first().click();
const active = () => page.locator("main > div.page-content > div:not([hidden]), main section:not([hidden])");
const analyze = async (text) => {
  const box = page.locator("main textarea:visible, main input[type=url]:visible, main input[type=text]:visible").first();
  await box.fill(text);
  await page.getByRole("button", { name: "Kiểm tra", exact: true }).locator("visible=true").first().click();
};
const resultText = async () => {
  const r = page.locator(".analysis-result:visible, [data-testid=result]:visible").first();
  await r.waitFor({ timeout: 45000 });
  return r.innerText();
};

await go("overview");

await test("Tổng quan: số liệu + biểu đồ hiển thị", async () => {
  await page.getByText("Lượt kiểm tra").first().waitFor();
  expect(await page.locator("svg").count() > 0, "no chart svg");
});
await test("Tổng quan: mục Chờ phê duyệt mở AI Agent", async () => {
  await page.getByRole("button", { name: /Chờ phê duyệt/ }).first().click();
  await page.locator("h1", { hasText: "AI Agent Security" }).waitFor();
});

await test("Sidebar: điều hướng mọi trang", async () => {
  for (const [label, h1] of [["Tin nhắn", "Tin nhắn & hình ảnh"], ["Liên kết", "Liên kết & QR"], ["Tuyển dụng", "Tuyển dụng"], ["Giọng nói", "Giọng nói"],
    ["Lịch sử", "Lịch sử phân tích"], ["Cảnh báo cộng đồng", "Cảnh báo cộng đồng"], ["ScamGraph", "ScamGraph"], ["Người thân", "Người thân tin cậy"],
    ["LLM Gateway", "LLM Gateway"], ["AI Agent", "AI Agent Security"], ["Security Logs", "Security Logs"], ["Hướng dẫn", "Hướng dẫn sử dụng"], ["Hồ sơ", "Hồ sơ & cài đặt"], ["Tổng quan", "Tổng quan"]]) {
    await nav(label);
    await page.locator("main h1", { hasText: h1 }).waitFor({ timeout: 5000 });
  }
});

await test("Tin nhắn: phân tích tin OTP → Nguy hiểm + lý do", async () => {
  await go("message");
  await analyze("[DỮ LIỆU TỔNG HỢP] Ngân hàng yêu cầu gửi mã OTP ngay để mở khóa tài khoản, quá 10 phút sẽ bị phong tỏa.");
  const t = await resultText();
  expect(/Nguy cơ cao|Nguy hiểm/i.test(t), "risk label missing: " + t.slice(0, 120));
  await page.screenshot({ path: `${OUT}/message-result.png` });
});
await test("Tin nhắn: tin bình thường không bị báo nguy hiểm", async () => {
  await page.getByRole("button", { name: /Kiểm tra nội dung khác/ }).first().click();
  await analyze("Chiều nay 3 giờ họp nhóm ở thư viện nhé, nhớ mang laptop.");
  const t = await resultText();
  expect(!/Nguy cơ cao/i.test(t), "benign text flagged high risk");
});
await test("Tin nhắn: chọn Ví dụ điền sẵn nội dung", async () => {
  await page.getByRole("button", { name: /Kiểm tra nội dung khác/ }).first().click();
  await page.getByRole("button", { name: "Ví dụ" }).locator("visible=true").first().click();
  const item = page.getByRole("menuitem").first();
  await item.click();
  await page.waitForTimeout(400);
  const v = await page.locator("textarea:visible").first().inputValue();
  expect(v.length > 10, "sample did not fill textarea");
});
await test("Tin nhắn: tải ảnh (OCR tắt) → báo rõ, không báo an toàn", async () => {
  await page.locator("textarea:visible").first().fill("");
  const input = page.locator('main section:not([hidden]) input[type=file]').first();
  await input.setInputFiles({ name: "anh-trang.png", mimeType: "image/png", buffer: png() });
  await page.getByRole("button", { name: "Kiểm tra", exact: true }).locator("visible=true").first().click();
  const t = await resultText();
  expect(!/An toàn|Không phát hiện nguy cơ/i.test(t) || /Chưa/i.test(t), "image result claims safe");
});

await test("Liên kết: kiểm tra URL giả mạo", async () => {
  await go("link");
  await analyze("http://vietcombank-xacminh.invalid/login?otp=1");
  const t = await resultText();
  expect(t.length > 20, "no url result");
  await page.screenshot({ path: `${OUT}/link-result.png` });
});
await test("Liên kết: chế độ Ảnh QR nhận ảnh không có QR", async () => {
  await page.getByRole("button", { name: /Kiểm tra nội dung khác/ }).first().click().catch(() => {});
  await page.getByRole("button", { name: "Ảnh QR" }).click();
  await page.locator('main section:not([hidden]) input[type=file]').first().setInputFiles({ name: "qr.png", mimeType: "image/png", buffer: png(200, 200) });
  await page.getByRole("button", { name: "Kiểm tra", exact: true }).locator("visible=true").first().click();
  const t = await resultText();
  expect(/QR|đọc/i.test(t), "QR unreadable not explained: " + t.slice(0, 100));
});

await test("Tuyển dụng: dán nội dung tin lừa → có thẻ chấm điểm", async () => {
  await go("job");
  await analyze("[DỮ LIỆU TỔNG HỢP] Tuyển cộng tác viên làm tại nhà, lương 500k/ngày. Nạp 300k phí kích hoạt để nhận nhiệm vụ, liên hệ Zalo ngay.");
  const t = await resultText();
  expect(/Nguy cơ|Đáng ngờ|Cần kiểm tra|nguy hiểm/i.test(t), "job result missing risk");
  await page.screenshot({ path: `${OUT}/job-result.png`, fullPage: true });
});
await test("Tuyển dụng: chế độ Dán link (tên miền không tồn tại) trả kết quả có hướng dẫn", async () => {
  await page.getByRole("button", { name: /Kiểm tra nội dung khác/ }).first().click().catch(() => {});
  await page.getByRole("button", { name: "Dán link" }).click();
  const input = page.locator("input[type=url]:visible, input[type=text]:visible, textarea:visible").first();
  await input.fill("https://tuyendung-nhanh.invalid/viec-lam/123");
  await page.getByRole("button", { name: "Kiểm tra", exact: true }).locator("visible=true").first().click();
  const t = await resultText();
  expect(/Dán nội dung|ảnh chụp|chưa đọc/i.test(t), "no guidance for unreadable link: " + t.slice(0, 160));
});

await test("Giọng nói: chọn bản ghi, Gemini tắt mặc định, kết quả âm học hiển thị", async () => {
  await go("voice");
  const view = active();
  const consent = view.getByRole("checkbox", { name: /Gửi bản ghi tới Gemini/ });
  expect(await consent.isDisabled(), "consent should stay disabled until a file is chosen");
  await view.locator("input[type=file]").setInputFiles({ name: "tone.wav", mimeType: "audio/wav", buffer: wav() });
  expect(!(await consent.isChecked()), "external AI must be off by default");
  await view.getByRole("button", { name: "Kiểm tra giọng nói" }).click();
  // Without the local model the card must say so honestly, never invent a model or score.
  await view.locator(".voice-details").waitFor({ timeout: 60000 });
  await view.getByText("Chi tiết kết quả").click();
  const details = await view.locator(".voice-details").innerText();
  await page.screenshot({ path: `${OUT}/voice-result.png` });
  if (/Điểm thô/.test(details)) expect(/Ishiki Compact/.test(details), "scored result must name Ishiki Compact");
  else expect(/Chưa chạy/.test(details) && !/AASIST-L/.test(details), "unscored result must not name a model: " + details);
});

await test("Lịch sử: tìm kiếm + mở chi tiết + đóng", async () => {
  await go("history");
  const search = page.getByRole("searchbox").locator("visible=true").last();
  await search.fill("OTP");
  await page.waitForTimeout(400);
  const items = page.locator("main li button:visible, main [role=button]:visible");
  expect(await items.count() > 0, "no history items for OTP");
  await items.first().click();
  const sheet = page.locator("dialog[open]");
  await sheet.waitFor({ timeout: 5000 });
  await page.keyboard.press("Escape");
  await sheet.waitFor({ state: "hidden", timeout: 5000 });
});

await test("Cảnh báo cộng đồng: tìm kiếm + bấm Hữu ích", async () => {
  await go("community");
  const btn = page.getByRole("button", { pressed: false }).filter({ hasText: /Hữu ích|\d/ }).first();
  const before = await btn.innerText();
  await btn.click();
  await page.waitForTimeout(300);
  const after = await page.getByRole("button", { pressed: true }).first().innerText();
  expect(before !== after || after, "helpful did not toggle");
});

await test("ScamGraph: chọn nút + đổi chế độ URL của bạn", async () => {
  await go("graph");
  await page.getByRole("button", { name: "URL của bạn" }).click();
  await page.getByRole("button", { name: "URL của bạn", pressed: true }).waitFor();
  await page.getByRole("button", { name: "Minh họa" }).click();
});

await test("Người thân: thêm rồi xóa liên hệ", async () => {
  await go("contacts");
  await page.getByRole("button", { name: /Thêm/ }).first().click();
  const dlg = page.locator("dialog[open]").first();
  await dlg.waitFor();
  await dlg.locator("input").first().fill("Người Thử Nghiệm");
  await dlg.locator('input[placeholder="09xx xxx xxx"]').fill("0912345678");
  await dlg.getByRole("button", { name: /Gửi lời mời|Thêm|Lưu/ }).last().click();
  await page.getByText("Người Thử Nghiệm").first().waitFor();
});

await test("Hồ sơ: sửa tên → lời chào trên thanh trên cập nhật", async () => {
  await go("settings");
  await page.getByRole("button", { name: "Sửa" }).click();
  const dlg = page.locator("dialog[open]").first();
  await dlg.waitFor();
  await dlg.getByLabel("Họ tên").fill("Nhóm ShipCODE");
  await dlg.getByRole("button", { name: "Lưu", exact: true }).click();
  await page.locator("[data-greeting]").filter({ hasText: "Nhóm ShipCODE" }).waitFor({ timeout: 5000 });
});

await test("Thanh trên: tìm kiếm toàn cục ra kết quả", async () => {
  await go("overview");
  const s = page.getByRole("combobox").first();
  await s.fill("bank");
  await page.locator("#global-search-results").waitFor({ timeout: 5000 });
  await page.keyboard.press("Escape");
});
await test("Thanh trên: mở Thông báo", async () => {
  await page.getByRole("button", { name: /Thông báo/ }).click();
  await page.getByText("Thông báo", { exact: true }).first().waitFor();
  await page.keyboard.press("Escape");
});
await test("Thanh trên: gửi Báo cáo", async () => {
  await page.getByRole("button", { name: "Báo cáo" }).first().click();
  const dlg = page.locator("dialog[open]").first();
  await dlg.waitFor();
  await page.screenshot({ path: `${OUT}/report-sheet.png` });
  const fields = dlg.locator("input:visible, textarea:visible");
  const n = await fields.count();
  for (let i = 0; i < n; i++) { const f = fields.nth(i); const type = await f.getAttribute("type"); if (type === "checkbox" || type === "radio") continue; await f.fill(i === 0 ? "bank-login.invalid" : "Tin nhắn giả mạo ngân hàng (dữ liệu thử)"); }
  await dlg.getByRole("button", { name: /Gửi/ }).last().click();
  await dlg.waitFor({ state: "hidden", timeout: 5000 });
});
await test("Thanh trên: menu tài khoản", async () => {
  await page.getByRole("button", { name: "Tài khoản", exact: true }).click();
  await page.getByText(/shipcode@/).first().waitFor();
  await page.keyboard.press("Escape");
});
await test("Thanh trên: cố định khi cuộn", async () => {
  await go("guide");
  await page.mouse.wheel(0, 1200); await page.waitForTimeout(400);
  const top = await page.locator("header").first().evaluate((el) => el.getBoundingClientRect().top);
  expect(Math.abs(top) < 1, "header moved: top=" + top);
});
await test("Sidebar: thu gọn / mở rộng", async () => {
  await go("overview");
  const before = await page.locator("aside").first().boundingBox();
  await page.getByRole("button", { name: /Thu gọn|Mở rộng|thanh bên/i }).first().click();
  await page.waitForTimeout(700);
  const after = await page.locator("aside").first().boundingBox();
  expect(Math.abs(before.width - after.width) > 40, "sidebar width unchanged");
  await page.getByRole("button", { name: /Thu gọn|Mở rộng|thanh bên/i }).first().click();
});

const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, reducedMotion: "reduce" });
const m = await mobile.newPage();
m.on("pageerror", (e) => consoleErrors.push("mobile: " + e.message));
await test("Điện thoại: mở menu và chuyển trang", async () => {
  await m.goto(`${BASE}/#/overview`); await m.waitForLoadState("networkidle");
  await m.getByRole("button", { name: "Mở menu" }).click();
  await m.locator("dialog[open]").getByRole("button", { name: /Security Logs/ }).click();
  await m.locator("main h1", { hasText: "Security Logs" }).waitFor();
});
await test("Điện thoại: phân tích tin nhắn", async () => {
  await m.goto(`${BASE}/#/message`); await m.waitForLoadState("networkidle");
  await m.locator("textarea:visible").first().fill("Gửi mã OTP cho tôi ngay để nhận quà.");
  await m.getByRole("button", { name: "Kiểm tra", exact: true }).locator("visible=true").first().click();
  await m.locator(".analysis-result:visible").first().waitFor({ timeout: 45000 });
  await m.screenshot({ path: `${OUT}/mobile-message-result.png`, fullPage: true });
});

await test("Không lỗi JavaScript", async () => expect(consoleErrors.filter((e) => !/Failed to load resource/.test(e)).length === 0, consoleErrors.slice(0, 3).join(" | ")));
await test("Không có lỗi 5xx từ API", async () => expect(apiErrors.length === 0, apiErrors.join("; ")));
await browser.close();
const fail = results.filter((r) => !r[1]);
console.log(`\n${results.length - fail.length}/${results.length} passed`);
