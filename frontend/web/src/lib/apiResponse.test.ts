import { describe, expect, it, vi, afterEach } from "vitest";
import { parseApiResponse } from "./apiResponse";
import { createHttpClient } from "./analysisClient";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import PhishingDetails from "../components/PhishingDetails";
import AnalysisForm from "../components/AnalysisForm";
import ResultCard from "../components/ResultCard";
import { greetingAt } from "../components/Toolbar";
import type { PhishingDetails as Details } from "./types";
import { isPageId } from "./pages";
import { EMPTY_DRAFT, SCREENS, screenById } from "./screens";
import { validateMedia } from "./files";

describe("Vietnam time greeting", () => {
  it.each([
    ["2026-12-11T21:59:00Z", "Chào buổi tối"],
    ["2026-12-11T22:00:00Z", "Chào buổi sáng"],
    ["2026-12-12T03:59:00Z", "Chào buổi sáng"],
    ["2026-12-12T04:00:00Z", "Chào buổi trưa"],
    ["2026-12-12T07:00:00Z", "Chào buổi chiều"],
    ["2026-12-12T11:00:00Z", "Chào buổi tối"],
  ])("uses Vietnam time for %s", (timestamp, expected) => {
    expect(greetingAt(new Date(timestamp))).toBe(expected);
  });
});

const result = () => ({
  case_id: "test",
  status: "ANALYZED",
  category: "GENERIC_SCAM",
  risk_level: "DANGEROUS",
  risk_score: null,
  analysis_mode: "REAL",
  signals: [
    {
      module: "scam_assistant",
      code: "SA_OTP_REQUEST",
      severity: "high",
      hard: true,
      message_vi: "Xin OTP",
      evidence: "Gửi mã OTP",
      source: "rule",
      confidence: "high",
      contributors: [{ module: "scam_assistant", source: "rule" }],
    },
  ],
  reasons_vi: ["Xin OTP"],
  recommendations_vi: ["Không gửi mã"],
  entities: { urls: [], phones_masked: [], bank_accounts_masked: [] },
  modules_run: ["scam_assistant"],
  module_statuses: [{ module: "scam_assistant", status: "SUCCEEDED", error_code: null }],
  limitations_vi: [],
});

describe("Receipt content boundary", () => {
  const receipt = () => ({
    document_type: "transfer_receipt", observed_fields: ["amount", "account"],
    extraction_complete: true, settlement: "UNVERIFIED", image_authenticity: "UNVERIFIED",
  });
  it("rejects invented settlement/authenticity and a SAFE document verdict", () => {
    expect(() => parseApiResponse({ ...result(), receipt_assessment: { ...receipt(), settlement: "VERIFIED" } })).toThrow();
    expect(() => parseApiResponse({ ...result(), receipt_assessment: { ...receipt(), image_authenticity: "GENUINE" } })).toThrow();
    expect(() => parseApiResponse({ ...result(), risk_level: "SAFE", signals: [], receipt_assessment: receipt() })).toThrow();
  });
  it("renders a compact unverified receipt card with details collapsed", () => {
    const response = parseApiResponse({ ...result(), receipt_assessment: { ...receipt(), extraction_complete: false } });
    const html = renderToStaticMarkup(createElement(ResultCard, {
      response, screen: screenById("message"), file: null, onCopy: () => {}, onViewImage: () => {},
    }));
    expect(html).toContain("Biên lai chuyển tiền");
    expect(html).toContain("chưa chứng minh tiền đã vào");
    expect(html).toContain("Nhãn thông tin: Số tiền · Tài khoản");
    expect(html).toContain("Nội dung còn thiếu");
    expect(html).not.toContain("<details open");
  });
  it("explains an unverified invoice without calling it a completed bank transfer", () => {
    const response = parseApiResponse({
      ...result(), risk_level: "UNKNOWN", status: "NEED_REVIEW", signals: [],
      reasons_vi: ["Đã đọc được nội dung hóa đơn; chưa xác minh tính xác thực."],
      receipt_assessment: { ...receipt(), document_type: "invoice" },
    });
    const html = renderToStaticMarkup(createElement(ResultCard, {
      response, screen: screenById("message"), file: null, onCopy: () => {}, onViewImage: () => {},
    }));
    expect(html).toContain("Chứng từ cần đối chiếu");
    expect(html).toContain("Chưa xác minh hóa đơn với đơn vị phát hành.");
    expect(html).not.toContain("Ảnh biên lai chưa chứng minh tiền đã vào.");
    expect(html).toContain("Đã đọc được nội dung hóa đơn");
  });
  it("shows the OCR failure and next action before any collapsed details", () => {
    const response = parseApiResponse({
      ...result(), risk_level: "UNKNOWN", status: "NEED_REVIEW", signals: [],
      reasons_vi: ["Chưa đọc được chữ trong ảnh vì dịch vụ đọc ảnh chưa sẵn sàng."],
      recommendations_vi: ["Thử lại sau hoặc nhập nội dung trong ảnh để kiểm tra bằng chữ."],
      module_statuses: [{ module: "scam_assistant", status: "PARTIAL", error_code: "PROVIDER_UNAVAILABLE" }],
    });
    const html = renderToStaticMarkup(createElement(ResultCard, {
      response, screen: screenById("message"), file: null, onCopy: () => {}, onViewImage: () => {},
    }));
    const detailIndex = html.indexOf("<details");
    expect(html).toContain("dịch vụ đọc ảnh chưa sẵn sàng");
    expect(html).toContain("nhập nội dung trong ảnh");
    expect(detailIndex < 0 || html.indexOf("dịch vụ đọc ảnh chưa sẵn sàng") < detailIndex).toBe(true);
    expect(detailIndex < 0 || html.indexOf("nhập nội dung trong ảnh") < detailIndex).toBe(true);
  });
  it("keeps the image gap visible beside a sourced OTP warning", () => {
    const gap = "Chưa đọc được nội dung đủ rõ từ ảnh.";
    const response = parseApiResponse({
      ...result(), status: "PARTIAL",
      reasons_vi: ["Xin OTP", "Không chia sẻ mã bí mật", gap],
      module_statuses: [{ module: "scam_assistant", status: "PARTIAL", error_code: "EXTRACTION_FAILED" }],
    });
    const html = renderToStaticMarkup(createElement(ResultCard, {
      response, screen: screenById("message"), file: null, onCopy: () => {}, onViewImage: () => {},
    }));
    expect(html).toContain(gap);
    const beforeGap = html.slice(0, html.indexOf(gap));
    expect((beforeGap.match(/<details\b/gu) ?? []).length)
      .toBe((beforeGap.match(/<\/details>/gu) ?? []).length);
    expect(html).toContain("Một phần nội dung chưa được kiểm tra.");
    expect(html).toContain("Gửi mã OTP");
  });
});

