export type ScreenId = "message" | "link" | "job" | "voice";

/** `video` is planned for the voice & video screen; backend support pending. */
export type InputType = "text" | "url" | "job" | "image" | "qr" | "audio" | "video";

export interface AnalyzeRequest {
  input_type: InputType;
  module_hint?: "scam_assistant" | "phishing" | "job_scam" | "voice_scam";
  text?: string;
  url?: string;
  file?: File;
  source: "web";
  language: "vi";
  /** Preview only: id of a known sample. Never sent to the backend. */
  fixtureId?: string | null;
  /** Preview only: makes the mock client fail once to demo the error state. */
  simulateFailure?: boolean;
}

export type Status = "ANALYZED" | "NEED_REVIEW" | "PARTIAL" | "ERROR";
export type Category =
  | "PHISHING"
  | "GENERIC_SCAM"
  | "VOICE_SCAM"
  | "JOB_SCAM"
  | "MULTI"
  | "UNKNOWN";
export type RiskLevel = "SAFE" | "SUSPICIOUS" | "DANGEROUS" | "UNKNOWN";
export type AnalysisMode = "MOCK" | "RULES_ONLY" | "REAL";

export type Evidence =
  | { kind: "quote"; text: string; highlight?: string[] }
  | { kind: "url"; text: string; highlight?: string[] }
  | { kind: "file"; caption: string };

export interface Signal {
  module: string;
  code: string;
  severity: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  hard: boolean;
  message_vi: string;
  evidence: Evidence[];
  source: "text" | "url" | "image" | "qr" | "audio" | "video" | "rule" | "model" | "reputation";
  confidence: number | "low" | "medium" | "high" | null;
  contributors: string[];
}

export interface ModuleStatus {
  module: string;
  status: "OK" | "PARTIAL" | "FAILED" | "SKIPPED";
  error_code: string | null;
}

export interface AnalyzeResponse {
  case_id: string;
  status: Status;
  category: Category;
  risk_level: RiskLevel;
  /** Always null for now — the UI must not render a score. */
  risk_score: null;
  analysis_mode: AnalysisMode;
  signals: Signal[];
  reasons_vi: string[];
  recommendations_vi: string[];
  entities: {
    urls: string[];
    phones_masked: string[];
    bank_accounts_masked: string[];
  };
  modules_run: string[];
  module_statuses: ModuleStatus[];
  limitations_vi: string[];
  /** Optional, already-masked transcript for audio input. */
  transcript_masked_vi?: string;
}

export class AnalysisError extends Error {
  constructor(
    public kind:
      | "network"
      | "server"
      | "aborted"
      | "timeout"
      | "unsupported"
      | "validation"
      | "rate_limited",
  ) {
    super(kind);
  }
}

export interface AnalysisClient {
  mode: "preview" | "http";
  analyze(request: AnalyzeRequest, signal: AbortSignal): Promise<AnalyzeResponse>;
}
