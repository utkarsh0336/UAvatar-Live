import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { LANGUAGES } from "../session/clauses.js";
import { liveMediaLabel } from "../session/callMediaLabel.ts";
import { describeMediaError } from "../media/media.ts";
import { joinsLine, MIC_GONE, noVideoLine, queueLine, readyLine, refusedText, sheetLines, VOICE_NOW } from "./visit.ts";
import { around, firstTongue, follows, fromBrowser, keyOf, looks, onCard, OWN_NAME, pageIn, pieces, ROWS, say, TONGUES } from "./words.ts";

const N = "Nancy", callName = `Call with ${N}`;

const HERE = new URL("../", import.meta.url), source = (file: string) => readFileSync(new URL(file, HERE), "utf8");
const HOLES = /\{(?:name|n|time)\}/g;

test("the card of an avatar names the languages that the server offers, and without them those of the profile", () => {
  assert.deepEqual(onCard(["en", "hi", "he", "es"], ["English"]), ["English", "Hindi", "עברית", "Español"]);
  assert.deepEqual(onCard(undefined, ["English"]), ["English"]);
  assert.match(source("App.tsx"), /languages: onCard\(calls\.languages, a\.languages\)/);
});

test("four languages, the same as those of the rules, and no sentence misses one", () => {
  assert.deepEqual([...TONGUES].sort(), [...LANGUAGES].sort());
  assert.deepEqual(Object.keys(OWN_NAME).sort(), [...LANGUAGES].sort());
  const same = ["AI avatar", "Live", "Live video call", "Layout"]; // said so in Hindi too
  for (const [english, row] of Object.entries(ROWS)) {
    assert.equal(row.length, 3, english);
    for (const [i, text] of row.entries()) {
      assert.ok(text.trim(), english);
      assert.deepEqual([...new Set(text.match(HOLES))].sort(), [...new Set(english.match(HOLES))].sort(), `${english}: ${text}`);
      assert.ok(text !== english || same.includes(english), `${english} is still English`);
      assert.equal(/[\u05d0-\u05ea]/.test(text), i === 1, text);
      assert.ok(!/[\u0900-\u097f]/.test(text), "Hindi in Latin letters, as he writes it");
    }
  }
});

test("a name, a number and a time come into the sentence; what the list does not have stays as it is; English is never changed", () => {
  assert.equal(say("es", readyLine("Nancy", 40), "Nancy"), "Nancy se está preparando, aproximadamente 40 segundos");
  assert.equal(say("es", queueLine(1, 20), "Nancy"), "Es el número 1, aproximadamente 1 minuto");
  assert.equal(say("he", readyLine("Jarvis", 120), "Jarvis"), "Jarvis בהכנה, בערך שתי דקות");
  assert.equal(say("hi", queueLine(2, 180), "Jarvis"), "Aapka number 2 hai, lagbhag 3 minute");
  assert.equal(say("he", "Reply failed (TypeError)."), ROWS["The answer could not be made. Please ask again."][1]);
  assert.equal(say("he", "Something nobody has written down."), "Something nobody has written down.");
  for (const english of Object.keys(ROWS)) assert.equal(say("en", english, "Nancy"), english);
  assert.deepEqual(around("en", "{time} left", "{time}"), ["", " left"]);
  assert.deepEqual(around("es", "{time} left", "{time}"), ["Quedan ", ""]);
  assert.deepEqual(around("en", "You can call again in {n} s.", "{n}"), ["You can call again in ", " s."]);
});

