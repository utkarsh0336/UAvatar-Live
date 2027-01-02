// Without SOFIA_INTERACTION the engine in v4 does what the one in v3 does: the same requests, sounds, words, subtitles and movements at the same moments.
import assert from "node:assert/strict";
import test from "node:test";
// @ts-expect-error a plain script
import { world } from "../../scripts/sofia/world.mjs";

type World = { run(ms: number): Promise<void>; words(text: string, final: boolean): void; loud(on: boolean): void; near(e: string, more?: object): void; engine: Record<string, (...a: unknown[]) => unknown>; diary: unknown[][]; pictures: [number, Record<string, number>][]; node: unknown; close(): void };

async function talk(w: World) {
  const { engine } = w;
  void engine.start(); await w.run(3000);
  w.loud(true); await w.run(300); w.loud(false); await w.run(1200);                                             // a cough while she speaks
  w.loud(true); await w.run(200); w.words("mm-hmm", false); await w.run(200); w.loud(false); w.words("mm-hmm", true); await w.run(900);
  w.loud(true); await w.run(1100); w.loud(false); await w.run(2500);                                             // a noise as long as a voice: she stops, and goes on
  for (const t of ["what", "what does", "what does it cost"]) { w.loud(true); await w.run(250); w.words(t, false); }
  w.loud(false); await w.run(500); w.words("what does it cost", true); await w.run(2500);
  w.loud(true); await w.run(200); w.words("wait", false); await w.run(300); w.loud(false); await w.run(2200); w.words("wait", true); await w.run(3000);
  w.words("go on", true); await w.run(3000);
  w.loud(true); w.words("no stop who is nancy", false); await w.run(400); w.loud(false); await w.run(900); w.words("no stop who is Nancy", true); await w.run(4000);
  engine.ask("show me the features"); await w.run(5000); engine.interrupt(); await w.run(500);
  w.words("price kya hai", true); await w.run(3000); w.words("रुको", true); await w.run(3000);
  engine.stop(); await w.run(1000); void engine.start(); await w.run(2500); engine.stop(); await w.run(300);
}
async function told(version: string, more = {}) {
  const w = (await world(version, more)) as World; await talk(w); const all = { diary: w.diary, pictures: w.pictures, node: w.node }; w.close(); return all;
}

test("off: every request, sound, subtitle and movement as in v3", async () => {
  const old = await told("v3"), off = await told("v4"), empty = await told("v4", { probe: { live: false, interaction: [] }, interaction: "listen" });
  assert.ok(old.diary.length > 200 && old.pictures.length > 1000, "the story is long enough to show a difference");
  for (const now of [off, empty]) { assert.deepEqual(now.diary, old.diary); assert.deepEqual(now.pictures, old.pictures); assert.equal(now.node, null); }
});
test("the comparison is no blind one: with a part switched on the diary is another", async () => {
  const old = await told("v3"), on = await told("v4", { interaction: "all" }); assert.notDeepEqual(on.diary, old.diary); assert.notDeepEqual(on.pictures, old.pictures);
});
