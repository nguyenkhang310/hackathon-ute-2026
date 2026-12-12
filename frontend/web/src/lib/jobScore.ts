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

export const CLEAR_JOB = {
  title: "Chưa thấy dấu hiệu lừa đảo",
  limit: "Chưa xác minh bài đăng và người tuyển với nguồn chính thức.",
  action: "Nếu muốn ứng tuyển, tự vào trang tuyển dụng từ website chính thức của công ty và tìm đúng vị trí.",
} as const;

const CLEAR_CHECKS = [
  ["FEE", "Yêu cầu đóng phí hoặc đặt cọc"],
  ["TOPUP", "Nạp tiền để làm nhiệm vụ"],
  ["CREDENTIAL", "Yêu cầu cung cấp OTP hoặc mật khẩu"],
  ["DOCUMENT_HOLD", "Yêu cầu giữ giấy tờ gốc"],
  ["INCOME_PROMISE", "Lời hứa thu nhập dễ dàng"],
] as const;

const SUPPORTING_CHECKS = [
  ["OFFICIAL_CHANNEL", "Tên doanh nghiệp có trong danh mục kênh chính thức"],
  ["IDENTIFIED_EMPLOYER", "Tin nhắc đến công ty và địa chỉ làm việc"],
  ["IN_PERSON", "Tin nêu phỏng vấn trực tiếp tại văn phòng"],
  ["TAX_VERIFIED", "Mã số thuế khớp doanh nghiệp đang hoạt động"],
] as const;

export function clearJobFindings(r: AnalyzeResponse) {
  const card = r.job_details;
  const criteria = new Map(card?.criteria?.map(item => [item.code, item]) ?? []);
  return {
    present: card?.information_gap?.fields.filter(field => field.present).map(field => field.label_vi) ?? [],
    missing: card?.information_gap?.fields.filter(field => !field.present).map(field => field.label_vi) ?? [],
    notSeen: CLEAR_CHECKS.filter(([code]) => criteria.get(code)?.status === "CLEAR").map(([, label]) => label),
    supporting: SUPPORTING_CHECKS.filter(([code]) => criteria.get(code)?.status === "HIT")
      .map(([code, label]) => ({ label, evidence: criteria.get(code)?.evidence ?? null,
        evidenceSource: code === "TAX_VERIFIED" ? "Nguồn tra cứu" : "Trong tin" })),
    wage: card?.wage ?? null,
  };
}

/** A zero index describes the text we read; it does not verify the posting or sender. */
export function clearJobObservation(r: AnalyzeResponse): boolean {
  const d = r.job_details;
  const criteria = new Map(d?.criteria?.map(item => [item.code, item]) ?? []);
  return !!d && d.risk_index === 0 && d.band === "LOW" &&
    !!d.read_method && d.read_method !== "UNREADABLE" &&
    !!d.information_gap?.fields.length && !!d.criteria?.length &&
    ["FEE", "TOPUP", "CREDENTIAL"].every(code => criteria.get(code)?.status === "CLEAR") &&
    !d.criteria?.some(item => item.status === "HIT" && (item.points ?? 0) > 0) &&
    r.modules_run.includes("job_scam") && r.signals.length === 0 &&
    (r.risk_level === "UNKNOWN" || r.risk_level === "SAFE") &&
    r.status !== "ERROR" && r.analysis_mode !== "MOCK";
}

/** The Job index describes Job criteria only; a stronger overall warning takes the headline. */
export function jobHeadline(r: AnalyzeResponse): JobHeadline | null {
  const d = r.job_details;
  if (!d || d.risk_index === null || d.band === "INSUFFICIENT") return null;
  if (d.risk_index === 0) return null;
  const key = BAND_TONE[d.band];
  if (r.risk_level !== "UNKNOWN" && ORDER[r.risk_level] > ORDER[key]) {
    return { tone: RISK[r.risk_level], label: RISK[r.risk_level].label, note: d.index_note_vi };
  }
  const name = d.band === "LOW" ? "Rủi ro thấp" : d.band_vi;
  return { tone: RISK[key], label: `${name} · ${d.risk_index}/100`, note: d.index_note_vi };
}
