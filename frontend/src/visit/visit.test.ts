import assert from "node:assert/strict";
import { test } from "node:test";
import { callLine, clock, contactParts, noVideoLine, queueLine, readyLine } from "./visit.ts";

test("the texts of a public call", () => {
  assert.equal(clock(120), "2:00");
  assert.equal(clock(9), "0:09");
  assert.equal(clock(-1), "0:00");
  assert.equal(queueLine(2, 180), "You are number 2, about 3 minutes");
  assert.equal(queueLine(1, 20), "You are number 1, about 1 minute");
  assert.equal(callLine(true, 120), "Live video call with an AI avatar, 2 minutes");
  assert.equal(readyLine("Jarvis", 40), "Jarvis is getting ready, about 40 seconds");
  assert.equal(noVideoLine("Jarvis", "full"), "Video calls are full for today");
  assert.equal(noVideoLine("Jarvis", "boot"), "Jarvis's video can't start right now");
  assert.equal(readyLine("Jarvis"), "Jarvis is getting ready");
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
