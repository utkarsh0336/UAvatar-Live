import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { callTexts } from "./calls.ts";

const words = (t: ReturnType<typeof callTexts>) => Object.values(t).flat().filter((x) => typeof x === "string") as string[];
const both = [{ id: "eitan", name: "Jarvis" }, { id: "nancy", name: "Nancy" }];

test("with the switch off every sentence is as it always was", () => {
  const t = callTexts();
  assert.equal(t.waysText, "Talk to Sofia on this page, call Nancy by voice, or ask about the teachers we are building.");
  assert.equal(t.callsText, "Choose Nancy, check your microphone and talk as you would on the phone. You see her picture, and she listens, answers aloud and stops when you start to speak.");
  assert.match(t.faqHow, /A camera is optional and only shows you yourself\. On a private copy of this site, the call also asks for an access code\.$/);
  assert.equal(words(t).some((w) => w.includes("Jarvis")), false);
  assert.deepEqual(callTexts({ avatars: [], video: true, callS: 120 }).faqWho, t.faqWho);
});

test("with the switch on the page says who can be called, how and how long", () => {
  for (const video of [true, false]) {
    const all = words(callTexts({ avatars: both, video, callS: 120 })).join("\n");
    assert.match(all, /Choose Jarvis or Nancy/);
    assert.match(all, /2 minutes/);
    assert.doesNotMatch(all, /access code|camera|Eitan|undefined|private copy/i);
    // "Noa will join a live video call" is about the teachers.
    assert.doesNotMatch(all.replace(/^Noa will.*$/m, ""), video ? /voice call/i : /video call/i);
  }
  const video = callTexts({ avatars: both, video: true, callS: 120 });
  assert.equal(video.salesTick, "Available today, in a live video call");
  assert.equal(video.avatarsText.startsWith("Three of them"), true);
  assert.equal(video.about("in a natural, live voice call."), "in a natural, live video call.");
  assert.equal(callTexts({ avatars: both, video: false, callS: 120 }).salesTick, "Available today, in a live voice call");
});

test("one avatar only", () => {
  const t = callTexts({ avatars: [{ id: "nancy", name: "Nancy" }], video: false, callS: 45 });
  assert.equal(t.lastText, "Sofia answers right here, for free. And Nancy is only a microphone check away.");
  assert.match(t.faqTeachers, /Noa and Eitan/);
  assert.match(t.wayText, /^Nancy answers/);
  assert.match(t.wayPriceText, /45 seconds/);
});

test("no page keeps a sentence of its own about calls", () => {
  const home = readFileSync(new URL("../screens/Home.tsx", import.meta.url), "utf8").replace(/const TALKS[\s\S]*?\n\];\n/, ""); // Sofia's recorded lines
  assert.deepEqual(home.match(/access code|voice call|by voice, or/gi), null);
});
