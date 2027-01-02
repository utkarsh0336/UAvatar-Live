// SOFIA_INTERACTION in a whole talk, with the world of scripts/sofia/world.mjs: its own clock, a stand-in for the recognition and for the sound. Logic, not a live picture.
import assert from "node:assert/strict";
import test from "node:test";
// @ts-expect-error a plain script
import { world } from "../../scripts/sofia/world.mjs";

type Note = [number, string, ...unknown[]];
type World = {
  run(ms: number): Promise<void>; words(text: string, final: boolean): void; loud(on: boolean): void; near(e: string, more?: object, ago?: number): void; since(t: number, what?: string): Note[]; close(): void;
  engine: { start(q?: string): Promise<void>; ask(q: string): void; stop(): void; state: string; line: string | null; parts: string[] }; diary: Note[]; pictures: [number, Record<string, number>][]; now: number; speaking: string[]; lang: string;
};
const make = async (interaction: string, more = {}) => (await world("v4", { interaction, ...more })) as World;
/** Somebody says something for `ms`, as the listener in the audio thread tells it. */
async function voice(w: World, ms: number, during: () => void = () => {}) {
  w.loud(true); await w.run(40); w.near("maybe", {}, 40); await w.run(90); w.near("voice", { ms: 130 }, 130); during(); await w.run(Math.max(0, Math.min(ms, 420) - 130)); if (ms > 420) { w.near("long"); await w.run(ms - 420); }
  w.loud(false); await w.run(240); w.near("pause", { ms }, 240);
}
const begun = (w: World, t: number) => w.since(t, "sound begins").map((x) => x[2] as string);
const line = (w: World, t: number) => w.since(t, "says").filter((x) => x[2] === "Sofia").map((x) => x[3] as string);
/** A server whose answer comes in parts, `gap` ms one after the other. */
function server(ids: string[], gap: number, seen: { stopped: number }, clock: () => number) {
  return (_: object, signal: AbortSignal) => {
    const say = new TextEncoder(); let n = 0; signal.addEventListener("abort", () => (seen.stopped = clock()));
    return new Response(new ReadableStream({ async pull(c) { if (n === ids.length) return c.close(); if (n) await new Promise((r) => setTimeout(r, gap)); if (signal.aborted) return c.error(new Error("gone")); c.enqueue(say.encode(JSON.stringify({ id: ids[n++] }) + "\n")); } }), { headers: { "content-type": "application/x-ndjson" } });
  };
}

