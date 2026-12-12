import { z } from "zod";
import type { AnalyzeResponse } from "./types";

const moduleId = z.enum(["scam_assistant", "phishing", "voice_scam", "job_scam"]);
const probability = z.number().min(0).max(1).nullable();
const urlFinding = z.object({
  display_url: z.string().min(1).max(500).regex(/^[\x20-\x7e]+$/),
  ascii_hostname: z.string().min(1).max(300).regex(/^[\x20-\x7e]+$/),
  unicode_hostname: z.string().min(1).max(300).regex(/^[^\p{Cc}\p{Cf}]+$/u),
  observations: z.array(z.object({
    code: z.string().min(1).max(100),
    severity: z.enum(["low", "medium", "high", "critical"]),
    start: z.number().int().min(0).max(500),
    end: z.number().int().min(1).max(500),
    message_vi: z.string().min(1).max(400),
    example_vi: z.string().max(400),
  })).max(12),
}).superRefine((value, context) => {
  value.observations.forEach((observation, index) => {
    if (observation.start >= observation.end || observation.end > value.display_url.length) {
      context.addIssue({ code: "custom", path: ["observations", index], message: "Invalid URL span" });
    }
  });
});
const phishingDetails = z.object({
  url_findings: z.array(urlFinding).max(10).optional(),
  ml: z.object({
    status: z.enum(["ok", "unavailable", "invalid"]),
    probability_phishing: probability,
    threshold: probability,
    predicted_phishing: z.boolean().nullable(),
    model_id: z.string().max(200).nullable(),
  }),
  rules: z.object({
    status: z.enum(["ok", "partial", "unavailable"]),
    signal_count: z.number().int().min(0).max(200),
  }),
  threat_intelligence: z.object({
    status: z.enum(["MATCH", "NO_MATCH", "UNAVAILABLE", "SKIPPED_SENSITIVE", "NOT_CONFIGURED"]),
    provider: z.string().max(200).nullable(),
    checked_at: z.string().max(80).nullable(),
    threat_types: z.array(z.string().max(100)).max(20),
    limitations_vi: z.array(z.string().max(1000)).max(20),
  }),
  stages: z.array(z.object({
    name: z.enum(["rules", "ml", "threat_intelligence", "gemini"]),
    status: z.string().min(1).max(80),
    detail_vi: z.string().max(1000),
  })).max(4),
  explanation_vi: z.string().max(3000).optional(),
});
// Job scorecard: only the fields the header needs are checked; a malformed scorecard is
// dropped (.catch) instead of failing the whole, already-validated result.
const jobDetails = z
  .object({
    risk_index: z.number().int().min(0).max(100).nullable(),
    band: z.enum(["LOW", "CAUTION", "HIGH", "VERY_HIGH", "INSUFFICIENT"]),
    band_vi: z.string().max(80),
    index_note_vi: z.string().max(500),
    headline_vi: z.string().max(1000),
  })
  .nullish()
  .catch(undefined);
const signal = z.object({
  module: moduleId,
  code: z.string().min(1),
  severity: z.enum(["low", "medium", "high", "critical"]),
  hard: z.boolean(),
  message_vi: z.string().min(1),
  evidence: z.string().min(1).max(320),
  source: z.enum(["rule", "model", "reputation"]),
  confidence: z.enum(["low", "medium", "high"]),
  contributors: z.array(
    z.object({ module: moduleId, source: z.enum(["rule", "model", "reputation"]) }),
  ),
});
const response = z
  .object({
    case_id: z.string().min(1),
    status: z.enum(["ANALYZED", "NEED_REVIEW", "PARTIAL", "ERROR"]),
    category: z.enum(["PHISHING", "GENERIC_SCAM", "VOICE_SCAM", "JOB_SCAM", "MULTI", "UNKNOWN"]),
    risk_level: z.enum(["SAFE", "SUSPICIOUS", "DANGEROUS", "UNKNOWN"]),
    risk_score: z.null(),
    analysis_mode: z.enum(["REAL", "RULES_ONLY", "MOCK"]),
    signals: z.array(signal).max(200),
    reasons_vi: z.array(z.string()).max(3),
    recommendations_vi: z.array(z.string()).max(3),
    entities: z.object({
      urls: z.array(z.string()),
      phones_masked: z.array(z.string()),
      bank_accounts_masked: z.array(z.string()),
    }),
    modules_run: z.array(moduleId),
    module_statuses: z.array(
      z.object({
        module: moduleId,
        status: z.enum(["SUCCEEDED", "PARTIAL", "FAILED", "NOT_SUPPORTED"]),
        error_code: z.string().nullable(),
      }),
    ),
    limitations_vi: z.array(z.string()),
    phishing_details: phishingDetails.optional(),
    job_details: jobDetails,
  })
  .superRefine((v, context) => {
    if (
      v.risk_level === "SAFE" &&
      (v.status !== "ANALYZED" || v.analysis_mode !== "REAL" || v.signals.length > 0)
    )
      context.addIssue({ code: "custom", message: "Incomplete assessment cannot be SAFE" });
    if (v.signals.some((s) => s.source !== "rule" && s.hard))
      context.addIssue({ code: "custom", message: "Model cannot assign hard" });
    if (v.signals.some((s) => s.hard && !["high", "critical"].includes(s.severity)))
      context.addIssue({ code: "custom", message: "Weak signal cannot assign hard" });
  });

/** Validate the common wire contract, then adapt to the existing presentation model. */
export function parseApiResponse(value: unknown): AnalyzeResponse {
  const v = response.parse(value);
  return {
    ...v,
    job_details: v.job_details ?? undefined,
    signals: v.signals.map((s) => ({
      ...s,
      severity: s.severity.toUpperCase() as AnalyzeResponse["signals"][number]["severity"],
      evidence: s.evidence ? [{ kind: "quote", text: s.evidence }] : [],
      contributors: s.contributors.map((c) => `${c.module}:${c.source}`),
    })),
    module_statuses: v.module_statuses.map((s) => ({
      ...s,
      status: s.status === "SUCCEEDED" ? "OK" : s.status === "NOT_SUPPORTED" ? "SKIPPED" : s.status,
    })),
  };
}
