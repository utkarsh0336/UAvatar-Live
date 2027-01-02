// The three modules on the first page: Sofia shows them and says what is true of them. The one thing in v4 that does not wait for SOFIA_INTERACTION.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
// @ts-expect-error a plain script
import { world } from "../../scripts/sofia/world.mjs";
// @ts-expect-error a plain script
import { MORE, ofModules } from "../../public/assets/sofia/v4/more.js";
// @ts-expect-error a plain script
import { clean } from "../../public/assets/sofia/v3/brain.js";

type Note = [number, string, ...unknown[]];
type World = { run(ms: number): Promise<void>; since(t: number, what?: string): Note[]; close(): void; engine: { start(): Promise<void>; ask(q: string): void }; now: number };
const says = (q: string) => (ofModules(clean(q)) as { play: string[] } | null)?.play[0] ?? null;

test("which question gets which line", () => {
  for (const q of ["show me the modules", "where are the modules?", "can you show me the three modules please", "open the training module", "go to the modules"]) assert.equal(says(q), "modules", q);
  for (const q of ["what modules are there?", "which modules do you have", "how many modules are there", "tell me about the modules", "what are the modules"]) assert.equal(says(q), "modules_1", q);
  for (const q of ["does the training module have lessons", "are there lessons in the training module"]) assert.equal(says(q), "modules_2", q);
  for (const q of ["which modules does Norvelo have", "which modules are in the payroll software", "show me the features", "what is uavatar", "modules", "what does a teacher teach"]) assert.equal(says(q), null, q);
});
test("the page shows them, and she says it", async () => {
  const w = (await world("v4", {})) as World; void w.engine.start(); await w.run(9000); let t = w.now; w.engine.ask("show me the modules"); await w.run(5000); assert.deepEqual(w.since(t, "shows").map((x) => x[2]), ["modules"]); assert.deepEqual(w.since(t, "sound begins").map((x) => x[2]), ["modules"]);
  t = w.now; w.engine.ask("what modules are there?"); await w.run(9000); assert.deepEqual(w.since(t, "sound begins").map((x) => x[2]), ["modules_1"]); assert.deepEqual(w.since(t, "shows"), []); assert.equal(w.since(t, "says").at(-1)![3], MORE.modules_1); w.close();
});
test("each recorded line has the times of its words and a movement as long as it", () => {
  for (const [id, text] of Object.entries(MORE as Record<string, string>)) {
    const { seconds, track, motion } = JSON.parse(readFileSync(new URL(`../../public/assets/sofia/v4/v/${id}.json`, import.meta.url), "utf8")) as { seconds: number; track: { words: { text: string; end: number }[] }; motion: { fps: number; yaw: number[] } };
    assert.deepEqual(track.words.map((w) => w.text), text.toLowerCase().match(/[a-z]+(?:'[a-z]+)*/g), id); assert.ok(track.words.at(-1)!.end <= seconds + 0.04, id); assert.ok(Math.abs(motion.yaw.length / motion.fps - seconds) < 0.12, id);
  }
});