describe("Phishing presentation", () => {
  it("keeps the model estimate separate from a final risk score", () => {
    const details = parseApiResponse({ ...result(), phishing_details: phishingDetails() }).phishing_details!;
    const html = renderToStaticMarkup(createElement(PhishingDetails, { details }));
    expect(html).toContain("82");
    expect(html).toContain("chưa hiệu chuẩn");
    expect(html).toContain("không phải điểm rủi ro cuối cùng");
    expect(html).toContain("Chưa cấu hình dịch vụ tra cứu");
  });
  it("does not display a fabricated ML estimate when unavailable", () => {
    const details: Details = {
      ...parseApiResponse({ ...result(), phishing_details: phishingDetails() }).phishing_details!,
      ml: { status: "unavailable", probability_phishing: null, threshold: null, predicted_phishing: null, model_id: null },
    };
    const html = renderToStaticMarkup(createElement(PhishingDetails, { details }));
    expect(html).toContain("Chưa có kết quả mô hình");
    expect(html).not.toContain("chưa hiệu chuẩn");
    expect(html).not.toContain("Ngưỡng phân loại");
  });
  it("renders external explanations as text and never makes an analyzed URL clickable", () => {
    const details = parseApiResponse({ ...result(), phishing_details: phishingDetails() }).phishing_details!;
    details.explanation_vi = '<img src=x onerror=alert(1)> https://phishing.invalid';
    const html = renderToStaticMarkup(createElement(PhishingDetails, { details }));
    expect(html).toContain("&lt;img");
    expect(html).not.toContain("<img");
    expect(html).not.toContain("href=");
  });
  it("restores Voice entry points with explicit experimental audio support", () => {
    expect(SCREENS.map((screen) => screen.id)).toEqual(["message", "link", "job", "voice"]);
    expect(isPageId("voice")).toBe(true);
    expect(screenById("voice").kind).toBe("media");
    expect(validateMedia(new File(["test"], "test.mp4", { type: "video/mp4" }))).toContain("WAV hoặc MP3");
  });
});

