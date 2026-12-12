import { describe, expect, it } from "vitest";
import { parseApiResponse } from "./apiResponse";
import { clearJobFindings, clearJobObservation, jobHeadline } from "./jobScore";

const card = (over: Record<string, unknown> = {}) => ({
  version: "job-criteria-2026-12-12",
  risk_index: 8,
  band: "LOW",
  band_vi: "Thấp",
  index_note_vi: "Chỉ số theo bộ tiêu chí công khai, không phải xác suất lừa đảo.",
  headline_vi: "Chỉ số rủi ro 8/100 – Thấp: …",
  criteria: [],
  wage: null,
  ...over,
});

const response = (job_details: unknown, risk_level = "UNKNOWN") => ({
  case_id: "job-test",
  status: "NEED_REVIEW",
  category: "UNKNOWN",
  risk_level,
  risk_score: null,
  analysis_mode: "RULES_ONLY",
  signals: [],
  reasons_vi: ["Chỉ số rủi ro 8/100 – Thấp"],
  recommendations_vi: [],
  entities: { urls: [], phones_masked: [], bank_accounts_masked: [] },
  modules_run: ["job_scam"],
  module_statuses: [{ module: "job_scam", status: "PARTIAL", error_code: null }],
  limitations_vi: [],
  job_details,
});

describe("Job scorecard header", () => {
  it("does not call an unverified zero-index post low risk", () => {
    const parsed = parseApiResponse(response(card({ risk_index: 0, read_method: "CONTENT",
      information_gap: { missing_percent: 80, fields: [
        { label_vi: "Tên nhà tuyển dụng", present: true },
        { label_vi: "Mô tả công việc", present: false },
        { label_vi: "Địa điểm làm việc", present: false },
        { label_vi: "Mức lương", present: false },
        { label_vi: "Cách ứng tuyển", present: false },
      ] },
      criteria: ["FEE", "TOPUP", "CREDENTIAL"].map(code => ({
        code, label_vi: code, status: "CLEAR", evidence: null, basis: [],
      })),
    })));
    expect(clearJobObservation(parsed)).toBe(true);
    expect(jobHeadline(parsed)).toBeNull();
    expect(clearJobFindings(parsed).present).toEqual(["Tên nhà tuyển dụng"]);
    expect(clearJobFindings(parsed).missing).toContain("Cách ứng tuyển");
    expect(clearJobFindings(parsed).notSeen).toContain("Yêu cầu đóng phí hoặc đặt cọc");
    expect(clearJobObservation({ ...parsed, risk_level: "SUSPICIOUS" })).toBe(false);
    expect(jobHeadline({ ...parsed, risk_level: "SUSPICIOUS" })).toBeNull();
    expect(clearJobObservation({ ...parsed, job_details: { ...parsed.job_details!, read_method: "UNREADABLE" } })).toBe(false);
    expect(clearJobObservation({ ...parsed, job_details: { ...parsed.job_details!, criteria: [
      ...parsed.job_details!.criteria!,
      { code: "WAGE", label_vi: "Lương bất thường", status: "HIT", points: 5, evidence: "Lương rất cao", basis: [] },
    ] } })).toBe(false);
  });

  it("replaces 'Chưa đủ dữ liệu' with the criteria index for a clean post", () => {
    const head = jobHeadline(parseApiResponse(response(card())));
    expect(head?.label).toBe("Rủi ro thấp · 8/100");
    expect(head?.note).toContain("không phải xác suất");
  });

  it("uses the band name for risky posts", () => {
    const parsed = parseApiResponse(
      response(card({ risk_index: 70, band: "HIGH", band_vi: "Nghi ngờ cao" }), "SUSPICIOUS"),
    );
    expect(jobHeadline(parsed)?.label).toBe("Nghi ngờ cao · 70/100");
  });

  it("uses the stronger overall warning when a different detector raises the risk", () => {
    const parsed = parseApiResponse(response(card(), "SUSPICIOUS"));
    expect(jobHeadline(parsed)?.label).toBe("Cần kiểm tra thêm");
  });

  it("never shows a calmer tone than the backend risk level", () => {
    const parsed = parseApiResponse(response(card(), "DANGEROUS"));
    expect(jobHeadline(parsed)?.tone.label).toBe("Nguy cơ cao");
  });

  it("falls back to the normal header without an index", () => {
    for (const details of [
      null,
      undefined,
      card({ risk_index: null, band: "INSUFFICIENT", band_vi: "Chưa đủ nội dung" }),
    ]) {
      expect(jobHeadline(parseApiResponse(response(details)))).toBeNull();
    }
  });

  it("drops a malformed scorecard instead of failing the whole result", () => {
    const parsed = parseApiResponse(response({ risk_index: "lots", band: "???" }));
    expect(parsed.job_details).toBeUndefined();
    expect(parsed.risk_level).toBe("UNKNOWN");
  });
});
