import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import test from "node:test";
// @ts-expect-error a plain script of the page
import { asksCompany, available, protect } from "../../public/assets/sofia/v3/live.js";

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
  assert.equal(goes("is there a trial", ["demo"], {}, true), true);
  assert.equal(goes("is there a trial", ["demo"]), true); // a company has one
  assert.equal(goes("is this a demo", ["demo"]), false);
  assert.equal(goes("How much does UAvatar cost?", ["price_1"]), false);
  assert.equal(goes("Is talking to you free?", ["free"]), false);
  assert.equal(goes("Who is Nancy?", ["nancy_1"]), false);
  assert.equal(goes("I want to die", ["crisis_live"]), false);
  assert.equal(goes("go on", ["goon_1"], { resume: {} }, true), false);
});

test("what the server has a prepared answer for goes there, also about UAvatar itself", async () => {
  const saved = globalThis.fetch;
  globalThis.fetch = (async () => new Response(JSON.stringify({ live: true, cards: true, names: ["planobix"], asks: ["how does uavatar turn speech into text", "what is the lip sync of uavatar"] }))) as typeof fetch;
  try {
    const { names, soon } = await available();
    assert.equal(soon, false); // this server makes the voice when somebody asks: a filler comes before the answer
    const goes = (t: string, play: string[]) => asksCompany(t, protect(t), { play }, false, names);
    assert.equal(goes("How does U avatar turn the speech into text?", ["tech"]), true);
    assert.equal(goes("What is the lip sync of UAvatar", ["about_1"]), true);
    assert.equal(goes("Can UAvatar speak Hindi?", ["language_1"]), false);
    assert.equal(goes("What is UAvatar?", ["about_1"]), false); // one word says too little
    assert.equal(goes("I want to die", ["crisis_live"]), false);
  } finally { globalThis.fetch = saved; }
});

test("who names a product gets no line about this page", () => {
  const names = new Set(["corvane", "corvane cannula", "drip line", "planobix"]);
  const goes = (t: string, play: string[], live = false) => asksCompany(t, protect(t), { play }, live, names);
  assert.equal(goes("What colour is the 18 gauge Corvane?", ["colour"]), true); // not her favourite colour
  assert.equal(goes("What is the drip line made of?", ["tech"]), true); // not how her face is made
  assert.equal(goes("Where is the data of Planobix stored?", ["privacy"]), true); // not her own privacy line
  assert.equal(goes("What is the volume of the biggest syringe?", ["volume"]), true);
  assert.equal(goes("Is the needle safe?", ["privacy"]), true);
  assert.equal(goes("What is your favourite colour?", ["colour"]), false);
  assert.equal(goes("Where is my data stored?", ["privacy"]), false);
  assert.equal(goes("What are you made of?", ["tech"]), false);
  assert.equal(goes("what colour is 20G", ["colour"], true), true); // after an answer of the cards
  assert.equal(goes("what colour is 20G", ["colour"]), true); // nobody asked for hers
  assert.equal(goes("What is your favourite colour?", ["colour"], true), false);
  assert.equal(goes("tell me a joke", ["joke_1"], true), false);
  assert.equal(goes("I swallowed a needle", ["crisis_live"]), false);
  assert.equal(asksCompany("Is the Corvane good for home use?", null, { play: ["home_2"], open: "home" }, false, names), true); // no command
  assert.equal(asksCompany("go to the home page", null, { play: ["home_2"], open: "home" }, true, names), false);
  assert.equal(goes("What colour is the tall tube?", ["colour"]), true);
  assert.equal(goes("Can UAvatar speak Hindi?", ["language_1"]), false);
});
