import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import test from "node:test";
// @ts-expect-error a plain script of the page
import { asksCompany, protect } from "../../public/assets/sofia/v2/live.js";

const profiles = new URL("../profiles/", import.meta.url);

test("the website lists only Nancy; Sofia's profile is a guide", () => {
  const all = readdirSync(profiles).filter((f) => f.endsWith(".json")).map((f) => JSON.parse(readFileSync(new URL(f, profiles), "utf8")));
  assert.deepEqual(all.filter((p) => p.listed === true).map((p) => p.id), ["nancy"]);
  assert.equal(all.find((p) => p.id === "sofia").kind, "guide");
});

test("questions about a company go to the server, those about this page do not", () => {
  const goes = (t: string, play: string[], more = {}, live = false) => asksCompany(t, protect(t), { play, ...more }, live);
  assert.equal(goes("How much does Planobix cost?", ["price_1"]), true);
  assert.equal(goes("How much does Planobix cost?", ["o_4", "price_1"]), true); // with a short start before it
  assert.equal(goes("How much does Planobix cost?", ["m_1", "price_2"]), true);
  assert.equal(goes("What is Planobix?", ["unknown_1"], { openQuestion: true }), true);
  assert.equal(goes("What is your phone number?", ["unsure_live"]), true);
  assert.equal(goes("And how much does it cost?", ["price_1"], {}, true), true);
  assert.equal(goes("How much does UAvatar cost?", ["price_1"]), false);
  assert.equal(goes("Is talking to you free?", ["free"]), false);
  assert.equal(goes("Who is Nancy?", ["nancy_1"]), false);
  assert.equal(goes("I want to die", ["crisis_live"]), false);
  assert.equal(goes("go on", ["goon_1"], { resume: {} }, true), false);
});
