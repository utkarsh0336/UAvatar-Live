import assert from "node:assert/strict";
import { test } from "node:test";
import { asksAgain, byVideo, callLine, clock, contactParts, noVideoLine, queueLine, readyLine, refusedText, sheetLines } from "./visit.ts";

test("the texts of a public call", () => {
  assert.equal(clock(120), "2:00");
  assert.equal(clock(9), "0:09");
  assert.equal(clock(-1), "0:00");
  assert.equal(queueLine(2, 180), "You are number 2, about 3 minutes");
  assert.equal(queueLine(1, 20), "You are number 1, about 1 minute");
  assert.equal(callLine(true, 120), "Live video call with an AI avatar, 2 minutes");
  assert.equal(readyLine("Jarvis", 40), "Jarvis is getting ready, about 40 seconds");
  assert.equal(readyLine("Jarvis", 262), "Jarvis is getting ready, about 4 minutes"); // the GPU starts with the call
  assert.equal(noVideoLine("Jarvis", "full"), "Video calls are full for today");
  assert.equal(noVideoLine("Jarvis", "boot"), "Jarvis's video can't start right now");
  assert.equal(readyLine("Jarvis"), "Jarvis is getting ready");
  assert.equal(readyLine("Nancy", 0), "Nancy needs a little longer today. Please stay, the video is still coming");
});

test("the sheet: the three sentences, where the voice goes, and what counts the calls", () => {
  assert.equal(sheetLines(false).length, 2);
  assert.equal(sheetLines(true).length, 3);
  assert.match(sheetLines(true)[1], /computer that we rent/);
  for (const rented of [true, false]) assert.match(sheetLines(rented).at(-1)!, /cookie/);
  assert.match(refusedText({ code: "unused", wait_s: 170 }, "Jarvis").text, /3 minutes/);
  assert.match(refusedText({ code: "near", wait_s: 130 }, "Jarvis").text, /one visitor can wait/);
});

test("the contact becomes links, and nothing of the text is lost", () => {
  for (const [text, href] of [
    ["You can call Norvelo Devices at +00-1234567890.", "tel:+001234567890"],
    ["The e-mail address is info@norvelo.example.", "mailto:info@norvelo.example"],
    ["The website is www.norvelo.example.", "https://www.norvelo.example"],
  ]) {
    const parts = contactParts(text);
    assert.equal(parts.map((p) => p.text).join(""), text);
    assert.deepEqual(parts.filter((p) => p.href).map((p) => p.href), [href]);
  }
});

test("only an avatar with a live face is called by video", () => {
  assert.equal(byVideo(true, { video: ["eitan"] }, "eitan"), true);
  assert.equal(byVideo(true, { video: ["eitan"] }, "nancy"), false); // her call is by voice from its beginning: no GPU starts for it
  assert.equal(byVideo(false, { video: ["eitan"] }, "eitan"), false); // a limit is reached
  assert.equal(byVideo(true, {}, "nancy"), true); // an older server
  assert.equal(byVideo(true, undefined, "nancy"), true);
});

test("a microphone that ends at once is not asked for again and again", () => {
  assert.equal(asksAgain(30000), true);
  assert.equal(asksAgain(50), false);
});
