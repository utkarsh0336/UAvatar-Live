import assert from "node:assert/strict";
import { test } from "node:test";
import { LANGUAGES } from "../session/clauses.js";
import { looks, pieces, WORDS } from "./words.ts";

test("four languages, the same as those of the rules, and every word in each", () => {
  assert.deepEqual(Object.keys(WORDS).sort(), [...LANGUAGES].sort());
  const keys = (o: object): string[] => Object.entries(o).flatMap(([k, v]) => (v && typeof v === "object" ? keys(v).map((x) => `${k}.${x}`) : [k])).sort();
  for (const [lang, words] of Object.entries(WORDS)) {
    assert.deepEqual(keys(words), keys(WORDS.en), lang);
    for (const text of Object.values(words.state)) assert.ok(text, lang);
    assert.equal(/[\u05d0-\u05ea]/.test(words.written), lang === "he");
  }
  assert.ok(!/[\u0900-\u097f]/.test(JSON.stringify(WORDS.hi)), "Hindi in Latin letters, as he writes it");
});

test("a Hebrew line runs from right to left also when a product name begins it; nothing is said of a caption without a language", () => {
  assert.deepEqual(looks("he", "SmartBoard מגיע היום"), { lang: "he", dir: "rtl" });
  assert.deepEqual(looks("he", "The exact text is in English."), { lang: "he", dir: "ltr" });
  assert.deepEqual(looks("hi", "Delivery kal hogi."), { lang: "hi-Latn", dir: "ltr" });
  assert.deepEqual(looks("hi", "डिलीवरी कल होगी"), { lang: "hi", dir: "ltr" });
  assert.deepEqual(looks("es", "¿Cuándo llega?"), { lang: "es", dir: "ltr" });
  assert.deepEqual(looks(undefined, "שלום"), {});
});

test("names, prices and telephone numbers stay in one piece; a list of numbers does not become one", () => {
  const odd = (text: string) => pieces(text).filter((_, i) => i % 2);
  assert.deepEqual(odd("המחיר הוא $1,250.50 ליחידה, Smart Board Pro, ב-12:30."), ["$1,250.50", "Smart Board Pro", "12:30"]);
  assert.deepEqual(odd("הטלפון: +972 50 123 4567, 15% הנחה"), ["+972 50 123 4567", "15%"]);
  assert.deepEqual(odd("5, 10, 15"), ["5", "10", "15"]);
  for (const text of ["", "שלום", "A", "מידה 7 (L) ו-8."]) assert.equal(pieces(text).join(""), text);
});
