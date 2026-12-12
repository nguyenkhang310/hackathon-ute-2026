import I, { type IconType } from "../components/icons";
import type { RiskLevel } from "./types";

export interface RiskTone {
  label: string;
  short: string;
  icon: IconType;
  panel: string;
  iconColor: string;
  title: string;
  chip: string;
  dot: string;
}

export const RISK: Record<RiskLevel, RiskTone> = {
  SAFE: {
    label: "Chưa thấy dấu hiệu rõ ràng",
    short: "Chưa thấy dấu hiệu",
    icon: I.CheckmarkShieldFill,
    panel: "bg-info-bg",
    iconColor: "text-sky",
    title: "text-navy",
    chip: "text-safe-ink",
    dot: "bg-sky",
  },
  SUSPICIOUS: {
    label: "Cần kiểm tra thêm",
    short: "Cần kiểm tra",
    icon: I.ExclamationmarkTriangleFill,
    panel: "bg-warn-bg",
    iconColor: "text-amber",
    title: "text-warn-ink",
    chip: "text-warn-ink",
    dot: "bg-amber",
  },
  DANGEROUS: {
    label: "Nguy cơ cao",
    short: "Nguy cơ cao",
    icon: I.ExclamationmarkOctagonFill,
    panel: "bg-danger-bg",
    iconColor: "text-flag",
    title: "text-danger-ink",
    chip: "text-danger-ink",
    dot: "bg-flag",
  },
  UNKNOWN: {
    label: "Chưa đủ dữ liệu",
    short: "Chưa đủ dữ liệu",
    icon: I.QuestionCircleFill,
    panel: "bg-quiet-bg",
    iconColor: "text-muted",
    title: "text-ink",
    chip: "text-subtle",
    dot: "bg-[#b8bfcc]",
  },
};

export const RISK_ORDER: RiskLevel[] = ["DANGEROUS", "SUSPICIOUS", "SAFE", "UNKNOWN"];

const MODULE_LABELS: Record<string, string> = {
  scam_assistant: "Tin nhắn & hình ảnh",
  phishing: "Liên kết",
  job_scam: "Tuyển dụng",
  voice_scam: "Lời thoại",
  TEXT_RULES: "Nội dung chữ",
  JOB_RULES: "Nội dung tuyển dụng",
  URL_RULES: "Liên kết",
  IMAGE_TEXT: "Chữ trong ảnh",
  QR_READ: "Mã QR",
  VOICE_TRANSCRIPT: "Lời thoại",
};

export const moduleLabel = (m: string) => MODULE_LABELS[m] ?? "Phần kiểm tra khác";

export const MODULE_STATUS_LABEL = {
  OK: "Đã kiểm tra",
  PARTIAL: "Chưa hoàn tất",
  FAILED: "Chưa kiểm tra được",
  SKIPPED: "Bỏ qua",
} as const;

/** Chart colours per risk level (brand-derived, consistent across charts). */
export const RISK_COLOR: Record<RiskLevel, string> = {
  DANGEROUS: "#E5484D",
  SUSPICIOUS: "#FBAD01",
  SAFE: "#039AE0",
  UNKNOWN: "#C4C7C5",
};
