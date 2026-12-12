import { z } from "zod";
import type { AnalyzeResponse } from "./types";
import { urlGraphSchema } from './investigations';

const moduleId = z.enum(["scam_assistant", "phishing", "voice_scam", "job_scam"]);
const probability = z.number().min(0).max(1).nullable();
const metric = z.number().min(0).max(1);
const count = z.number().int().min(0).max(10_000_000);
const matrix = z.tuple([z.tuple([count, count]), z.tuple([count, count])]);
const evaluation = z.object({
  model_id: z.string().min(1).max(200), dataset: z.string().max(200),
  status: z.literal("EXPLORATORY_REUSED_TEST_SPLIT"),
  test_urls: count, unseen_domains: count, threshold: metric,
  feature_names: z.array(z.string().max(100)).max(100),
  methods: z.array(z.object({
    name: z.string().min(1).max(100), precision: metric, recall: metric, f1: metric,
    p95_ms: z.number().min(0).max(1_000_000).nullable(), matrix,
  })).min(1).max(10),
  limitations_vi: z.array(z.string().max(1000)).max(20),
}).superRefine((v, ctx) => {
  if (v.unseen_domains > v.test_urls || v.methods.some(m => m.matrix.flat().reduce((a, b) => a + b, 0) !== v.test_urls))
    ctx.addIssue({ code: "custom", message: "Invalid evaluation sample counts" });
});
const urlFinding = z.object({
  display_url: z.string().min(1).max(500).regex(/^[\x20-\x7e]+$/),
  ascii_hostname: z.string().min(1).max(300).regex(/^[\x20-\x7e]+$/),
  unicode_hostname: z.string().min(1).max(300).regex(/^[^\p{Cc}\p{Cf}]+$/u),
  parts: z.array(z.object({
    kind: z.enum(["scheme", "subdomain", "domain", "host", "port"]),
    start: z.number().int().min(0), end: z.number().int().min(1),
  })).min(1).max(5).optional(),
  observations: z.array(z.object({
    code: z.string().min(1).max(100),
    severity: z.enum(["low", "medium", "high", "critical"]),
    start: z.number().int().min(0).max(500),
    end: z.number().int().min(1).max(500),
    message_vi: z.string().min(1).max(400),
    example_vi: z.string().max(400),
  })).max(12),
}).superRefine((value, context) => {
  if (value.parts?.some((part, i, parts) => part.start !== (i ? parts[i - 1].end : 0) || part.end <= part.start || part.end > value.display_url.length)
    || (value.parts && value.parts.at(-1)?.end !== value.display_url.length))
    context.addIssue({ code: "custom", path: ["parts"], message: "Invalid URL parts" });
  value.observations.forEach((observation, index) => {
    if (observation.start >= observation.end || observation.end > value.display_url.length) {
      context.addIssue({ code: "custom", path: ["observations", index], message: "Invalid URL span" });
    }
  });
});
const phishingDetails = z.object({
  graph: urlGraphSchema.optional(),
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
  evaluation: evaluation.optional(),
}).superRefine((v, ctx) => {
  if (v.evaluation && v.evaluation.model_id !== v.ml.model_id)
    ctx.addIssue({ code: "custom", message: "Evaluation does not describe this model" });
});
const voiceAssessment = z.object({
  model: z.enum(["AASIST-L", "Ishiki Compact"]), status: z.enum(["NEED_REVIEW", "SCORED_UNVALIDATED", "SCORED_PILOT"]),
  authenticity: z.literal("UNKNOWN"), vietnamese_validated: z.literal(false),
  duration_seconds: z.number().min(0).max(60), elapsed_seconds: z.number().min(0),
  error_code: z.string().max(100).nullable(),
  acoustic_summary: z.object({ spoof_margin: z.number(), conflicting_segments: z.boolean() }).nullable().optional(),
  pilot_detection: z.object({
    score: z.number().finite(), threshold: z.number().finite(),
    decision: z.enum(["SPOOF_LIKE", "BONAFIDE_LIKE"]),
    analyzed_seconds: z.number().positive().max(4.0375),
    scope: z.literal("first_window_64600"), calibration_scope: z.literal("pilot_development"),
    manifest_sha256: z.string().regex(/^[a-f0-9]{64}$/),
  }).nullable().optional(),
  limitations_vi: z.array(z.string().max(1000)).max(20),
}).superRefine((value, context) => {
  const pilot = value.pilot_detection;
  if (value.status === "SCORED_PILOT") {
    if (value.model !== "Ishiki Compact" || !pilot || value.error_code !== null || value.acoustic_summary != null)
      context.addIssue({ code: "custom", message: "Pilot score requires an Ishiki observation" });
  } else if (pilot) {
    context.addIssue({ code: "custom", message: "Pilot observation requires pilot status" });
  }
  if (pilot && (pilot.analyzed_seconds > value.duration_seconds || pilot.decision !== (pilot.score >= pilot.threshold ? "SPOOF_LIKE" : "BONAFIDE_LIKE")))
    context.addIssue({ code: "custom", message: "Pilot decision does not match its score or duration" });
});
const receiptAssessment = z.object({
  document_type: z.enum(["transfer_receipt", "invoice"]),
  observed_fields: z.array(z.enum(["amount", "transaction_reference", "account", "timestamp", "bank", "merchant", "tax_code", "invoice_reference"])).min(2).max(8),
  extraction_complete: z.boolean(),
  settlement: z.literal("UNVERIFIED"),
  image_authenticity: z.literal("UNVERIFIED"),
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
    read_method: z.enum(["CONTENT", "IMAGE", "HTML", "JSONLD", "GEMINI", "UNREADABLE"]).optional(),
    read_note_vi: z.string().max(500).optional(),
    information_gap: z.object({
      missing_percent: z.number().int().min(0).max(100),
      fields: z.array(z.object({ label_vi: z.string().max(100), present: z.boolean() })).length(5),
    }).optional().catch(undefined),
    wage: z.object({
      quote: z.string().max(320),
      explanation_vi: z.string().max(1000),
    }).nullable().optional().catch(undefined),
    criteria: z.array(z.object({
      code: z.string().max(100),
      label_vi: z.string().max(300),
      status: z.enum(["HIT", "CLEAR"]),
      evidence: z.string().max(320).nullable(),
      advice_vi: z.string().max(600).optional(),
      points: z.number().int().optional(),
      basis: z.array(z.object({
        title: z.string().max(350),
        url: z.string().url().startsWith("https://").max(2048),
      })).max(10),
    })).max(60).optional().catch(undefined),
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
    voice_assessment: voiceAssessment.nullish(),
    receipt_assessment: receiptAssessment.nullish(),
    transcript_masked_vi: z.string().max(10_000).nullish(),
  })
  .superRefine((v, context) => {
    if (v.voice_assessment && v.risk_level === "SAFE")
      context.addIssue({ code: "custom", message: "Unvalidated voice cannot prove authenticity" });
    if (v.receipt_assessment && v.risk_level === "SAFE")
      context.addIssue({ code: "custom", message: "Document content cannot certify payment" });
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
    voice_assessment: v.voice_assessment ?? undefined,
    receipt_assessment: v.receipt_assessment ?? undefined,
    transcript_masked_vi: v.transcript_masked_vi ?? undefined,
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
