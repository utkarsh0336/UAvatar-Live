import assert from "node:assert/strict";
import test from "node:test";
import { at, before, gateOf, gatesPass, nextStep, reduce, start, testsOf, why, type Act, type State } from "./model.ts";

const id = "nancy-voice-2-4-0";
const create: Act = { t: "create", avatar: "nancy", part: "Voice", version: "2.4.0", title: "Nancy voice 2.4.0", changes: ["Calmer pauses"], base: "2.3.1", demo: true };
const run = (s: State, ...acts: Act[]) => acts.reduce(reduce, s), get = (s: State, x = id) => s.releases.find((r) => r.id === x)!;
const submitted = () => run(start(), create, { t: "submit", id, evidence: ["Clips"] });
const tested = () => { let s = run(submitted(), { t: "review", id }, { t: "run", id }); for (const t of testsOf(get(s)).filter((x) => !x.auto)) s = reduce(s, { t: "result", id, test: t.id, state: "pass" }); return s; };
const certified = () => reduce(tested(), { t: "certify", id, verdict: "approve", note: "" });

test("the whole way: created, tested, certified, approved, live, rolled back, always the same fingerprint", () => {
  let s = certified(); const fp = get(s).fp;
  assert.equal(get(s).status, "Approved"); assert.equal(get(s).certified!.fp, fp);
  s = reduce(s, { t: "release", id, ok: true, note: "" }); assert.equal(get(s).status, "Ready for Release");
  for (const share of [0, 10, 50]) { s = reduce(s, { t: "stage", id }); assert.equal(get(s).share, share); assert.equal(get(s, "nancy-voice-2-3-1").status, "Live"); }
  s = reduce(s, { t: "stage", id }); assert.equal(get(s).status, "Live"); assert.equal(get(s, "nancy-voice-2-3-1").status, "Retired");
  assert.equal(before(s, get(s))!.version, "2.3.1");
  s = reduce(s, { t: "rollback", id, reason: "Callers hear a click" });
  assert.equal(get(s).status, "Rolled Back"); assert.equal(get(s, "nancy-voice-2-3-1").status, "Live"); assert.ok(get(s).steps.every((x) => x.fp === fp));
});
test("nobody skips a gate", () => {
  let s = submitted();
  assert.match(why(s, { t: "certify", id, verdict: "approve", note: "" })!, /Submitted/); assert.match(why(s, { t: "stage", id })!, /Submitted/);
  s = run(s, { t: "review", id }, { t: "run", id }); assert.equal(gatesPass(get(s)), false); assert.match(why(s, { t: "certify", id, verdict: "approve", note: "" })!, /six gates/);
  assert.equal(get(reduce(s, { t: "certify", id, verdict: "approve", note: "" })).status, "Under Review");
});
test("a stand-in result does not prove a gate", () => {
  const s = tested(), r = structuredClone(get(s)); assert.equal(gateOf(r, "voice").state, "pass");
  r.results["VB-01"]!.source = "Stand-in"; assert.equal(gateOf(r, "voice").state, "unproven"); assert.equal(gatesPass(r), false);
});
test("another content is another fingerprint, and the certificate does not move to it", () => {
  const s = certified(), r = get(s), changed = run(start(), create, { t: "change", id, text: "One more" });
  assert.notEqual(get(changed).fp, r.fp); assert.match(why(s, { t: "change", id, text: "x" })!, /Approved/);
  const other = { ...s, releases: s.releases.map((x) => (x.id === id ? { ...x, fp: "00000000" } : x)) };
  assert.match(why(other, { t: "release", id, ok: true, note: "" })!, /another fingerprint/);
});
test("each role does only its own part", () => {
  const s = certified();
  assert.match(why({ ...s, me: { admin: "daniel" } }, { t: "release", id, ok: true, note: "" })!, /Finance admin/);
  assert.match(why({ ...submitted(), me: { dev: "ines" } }, create)!, /exists already/); assert.match(why({ ...start(), me: { dev: "ines" } }, { t: "submit", id: "nancy-behaviour-1-4-0", evidence: ["x"] })!, /Development lead/);
  assert.match(why({ ...tested(), me: { quality: "jonas" } }, { t: "certify", id, verdict: "approve", note: "" })!, /Quality lead/);
});
test("a failed test opens a defect for Dev, and changes need a reason", () => {
  const s = run(submitted(), { t: "review", id }, { t: "result", id, test: "VB-04", state: "fail", note: "Sounds tired" });
  assert.equal(s.rows.defects![0]!.title, "Sounds tired"); assert.equal(gateOf(get(s), "voice").state, "fail"); assert.match(why(s, { t: "certify", id, verdict: "changes", note: " " })!, /what has to change/);
});
test("the walkthrough names the next stop at every status", () => {
  const seen: number[] = []; let s = start(); const look = () => seen.push(nextStep(s).n); look();
  for (const a of [create, { t: "submit", id, evidence: ["Clips"] }, { t: "review", id }] as Act[]) { s = reduce(s, a); look(); }
  s = tested(); look(); s = certified(); look(); s = reduce(s, { t: "release", id, ok: true, note: "" }); look();
  for (let i = 0; i < 4; i++) s = reduce(s, { t: "stage", id }); look(); assert.deepEqual(seen, [1, 2, 3, 4, 5, 6, 7, 8]);
});
test("the clock and the seed", () => { assert.equal(at(0), "2 Jan, 14:20"); assert.equal(at(150), "3 Jan, 00:20"); const s = start(); assert.equal(new Set(s.releases.map((r) => r.id)).size, s.releases.length); for (const r of s.releases) assert.ok(s.rows.avatars!.some((a) => a.id === r.avatar), r.id); });
