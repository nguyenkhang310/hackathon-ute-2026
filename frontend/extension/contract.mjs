export const API_URL = "http://127.0.0.1:8000/api/v1/analyze";
export const MAX_RESPONSE_BYTES = 524288;
const RISK = ["SAFE", "SUSPICIOUS", "DANGEROUS", "UNKNOWN"];
const STATUS = ["ANALYZED", "NEED_REVIEW", "PARTIAL", "ERROR"];
const MODE = ["REAL", "RULES_ONLY", "MOCK"];
const SEVERITY = ["low", "medium", "high", "critical"];
const TI = ["MATCH", "NO_MATCH", "UNAVAILABLE", "SKIPPED_SENSITIVE", "NOT_CONFIGURED"];
const object = v => v !== null && typeof v === "object" && !Array.isArray(v);
const string = (v, max) => typeof v === "string" && v.length <= max;
const strings = (v, maxCount = 20) => Array.isArray(v) && v.length <= maxCount && v.every(s => string(s, 1500));
const probability = v => v === null || (typeof v === "number" && Number.isFinite(v) && v >= 0 && v <= 1);
function requireValid(condition) { if (!condition) throw new Error("INVALID_RESPONSE"); }

export function validInput(raw) {
  if (typeof raw !== "string" || !raw || raw.length > 2048 || /[\s\\\u0000-\u001f\u007f]/u.test(raw)) return false;
  try { const url = new URL(raw); return ["http:", "https:"].includes(url.protocol) && Boolean(url.hostname); }
  catch { return false; }
}

export function parseAnalysis(v) {
  requireValid(object(v) && RISK.includes(v.risk_level) && STATUS.includes(v.status) && MODE.includes(v.analysis_mode));
  requireValid(v.risk_score === null && string(v.case_id, 200) && v.case_id.length > 0);
  requireValid(strings(v.recommendations_vi, 3) && strings(v.limitations_vi));
  requireValid(Array.isArray(v.signals) && v.signals.length <= 200);
  for (const s of v.signals) {
    requireValid(object(s) && SEVERITY.includes(s.severity) && typeof s.hard === "boolean");
    requireValid(["rule", "model", "reputation"].includes(s.source) && string(s.message_vi, 1500) && string(s.evidence, 320));
    requireValid(!s.hard || (s.source === "rule" && ["high", "critical"].includes(s.severity)));
  }
  requireValid(v.risk_level !== "SAFE" || (v.status === "ANALYZED" && v.analysis_mode === "REAL" && v.signals.length === 0));
  if (v.phishing_details !== undefined && v.phishing_details !== null) {
    const d = v.phishing_details;
    requireValid(object(d) && object(d.ml) && object(d.threat_intelligence));
    requireValid(["ok", "invalid", "unavailable"].includes(d.ml.status));
    requireValid(probability(d.ml.probability_phishing) && probability(d.ml.threshold));
    requireValid(d.ml.predicted_phishing === null || typeof d.ml.predicted_phishing === "boolean");
    if (d.ml.status === "ok") requireValid(d.ml.probability_phishing !== null && d.ml.threshold !== null && d.ml.predicted_phishing === (d.ml.probability_phishing >= d.ml.threshold));
    requireValid(TI.includes(d.threat_intelligence.status));
    if (d.url_findings !== undefined) {
      requireValid(Array.isArray(d.url_findings) && d.url_findings.length <= 10);
      for (const item of d.url_findings) {
        requireValid(object(item) && string(item.display_url, 500) && /^[\x20-\x7e]+$/.test(item.display_url));
        requireValid(string(item.ascii_hostname, 300) && string(item.unicode_hostname, 300));
        requireValid(Array.isArray(item.observations) && item.observations.length <= 12);
        for (const o of item.observations) {
          requireValid(object(o) && string(o.code, 120) && SEVERITY.includes(o.severity));
          requireValid(Number.isInteger(o.start) && Number.isInteger(o.end) && o.start >= 0 && o.start < o.end && o.end <= item.display_url.length);
          requireValid(string(o.message_vi, 400) && string(o.example_vi, 400));
        }
      }
    }
  }
  return v;
}

// Read the stream under the same deadline as fetch, before parsing untrusted JSON.
export async function readJsonBounded(response) {
  if (!response.body) throw new Error("INVALID_RESPONSE");
  const declared = response.headers.get("content-length");
  if (declared && Number(declared) > MAX_RESPONSE_BYTES) throw new Error("INVALID_RESPONSE");
  const reader = response.body.getReader();
  const chunks = []; let size = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > MAX_RESPONSE_BYTES) throw new Error("INVALID_RESPONSE");
      chunks.push(value);
    }
  } catch (error) { await reader.cancel().catch(() => {}); throw error; }
  finally { reader.releaseLock(); }
  const bytes = new Uint8Array(size); let offset = 0;
  for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
  try { return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes)); }
  catch { throw new Error("INVALID_RESPONSE"); }
}

// Non-overlapping text pieces; overlapping observations keep the stronger visual cue.
export function highlightParts(item) {
  const boundaries = [...new Set([0, item.display_url.length, ...item.observations.flatMap(o => [o.start, o.end])])].sort((a, b) => a - b);
  return boundaries.slice(0, -1).map((start, i) => {
    const end = boundaries[i + 1];
    const observations = item.observations.filter(o => o.start < end && o.end > start);
    const severe = observations.some(o => o.severity !== "low");
    return { text: item.display_url.slice(start, end), marked: observations.length > 0, low: !severe };
  });
}
