import assert from "node:assert/strict";
import { test } from "node:test";
import { readHearing, readHm, readOff, readOffer } from "./interaction.ts";

test("the offer: only version 2, only known parts, sounds only from this server", () => {
  const good = { v: 2, session_id: "s1", parts: ["stop", "listen", "fly"] };
  assert.deepEqual(readOffer(good), { session: "s1", parts: ["listen", "stop"], measure: false, hm: [] });
  assert.deepEqual(readOffer({ ...good, measure: true, hm: { a: "/api/hm/a.wav", b: "https://far.example/b.wav", c: "//far.example/c.wav", d: 3 } }), { session: "s1", parts: ["listen", "stop"], measure: true, hm: [["a", "/api/hm/a.wav"]] });
  for (const no of [undefined, null, true, [], {}, { ...good, v: 1 }, { ...good, session_id: "" }, { ...good, session_id: "x".repeat(65) }, { ...good, parts: [] }, { ...good, parts: ["fly"] }, { ...good, parts: "listen" }]) assert.equal(readOffer(no), null);
});

test("the messages of a line: another call, a wrong number or an unknown state is of no use", () => {
  const hears = { session_id: "s1", line: 3, state: "begins", at: 16000 };
  assert.deepEqual(readHearing(hears, "s1"), { line: 3, state: "begins", at: 16000 });
  for (const no of [{ session_id: "s2" }, { line: 0 }, { line: 1.5 }, { state: "sleeps" }]) assert.equal(readHearing({ ...hears, ...no }, "s1"), null);
  assert.deepEqual(readOff({ session_id: "s1", line: 3, from_clause: 0 }, "s1"), { line: 3, from: 0 });
  assert.equal(readOff({ session_id: "s1", line: 3 }, "s1"), null);
  assert.deepEqual(readHm({ line: 1, at: 100, until: 9000, sound: "a" }), { line: 1, at: 100, until: 9000, sound: "a" });
  assert.equal(readHm({ line: 1, at: 100, until: 90, sound: "a" }), null);
});
