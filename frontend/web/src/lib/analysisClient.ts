import { parseApiResponse } from "./apiResponse";
import { FIXTURES, fixtureResponse } from "./fixtures";
import {
  AnalysisError,
  type AnalysisClient,
  type AnalyzeRequest,
  type AnalyzeResponse,
} from "./types";

const EMPTY_ENTITIES: AnalyzeResponse["entities"] = {
  urls: [],
  phones_masked: [],
  bank_accounts_masked: [],
};

function wait(ms: number, signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    if (signal.aborted) return reject(new AnalysisError("aborted"));
    const t = setTimeout(resolve, ms);
    signal.addEventListener("abort", () => {
      clearTimeout(t);
      reject(new AnalysisError("aborted"));
    });
  });
}

const norm = (v: string) => v.trim().replace(/\s+/g, " ").toLowerCase();

function findFixtureId(req: AnalyzeRequest): string | null {
  if (req.fixtureId && FIXTURES[req.fixtureId]) return req.fixtureId;
  if (req.file) return null; // never infer file content
  const value = req.input_type === "url" ? req.url : req.text;
  if (!value) return null;
  const hit = Object.entries(FIXTURES).find(
    ([, f]) =>
      f.match && f.match.input_type === req.input_type && norm(f.match.value) === norm(value),
  );
  return hit ? hit[0] : null;
}

function hostnameOf(url?: string) {
  if (!url) return [];
  try {
    return [new URL(url).hostname];
  } catch {
    return [];
  }
}

/** Local fixtures only — nothing leaves the browser. */
function createMockClient(): AnalysisClient {
  return {
    mode: "preview",
    async analyze(req, signal) {
      await wait(1100 + Math.random() * 500, signal);
      if (req.simulateFailure) throw new AnalysisError("network");

      const id = findFixtureId(req);
      const caseId = `preview-${Date.now().toString(36)}`;
      const known = id ? fixtureResponse(id, caseId) : null;
      if (known) return known;

      // Arbitrary input: be explicit that nothing was analysed.
      return {
        case_id: caseId,
        status: "NEED_REVIEW",
        category: "UNKNOWN",
        risk_level: "UNKNOWN",
        risk_score: null,
        analysis_mode: "MOCK",
        signals: [],
        reasons_vi: ["Chưa có dữ liệu phân tích cho nội dung này."],
        recommendations_vi: [
          "Không cung cấp OTP hay mật khẩu",
          "Xác minh qua kênh chính thức",
          "Thử dữ liệu mẫu để xem kết quả",
        ],
        entities: { ...EMPTY_ENTITIES, urls: hostnameOf(req.url) },
        modules_run: [],
        module_statuses: [],
        limitations_vi: ["Chưa kết nối máy chủ phân tích.", "Nội dung bạn nhập không được gửi đi."],
      };
    },
  };
}

/** HTTP adapter for `POST /api/v1/analyze`. */
export function createHttpClient(baseUrl: string, timeoutMs = 65_000): AnalysisClient {
  const endpoint = `${baseUrl.replace(/\/+$/, "").replace(/\/api\/v1$/, "")}/api/v1/analyze`;
  return {
    mode: "http",
    async analyze(req, signal) {
      const ctrl = new AbortController();
      let timedOut = false;
      const cancel = () => ctrl.abort();
      if (signal.aborted) throw new AnalysisError("aborted");
      signal.addEventListener("abort", cancel, { once: true });
      const timer = setTimeout(() => {
        timedOut = true;
        ctrl.abort();
      }, timeoutMs);
      try {
        let init: RequestInit;
        if (req.file) {
          const body = new FormData();
          body.append("input_type", req.input_type);
          if (req.input_type === "audio") body.append("audio_processing", req.audio_processing ?? "local_only");
          if (req.module_hint) body.append("module_hint", req.module_hint);
          body.append("file", req.file);
          if (req.text) body.append("text", req.text);
          body.append("source", req.source);
          body.append("language", req.language);
          init = { method: "POST", body, signal: ctrl.signal };
        } else {
          init = {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              input_type: req.input_type,
              module_hint: req.module_hint,
              text: req.text,
              url: req.url,
              source: req.source,
              language: req.language,
            }),
            signal: ctrl.signal,
          };
        }
        const res = await fetch(endpoint, init);
        if (!res.ok) {
          if (res.status === 415) throw new AnalysisError("unsupported");
          if ([400, 413, 422].includes(res.status)) throw new AnalysisError("validation");
          if (res.status === 429) throw new AnalysisError("rate_limited");
          throw new AnalysisError("server");
        }
        try {
          return parseApiResponse(await res.json());
        } catch {
          throw new AnalysisError("server");
        }
      } catch (error) {
        if (signal.aborted) throw new AnalysisError("aborted");
        if (timedOut) throw new AnalysisError("timeout");
        if (error instanceof AnalysisError) throw error;
        throw new AnalysisError("network");
      } finally {
        clearTimeout(timer);
        signal.removeEventListener("abort", cancel);
      }
    },
  };
}

const baseUrl = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

export const analysisClient: AnalysisClient = baseUrl
  ? createHttpClient(baseUrl)
  : createMockClient();
export const isPreviewMode = analysisClient.mode === "preview";
