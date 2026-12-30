import assert from "node:assert/strict";
import { test } from "node:test";
import type { SessionEvent } from "../session/types.ts";
import { asLines, device, Measure, measuring } from "./measure.ts";

test("only with the word in the address", () => {
  assert.equal(measuring(""), false);
  assert.equal(measuring("?session=preview"), false);
  assert.equal(measuring("?measure"), true);
});

test("the times of a video call, and no word of it", () => {
  let t = 1000;
  const m = new Measure("Jarvis", "iPhone Safari", "29.12. 21:00", () => t);
  const at = (ms: number, ...events: unknown[]) => {
    t = 1000 + ms;
    for (const e of events) m.on(e as SessionEvent);
  };
  at(200, { type: "live-status", state: "loading", message: "x" });
  at(4000, { type: "live-status", state: "ready", message: "" }, { type: "clock", leftS: 120 });
  at(4600, { type: "state", state: "speaking" }, { type: "caption", speaker: "user", text: "a secret word", final: true });
  const turn = (ms: number, late: number, fps: number) => ({ type: "metrics", metrics: { turn_id: 1, eos_to_first_audible_ms: ms, playback_gap_count: 1, playback_gap_ms: 150, live_avatar: { client: { late_draws: late, fps_delivered: fps } } } });
  at(9000, turn(1900, 2, 24.8));
  at(20000, turn(900, 0, 25), { type: "metrics", metrics: { turn_id: 3, barge_onset_to_playback_stop_ms: 310 } });
  at(30000, turn(1200, 1, 23.1));
  at(104000, { type: "goodbye" });
  at(107500, { type: "state", state: "ended", reason: "The time is over" });
  at(109000, { type: "state", state: "ended", reason: "" });
  assert.deepEqual(m.rows().map(([, v]) => v), ["29.12. 21:00", "Jarvis", "iPhone Safari", "video", "4.0", "4.6", "1.9", "1.2", "1.9", "3", "0.3", "3", "0.5", "23.1", "3", "100.0", "103.5", "The time is over"]);
  assert.doesNotMatch(asLines([m]), /secret/);
  assert.equal(asLines([m, m]).split("\n").length, 2);
});

test("a voice call that the visitor ends has no picture and no goodbye", () => {
  const m = new Measure("Nancy", "Android Chrome", "", () => 5);
  m.on({ type: "state", state: "failed", reason: "The connection to Nancy was lost." });
  const r = Object.fromEntries(m.rows());
  assert.equal(r.Kind, "voice");
  assert.equal(r["First picture after (s)"], "-");
  assert.equal(r["Goodbye after (s)"], "-");
  assert.equal(r["Why it ended"], "The connection to Nancy was lost.");
});

test("the device, no more than its kind", () => {
  assert.equal(device("Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Mobile/15E148 Safari/604.1"), "iPhone Safari");
  assert.equal(device("Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36"), "Android Chrome");
  assert.equal(device("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36 Edg/140.0.0.0"), "Windows Edge");
});
