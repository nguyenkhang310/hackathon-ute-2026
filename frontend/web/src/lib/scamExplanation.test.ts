import { describe, expect, it } from "vitest";
import { scamCatalog, scamExplanation } from "./scamExplanation";
import type { Signal } from "./types";

function signal(code: string, options: Partial<Signal> = {}): Signal {
  return {
    module: "scam_assistant",
    code,
    severity: "HIGH",
    hard: false,
    message_vi: "Synthetic test",
    evidence: [{ kind: "quote", text: "Gửi mã OTP cho tôi để xác minh." }],
    source: "rule",
    confidence: "high",
    contributors: [],
    ...options,
  };
}

describe("Sourced presentation of existing findings", () => {
  it("does not turn one repeated signal into a multi-stage scenario", () => {
    const value = signal("SA_OTP_REQUEST");
    const result = scamExplanation([value, value, value]);
    expect(result.findings).toHaveLength(1);
    expect(result.scenarios).toHaveLength(0);
    expect(result.findings[0].sources[0].publisher).toBe("Vietcombank");
  });
  it("requires both impersonation and a credential request for the paired scenario", () => {
    expect(scamExplanation([signal("SA_AUTHORITY_PRESSURE")]).scenarios).toHaveLength(0);
    const result = scamExplanation([signal("SA_AUTHORITY_PRESSURE"), signal("SA_OTP_REQUEST")]);
    expect(result.scenarios[0].id).toBe("SC-CREDENTIAL-IMPERSONATION");
  });
  it("preserves model-only attribution rather than pretending a rule matched", () => {
    const result = scamExplanation([signal("SA_PASSWORD_REQUEST", { source: "model" })]);
    expect(result.findings[0].modelObserved).toBe(true);
    expect(result.findings[0].ruleMatched).toBe(false);
  });
  it("retains combined attribution from merged backend contributors", () => {
    const result = scamExplanation([
      signal("SA_OTP_REQUEST", { contributors: ["scam_assistant:rule", "scam_assistant:model"] }),
    ]);
    expect(result.findings[0].modelObserved).toBe(true);
    expect(result.findings[0].ruleMatched).toBe(true);
  });
  it("does not fabricate citations for another module or an unknown code", () => {
    expect(
      scamExplanation([signal("JOB_UPFRONT_FEE", { module: "job_scam" }), signal("UNRECOGNIZED")])
        .findings,
    ).toHaveLength(0);
  });
  it("requires a visible quote before displaying a sourced finding", () => {
    expect(scamExplanation([signal("SA_OTP_REQUEST", { evidence: [] })]).findings).toHaveLength(0);
  });
  it.each([" ", "[BẰNG CHỨNG ĐÃ CHE]"])("does not cite an empty/opaque quote: %s", (text) => {
    expect(
      scamExplanation([signal("SA_OTP_REQUEST", { evidence: [{ kind: "quote", text }] })]).findings,
    ).toHaveLength(0);
  });
  it("keeps backend ordering/data immutable and never adds a score", () => {
    const input = [signal("SA_AUTHORITY_PRESSURE"), signal("SA_OTP_REQUEST", { hard: true })];
    const copy = structuredClone(input);
    const result = scamExplanation(input);
    expect(input).toEqual(copy);
    expect(result.findings[0].code).toBe("SA_OTP_REQUEST");
    expect(result).not.toHaveProperty("risk_score");
    expect(Object.keys(scamCatalog.rules)).toHaveLength(12);
  });
});
