/** clauses.js in the page. That it answers every case exactly as Python does is checked by backend/tests/test_clauses.py; here: that it works alone, and the sentence of the paper. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { Ear, LANGUAGES, Line, parse, RULES, talk } from "./clauses.js";
import type { LineMessage } from "./clauses.d.ts";

const names = (found: LineMessage[]) => found.map((x) => (x.type === "reaction" ? x.reaction : "off"));
const source = readFileSync(new URL("./clauses.js", import.meta.url), "utf8");

test("good news and then a trouble, in one breath: a smile, then an attentive look, before the sentence is over", () => {
  for (let seed = 0; seed < 40; seed++) {
    const line = new Line(seed, ["en", "hi"], { session_id: "s" }), found: LineMessage[] = [];
    line.begins(1, 1, 0);
    ["we got", "we got the order", "we got the order but", "we got the order but delivery", "we got the order but delivery is a problem"].forEach((text, i) => found.push(...line.heard(text, null, 16000 + i * 4800)));
    assert.deepEqual(names(found).filter((x) => x === "warm_smile" || x === "focused"), ["warm_smile", "focused"]);
    assert.ok(!names(line.ends(48000, "We got the order, but delivery is a problem.")).includes("warm_smile"));
  }
});

test("a correction takes it back, a dropped line too", () => {
  const line = new Line(1);
  for (const at of [16000, 20800]) assert.deepEqual(line.heard("we got the order", null, at), [], "the next word may be 'late'");
  assert.deepEqual(names(line.heard("we got the order", null, 25600)), ["warm_smile"]);
  assert.deepEqual(names(line.heard("we got the wrong order", null, 30400)), ["off", "focused"]);
  assert.deepEqual(names(line.dropped()), ["off"]);
});

test("the three ways to write Hindi and English mean the same", () => {
  for (const text of ["We got the order, but delivery is a problem.", "order mil gaya lekin delivery mein problem hai", "ऑर्डर मिल गया लेकिन डिलीवरी में प्रॉब्लम है", "Recibimos el pedido, pero hay un problema con la entrega.", "קיבלנו את ההזמנה, אבל יש בעיה עם המשלוח."])
    assert.deepEqual(parse(text)[0].map((c) => c.kind), ["good", "trouble"], text);
});

test("praise waits for its smile, because a but may follow", () => {
  for (const [alone, but] of [["I like the board", " but it is too expensive"], ["me gusta la pizarra", " pero es demasiado cara"], ["אני אוהב את הלוח", " אבל הוא יקר מדי"]]) {
    const line = new Line(3), other = new Line(3);
    assert.ok(!names([...line.heard(alone, null, 16000), ...line.heard(alone, null, 20800)]).includes("warm_smile"), alone);
    assert.ok(names(line.heard(alone, null, 28000)).includes("warm_smile"), alone);
    assert.ok(!names([...other.heard(alone, null, 16000), ...other.heard(alone + but, null, 28000), ...other.ends(40000, alone + but)]).includes("warm_smile"), alone + but);
  }
});

test("stop, go on, goodbye and a line in the air, in Hebrew and Spanish", () => {
  assert.deepEqual(LANGUAGES, ["en", "hi", "he", "es"]);
  assert.ok(talk("Espera un momento", "es").has("only_stop") && talk("חכה רגע", "he").has("only_stop"));
  assert.ok(talk("Sí, vale.", "es").has("listening") && talk("quiero saber sobre", "es").has("open") && talk("אני רוצה לדעת על", "he").has("open"));
  assert.equal(talk("stop", "en").size, 0, "English and Hindi have their rules in interaction.py");
});

test("one file, nothing to load: a page without a bundler can take it", () => {
  assert.ok(!/^\s*import\b|\brequire\(|\bfetch\(/m.test(source));
  assert.ok(Object.keys(RULES).includes("en") && Object.keys(RULES).includes("hi"));
  assert.deepEqual(new Ear().tone(), { loud: 0, pitch: 0, pace: 0, rising: null });
});
