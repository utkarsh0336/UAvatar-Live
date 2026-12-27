/** The tone of the room and the soft end, without a browser (part of teacher.test.ts). */
import assert from "node:assert/strict";
import { test } from "node:test";
import { FADE, fadeOut, roomTone } from "./room.ts";

test("the room is never without a sound, far below his voice, and has no seam", () => {
  const rate = 16000, tone = roomTone(4, rate), twice = [...tone, ...tone].map((x) => Math.trunc(x * 32767));
  for (let i = 0; i + 320 <= twice.length; i += 320) assert.ok(twice.slice(i, i + 320).some((x) => x !== 0), "20 ms without any sound");
  const loud = 20 * Math.log10(Math.sqrt(tone.reduce((s, x) => s + x * x, 0) / tone.length));
  assert.ok(Math.abs(loud + 58) < 0.5, `${loud} dB`);
  let steps = 0;
  for (let i = 1; i < tone.length; i++) steps += (tone[i] - tone[i - 1]) ** 2;
  assert.ok(Math.abs(tone[0] - tone[tone.length - 1]) < 6 * Math.sqrt(steps / tone.length), "no seam");
});

test("interrupted he becomes silent softly, within a quarter of a second after the student began", (t) => {
  assert.ok(FADE >= 60 && FADE <= 100 && FADE + 100 < 250);
  const heard: number[] = [];
  const voice = { set volume(v: number) { heard.push(v); }, get volume() { return heard.at(-1) ?? 1; } };
  t.mock.timers.enable({ apis: ["setTimeout"] }); // a clock of its own: a busy computer must not make this red
  let now = 0, silent = 0;
  fadeOut(voice, () => { silent = now; }, () => now);
  while (!silent && now < 1000) { now += 8; t.mock.timers.tick(8); }
  assert.ok(silent >= FADE && silent <= FADE + 8, `silent after ${silent} ms`);
  assert.ok(heard.length >= 3 && heard[0] > 0.9, "it begins where his voice was");
  assert.ok(heard.every((v, i) => !i || v <= heard[i - 1]), "only softer");
});
