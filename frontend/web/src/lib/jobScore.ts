import { RISK, type RiskTone } from "./labels";
import type { AnalyzeResponse, RiskLevel } from "./types";

/** Visual tone per scorecard band; LOW reuses the calm "no clear sign" style, never "safe". */
const BAND_TONE: Record<"LOW" | "CAUTION" | "HIGH" | "VERY_HIGH", RiskLevel> = {
  LOW: "SAFE",
  CAUTION: "SUSPICIOUS",
  HIGH: "SUSPICIOUS",
  VERY_HIGH: "DANGEROUS",
};
const ORDER: Record<RiskLevel, number> = { SAFE: 0, UNKNOWN: 1, SUSPICIOUS: 2, DANGEROUS: 3 };

export interface JobHeadline {
  tone: RiskTone;
  label: string;
  note: string;
}

/**
 * Job tab header from the criteria index (e.g. "Rủi ro thấp · 8/100") instead of the generic
 * "Chưa đủ dữ liệu". Never shows a weaker tone than the backend risk_level (D-06 stays
 * authoritative), and returns null when there is no index to show.
 */
export function jobHeadline(r: AnalyzeResponse): JobHeadline | null {
  const d = r.job_details;
  if (!d || d.risk_index === null || d.band === "INSUFFICIENT") return null;
  let key = BAND_TONE[d.band];
  if (ORDER[r.risk_level] > ORDER[key]) key = r.risk_level;
  const name = d.band === "LOW" ? "Rủi ro thấp" : d.band_vi;
  return { tone: RISK[key], label: `${name} · ${d.risk_index}/100`, note: d.index_note_vi };
}