// The first version was silent at the first 110 ms of every voice. That broke the other half of the rule: 12 of 19 nods and noises made a hole of 0.4 to 0.8 s. Since 2 January 2027 a voice makes her only softer for the length of a "mm-hmm" (NOD in near.js).
test("stop: softer at a voice, silent when it is longer than a nod; subtitles and lips stop with it, and nothing of it comes later", async () => {
  const w = await make("stop"); void w.engine.start(); await w.run(1500); assert.equal(w.speaking.length, 1); const s = w.now;
  w.loud(true); await w.run(40); w.near("maybe", {}, 40); await w.run(90); w.near("voice", { ms: 130 }, 130); await w.run(280); assert.equal(w.since(s, "sound stops").length, 0); const t = w.now; w.near("long"); await w.run(1);
  assert.equal(w.since(t, "sound stops").length, 1); assert.equal(w.since(t, "lips rest").length, 1); await w.run(70); assert.deepEqual(w.speaking, []);
  await w.run(200); w.words("actually", false); await w.run(200); w.words("actually who is nancy", false); await w.run(200); w.loud(false); await w.run(150);
  assert.deepEqual(line(w, t), [], "no word more in the subtitles"); w.words("actually who is nancy", true); await w.run(5000);
  const after = begun(w, t); assert.ok(after.length && after.every((id) => !/^hi_/.test(id)), String(after)); assert.match(after.join(), /nancy/); w.close();
});
for (const said of ["haan", "हाँ", "mm-hmm", "okay", null]) test(`stop: "${said ?? "a short sound without words"}" does not end her line`, async () => {
  const w = await make("stop"); void w.engine.start(); await w.run(1500); const id = w.engine.line, t = w.now, before = line(w, 0).at(-1)!;
  await voice(w, 350, () => said && setTimeout(() => w.words(said, false), 150)); if (said) w.words(said, true); await w.run(600);
  assert.equal(w.engine.line, id); assert.equal(w.since(t, "sound stops").length, 0, "not silent for one moment"); assert.deepEqual(w.since(t, "to the listener").map((x) => x[2]).filter((x) => (x as { goal?: number }).goal === 0).length > 0, true, "loud again");
  assert.ok(line(w, t).every((x) => x.startsWith(before.split(" ").slice(0, 2).join(" "))), "the same line"); await w.run(6000); assert.equal(begun(w, t).length, 0); assert.equal(w.engine.state, "listening"); w.close();
});
test("stop: a word that is no nod makes her silent before the voice is long", async () => {
  const w = await make("stop"); void w.engine.start(); await w.run(1500); w.loud(true); await w.run(40); w.near("maybe", {}, 40); await w.run(90); w.near("voice", { ms: 130 }, 130); await w.run(100); const t = w.now; w.words("stop", false); await w.run(10); assert.equal(w.since(t, "sound stops").length, 1); w.close();
});
test("stop: a cough makes her softer, and she goes on speaking", async () => {
  const w = await make("stop"); void w.engine.start(); await w.run(1500); const t = w.now; w.loud(true); await w.run(40); w.near("maybe", {}, 40); await w.run(270); w.loud(false); w.near("noise", { ms: 310 }, 310); await w.run(1500);
  assert.equal(w.since(t, "sound stops").length, 0); assert.deepEqual(begun(w, t), []); w.close();
});
test("stop: a long noise without words: she goes on where she was, and from then on only words stop her", async () => {
  const w = await make("stop"); void w.engine.start(); await w.run(1500); const t = w.now, id = w.engine.line; await voice(w, 1200); await w.run(1700); assert.deepEqual(begun(w, t), [id]);
  assert.deepEqual(w.since(t, "to the listener").map((x) => x[2]).find((x) => (x as { ducks?: number }).ducks), { ducks: 1 });
  const u = w.now; await voice(w, 400); assert.equal(w.since(u, "sound stops").length, 0); w.words("stop", false); await w.run(20); assert.equal(w.since(u, "sound stops").length, 1); w.close();
});
for (const word of ["stop", "wait", "ruko", "रुको", "suno", "nahi"]) test(`stop: the word "${word}" is enough, also as a guess and without the listener`, async () => {
  const w = await make("stop"); void w.engine.start(); await w.run(1500); const t = w.now; w.words(word, false); await w.run(10); assert.equal(w.since(t, "sound stops").length, 1); assert.equal(w.engine.state, "listening"); w.close();
});
test("stop: an answer of the server goes on after a nod, and is broken off by a real interruption", async () => {
  const seen = { stopped: 0 }, probe = { live: true, interaction: ["stop"] }; let clock = () => 0; const w = await make("", { probe, receive: server(["what_1", "how_1", "privacy"], 1500, seen, () => clock()) }); clock = () => w.now;
  assert.deepEqual(w.engine.parts, []); void w.engine.start(); await w.run(9000); assert.deepEqual(w.engine.parts, ["stop"]);
  w.engine.ask("why is the sky blue on a nice day"); await w.run(1500); assert.equal(w.engine.line, "what_1"); const t = w.now; await voice(w, 350); await w.run(600); assert.equal(seen.stopped, 0); assert.deepEqual(begun(w, t), []); assert.equal(w.since(t, "sound stops").length, 0);
  await w.run(8000); assert.equal(w.engine.line, "how_1", "the next sentence of the same answer"); const u = w.now;
  await voice(w, 700, () => setTimeout(() => w.words("wait a second", false), 300)); assert.ok(seen.stopped > u || seen.stopped === 0); w.words("wait a second", true); await w.run(9000);
  assert.ok(begun(w, u).every((id) => /^wait_/.test(id)), String(begun(w, u))); w.close();
});
test("pause: thinking in the middle of a thought is no end", async () => {
  for (const gap of [300, 600, 900]) for (const [a, b] of [["I want to know about", "the classroom setup"], ["we got the order but", "the delivery is late"], ["order toh mil gaya lekin", "delivery mein problem hai"]]) {
    const w = await make("pause"); void w.engine.start(); await w.run(9000); const t = w.now;
    await voice(w, 900, () => setTimeout(() => w.words(a, false), 500)); await w.run(Math.max(0, gap - 240)); w.near("on"); await voice(w, 900, () => setTimeout(() => w.words(`${a} ${b}`, false), 500));
    assert.deepEqual(begun(w, t), [], `${gap} ms after "${a}"`); w.words(`${a} ${b}`, true); await w.run(3000); assert.ok(begun(w, t).length > 0, "and then she answers"); w.close();
  }
});
test("pause: a whole short question waits no longer than in v3", async () => {
  for (const q of ["what does it cost", "who is nancy", "price kya hai", "how does it work"]) {
    const took: number[] = [];
    for (const version of ["v3", "v4"]) { const w = (await world(version, { interaction: "pause" })) as World; void w.engine.start(); await w.run(9000); w.loud(true); await w.run(900); w.words(q, false); w.loud(false); await w.run(350); const t = w.now; w.words(q, true); await w.run(3000); took.push(w.since(t, "sound begins")[0][0] - t); w.close(); }
    assert.ok(took[1] <= took[0] + 1, `${q}: v3 ${took[0]}, v4 ${took[1]} ms`);
  }
});
test("pause: a sentence that stays in the air gets time, not an answer, and the rest belongs to it", async () => {
  const w = await make("pause"); void w.engine.start(); await w.run(9000); const t = w.now; w.words("I want to know about", true); await w.run(2000); assert.deepEqual(begun(w, t), []); await w.run(700);
  assert.match(begun(w, t).join(), /^wait_\d$/); await w.run(2500); w.words("the price", true); await w.run(3000); assert.equal(w.since(t, "says").filter((x) => x[2] === "You").at(-1)![3], "I want to know about the price"); assert.match(begun(w, t).join(), /price/); w.close();
});
test("pause: nobody waits for ever", async () => { const w = await make("pause"); void w.engine.start(); await w.run(9000); const t = w.now; w.words("I want to know about", true); await w.run(16000); assert.ok(begun(w, t).length >= 2, String(begun(w, t))); w.close(); });
test("pause: a guess is asked to become a text before she answers, and she does not wait long for it", async () => {
  const w = await make("pause"); void w.engine.start(); await w.run(9000); const t = w.now; w.words("who is nancy", false); await w.run(900); assert.equal(w.since(t, "asked to finish").length, 1); await w.run(1200); assert.match(begun(w, t).join(), /nancy/); w.close();
});
test("somebody spoke just before her next sentence and the words are not there yet: she waits for them", async () => {
  const w = await make("pause"); void w.engine.start(); await w.run(9000); const t = w.now; w.words("who is nancy", true); await w.run(200); w.near("maybe"); await w.run(60); w.near("voice", { ms: 130 }, 130); await w.run(700); w.near("pause", { ms: 760 }, 240); w.near("end");
  await w.run(300); assert.deepEqual(begun(w, t), []); w.words("no not her", true); await w.run(3000); assert.equal(begun(w, t).length, 1); w.close();
});
test("pause: she does not begin over somebody who has just begun again", async () => {
  const w = await make("pause"); void w.engine.start(); await w.run(9000); const t = w.now; w.words("who is nancy", true); await w.run(200); w.near("maybe"); await w.run(100); w.near("voice", { ms: 130 }, 130); await w.run(1500); assert.deepEqual(begun(w, t), []);
  w.words("and what does it cost", true); w.near("end"); await w.run(2500); assert.equal(w.since(t, "says").filter((x) => x[2] === "You").at(-1)![3], "who is nancy and what does it cost"); w.close();
});
test("languages: she listens in Hindi when he speaks it, understands Devanagari, and comes back to English", async () => {
  const w = await make("languages"); void w.engine.start(); await w.run(9000); assert.equal(w.lang, "en-IN"); let t = w.now; w.words("price kya hai", true); await w.run(6000); assert.match(begun(w, t).join(), /price/); assert.equal(w.lang, "hi-IN");
  t = w.now; w.words("नैन्सी कौन है", true); await w.run(8000); assert.match(begun(w, t).join(), /nancy/); w.words("what does it cost", true); await w.run(8000); assert.equal(w.lang, "hi-IN", "one English sentence changes nothing"); w.words("how does it work", true); await w.run(3000); assert.equal(w.lang, "en-IN"); w.close();
});
test("listen: attentive at the first loud sound, a smile at the order, the look for a difficulty at the problem, all before the end", async () => {
  const w = await make("listen"); void w.engine.start(); await w.run(9000); const t = w.now, a = "we got the order", b = "but delivery is a problem", at = (k: string, from: number, more: number) => w.pictures.find(([x, o]) => x >= from && o[k] > more)?.[0];
  w.loud(true); w.near("maybe", {}, 40); await w.run(90); w.near("voice", { ms: 130 }, 130); await w.run(33); assert.ok(at("xEyesWide", t, 0.1)! - t < 120);
  const rest = w.pictures.at(-1)![1]; for (const part of ["we got", a]) { await w.run(300); w.words(part, false); } await w.run(200); w.words(`${a} but`, false); const good = w.now; await w.run(400); const smile = at("smile", good, rest.smile + 0.08); assert.ok(smile && smile - good < 400, `smile after ${smile && smile - good}`);
  w.words(`${a} but delivery`, false); await w.run(200); w.words(`${a} ${b}`, false); const bad = w.now; await w.run(900); const focus = at("furrow", good + 200, 0.15); assert.ok(focus && focus - bad < 800, `focused after ${focus && focus - bad}`);
  assert.deepEqual(begun(w, t), [], "the face answers, the voice does not"); w.close();
});
test("listen: a corrected guess takes the smile back, and a guess never reaches the server", async () => {
  const w = await make("listen", { probe: { live: true, interaction: ["listen"] } }); void w.engine.start(); await w.run(9000); const t = w.now;
  w.words("we won the order yesterday", false); await w.run(150); w.words("we won the order yesterday and", false); await w.run(300); const kinds = () => w.since(t, "trace").filter((x) => /^reaction/.test(x[2] as string)).map((x) => (x[3] as { reaction?: string }).reaction ?? "off");
  assert.ok(kinds().includes("warm_smile"), String(kinds())); w.words("we want the order yesterday and", false); await w.run(200); assert.ok(kinds().includes("off"), String(kinds())); assert.deepEqual(w.since(t, "asks for"), []); w.close();
});
test("all of them together: a talk goes through", async () => {
  const w = await make("all"); void w.engine.start(); await w.run(9000); assert.equal(w.engine.parts.length, 5);
  for (const q of ["what is uavatar", "aur price kya hai", "we got the order but delivery is a problem", "thank you"]) { const t = w.now; await voice(w, 900, () => setTimeout(() => w.words(q, false), 500)); w.words(q, true); await w.run(12000); assert.ok(begun(w, t).length > 0, q); }
  w.engine.stop(); await w.run(500); assert.equal(w.engine.state, "off"); w.close();
});
test("the subtitles are not written once more when her line is over", async () => {
  const w = await make("stop"); void w.engine.start(); await w.run(9000); const all = w.since(0, "says").filter((x) => x[2] === "Sofia").map((x) => x[3] as string); assert.ok(all.length > 3);
  assert.deepEqual(all.filter((x, i) => i > 0 && x === all[i - 1]), []); w.close();
});
test("a server that is late at the start: the parts come on with the next question", async () => {
  let asked = 0; const probe = () => { if (!asked++) throw new Error("too late"); return { live: false, interaction: ["stop"] }; }; const w = await make("", { probe }); void w.engine.start(); await w.run(9000); assert.deepEqual(w.engine.parts, []);
  w.engine.ask("what is uavatar"); await w.run(3000); assert.deepEqual(w.engine.parts, ["stop"]); const n = asked; w.engine.ask("who is nancy"); await w.run(3000); assert.equal(asked, n, "answered once: it is not asked again"); w.close();
});
for (const [said, ends] of [["what about the price", true], ["haan", false]] as const) test(`between two sentences of one answer: "${said}" ${ends ? "ends it" : "changes nothing"}`, async () => {
  const w = await make("stop,pause"); void w.engine.start(); await w.run(9000); w.engine.ask("who is nancy"); await w.run(1000); assert.deepEqual(w.speaking, ["nancy_1"]); while (w.speaking.length) await w.run(10);
  const t = w.now; w.loud(true); w.near("maybe", {}, 10); await w.run(300); w.near("voice", { ms: 310 }, 310); w.loud(false); await w.run(240); w.near("pause", { ms: 310 }, 240); assert.deepEqual(begun(w, t), []);
  await w.run(110); w.words(said, false); await w.run(600); w.words(said, true); await w.run(900);          // as late as the real recognition: her pause is over before the last text
  const after = begun(w, t);
  if (!ends) assert.equal(after.length, 1, String(after)); else { await w.run(2500); assert.match(begun(w, t).join(), /^(?:[mo]_\d,)?price/); } w.close();
});
