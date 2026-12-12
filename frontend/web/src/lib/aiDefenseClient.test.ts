import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import {
  createProposalsSchema,
  decisionResultSchema,
  errorSchema,
  eventsSchema,
  inspectSchema,
  overviewSchema,
  proposalListSchema,
  REASON_LABEL,
} from "./aiDefenseClient";

// Examples captured from the real backend (synthetic input), not hand-written.
const examples = JSON.parse(
  readFileSync(
    fileURLToPath(new URL("../../../../backend/app/modules/ai_defense/fixtures/contract_examples.json", import.meta.url)),
    "utf-8",
  ),
);

describe("AI Defense contract examples parse with the client schemas", () => {
  it("gateway", () => {
    expect(overviewSchema.parse(examples.gateway_overview).stats.gateway_calls).toBeGreaterThan(0);
    expect(overviewSchema.parse(examples.gateway_overview_empty).empty).toBe(true);
    expect(inspectSchema.parse(examples.inspect_block).decision).toBe("BLOCK");
    expect(inspectSchema.parse(examples.inspect_redact).decision).toBe("REDACT");
    expect(inspectSchema.parse(examples.inspect_call_provider).provider.status).toBe("SUCCEEDED");
  });
  it("agents and logs", () => {
    expect(createProposalsSchema.parse(examples.proposals_create).items).toHaveLength(2);
    expect(decisionResultSchema.parse(examples.decision_approve).proposal.result?.sent).toBe(false);
    expect(decisionResultSchema.parse(examples.decision_reject).proposal.status).toBe("REJECTED");
    expect(proposalListSchema.parse(examples.proposals_list).items.length).toBeGreaterThan(0);
    expect(eventsSchema.parse(examples.events).items.length).toBeGreaterThan(0);
    expect(errorSchema.parse(examples.error_already_decided.body).error.code).toBe("PROPOSAL_ALREADY_DECIDED");
  });
  it("every reason code in examples has a label", () => {
    const events = eventsSchema.parse(examples.events).items;
    for (const e of events) for (const r of e.reasons) expect(REASON_LABEL[r]).toBeTruthy();
  });
});
