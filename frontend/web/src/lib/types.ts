export type ScreenId = "message" | "link" | "job" | "voice";

/** Video is retained in the type for old history; new uploads support WAV/MP3 only. */
export type InputType = "text" | "url" | "job" | "image" | "qr" | "audio" | "video";

export interface AnalyzeRequest {
  input_type: InputType;
  module_hint?: "scam_assistant" | "phishing" | "job_scam" | "voice_scam";
  text?: string;
  url?: string;
  file?: File;
  source: "web";
  language: "vi";
  audio_processing?: "local_only" | "external_ai";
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

export interface PhishingDetails {
  graph?: UrlGraph;
  /** Masked public origins and observed spans supplied by the backend, never raw URLs. */
  url_findings?: UrlFinding[];
  ml: {
    status: "ok" | "unavailable" | "invalid";
    probability_phishing: number | null;
    threshold: number | null;
    predicted_phishing: boolean | null;
    model_id: string | null;
  };
  rules: {
    status: "ok" | "partial" | "unavailable";
    signal_count: number;
  };
  threat_intelligence: {
    status: "MATCH" | "NO_MATCH" | "UNAVAILABLE" | "SKIPPED_SENSITIVE" | "NOT_CONFIGURED";
    provider: string | null;
    checked_at: string | null;
    threat_types: string[];
    limitations_vi: string[];
  };
  stages: {
    name: "rules" | "ml" | "threat_intelligence" | "gemini";
    status: string;
    detail_vi: string;
  }[];
  explanation_vi?: string;
  evaluation?: ModelEvaluation;
}

export interface ModelEvaluation {
  model_id: string;
  dataset: string;
  status: "EXPLORATORY_REUSED_TEST_SPLIT";
  test_urls: number;
  unseen_domains: number;
  threshold: number;
  feature_names: string[];
  methods: {
    name: string;
    precision: number;
    recall: number;
    f1: number;
    p95_ms: number | null;
    /** Actual rows [benign, phishing], predicted columns [benign, phishing]. */
    matrix: [[number, number], [number, number]];
  }[];
  limitations_vi: string[];
}

export interface UrlFinding {
  display_url: string;
  ascii_hostname: string;
  unicode_hostname: string;
  parts?: { kind: "scheme" | "subdomain" | "domain" | "host" | "port"; start: number; end: number }[];
  observations: {
    code: string;
    severity: "low" | "medium" | "high" | "critical";
    start: number;
    end: number;
    message_vi: string;
    example_vi: string;
  }[];
}

/** Job Scam scorecard summary (backend `job_details`); index 0-100 is NOT a probability. */
export interface JobScorecard {
  risk_index: number | null;
  band: "LOW" | "CAUTION" | "HIGH" | "VERY_HIGH" | "INSUFFICIENT";
  band_vi: string;
  index_note_vi: string;
  headline_vi: string;
  read_method?: "CONTENT" | "IMAGE" | "HTML" | "JSONLD" | "GEMINI" | "UNREADABLE";
  read_note_vi?: string;
  information_gap?: { missing_percent: number; fields: { label_vi: string; present: boolean }[] };
  criteria?: {
    code: string;
    label_vi: string;
    status: "HIT" | "CLEAR";
    evidence: string | null;
    advice_vi?: string;
    points?: number;
    basis: { title: string; url: string }[];
  }[];
}

export interface AnalyzeResponse {
  visual_assessment?: VisualAssessment;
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
  /** Backend evidence only; the frontend never combines these into a risk decision. */
  phishing_details?: PhishingDetails;
  /** Job criteria index; risk_level stays the authoritative verdict (D-06). */
  job_details?: JobScorecard;
  /** Document cues only, never proof that money arrived or an image is genuine. */
  receipt_assessment?: {
    document_type: "transfer_receipt" | "invoice";
    observed_fields: ("amount" | "transaction_reference" | "account" | "timestamp" | "bank" | "merchant" | "tax_code" | "invoice_reference")[];
    extraction_complete: boolean;
    settlement: "UNVERIFIED";
    image_authenticity: "UNVERIFIED";
  };
  /** Optional, already-masked transcript for audio input. */
  transcript_masked_vi?: string;
  voice_assessment?: {
    model: "AASIST-L";
    status: "NEED_REVIEW" | "SCORED_UNVALIDATED";
    authenticity: "UNKNOWN";
    vietnamese_validated: false;
    duration_seconds: number;
    elapsed_seconds: number;
    error_code: string | null;
    acoustic_summary?: { spoof_margin: number; conflicting_segments: boolean } | null;
    limitations_vi: string[];
  };
}

export interface UrlGraph {
  scope: 'CURRENT_INPUT';
  nodes: { id: string; origin: string }[];
  edges: { source: string; target: string; relation: 'SAME_REGISTERED_DOMAIN' }[];
}

export interface VisualAssessment {
  basis: 'OCR_TEXT_ONLY';
  status: 'NEED_REVIEW' | 'NO_BRAND_CUE' | 'UNREADABLE';
  credential_prompt: boolean;
  extraction_complete: boolean;
  logo_authenticity: 'UNVERIFIED';
  observations: { brand: string; official_domain: string; reference_url: string; different_origins: string[] }[];
  limitations_vi: string[];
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
