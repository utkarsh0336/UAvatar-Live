/** A sentence in a language for which no voice is there: it stands on the page for as long as one reads it, and the page says that it is only in writing. Never a silent mouth that pretends. */
import assert from "node:assert/strict";
import { test } from "node:test";
import { Asking } from "./asking.ts";

Object.assign(globalThis, { window: globalThis });

function talk(writes: boolean) {
  const asking = new Asking(() => null, () => ({ step: "s1", part: 0, stroke: 0 }), () => undefined);
  Object.assign(asking, { active: true, begun: true, writes });
  asking.take({ type: "sound", id: "call1-1-0", at: 0, seconds: 0.2, file: "", question: "call1", text: "בסדר, אדבר לאט יותר.", silent: true }, null);
  return asking;
}

test("no voice for it: it is said that the sentence is only in writing, and no voice is measured for his mouth", async () => {
  const asking = talk(true);
  await new Promise((r) => setTimeout(r, 20));
  assert.equal(asking.caption, "בסדר, אדבר לאט יותר.");
  assert.equal(asking.written, true);
  assert.equal(asking.voice, null);
  await new Promise((r) => setTimeout(r, 250));
});

test("without a talk in several languages the page is as it was", async () => {
  const asking = talk(false);
  await new Promise((r) => setTimeout(r, 20));
  assert.ok(asking.caption);
  assert.equal(asking.written, false);
});
