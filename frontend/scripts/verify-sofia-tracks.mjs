// Run from frontend with node scripts/verify-sofia-tracks.mjs. No server required.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { spoken, letters } from "../public/assets/sofia/v3/face.js";
import { LINES } from "../public/assets/sofia/v3/lines.js";
import { MotionPlayer } from "../public/assets/sofia/v3/apply_motion.js";
const read = file => JSON.parse(readFileSync(new URL("../public/assets/sofia/v3/" + file, import.meta.url)));
const idle = read("idle.json");
assert.equal(idle.yaw.length, idle.fps * 60);
let now = 0;
const viewer = { addLayer() {}, setFigure(f) { assert.ok(Object.values(f).every(Number.isFinite)); } };
const player = new MotionPlayer(viewer, idle, null, () => now);
now = .7;
player.frame();
assert.deepEqual(Object.values(player.figure).map(Math.abs), [0, .135, 1, 0]);
for (const id of Object.keys(LINES)) {
  const { track, motion, seconds, audioSha256 } = read("v/" + id + ".json");
  const clip = readFileSync(new URL("../public/assets/sofia/v3/v/" + id + ".mp3", import.meta.url));
  assert.equal(audioSha256, createHash("sha256").update(clip).digest("hex"), id + ": regenerate the timing file");
  assert.ok(seconds > 0 && track.words.at(-1).end <= seconds + .04, id + ": speech outside clip");
  assert.ok(Math.abs(motion.yaw.length / motion.fps - seconds) < .12, id + ": motion length");
  const { text } = spoken(id);
  const times = letters(text, track.words);
  assert.equal(times.length, text.length, id);
  assert.deepEqual(track.words.map(w => w.text), text.toLowerCase().replaceAll("’", "'").match(/[a-z]+(?:'[a-z]+)*/g), id);
  assert.ok(times.every(([a,b],i) => a <= b && (!i || times[i-1][1] <= a + 1e-6)), id);
  assert.ok(track.phones.length && track.phones.every(p => p.end >= p.start && p.start >= 0), id);
  assert.equal(motion.fps, 25);
  for (const key of Object.keys(idle).filter(k => k !== "fps")) {
    assert.equal(motion[key].length, motion.yaw.length, id + " " + key);
    assert.ok(motion[key].every(Number.isFinite));
  }
  // Seek halfway into the recording, then cut. Both transitions preserve the previous pose.
  const before = player.frame(), offset = motion.yaw.length / motion.fps / 2;
  player.play(motion, () => offset);
  assert.ok(Math.abs(player.frame().yawDeg - before.yawDeg) < 1e-6);
  now += .6;
  const speaking = player.frame();
  assert.ok(Math.abs(speaking.pitchDeg - player.sample(motion, offset).pitch) < 1e-6);
  player.rest();
  assert.ok(Math.abs(player.frame().pitchDeg - speaking.pitchDeg) < 1e-6);
  now += .25;
}
console.log("PASS", Object.keys(LINES).length, "recordings, alignment, resumption, handovers and one minute of listening");
