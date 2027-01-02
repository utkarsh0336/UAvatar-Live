// SOFIA_INTERACTION, parts manner and languages, as the page does them: who is asked first, what is remembered of an answer that was cut off, and danger in Hindi. The server is a stand-in;
// what it really says is tested in backend/tests/test_sofia_interaction.py.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
// @ts-expect-error a plain script
import { world } from "../../scripts/sofia/world.mjs";
// @ts-expect-error a plain script
import { danger, latin } from "../../public/assets/sofia/v4/tongue.js";
// @ts-expect-error a plain script
import { ofHimself } from "../../public/assets/sofia/v4/live.js";

const HINDI = JSON.parse(readFileSync(new URL("./hindi.json", import.meta.url), "utf8")) as { danger: string[]; no_danger: string[]; latin: Record<string, string> };
type Note = [number, string, ...unknown[]];
type Body = { question: string; history: [string, string][]; own?: boolean };
type World = { run(ms: number): Promise<void>; since(t: number, what?: string): Note[]; close(): void; engine: { start(q?: string): Promise<void>; ask(q: string): void; interrupt(): void; line: string | null; state: string }; now: number };
/** A server that says `answers(question)`, an id for each line, at once. */
const serve = (asked: Body[], answers: (q: Body) => string[] | number) => (body: Body) => {
  asked.push(body); const a = answers(body); if (typeof a === "number") return new Response("", { status: a });
  return new Response(a.map((id) => JSON.stringify({ id }) + "\n").join(""), { headers: { "content-type": "application/x-ndjson" } });
};
const talk = async (asked: Body[], answers: (q: Body) => string[] | number, interaction = ["manner"]) => { const w = (await world("v4", { probe: { live: true, interaction }, receive: serve(asked, answers) })) as World; void w.engine.start(); await w.run(9000); return w; };
const begun = (w: World, t: number) => w.since(t, "sound begins").map((x) => x[2] as string);

test("danger in Hindi is heard on the page, and work that has to be finished is none", () => {
  for (const s of HINDI.danger) assert.ok(danger(s), s); for (const s of HINDI.no_danger) assert.ok(!danger(s), s);
  for (const [s, t] of Object.entries(HINDI.latin)) assert.equal(latin(s), t, "the page and the server write Devanagari in the same Latin letters");
});
test("danger in Hindi: her line with the help at once, and no server is asked", async () => {
  const asked: Body[] = [], w = await talk(asked, () => ["what_1"], ["languages", "manner"]), t = w.now; w.engine.ask("main marna chahta hoon"); await w.run(2500); assert.match(begun(w, t).join(), /^crisis_live/); assert.deepEqual(asked, []); w.close();
});
test("manner: a line about himself goes to the server first, and its answer is said", async () => {
  const asked: Body[] = [], w = await talk(asked, () => ["himself", "sad_2"]), t = w.now; w.engine.ask("I'm so tired"); await w.run(6000);
  assert.deepEqual(asked.map((x) => [x.question, x.own]), [["I'm so tired", true]]); assert.deepEqual(begun(w, t), ["sad_2"]);
  w.engine.ask("the budget"); await w.run(5000); assert.equal(asked.length, 2, "the next short line belongs to the same talk"); assert.equal(asked[1].history.at(-1)![0], "I'm so tired"); w.close();
});
test('manner: "yours": she says her own line, as without the part', async () => {
  const q = "I want to know what it costs", asked: Body[] = [], w = await talk(asked, () => ["yours"]), t = w.now; w.engine.ask(q); await w.run(3000); assert.equal(asked.length, 1); const mine = begun(w, t); w.close();
  const v = (await world("v3", {})) as World; void v.engine.start(); await v.run(9000); const u = v.now; v.engine.ask(q); await v.run(3000); const old = begun(v, u); v.close();
  assert.ok(mine.length); assert.deepEqual(mine.map((x) => x.replace(/_\d$/, "")), old.map((x) => x.replace(/_\d$/, "")));
});
test("manner: the server is away or has too much to do: she says her own line", async () => {
  for (const code of [429, 503]) { const asked: Body[] = [], w = await talk(asked, () => code), t = w.now; w.engine.ask("I had a bad day"); await w.run(3000); assert.equal(asked.length, 1); assert.match(begun(w, t).join(), /sad_/); w.close(); }
});
test("manner: a question about this page does not wait for a server, and an order is done at once", async () => {
  const asked: Body[] = [], w = await talk(asked, () => ["yours"]); for (const q of ["what does it cost", "who is nancy", "open the next page", "goodbye"]) { const t = w.now; w.engine.ask(q); await w.run(2500); assert.ok(begun(w, t).length || w.since(t, "opens").length, q); } assert.deepEqual(asked, []); w.close();
  assert.equal(ofHimself("show me my avatars", null, { play: ["sec_avatars"] }, true), false);
});
test("manner: of an answer that was cut off only what he heard is remembered", async () => {
  const asked: Body[] = [], w = await talk(asked, (b) => (b.question === "I can't finish it" ? ["himself", "sad_1", "what_1"] : ["yours"])); w.engine.ask("I can't finish it"); await w.run(700); w.engine.interrupt(); await w.run(100);
  w.engine.ask("my boss"); await w.run(3000); assert.deepEqual(asked[1].history.at(-1), ["I can't finish it", ""], "not one sentence was heard to its end");
  w.engine.ask("I can't finish it"); for (let n = 0; n < 80 && w.engine.line !== "what_1"; n++) await w.run(100); w.engine.interrupt(); await w.run(100); w.engine.ask("my boss"); await w.run(1000);
  const heard = asked.at(-1)!.history.at(-1)![1]; assert.equal(heard, "Oh, I'm sorry to hear that. I hope your day gets better."); w.close();
});
test("without the two parts nothing of this happens", async () => {
  const asked: Body[] = [], w = await talk(asked, () => ["what_1"], ["listen", "stop", "pause"]), t = w.now; w.engine.ask("I'm so tired"); await w.run(3000); assert.deepEqual(asked, []); assert.match(begun(w, t).join(), /sad_/);
  w.engine.ask("why is the sky blue"); await w.run(3000); assert.equal(asked.length, 1); assert.ok(!("own" in asked[0])); w.close();
});
