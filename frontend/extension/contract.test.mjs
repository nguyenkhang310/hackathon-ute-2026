import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { parseAnalysis, validInput, highlightParts, readJsonBounded, MAX_RESPONSE_BYTES } from "./contract.mjs";

function fixture() {
  return { case_id:"test-case", risk_level:"UNKNOWN", status:"NEED_REVIEW", analysis_mode:"REAL", risk_score:null, signals:[], recommendations_vi:["Xác minh qua kênh chính thức."], limitations_vi:[], phishing_details:{ ml:{ status:"ok", probability_phishing:0.3, threshold:0.5, predicted_phishing:false }, threat_intelligence:{ status:"NO_MATCH" }, url_findings:[{ display_url:"https://example.com", ascii_hostname:"example.com", unicode_hostname:"example.com", observations:[{ code:"TEST", severity:"low", start:8, end:15, message_vi:"Kiểm tra domain.", example_vi:"Chỉ minh họa." }] }] } };
}
test("URL input permits only bounded HTTP(S) without whitespace or controls", () => {
  for (const url of ["https://example.com/", "https://аpple.com/"]) assert.equal(validInput(url), true);
  for (const url of ["", "javascript:alert(1)", "file:///tmp/a", "https://exam ple.com", "https://example.com\\evil", "https://example.com/\n", "https://example.com/" + "a".repeat(2050)]) assert.equal(validInput(url), false);
});
test("UNKNOWN and NO_MATCH remain backend values", () => {
  const value = parseAnalysis(fixture()); assert.equal(value.risk_level, "UNKNOWN"); assert.equal(value.phishing_details.threat_intelligence.status, "NO_MATCH");
});
test("rejects invalid risk, probability, model decision and SAFE from mock/incomplete", () => {
  for (const mutate of [v => v.risk_level="GREEN", v => v.phishing_details.ml.probability_phishing=NaN, v => v.phishing_details.ml.probability_phishing=1.1, v => v.phishing_details.ml.predicted_phishing=true, v => {v.risk_level="SAFE";v.analysis_mode="MOCK";}, v => v.phishing_details.threat_intelligence.status="SAFE"]) {
    const v=fixture(); mutate(v); assert.throws(() => parseAnalysis(v), /INVALID_RESPONSE/);
  }
});
test("model cannot emit hard signal", () => {
  const v=fixture(); v.signals=[{severity:"high",hard:true,source:"model",message_vi:"x",evidence:"x"}]; assert.throws(() => parseAnalysis(v));
});
test("rejects annotation range outside displayed masked URL", () => {
  const v=fixture(); v.phishing_details.url_findings[0].observations[0].end=500; assert.throws(() => parseAnalysis(v));
});
test("overlapping annotations retain all text and stronger underline", () => {
  const item=fixture().phishing_details.url_findings[0]; item.observations.push({start:10,end:18,severity:"medium"});
  const parts=highlightParts(item); assert.equal(parts.map(p=>p.text).join(""),item.display_url); assert.equal(parts.find(p=>p.text==="ample")?.low, false);
});
test("streamed response must fit byte limit, even without content-length", async () => {
  const oversized=new Response(new Uint8Array(MAX_RESPONSE_BYTES+1)); await assert.rejects(readJsonBounded(oversized), /INVALID_RESPONSE/);
  assert.deepEqual(await readJsonBounded(new Response('{"ok":true}')), {ok:true});
  await assert.rejects(readJsonBounded(new Response("not json")), /INVALID_RESPONSE/);
});
test("manifest grants only activeTab and exact local API host", async () => {
  const manifest=JSON.parse(await readFile(new URL("./manifest.json",import.meta.url),"utf8"));
  assert.equal(manifest.manifest_version,3); assert.deepEqual(manifest.permissions,["activeTab"]); assert.deepEqual(manifest.host_permissions,["http://127.0.0.1:8000/*"]); assert.equal(manifest.content_scripts,undefined); assert.equal(manifest.background,undefined);
});