test("every sentence that a caller can get is in the list: the texts of the pages, the reasons of a refusal, the microphone and the camera, the notices of the call", () => {
  const all: string[] = [...sheetLines(true), callName, readyLine(N), readyLine(N, 0), readyLine(N, 30), readyLine(N, 200), joinsLine(N), noVideoLine(N), noVideoLine(N, "full"), queueLine(2, 120), VOICE_NOW, MIC_GONE];
  for (const code of ["day", "gap", "busy", "full", "taken", "near", "unused", "cookie", "?"]) all.push(...Object.values(refusedText({ code, wait_s: 120 }, N)));
  for (const isSecureContext of [true, false]) for (const device of ["microphone", "camera"] as const) for (const name of ["SecurityError", "NotAllowedError", "NotFoundError", "OverconstrainedError", "NotReadableError", "AbortError", "?"]) {
    (globalThis as { window?: object }).window = { isSecureContext };
    const p = describeMediaError(Object.assign(new Error("x"), { name }), device);
    all.push(p.title, p.detail, ...p.steps);
  }
  delete (globalThis as { window?: object }).window;
  for (const status of ["failed", "voice", "ready", "loading"]) all.push(...Object.values(liveMediaLabel(N, true, status)));
  // what the pages give to say, t and tell
  const pages = ["visit/VisitRoom.tsx", "visit/VisitParts.tsx", "screens/CallRoom.tsx"].map(source).join("\n");
  for (const [, inside] of pages.matchAll(/\b(?:t|tell|say|around)\(((?:[^()`]|`[^`]*`|\([^()]*\))*)\)/g))
    for (const [, a, b] of inside.matchAll(/"([A-Z{][^"]+)"|`([A-Z$][^`]+)`/g)) if (!/^\{/.test(a ?? b)) all.push((a ?? b).replace(/\$\{[\w.?]*name(?: \?\? "")?\}/g, N));
  // the reasons and notices of the session itself
  const ours = /^UAvatar AI$|isn't running|^The browser blocked video playback|^The backend could not start/; // for whoever runs the server, and for the recorded replies
  for (const [, a, b] of source("session/voiceSession.ts").matchAll(/(?:fail\(|end\(|this\.end\(ev\.reason \|\| |reason = |return |text: |\? |: |STOPPED = |\?\? )(?:"([A-Z][^"]*[a-z] [^"]*)"|`([^`]*[a-z] [^`]*)`)/g)) {
    const text = (a ?? b).replace(/\$\{this\.avatarName\}/g, N);
    if (!ours.test(text) && /^(?:[A-Z])/.test(text)) all.push(text);
  }
  assert.ok(all.length > 120, String(all.length));
  assert.deepEqual([...new Set(all.map((text) => keyOf(text, N)).filter((key) => !ROWS[key]))], []);
});

test("nothing is written into the page of a call past the list", () => {
  const page = source("visit/VisitRoom.tsx").replace(/function Times\(\)[^]*$/, ""); // the last part is for testers, with ?measure in the address
  assert.deepEqual([...page.matchAll(/>\s*([A-Z][a-z]+[^<>{}=;]*)<|(?:aria-label|alt|title)=(?:"([^"]+)"|\{`([^`]+)`\})/g)].map((m) => m[1] ?? m[2] ?? m[3]), []);
});

test("the language before the call: the browser's, if it is one of the four, else English; only of those the server offers", () => {
  assert.equal(fromBrowser(["es-MX", "en"]), "es");
  assert.equal(fromBrowser(["fr-FR", "iw", "en"]), "he");
  assert.equal(fromBrowser(["hi-IN"]), "hi");
  assert.equal(fromBrowser(["fr", "de-DE"]), "en");
  assert.equal(fromBrowser([]), "en");
  assert.equal(fromBrowser(["es"], ["en", "he"]), "en");
  assert.equal(firstTongue(undefined), "en");
  assert.deepEqual(pageIn("en"), {});
  assert.deepEqual(pageIn("he"), { lang: "he", dir: "rtl" });
  assert.deepEqual(pageIn("hi"), { lang: "hi-Latn", dir: "ltr" });
});

test("one English sentence of his does not turn the page of a Hebrew talk English; a caller who speaks English does", () => {
  assert.equal(follows("en", "he"), false);
  assert.equal(follows("en", "en"), true);
  assert.equal(follows("en", undefined), true);
  assert.equal(follows("es", "he"), true);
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
