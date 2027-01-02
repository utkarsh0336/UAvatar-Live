/** What the page does in the first fifth of a second of a sound while he speaks (L05, L06). The sounds are made here: a voice is a pitch with the tones of a vowel, noises have none. */
import assert from "node:assert/strict";
import { test } from "node:test";
import { Ear, type Heard } from "./hearing.ts";

const RATE = 16000;
let seed = 7;
const chance = () => (seed = (seed * 16807) % 2147483647) / 2147483647 * 2 - 1;
type Sound = (t: number) => number;
/** Pulses of the voice, each one ringing in the tones of the vowel: the way a throat and a mouth do it. */
const vowel = (pitch: number, tones: number[], loud = 0.25): Sound => (t) => {
  const since = t % (1 / pitch);
  return loud * tones.reduce((sum, f, i) => sum + Math.sin(2 * Math.PI * f * since) * Math.exp(-since * 220) / (i + 1), 0);
};
const s: Sound = () => 0.05 * chance();
const pieces = (sound: Sound, seconds: number, room = 0.0015) => Array.from({ length: Math.round(seconds * 50) }, (_, k) =>
  Int16Array.from({ length: 320 }, (_, i) => 32767 * Math.max(-1, Math.min(1, sound(k / 50 + i / RATE) + room * chance()))));
const nothing: Sound = () => 0;
/** After how many milliseconds of the sound each thing happened. */
const listens = (ear: Ear, sound: Sound, seconds: number, he = true) => {
  const out: Partial<Record<Exclude<Heard, "">, number>> = {};
  pieces(nothing, 0.5).forEach((p) => ear.piece(p, he));
  pieces(sound, seconds).forEach((p, i) => {
    const heard = ear.piece(p, he);
    if (heard) out[heard] ??= (i + 1) * 20;
  });
  return out;
};

test("a voice: softer after 60 ms, silent well within 200 ms, deep and high, open and closed mouths", () => {
  for (const pitch of [95, 130, 180, 230, 290]) for (const tones of [[700, 1200, 2500], [300, 870, 2200], [280, 1000, 2100], [500, 1800, 2500]]) {
    const got = listens(new Ear(), vowel(pitch, tones), 0.4);
    assert.equal(got.soft, 60, `${pitch} ${tones}`);
    assert.ok(got.silent && got.silent <= 140, `${pitch} ${tones}: ${got.silent}`);
  }
});

test("\"stop\" begins with an s, which has no pitch: softer at once, silent with the vowel", () => {
  const o = vowel(120, [550, 900, 2400]);
  const got = listens(new Ear(), (t) => (t < 0.1 ? s(t) : t < 0.14 ? 0 : o(t)), 0.5);
  assert.equal(got.soft, 60);
  assert.ok(got.silent && got.silent <= 220, String(got.silent));
});

test("noises make him softer at the most, never silent", () => {
  const noises: Record<string, [Sound, number]> = {
    click: [(t) => 0.4 * chance() * Math.exp(-t / 0.008), 0.3],
    chair: [(t) => 0.3 * chance() * (0.6 + 0.4 * Math.sin(2 * Math.PI * 27 * t)), 0.5],
    cough: [(t) => 0.4 * chance() * Math.exp(-t / 0.09), 0.4],
    door: [(t) => 0.5 * Math.sin(2 * Math.PI * 82 * t) * Math.exp(-t / 0.07) + 0.02 * chance(), 0.4],
    fan: [(t) => 0.06 * chance() * Math.min(1, t * 4), 2],
  };
  for (const [name, [sound, seconds]] of Object.entries(noises)) assert.equal(listens(new Ear(), sound, seconds).silent, undefined, name);
});

test("another student far away is not the one who talks to him", () => {
  const ear = new Ear(), near = vowel(140, [700, 1200, 2500], 0.3), far = vowel(210, [600, 1500, 2600], 0.03);
  assert.ok(listens(new Ear(), far, 0.5).silent, "alone it would be a voice");
  listens(ear, near, 1.5, false);
  ear.again();
  assert.equal(listens(ear, far, 0.6).silent, undefined, "softer than a fifth of the voice that he knows");
  ear.again();
  assert.ok(listens(ear, near, 0.5).silent);
});

test("his own voice from the loudspeaker: once softer, then never again, and a student still stops him", () => {
  const ear = new Ear(), own = vowel(110, [650, 1100, 2400], 0.045);
  const comes: number[] = [1, 1, 1, 1, 1]; // the loudspeaker and the way back need 100 ms
  let soft = 0, silent = 0, quiet = 0, loudness = 1;
  const talk = (seconds: number, student: Sound = nothing) => {
    soft = silent = 0;
    for (let i = 0; i < seconds * 50; i++) {
      comes.push(loudness);
      const heard = ear.piece(pieces((t) => comes.at(-5)! * own(i / 50 + t) + student(i / 50 + t), 0.02)[0], true);
      if (heard === "soft") [soft, loudness] = [soft + 1, 0.3];
      if (heard === "silent") [silent, loudness] = [(i + 1) * 20, 0];
      quiet = loudness < 1 && ear.level < 0.01 ? quiet + 1 : 0;
      if (quiet > 12) { // the service: nobody
        ear.nobody();
        [loudness, quiet] = [1, 0];
      }
    }
  };
  pieces(nothing, 0.5).forEach((p) => ear.piece(p, true));
  talk(6);
  assert.equal(soft, 1, "he hears himself once, and learns it");
  talk(0.5, vowel(190, [800, 1300, 2600], 0.3));
  assert.ok(silent && silent <= 160, String(silent));
});

test("while nobody speaks, the first 40 ms of a voice are enough for an attentive face, and the next word is no new beginning", () => {
  const ear = new Ear(), got = listens(ear, vowel(150, [700, 1200, 2500]), 0.3, false);
  assert.equal(got.attentive, 40);
  assert.equal(got.soft, undefined);
  const more: Heard[] = [...pieces(nothing, 0.1), ...pieces(vowel(150, [500, 1700, 2500]), 0.3)].map((p) => ear.piece(p, false));
  assert.ok(more.filter(Boolean).length <= 1);
});