describe("Job result without warning signals", () => {
  it("lists the fields and checks actually recorded for a zero-index post", () => {
    const response = parseApiResponse({
      ...result(), status: "PARTIAL", category: "UNKNOWN", risk_level: "UNKNOWN",
      analysis_mode: "RULES_ONLY", signals: [], modules_run: ["job_scam"],
      module_statuses: [{ module: "job_scam", status: "PARTIAL", error_code: null }],
      reasons_vi: ["Chỉ số rủi ro 0/100 – Thấp"],
      recommendations_vi: ["Không đóng bất kỳ khoản phí nào.", "Hỏi tên công ty."],
      job_details: {
        risk_index: 0, band: "LOW", band_vi: "Thấp",
        index_note_vi: "Không phải xác suất lừa đảo.", headline_vi: "Chỉ số rủi ro 0/100",
        read_method: "CONTENT", criteria: [
          { code: "FEE", label_vi: "Đòi phí", status: "CLEAR", evidence: null, points: 0, basis: [] },
          { code: "TOPUP", label_vi: "Nạp tiền", status: "CLEAR", evidence: null, points: 0, basis: [] },
          { code: "CREDENTIAL", label_vi: "Xin OTP", status: "CLEAR", evidence: null, points: 0, basis: [] },
          { code: "IN_PERSON", label_vi: "Phỏng vấn trực tiếp", status: "HIT", evidence: "Phỏng vấn trực tiếp tại văn phòng", points: -5, basis: [] },
          { code: "TAX_VERIFIED", label_vi: "Mã số thuế khớp", status: "HIT", evidence: "MST 0123456789: Công ty Mẫu (đang hoạt động)", points: -5, basis: [] },
        ],
        wage: { quote: "Lương 10 triệu/tháng", explanation_vi: "Lương 10 triệu/tháng: đã quy đổi để tham khảo." },
        information_gap: { missing_percent: 20, fields: [
          { label_vi: "Tên nhà tuyển dụng", present: true },
          { label_vi: "Mô tả công việc", present: true },
          { label_vi: "Địa điểm", present: true },
          { label_vi: "Lương", present: true },
          { label_vi: "Cách ứng tuyển", present: false },
        ] },
      },
    });
    const html = renderToStaticMarkup(createElement(ResultCard, {
      response, screen: screenById("job"), file: null, onCopy: () => {}, onViewImage: () => {},
    }));
    expect(html).toContain("Chưa thấy dấu hiệu lừa đảo");
    expect(html).toContain("Chưa xác minh bài đăng và người tuyển");
    expect(html).toContain("trang tuyển dụng từ website chính thức");
    expect(html).toContain("Thông tin trong bài tuyển dụng");
    expect(html).toContain("Tên nhà tuyển dụng");
    expect(html).toContain("Cách ứng tuyển");
    expect(html).toContain("Chưa thấy");
    expect(html).toContain("Yêu cầu đóng phí hoặc đặt cọc");
    expect(html).toContain("Nạp tiền để làm nhiệm vụ");
    expect(html).toContain("Tin nêu phỏng vấn trực tiếp tại văn phòng");
    expect(html).toContain("Nguồn tra cứu: “MST 0123456789");
    expect(html).toContain("Lương 10 triệu/tháng: đã quy đổi để tham khảo.");
    expect(html).not.toContain("Yêu cầu chuyên môn hợp lý");
    expect(html).not.toContain("Doanh nghiệp có website chính thức");
    expect(html).toContain("<summary");
    expect(html).toContain("0/100");
    expect(html).not.toContain("Rủi ro thấp");
    expect(html).not.toContain("Một phần nội dung chưa được kiểm tra.");
    expect(html).not.toContain("Không đóng bất kỳ khoản phí nào.");
  });

  it("keeps a warning from the link detector ahead of a zero Job index", () => {
    const signal = { ...result().signals[0], module: "phishing", code: "URL_WARNING",
      hard: false, message_vi: "Liên kết cần kiểm tra", evidence: "Tên miền bất thường",
      contributors: [{ module: "phishing", source: "rule" }] };
    const response = parseApiResponse({
      ...result(), status: "PARTIAL", category: "MULTI", risk_level: "SUSPICIOUS",
      signals: [signal], modules_run: ["job_scam", "phishing"],
      reasons_vi: ["Trong phần nội dung đã đọc, chưa thấy yêu cầu đóng phí, nạp tiền hoặc cung cấp OTP.",
        "Chưa xác minh bài đăng và người tuyển với nguồn chính thức.", "Liên kết cần kiểm tra"],
      job_details: { risk_index: 0, band: "LOW", band_vi: "Thấp",
        index_note_vi: "Không phải xác suất.", headline_vi: "Chỉ số 0/100",
        read_method: "CONTENT", information_gap: { missing_percent: 0, fields: [
          { label_vi: "Công ty", present: true }, { label_vi: "Mô tả", present: true },
          { label_vi: "Địa điểm", present: true }, { label_vi: "Lương", present: true },
          { label_vi: "Ứng tuyển", present: true },
        ] },
      },
    });
    const html = renderToStaticMarkup(createElement(ResultCard, {
      response, screen: screenById("job"), file: null, onCopy: () => {}, onViewImage: () => {},
    }));
    expect(html).toContain("Cần kiểm tra thêm");
    expect(html).toContain("Liên kết cần kiểm tra");
    expect(html).not.toContain("Rủi ro thấp");
    expect(html).not.toContain("Chưa thấy dấu hiệu lừa đảo");
    expect(html).not.toContain("Trong phần nội dung đã đọc, chưa thấy yêu cầu đóng phí");
  });

  it("does not claim a clean result for an unreadable posting", () => {
    const response = parseApiResponse({
      ...result(), status: "NEED_REVIEW", category: "UNKNOWN", risk_level: "UNKNOWN",
      signals: [], modules_run: ["job_scam"],
      reasons_vi: ["Chưa đọc được bài tuyển dụng."],
      job_details: { risk_index: null, band: "INSUFFICIENT", band_vi: "Chưa đủ nội dung",
        index_note_vi: "Không phải xác suất.", headline_vi: "Chưa chấm được",
        read_method: "UNREADABLE", information_gap: { missing_percent: 100, fields: [
          { label_vi: "Công ty", present: false }, { label_vi: "Mô tả", present: false },
          { label_vi: "Địa điểm", present: false }, { label_vi: "Lương", present: false },
          { label_vi: "Ứng tuyển", present: false },
        ] },
      },
    });
    const html = renderToStaticMarkup(createElement(ResultCard, {
      response, screen: screenById("job"), file: null, onCopy: () => {}, onViewImage: () => {},
    }));
    expect(html).toContain("Chưa đọc được bài");
    expect(html).not.toContain("Chưa thấy dấu hiệu lừa đảo");
  });
});
const request = {
  input_type: "text" as const,
  text: "Gửi mã OTP",
  source: "web" as const,
  language: "vi" as const,
  fixtureId: "must-not-send",
  simulateFailure: true,
};
const phishingDetails = () => ({
  ml: {
    status: "ok",
    probability_phishing: 0.82,
    threshold: 0.5,
    predicted_phishing: true,
    model_id: "test-model",
  },
  rules: { status: "ok", signal_count: 1 },
  threat_intelligence: {
    status: "NOT_CONFIGURED",
    provider: "google-safe-browsing",
    checked_at: null,
    threat_types: [],
    limitations_vi: ["Chưa có key"],
  },
  stages: [{ name: "ml", status: "ok", detail_vi: "Chạy local" }],
  explanation_vi: "Giải thích từ bằng chứng",
});
const urlFinding = () => ({
  display_url: "https://xn--pple-43d.com",
  ascii_hostname: "xn--pple-43d.com",
  unicode_hostname: "аpple.com",
  observations: [
    { code: "URL_IDN_HOST", severity: "low", start: 8, end: 23, message_vi: "Tên miền quốc tế cần kiểm tra thêm.", example_vi: "Tên miền có dấu cũng có thể hợp lệ." },
    { code: "URL_MIXED_SCRIPT_HOST", severity: "medium", start: 8, end: 19, message_vi: "Có ký tự trông giống chữ Latin.", example_vi: "Chữ а Cyrillic và a Latin có thể trông giống nhau." },
  ],
});

