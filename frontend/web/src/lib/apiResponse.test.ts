import { describe, expect, it, vi, afterEach } from "vitest";
import { parseApiResponse } from "./apiResponse";
import { createHttpClient } from "./analysisClient";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import PhishingDetails from "../components/PhishingDetails";
import type { PhishingDetails as Details } from "./types";
import { isPageId } from "./pages";
import { SCREENS, screenById } from "./screens";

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
  it("removes Voice entry points while keeping legacy history readable", () => {
    expect(SCREENS.map((screen) => screen.id)).toEqual(["message", "link", "job"]);
    expect(isPageId("voice")).toBe(false);
    expect(screenById("voice").nav).toContain("đã dừng");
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
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});
describe("API boundary", () => {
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
