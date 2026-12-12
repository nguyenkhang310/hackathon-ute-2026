import rawCatalog from "./scamKnowledge.generated.json";
import type { Signal } from "./types";

export interface ReferenceSource {
  title: string;
  publisher: string;
  url: string;
  locator: string;
  checked_at: string;
}

interface RuleReference {
  title_vi: string;
  condition_vi: string;
  insufficient_alone_vi: string;
  why_vi: string;
  unverified_vi: string;
  verify_vi: string;
  source_ids: string[];
}

interface ScenarioReference {
  id: string;
  title_vi: string;
  all_of: string[];
  any_of: string[];
  stages_vi: string[];
}

interface Catalog {
  version: string;
  reviewed_at: string;
  scope_vi: string;
  sources: Record<string, ReferenceSource>;
  rules: Record<string, RuleReference>;
  scenarios: ScenarioReference[];
}

export const scamCatalog: Catalog = rawCatalog;

export interface RuleFinding {
  code: string;
  reference: RuleReference;
  quotes: string[];
  ruleMatched: boolean;
  modelObserved: boolean;
  sources: ReferenceSource[];
}

/** Presentation of existing grounded signals; never classifies text or computes risk. */
export function scamExplanation(signals: Signal[]) {
  const severity = { LOW: 0, MEDIUM: 1, HIGH: 2, CRITICAL: 3 };
  const ordered = signals
    .filter((s) => s.module === "scam_assistant" && scamCatalog.rules[s.code])
    .slice()
    .sort((a, b) => Number(b.hard) - Number(a.hard) || severity[b.severity] - severity[a.severity]);
  const grouped = new Map<string, RuleFinding>();
  for (const signal of ordered) {
    const reference = scamCatalog.rules[signal.code];
    const finding = grouped.get(signal.code) ?? {
      code: signal.code,
      reference,
      quotes: [],
      ruleMatched: false,
      modelObserved: false,
      sources: reference.source_ids.map((id) => scamCatalog.sources[id]),
    };
    for (const evidence of signal.evidence) {
      if (
        evidence.kind === "quote" &&
        evidence.text.trim() &&
        evidence.text.trim() !== "[BẰNG CHỨNG ĐÃ CHE]" &&
        !finding.quotes.includes(evidence.text)
      )
        finding.quotes.push(evidence.text);
    }
    finding.ruleMatched ||=
      signal.source === "rule" || signal.contributors.includes("scam_assistant:rule");
    finding.modelObserved ||=
      signal.source === "model" || signal.contributors.includes("scam_assistant:model");
    // A known code without a visible quote is not enough for a sourced finding.
    if (finding.quotes.length) grouped.set(signal.code, finding);
  }
  const codes = new Set(grouped.keys());
  const scenarios = scamCatalog.scenarios
    .filter(
      (s) =>
        s.all_of.every((code) => codes.has(code)) &&
        (!s.any_of.length || s.any_of.some((code) => codes.has(code))),
    )
    .sort(
      (a, b) =>
        b.all_of.length + Number(!!b.any_of.length) - a.all_of.length - Number(!!a.any_of.length),
    )
    .slice(0, 2);
  return { findings: [...grouped.values()], scenarios };
}
