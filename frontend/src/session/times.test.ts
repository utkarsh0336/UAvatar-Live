import assert from "node:assert/strict";
import { test } from "node:test";
import { Times, share, type Measured } from "./times.ts";

/** A page with known delays: the microphone began at 1000 ms, each piece needs 3 ms or more to the page, a picture is on the screen 16 ms after it was drawn. */
const desk = () => {
  const d = { now: 1000, sent: [] as Measured[], later: [] as [number, () => void][] };
  const times = new Times((m) => d.sent.push(m), () => d.now, (then) => d.later.push([d.now + 16, then]));
  let n = 0;
  const go = (to: number) => {
    for (; ; ) {
      const piece = 1000 + (n + 1) * 20 + 3 + ((n * 7) % 11), picture = Math.min(Infinity, ...d.later.map(([at]) => at)), at = Math.min(piece, picture);
      if (at > to) break;
      d.now = at;
      if (at === picture) d.later.splice(d.later.findIndex(([t]) => t === at), 1)[0][1]();
      else times.mic(320 * ++n);
    }
    d.now = to;
  };
  return Object.assign(d, { times, go });
};

test("the clock of the microphone: right within 4 ms although the pieces come unevenly", () => {
  const d = desk();
  d.go(3000);
  assert.ok(Math.abs(d.times.spoken(16000) - 2000) <= 4, String(d.times.spoken(16000)));
});

test("known delays come out as they were put in: 140 ms to the attentive face, 420 ms to a reaction, 90 ms to the end of the sound, 55 ms more for the lips", () => {
  const d = desk();
  d.go(4000);
  d.times.onset((4000 - 1000 - 30) * 16); // spoken at 3970
  d.go(4110 - 16);
  d.times.seen("attentive");
  d.go(4300);
  d.times.line(2);
  d.times.reaction({ line: 2, turn_id: 5, clause_id: 0, rev: 1, reaction: "warm_smile", offset_samples: (4200 - 1000) * 16 });
  d.times.reaction({ line: 2, turn_id: 5, clause_id: 1, rev: 2, reaction: "nod", offset_samples: (4250 - 1000) * 16 });
  d.go(4620 - 16);
  d.times.seen("2/0/warm_smile");
  d.go(5000);
  const ctx = { currentTime: 9, getOutputTimestamp: () => ({ contextTime: 8.9, performanceTime: 5000 }) }; // what is written at 9.0 is heard 100 ms later
  d.times.stopped(4, d.times.heard(8.99, ctx), 100);
  d.go(5145 - 16);
  d.times.lipsGone();
  d.go(5300);
  d.times.flush();
  const [m] = d.sent, near = (a: number | null, b: number) => assert.ok(a !== null && Math.abs(a - b) <= 4, `${a}, not ${b}`);
  near(m.attentive_ms! - m.onset_ms!, 140);
  near(m.reactions[0].drawn_ms! - m.reactions[0].due_ms, 420);
  assert.equal(m.reactions[1].drawn_ms, null, "what was never seen has no time");
  near(m.last_sound_ms!, 5090);
  near(m.last_lips_ms! - m.last_sound_ms!, 55);
  assert.deepEqual([m.line, m.turn_id, m.over_ms], [2, 4, null]);
});

test("a noise leaves no record; a new beginning closes the one before; late pictures are counted, a hidden page is not", () => {
  const d = desk();
  d.go(3000);
  d.times.onset(30000);
  d.times.nothing();
  d.times.flush();
  assert.equal(d.sent.length, 0);
  d.times.onset(31000);
  for (let i = 0; i < 40; i++) d.go(d.now + (i === 20 ? 90 : i === 30 ? 2000 : 33)), d.times.picture();
  d.times.line(1);
  d.times.onset(70000);
  assert.equal(d.sent.length, 1);
  assert.deepEqual([d.sent[0].pictures!.late, d.sent[0].pictures!.p50_ms], [1, 33]);
});

test("p50 and p95", () => {
  const v = Array.from({ length: 20 }, (_, i) => i + 1);
  assert.deepEqual([share(v, 0.5), share(v, 0.95), share([7], 0.95)], [10, 19, 7]);
});
