import { API_URL, validInput, parseAnalysis, readJsonBounded, highlightParts } from "./contract.mjs";

const byId = id => document.getElementById(id);
const labels = { SAFE:"Chưa thấy dấu hiệu rủi ro", SUSPICIOUS:"Có dấu hiệu đáng ngờ", DANGEROUS:"Cảnh báo nguy hiểm", UNKNOWN:"Chưa đủ bằng chứng" };
const states = { ANALYZED:"Đã phân tích", NEED_REVIEW:"Cần xác minh thêm", PARTIAL:"Kết quả còn thiếu một phần", ERROR:"Phân tích chưa hoàn tất" };
const modes = { REAL:"Có model thật", RULES_ONLY:"Chỉ quy tắc", MOCK:"Dữ liệu giả lập" };
const tiLabels = { MATCH:"Khớp nguồn cảnh báo", NO_MATCH:"Không thấy bản ghi khớp", UNAVAILABLE:"Dịch vụ chưa khả dụng", SKIPPED_SENSITIVE:"Giữ URL nhạy cảm ở local", NOT_CONFIGURED:"Chưa cấu hình nguồn" };
const node = (tag, text, className) => { const el = document.createElement(tag); if (text !== undefined) el.textContent = text; if (className) el.className = className; return el; };
function notice(message, error = false) { byId("notice").textContent = message; byId("notice").dataset.error = String(error); }
function setBusy(busy) { for (const id of ["analyze", "current", "url"]) byId(id).disabled = busy; byId("analyze").textContent = busy ? "Đang kiểm tra…" : "Kiểm tra link"; }
function fillList(id, values) { byId(id).replaceChildren(...values.map(value => node("li", value))); }

function render(v) {
  byId("risk").textContent = labels[v.risk_level];
  byId("risk-panel").dataset.risk = v.risk_level;
  byId("risk-symbol").textContent = v.risk_level === "DANGEROUS" ? "!" : v.risk_level === "SUSPICIOUS" ? "⚠" : "?";
  byId("state").textContent = `${states[v.status]} · ${modes[v.analysis_mode]}`;
  const d = v.phishing_details;
  byId("ml").textContent = d?.ml.status === "ok" ? `${(d.ml.probability_phishing * 100).toFixed(1)}% · ngưỡng ${(d.ml.threshold * 100).toFixed(1)}%` : "Chưa có kết quả model";
  byId("ti").textContent = d ? tiLabels[d.threat_intelligence.status] : "Chưa có kết quả tra cứu";
  fillList("evidence", v.signals.length ? v.signals.slice(0, 12).map(s => `${s.message_vi}${s.evidence ? ` — ${s.evidence}` : ""}`) : ["Chưa có bằng chứng đủ để kết luận an toàn."]);
  fillList("recommendations", v.recommendations_vi);
  fillList("limitations", v.limitations_vi.length ? v.limitations_vi : ["Không phải cam kết an toàn hoặc kết luận pháp lý."]);
  const findings = byId("findings"); findings.replaceChildren();
  for (const item of d?.url_findings || []) {
    const section = node("div", undefined, "url-review");
    const strip = node("div", undefined, "url-strip");
    strip.setAttribute("aria-label", "URL đã ẩn phần riêng tư; gạch chân theo bằng chứng");
    for (const part of highlightParts(item)) strip.append(node(part.marked ? "mark" : "span", part.text, part.low ? "low" : ""));
    section.append(strip);
    if (item.ascii_hostname !== item.unicode_hostname) section.append(node("p", `Tên Unicode: ${item.unicode_hostname}. Đối chiếu dạng ASCII ở trên.`, "unicode"));
    for (const [index, o] of item.observations.entries()) {
      const p = node("p", undefined, `finding-note ${o.severity === "low" ? "low" : ""}`);
      p.append(node("strong", `↳ ${index + 1}. `), document.createTextNode(o.message_vi));
      if (o.example_vi) p.append(node("span", `Ví dụ minh họa: ${o.example_vi.replace(/^Ví dụ minh họa:\s*/u, '')}`, "example"));
      section.append(p);
    }
    findings.append(section);
  }
  byId("result").hidden = false;
}

byId("current").addEventListener("click", async () => {
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!validInput(tab?.url)) { notice("Tab này không có URL http/https hợp lệ. Hãy dán link vào ô phía trên.", true); return; }
    byId("url").value = tab.url; byId("result").hidden = true;
    notice("Đã lấy URL, chưa gửi đi. Bấm “Kiểm tra link” để phân tích.");
  } catch { notice("Không đọc được tab. Bạn có thể dán URL để kiểm tra.", true); }
});
byId("form").addEventListener("submit", async event => {
  event.preventDefault();
  const raw = byId("url").value.trim();
  if (!validInput(raw)) { notice("Nhập URL http:// hoặc https:// hợp lệ, tối đa 2.048 ký tự, không có khoảng trắng.", true); return; }
  byId("result").hidden = true; setBusy(true); notice("Đang kiểm tra quy tắc, model local và nguồn cảnh báo…");
  const controller = new AbortController(); const timer = setTimeout(() => controller.abort(), 65000);
  try {
    const response = await fetch(API_URL, { method:"POST", headers:{ "Content-Type":"application/json" }, body:JSON.stringify({ input_type:"url", url:raw }), signal:controller.signal, credentials:"omit", cache:"no-store", redirect:"error", referrerPolicy:"no-referrer" });
    if (!response.ok) {
      const messages = { 403:"Backend chưa cho phép extension này. Cấu hình CHROME_EXTENSION_ID trong .env và khởi động lại backend.", 422:"Backend từ chối định dạng URL. Hãy kiểm tra lại liên kết.", 429:"Đã vượt giới hạn lượt kiểm tra. Chờ một phút rồi thử lại.", 503:"Backend đang bận. Đợi một chút rồi thử lại." };
      notice(messages[response.status] || "Backend chưa xử lý được yêu cầu. Thử lại sau.", true); return;
    }
    const value = parseAnalysis(await readJsonBounded(response)); render(value); notice("Đã nhận kết quả từ backend.");
  } catch (error) {
    notice(error?.name === "AbortError" ? "Hết thời gian chờ. Kết quả chưa được xác minh; thử lại sau." : error?.message === "INVALID_RESPONSE" ? "Backend trả dữ liệu không đúng contract. Không hiển thị kết luận từ dữ liệu này." : "Không kết nối được backend local. Kiểm tra cổng 8000 và CHROME_EXTENSION_ID theo README.", true);
  } finally { clearTimeout(timer); setBusy(false); }
});
byId("url").addEventListener("input", () => { byId("result").hidden = true; notice(""); });
byId("open-web").addEventListener("click", () => { chrome.tabs.create({ url:"http://127.0.0.1:5173/" }); });