describe("URL visual evidence", () => {
  it("does not label a URL suspicious when there are no technical observations", () => {
    const finding = { ...urlFinding(), observations: [] };
    const details = parseApiResponse({
      ...result(), phishing_details: {
        ...phishingDetails(), rules: { status: "ok", signal_count: 0 },
        ml: { status: "unavailable", probability_phishing: null, threshold: null, predicted_phishing: null, model_id: null },
        url_findings: [finding],
      },
    }).phishing_details!;
    const html = renderToStaticMarkup(createElement(PhishingDetails, { details }));
    expect(html).toContain("0 dấu hiệu kỹ thuật");
    expect(html).toContain("Chưa thấy dấu hiệu kỹ thuật");
    expect(html).not.toContain("Đáng ngờ");
  });

  it("keeps annotated URL parts interactive, accessible and in server order", () => {
    const finding = { ...urlFinding(), parts: [
      { kind: "scheme", start: 0, end: 8 }, { kind: "domain", start: 8, end: urlFinding().display_url.length },
    ] };
    const details = parseApiResponse({ ...result(), phishing_details: { ...phishingDetails(), url_findings: [finding] } }).phishing_details!;
    const html = renderToStaticMarkup(createElement(PhishingDetails, { details }));
    expect(html).toContain('class="url-explode"');
    expect(html).toContain('aria-expanded="true"');
    expect(html).toContain("Tên miền chính");
    expect(html).toContain("Tách các phần của liên kết");
    const broken = { ...finding, parts: [{ kind: "host", start: 1, end: 23 }] };
    expect(() => parseApiResponse({ ...result(), phishing_details: { ...phishingDetails(), url_findings: [broken] } })).toThrow();
  });
  it("retains backend annotations, marks overlapping spans and shows numbered explanations", () => {
    const details = parseApiResponse({ ...result(), phishing_details: { ...phishingDetails(), url_findings: [urlFinding()] } }).phishing_details!;
    const html = renderToStaticMarkup(createElement(PhishingDetails, { details }));
    expect(details.url_findings).toEqual([urlFinding()]);
    expect(html).toContain("data-url-highlight");
    expect(html).toContain("decoration-danger-ink");
    expect(html).toContain("decoration-[#b76115]");
    expect(html).toContain("[1]");
    expect(html).toContain("[2]");
    expect(html).toContain("Ví dụ minh họa");
    expect(html).toContain("Dạng Unicode");
    expect(html).toContain("аpple.com");
    expect(html).toContain("2 dấu hiệu kỹ thuật");
    expect(html).not.toContain("href=");
    expect(parseApiResponse({ ...result(), phishing_details: { ...phishingDetails(), url_findings: [urlFinding()] } }).risk_level).toBe("DANGEROUS");
  });
  it.each([
    { start: -1, end: 2 },
    { start: 8, end: 8 },
    { start: 8, end: 100 },
    { start: 1.5, end: 9 },
  ])("rejects invalid annotation bounds %s", (span) => {
    const finding = urlFinding();
    finding.observations[0] = { ...finding.observations[0], ...span };
    expect(() => parseApiResponse({ ...result(), phishing_details: { ...phishingDetails(), url_findings: [finding] } })).toThrow();
  });
  it("rejects control and bidi formatting characters in hostnames", () => {
    const finding = { ...urlFinding(), unicode_hostname: "аpple\u202e.com" };
    expect(() => parseApiResponse({ ...result(), phishing_details: { ...phishingDetails(), url_findings: [finding] } })).toThrow();
  });
  it("renders observed text and examples safely, never as HTML", () => {
    const finding = urlFinding();
    finding.observations[0].message_vi = "<img src=x onerror=alert(1)>";
    const details = parseApiResponse({ ...result(), phishing_details: { ...phishingDetails(), url_findings: [finding] } }).phishing_details!;
    const html = renderToStaticMarkup(createElement(PhishingDetails, { details }));
    expect(html).toContain("&lt;img");
    expect(html).not.toContain("<img");
  });
  it("does not invent annotations or claim safety when no rule marked a span", () => {
    const finding = { ...urlFinding(), observations: [] };
    const details = parseApiResponse({ ...result(), phishing_details: { ...phishingDetails(), url_findings: [finding] } }).phishing_details!;
    const html = renderToStaticMarkup(createElement(PhishingDetails, { details }));
    expect(html).toContain("không chứng minh an toàn");
    expect(html).not.toContain("decoration-danger-ink");
  });
  it.each(["url", "qr"] as const)("keeps the glass camera control scoped to QR mode: %s", (linkMode) => {
    const noop = () => {};
    const html = renderToStaticMarkup(createElement(AnalysisForm, {
      config: screenById("link"), draft: { ...EMPTY_DRAFT, linkMode }, active: true,
      busy: false, loadingSample: false, canSubmit: false, fieldError: null,
      samples: [], formRef: null, submitRef: null,
      onText: noop, onUrl: noop, onLinkMode: noop, onJobMode: noop, onFile: noop,
      onRemoveFile: noop, onViewImage: noop, onClear: noop,
      onSubmit: noop, onCancel: noop, onPickSample: noop,
    }));
    if (linkMode === "qr") {
      expect(html).toContain("Quét QR bằng camera");
      expect(html).toContain("btn btn-glass");
      expect(html).toContain('capture="environment"');
    } else {
      expect(html).not.toContain("Quét QR bằng camera");
      expect(html).not.toContain('capture="environment"');
      expect(html).toContain('type="url"');
    }
  });
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});
describe("API boundary", () => {
  it.each(["SAFE", "UNKNOWN"] as const)("shows the backend verdict without relabeling: %s", (risk_level) => {
    const response = parseApiResponse({ ...result(), risk_level, signals: [],
      status: risk_level === "SAFE" ? "ANALYZED" : "PARTIAL",
      reasons_vi: [], recommendations_vi: [] });
    const html = renderToStaticMarkup(createElement(ResultCard, {
      response, screen: screenById("link"), file: null, onCopy: () => {}, onViewImage: () => {},
    }));
    expect(html).toContain(risk_level === "SAFE" ? "Chưa phát hiện rủi ro" : "Chưa đủ dữ liệu");
    expect(html).not.toContain(risk_level === "SAFE" ? "Chưa đủ dữ liệu" : "Chưa phát hiện rủi ro");
  });

  it("retains aggregate benchmark only for the matching model and valid sample counts", () => {
    const evaluation = {
      model_id: "test-model", dataset: "Synthetic contract fixture", status: "EXPLORATORY_REUSED_TEST_SPLIT",
      test_urls: 10, unseen_domains: 8, threshold: 0.5, feature_names: ["is_idn"],
      methods: [{ name: "RF", precision: 0.8, recall: 0.8, f1: 0.8, p95_ms: 2, matrix: [[4, 1], [1, 4]] }],
      limitations_vi: ["Synthetic UI contract test, not a model benchmark."],
    };
    const details = { ...phishingDetails(), evaluation };
    const parsed = parseApiResponse({ ...result(), phishing_details: details });
    const html = renderToStaticMarkup(createElement(PhishingDetails, { details: parsed.phishing_details! }));
    expect(html).toContain("Chi tiết mô hình");
    expect(html).toContain("FN 1");
    expect(html).toContain("FP 1");
    expect(html).not.toMatch(/<details[^>]*\sopen(?:\s|=|>)/u);
    for (const invalid of [{ ...evaluation, model_id: "wrong-model" }, { ...evaluation, test_urls: 11 }, { ...evaluation, methods: [{ ...evaluation.methods[0], f1: Infinity }] }])
      expect(() => parseApiResponse({ ...result(), phishing_details: { ...details, evaluation: invalid } })).toThrow();
  });
  it("preserves experimental Voice diagnostics without turning them into authenticity", () => {
    const voice = { model: "AASIST-L", status: "NEED_REVIEW", authenticity: "UNKNOWN", vietnamese_validated: false,
      duration_seconds: 0, elapsed_seconds: 0.1, error_code: "MODEL_ENV_UNAVAILABLE", acoustic_summary: null, limitations_vi: ["Chưa chạy model."] };
    expect(parseApiResponse({ ...result(), voice_assessment: voice }).voice_assessment?.error_code).toBe("MODEL_ENV_UNAVAILABLE");
    expect(parseApiResponse({ ...result(), voice_assessment: null }).voice_assessment).toBeUndefined();
    for (const invalid of [{ ...voice, authenticity: "FAKE" }, { ...voice, vietnamese_validated: true }, { ...voice, elapsed_seconds: NaN }])
      expect(() => parseApiResponse({ ...result(), voice_assessment: invalid })).toThrow();
    expect(() => parseApiResponse({ ...result(), signals: [], risk_level: "SAFE", voice_assessment: voice })).toThrow();
  });
  it.each([
    [0.4, "SPOOF_LIKE", "Có dấu hiệu giả giọng"],
    [-0.5, "BONAFIDE_LIKE", "Chưa thấy dấu hiệu giả giọng"],
  ] as const)("renders real Ishiki pilot observations without inventing probability: %s", (score, decision, message) => {
    const voice = {
      model: "Ishiki Compact", status: "SCORED_PILOT", authenticity: "UNKNOWN", vietnamese_validated: false,
      duration_seconds: 8, elapsed_seconds: 2, error_code: null, acoustic_summary: null, limitations_vi: [],
      pilot_detection: { score, threshold: -0.1677, decision, analyzed_seconds: 4.0375,
        scope: "first_window_64600", calibration_scope: "pilot_development", manifest_sha256: "a".repeat(64) },
    };
    const response = parseApiResponse({ ...result(), voice_assessment: voice });
    const html = renderToStaticMarkup(createElement(ResultCard, {
      response, screen: screenById("voice"), file: null, onCopy: () => {}, onViewImage: () => {},
    }));
    expect(html).toContain("Ishiki Compact");
    expect(html).toContain(message);
    expect(html).toContain("4.04 giây đầu");
    expect(html).toContain("không phải xác suất");
    expect(html).not.toContain("AASIST-L");
    for (const invalid of [
      { ...voice, model: "AASIST-L" },
      { ...voice, pilot_detection: null },
      { ...voice, status: "NEED_REVIEW" },
      { ...voice, duration_seconds: 3 },
      { ...voice, pilot_detection: { ...voice.pilot_detection, score: Infinity } },
      { ...voice, pilot_detection: { ...voice.pilot_detection, decision: decision === "SPOOF_LIKE" ? "BONAFIDE_LIKE" : "SPOOF_LIKE" } },
      { ...voice, pilot_detection: { ...voice.pilot_detection, analyzed_seconds: 5 } },
      { ...voice, pilot_detection: { ...voice.pilot_detection, manifest_sha256: "unverified" } },
    ]) expect(() => parseApiResponse({ ...result(), voice_assessment: invalid })).toThrow();
    expect(() => parseApiResponse({ ...result(), risk_level: "SAFE", voice_assessment: voice })).toThrow();
  });
  it.each([undefined, "external_ai"] as const)("sends explicit Voice processing consent: %s", async (consent) => {
    const fetcher = vi.fn().mockResolvedValue(new Response(JSON.stringify(result()), { status: 200 }));
    vi.stubGlobal("fetch", fetcher);
    await createHttpClient("/api/v1").analyze({ ...request, input_type: "audio", module_hint: "voice_scam", audio_processing: consent,
      file: new File(["synthetic"], "sample.wav", { type: "audio/wav" }) }, new AbortController().signal);
    const body = fetcher.mock.calls[0][1].body as FormData;
    expect(body.get("audio_processing")).toBe(consent ?? "local_only");
    expect(body.get("module_hint")).toBe("voice_scam");
    expect(body.has("fixtureId")).toBe(false);
  });
  it.each([false, true])("keeps local Voice output compact and reports requested ASR failure: requested=%s", (requested) => {
    const response = parseApiResponse({ ...result(), status: "NEED_REVIEW", risk_level: "UNKNOWN",
      signals: [], modules_run: ["voice_scam"], reasons_vi: ["Internal acoustic diagnostic"],
      recommendations_vi: ["Gọi lại qua số đã biết trước khi cung cấp OTP"],
      limitations_vi: ["CPU debug information"],
      voice_assessment: { model: "Ishiki Compact", status: "NEED_REVIEW", authenticity: "UNKNOWN", vietnamese_validated: false,
        duration_seconds: 5, elapsed_seconds: 2, error_code: "MODEL_ENV_UNAVAILABLE",
        limitations_vi: ["CPU debug information"] },
    });
    const html = renderToStaticMarkup(createElement(ResultCard, {
      response, screen: screenById("voice"), file: null, audioContentRequested: requested,
      onCopy: () => {}, onViewImage: () => {},
    }));
    expect(html).toContain("Chưa thể kiểm tra giọng nói");
    expect(html).toContain("Chi tiết kết quả");
    for (const hidden of ["CPU debug information", "Internal acoustic diagnostic", "Nên làm gì", "OTP", "Chưa có bản chép lời",
      "Thử nghiệm âm thanh", "Xem chi tiết", "MODEL_ENV_UNAVAILABLE"]) expect(html).not.toContain(hidden);
    expect(html.includes("Chưa phân tích được lời nói")).toBe(requested);
    expect(html).not.toMatch(/<details[^>]*\sopen(?:\s|=|>)/u);
  });
  it("shows completed Voice content warnings when the server withholds transcript", () => {
    const response = parseApiResponse({ ...result(), modules_run: ["voice_scam", "scam_assistant"] });
    const html = renderToStaticMarkup(createElement(ResultCard, {
      response, screen: screenById("voice"), file: null, audioContentRequested: true,
      onCopy: () => {}, onViewImage: () => {},
    }));
    expect(html).toContain("Nội dung lời nói");
    expect(html).toContain("Nguy cơ cao");
    expect(html).toContain("Không gửi mã");
    expect(html).not.toContain("Chưa phân tích được lời nói");
    expect(html).not.toContain("Đọc lời nói đã nhận dạng");
  });
  it("keeps a bonafide-like acoustic result separate from a dangerous transcript", () => {
    const response = parseApiResponse({ ...result(), transcript_masked_vi: "Gửi mã OTP cho tôi",
      voice_assessment: {
        model: "Ishiki Compact", status: "SCORED_PILOT", authenticity: "UNKNOWN", vietnamese_validated: false,
        duration_seconds: 5, elapsed_seconds: 2, error_code: null, limitations_vi: [],
        pilot_detection: { score: -0.5, threshold: -0.1677, decision: "BONAFIDE_LIKE", analyzed_seconds: 4.0375,
          scope: "first_window_64600", calibration_scope: "pilot_development", manifest_sha256: "a".repeat(64) },
      },
    });
    const html = renderToStaticMarkup(createElement(ResultCard, {
      response, screen: screenById("voice"), file: null, onCopy: () => {}, onViewImage: () => {},
    }));
    expect(html).toContain("Chưa thấy dấu hiệu giả giọng");
    expect(html).toContain("Nội dung lời nói");
    expect(html).toContain("Gửi mã OTP cho tôi");
    expect(html).toContain("Nên làm gì");
    expect(html).toContain("Không gửi mã");
    expect(html).toContain("Nguy cơ cao");
    expect(html).not.toContain("<details open");
    expect(html).not.toMatch(/\d+(?:[.,]\d+)?%/);
  });
  it("keeps transcript warnings when the acoustic worker is unavailable", () => {
    const response = parseApiResponse({ ...result(), status: "PARTIAL", transcript_masked_vi: "Gửi mã OTP",
      voice_assessment: { model: "Ishiki Compact", status: "NEED_REVIEW", authenticity: "UNKNOWN", vietnamese_validated: false,
        duration_seconds: 3, elapsed_seconds: 1, error_code: "MODEL_ENV_UNAVAILABLE", limitations_vi: [] },
    });
    const html = renderToStaticMarkup(createElement(ResultCard, {
      response, screen: screenById("voice"), file: null, onCopy: () => {}, onViewImage: () => {},
    }));
    expect(html).toContain("Chưa thể kiểm tra giọng nói");
    expect(html).toContain("Nguy cơ cao");
    expect(html).toContain("Gửi mã OTP");
    expect(html).not.toContain("Có dấu hiệu giả giọng");
  });
  it.each([false, true])("shows explicit optional consent and honest loading feedback: busy=%s", (busy) => {
    const noop = () => {};
    const html = renderToStaticMarkup(createElement(AnalysisForm, {
      config: screenById("voice"), draft: { ...EMPTY_DRAFT,
        file: { file: new File(["test"], "voice.wav", { type: "audio/wav" }), url: "blob:test", duration: 5 } },
      active: true, busy, loadingSample: false, canSubmit: true, fieldError: null,
      samples: [], formRef: null, submitRef: null,
      onText: noop, onUrl: noop, onLinkMode: noop, onJobMode: noop, onFile: noop,
      onAudioExternalAi: noop, onRemoveFile: noop, onViewImage: noop, onClear: noop,
      onSubmit: noop, onCancel: noop, onPickSample: noop,
    }));
    expect(html).toContain("Gửi bản ghi tới Gemini để phân tích nội dung");
    expect(html).not.toMatch(/<input[^>]*type="checkbox"[^>]*\schecked/);
    expect(html).toContain(`aria-busy="${busy}"`);
    expect(html).not.toContain("Ví dụ");
    if (busy) {
      expect(html).toContain("Đang phân tích bản ghi");
      expect(html).toContain("Hủy");
      expect(html).not.toMatch(/\d+%/);
    } else expect(html).toContain("Kiểm tra giọng nói");
  });
  it("maps evidence, severity, mode and contributors without inventing a score", () => {
    const parsed = parseApiResponse(result());
    expect(parsed.signals[0].evidence).toEqual([{ kind: "quote", text: "Gửi mã OTP" }]);
    expect(parsed.signals[0].severity).toBe("HIGH");
    expect(parsed.analysis_mode).toBe("REAL");
    expect(parsed.risk_score).toBe(null);
    expect(parsed.module_statuses[0].status).toBe("OK");
  });
  it.each([
    {},
    { ...result(), risk_score: 90 },
    { ...result(), risk_level: "SAFE", status: "PARTIAL" },
    { ...result(), risk_level: "SAFE" },
    { ...result(), risk_level: "SAFE", signals: [], analysis_mode: "MOCK" },
    { ...result(), signals: [{ ...result().signals[0], source: "model", hard: true }] },
    { ...result(), signals: [{ ...result().signals[0], severity: "low", hard: true }] },
  ])("rejects invalid or misleading output", (value) =>
    expect(() => parseApiResponse(value)).toThrow(),
  );
  it("retains PARTIAL and CRITICAL", () => {
    const value = result();
    value.module_statuses[0].status = "PARTIAL";
    value.status = "PARTIAL";
    value.signals[0].severity = "critical";
    expect(parseApiResponse(value).module_statuses[0].status).toBe("PARTIAL");
    expect(parseApiResponse(value).signals[0].severity).toBe("CRITICAL");
  });
  it("retains phishing evidence without calculating a different risk level", () => {
    const parsed = parseApiResponse({ ...result(), phishing_details: phishingDetails() });
    expect(parsed.phishing_details).toEqual(phishingDetails());
    expect(parsed.risk_level).toBe("DANGEROUS");
    expect(parsed.risk_score).toBe(null);
  });
  it("accepts unavailable ML and unconfigured threat intelligence without a fabricated estimate", () => {
    const details = phishingDetails();
    const ml = {
      status: "unavailable", probability_phishing: null, threshold: null,
      predicted_phishing: null, model_id: null,
    };
    const parsed = parseApiResponse({ ...result(), phishing_details: { ...details, ml } });
    expect(parsed.phishing_details?.ml.probability_phishing).toBe(null);
    expect(parsed.phishing_details?.threat_intelligence.status).toBe("NOT_CONFIGURED");
  });
  it("accepts common responses without the optional phishing extension", () => {
    expect(parseApiResponse(result()).phishing_details).toBeUndefined();
  });
  it.each([-0.01, 1.01, NaN, Infinity, -Infinity])("rejects invalid ML probability %s", (value) => {
    const details = phishingDetails();
    details.ml.probability_phishing = value;
    expect(() => parseApiResponse({ ...result(), phishing_details: details })).toThrow();
  });
  it("rejects unknown threat lookup status instead of presenting it as checked", () => {
    const details = phishingDetails();
    details.threat_intelligence.status = "SAFE";
    expect(() => parseApiResponse({ ...result(), phishing_details: details })).toThrow();
  });
  it("sends only contract fields and never fixture metadata", async () => {
    const fetcher = vi
      .fn()
      .mockResolvedValue(new Response(JSON.stringify(result()), { status: 200 }));
    vi.stubGlobal("fetch", fetcher);
    await createHttpClient("/api/v1").analyze(request, new AbortController().signal);
    expect(fetcher.mock.calls[0][0]).toBe("/api/v1/analyze");
    expect(JSON.parse(fetcher.mock.calls[0][1].body)).toEqual({
      input_type: "text",
      text: request.text,
      source: "web",
      language: "vi",
    });
  });
  it.each([
    [415, "unsupported"],
    [422, "validation"],
    [429, "rate_limited"],
    [503, "server"],
  ])("handles HTTP %s", async (status, kind) => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("", { status: Number(status) })));
    await expect(
      createHttpClient("/api/v1").analyze(request, new AbortController().signal),
    ).rejects.toMatchObject({ kind });
  });
  it.each([false, true])(
    "forwards the module hint for JSON and multipart: file=%s",
    async (withFile) => {
      const fetcher = vi
        .fn()
        .mockResolvedValue(new Response(JSON.stringify(result()), { status: 200 }));
      vi.stubGlobal("fetch", fetcher);
      await createHttpClient("/api/v1").analyze(
        {
          ...request,
          module_hint: "job_scam",
          input_type: withFile ? "image" : "job",
          file: withFile ? new File(["synthetic"], "sample.png", { type: "image/png" }) : undefined,
        },
        new AbortController().signal,
      );
      const body = fetcher.mock.calls[0][1].body;
      expect(withFile ? body.get("module_hint") : JSON.parse(body).module_hint).toBe("job_scam");
    },
  );
  it("does not fall back to mock on network failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
    await expect(
      createHttpClient("/api/v1").analyze(request, new AbortController().signal),
    ).rejects.toMatchObject({ kind: "network" });
  });
  it("rejects HTML/malformed JSON", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html>broken</html>")));
    await expect(
      createHttpClient("/api/v1").analyze(request, new AbortController().signal),
    ).rejects.toMatchObject({ kind: "server" });
  });
  it("supports cancellation before sending", async () => {
    const fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    const ctrl = new AbortController();
    ctrl.abort();
    await expect(createHttpClient("/api/v1").analyze(request, ctrl.signal)).rejects.toMatchObject({
      kind: "aborted",
    });
    expect(fetcher).not.toHaveBeenCalled();
  });
  it("bounds request time and aborts transport", async () => {
    vi.useFakeTimers();
    vi.stubGlobal(
      "fetch",
      vi.fn(
        (_url, init) =>
          new Promise((_resolve, reject) =>
            init.signal.addEventListener("abort", () => reject(new Error("abort"))),
          ),
      ),
    );
    const promise = createHttpClient("/api/v1", 10).analyze(request, new AbortController().signal);
    const checked = expect(promise).rejects.toMatchObject({ kind: "timeout" });
    await vi.advanceTimersByTimeAsync(11);
    await checked;
  });
});
