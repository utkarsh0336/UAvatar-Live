import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { asksAgain, begins, waits, type Door } from "./door.ts";

const door = (d: Partial<Door>): Door => ({ lesson: "running", begins_in: -60, face: "ready", seconds: 0, ...d });

test("when it begins", () => {
  assert.deepEqual(begins(door({ lesson: "planned", begins_in: 301 })), { key: "online.begins.in", values: { n: 6 } });
  assert.deepEqual(begins(door({ lesson: "planned", begins_in: 31 })), { key: "online.begins.in", values: { n: 1 } });
  for (const at of [30, 0, -200]) assert.deepEqual(begins(door({ lesson: "planned", begins_in: at })), { key: "online.begins.now" });
  assert.deepEqual(begins(door({ lesson: "planned", begins_in: 7200 })), { key: "online.begins.later" });
  assert.equal(begins(door({})), null);
});

test("what it waits for, and silence when there is nothing to wait for", () => {
  assert.deepEqual(waits(door({ face: "starting", seconds: 100 })), { key: "online.face.starting", values: { n: 2 } });
  assert.deepEqual(waits(door({ face: "starting" })), { key: "online.face.soon" });
  for (const face of ["waiting", "full", "limit"] as const) assert.deepEqual(waits(door({ face })), { key: `online.face.${face}` });
  for (const face of ["ready", "none", "soon", "over"] as const) assert.equal(waits(door({ face })), null);
  assert.equal(waits(door({ lesson: "ended", face: "waiting" })), null);
});

test("it asks often only while something changes, and never after the lesson", () => {
  assert.equal(asksAgain(door({ lesson: "ended" }), 0.5), 0);
  assert.equal(asksAgain(undefined, 0.5), 10);
  assert.equal(asksAgain(door({ face: "full" }), 0.5), 10);
  assert.equal(asksAgain(door({}), 0.5), 60);
  assert.equal(asksAgain(door({ lesson: "planned", begins_in: 3000, face: "soon" }), 0.5), 30);
  assert.notEqual(asksAgain(door({}), 0), asksAgain(door({}), 1));
});

test("every word has its text in every language", () => {
  const all = ["en", "he", "ar"].map((l) => JSON.parse(readFileSync(new URL(`./texts/${l}.json`, import.meta.url), "utf8")) as Record<string, string>);
  for (const key of ["online.begins.later", "online.begins.now", "online.begins.in.other", "online.face.starting.other", "online.face.soon", "online.face.waiting", "online.face.full", "online.face.limit"])
    for (const texts of all) assert.ok(texts[key], key);
});
