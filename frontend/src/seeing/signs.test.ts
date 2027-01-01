import assert from "node:assert/strict";
import { test } from "node:test";
import { turned, type Point } from "./faces.ts";
import { chosen, KNOWN, moves } from "./moves.ts";
import { NAMES, Pace, Watcher, type Look, type Name } from "./signs.ts";

/** Five points of a head of cardboard: eyes 95 apart, mouth 100 below, the nose 62 in front of them; turned by so many degrees. */
const five = (side: number, down = 0): Point[] => {
  const [a, b] = [side, down].map((d) => (d * Math.PI) / 180);
  return [[-47, -52, 0], [47, -52, 0], [0, 0, 62], [-30, 48, 0], [30, 48, 0]].map(([x, y, z]) => {
    const across = x * Math.cos(a) + z * Math.sin(a), deep = -x * Math.sin(a) + z * Math.cos(a);
    return { x: 300 + across, y: 300 + y * Math.cos(b) + deep * Math.sin(b) };
  });
};

test("where a head is turned to comes from five points and from nothing else", () => {
  for (const side of [-40, -20, 0, 20, 40]) assert.ok(Math.abs(turned(five(side)).side - side) < 4, `${side}: ${turned(five(side)).side}`);
  for (const side of [-70, 70]) assert.ok(Math.sign(side) * turned(five(side)).side > 55, "a profile is far to the side, although the nose says little there");
  assert.ok(turned(five(0, 25)).down > 12 && Math.abs(turned(five(0, 25)).side) < 1);
  assert.ok(Math.abs(turned(five(0)).tilt) < 1);
});

const PERSON = { what: "person", x: 200, y: 100, w: 300, h: 400, sure: 0.8 } as const, PHONE = { what: "phone", x: 260, y: 380, w: 40, h: 70, sure: 0.6 } as const;
/** A little film: what is seen in each third of a second; gives the signs at its end and everything that was said on the way. */
function film(w: Watcher, from: number, seconds: number, look: (s: number) => Omit<Look, "at">) {
  const said = new Set<Name>();
  let now: Name[] = [], at = from;
  for (; at < from + seconds * 1000; at += 333) for (const n of (now = w.look({ at, ...look((at - from) / 1000) }).map((s) => s.name))) said.add(n);
  return { now, said, at };
}
const head = (side: number, down = 4, size = 120, more = {}): Omit<Look, "at"> => ({ faces: 1, head: { side, down, tilt: 0, size, x: 350, y: 200, ...more }, things: [PERSON] });
const gone: Omit<Look, "at"> = { faces: 0, things: [] };

test("somebody sits there and looks at the screen; more is not said", () => {
  assert.deepEqual(film(new Watcher(), 1000, 20, (s) => head(Math.sin(s) * 3, 4 + Math.cos(s * 1.3) * 2)).said, new Set(["here", "screen"]));
});

test("looking away stays looking away, however long it lasts, and ends with the look back", () => {
  const w = new Watcher();
  const a = film(w, 1000, 15, () => head(2)), b = film(w, a.at, 90, () => head(48));
  assert.ok(b.now.includes("away") && !b.now.includes("screen"), "the usual direction does not follow somebody who looks out of the window");
  assert.ok(!film(w, b.at, 3, () => head(2)).now.includes("away"));
});

test("down is not away, and a head of five points that is only a little aside is neither", () => {
  const w = new Watcher(), a = film(w, 1000, 12, () => head(0)), b = film(w, a.at, 6, () => head(4, 30));
  assert.ok(b.now.includes("down") && !b.said.has("away"));
  const five = new Watcher(), c = film(five, 1000, 12, () => head(0, 0, 120, { rough: true })), d = film(five, c.at, 6, () => head(32, 2, 120, { rough: true }));
  assert.ok(!d.said.has("away"), "the rough way needs more before it says that somebody looks away");
});

test("whoever leaves is gone after three seconds, not after one picture, and a body without a face is not gone", () => {
  const w = new Watcher(), a = film(w, 1000, 10, () => head(0));
  const b = film(w, a.at, 2, () => gone);
  assert.ok(!b.said.has("gone"));
  const c = film(w, b.at, 5, () => gone);
  assert.deepEqual(c.now, ["gone"], "and then nothing else is said");
  assert.ok(film(w, c.at, 2, () => head(0)).now.includes("here"));
  const hidden = film(w, c.at + 3000, 8, () => ({ faces: 0, things: [PERSON] }));
  assert.ok(!hidden.said.has("gone") && !hidden.now.includes("screen"), "the head is hidden: nobody knows where it looks");
});

test("a nod, a shaken head, and a slow look round that is neither", () => {
  const w = new Watcher(), a = film(w, 1000, 10, () => head(0));
  const nod = film(w, a.at, 2.6, (s) => head(0, 4 + 12 * Math.sin(s * 5)));
  assert.ok(nod.said.has("nod") && !nod.said.has("shake"));
  const calm = film(w, nod.at, 6, () => head(0)), shake = film(w, calm.at, 2.6, (s) => head(16 * Math.sin(s * 5)));
  assert.ok(shake.said.has("shake") && !shake.said.has("nod"));
  const round = film(w, film(w, shake.at, 6, () => head(0)).at, 8, (s) => head(20 * Math.sin(s * 0.7)));
  assert.ok(!round.said.has("shake") && !round.said.has("nod"));
});

test("a phone needs more than one picture, and a cup on the table is not a drink", () => {
  const w = new Watcher(), a = film(w, 1000, 5, (s) => ({ ...head(0), things: s > 2 && s < 2.3 ? [PERSON, PHONE] : [PERSON] }));
  assert.ok(!a.said.has("phone"));
  assert.ok(film(w, a.at, 3, () => ({ ...head(0), things: [PERSON, PHONE] })).now.includes("phone"));
  const cup = (y: number) => ({ what: "cup", x: 330, y, w: 50, h: 60, sure: 0.6 }) as const;
  assert.ok(!film(new Watcher(), 1000, 4, () => ({ ...head(0), things: [PERSON, cup(420)] })).said.has("drink"));
  assert.ok(film(new Watcher(), 1000, 4, () => ({ ...head(0), things: [PERSON, cup(200)] })).said.has("drink"));
});

test("two people are two people, one body that is framed twice is one", () => {
  const other = { ...PERSON, x: 620 };
  assert.ok(film(new Watcher(), 1000, 4, () => ({ ...head(0), things: [PERSON, other] })).now.includes("several"));
  assert.ok(!film(new Watcher(), 1000, 4, () => ({ ...head(0), things: [PERSON, { ...PERSON, x: 180, w: 340 }] })).said.has("several"));
});

test("a raised hand counts while the face is seen from the front, and a moving one is a wave", () => {
  const up = (x: number, side = 0) => ({ ...head(side), hand: { up: true, x } });
  const still = film(new Watcher(), 1000, 4, () => up(500));
  assert.ok(still.now.includes("hand") && !still.said.has("wave"));
  assert.ok(film(new Watcher(), 1000, 4, (s) => up(500 + 60 * Math.sin(s * 6))).said.has("wave"));
  const w = new Watcher(), a = film(w, 1000, 8, () => head(0)), b = film(w, a.at, 3, () => head(70));
  assert.ok(!film(w, b.at, 4, () => up(500, 70)).said.has("hand"), "from the side a shoulder looks like a hand");
});

test("a face that leans in is near; the same face a little larger is not", () => {
  const w = new Watcher(), a = film(w, 1000, 15, () => head(0)), b = film(w, a.at, 4, () => head(0, 4, 135));
  assert.ok(!b.said.has("near"));
  assert.ok(film(w, b.at, 4, () => head(0, 4, 175)).now.includes("near"));
});

test("a smile is measured against this face, and a mouth that talks is no smile", () => {
  const shape = (more = {}) => ({ side: 0, down: 4, tilt: 0, size: 120, x: 350, y: 200, open: 0.02, brow: 0.2, eyes: 0.25, ...more }), one = (more = {}, moves = {}) => ({ ...head(0), shape: shape(more), moves: { frown: 0.3, smile: 0.6, mouth: 0.1, ...moves } }) as Omit<Look, "at">;
  const w = new Watcher(), a = film(w, 1000, 20, () => one());
  assert.ok(film(w, a.at, 4, (s) => one({ open: 0.02 + 0.05 * Math.abs(Math.sin(s * 9)) }, { mouth: 0.1 + 0.3 * Math.abs(Math.sin(s * 9)) })).said.has("smile") === false);
  const calm = film(w, a.at + 5000, 3, () => one()), smile = film(w, calm.at, 3, () => one({}, { smile: 0.75 }));
  assert.ok(smile.now.includes("smile") && !smile.said.has("surprised") && !smile.said.has("puzzled"));
  const after = film(w, smile.at, 4, () => one()), surprise = film(w, after.at, 2, () => one({ eyes: 0.28, open: 0.045, brow: 0.203 }));
  assert.ok(surprise.said.has("surprised"));
  const bent = film(w, surprise.at + 5000, 4, () => ({ ...one({ down: 18 }, { smile: 0.75 }), ...head(0, 18) }));
  assert.ok(!bent.said.has("smile"), "a bent head only looks like a smile");
});

test("a frown is switched off: the network says it too seldom and sometimes of somebody who talks", () => {
  const w = new Watcher(), look = (frown: number) => ({ ...head(0), shape: { side: 0, down: 4, tilt: 0, size: 120, x: 350, y: 200, open: 0.02, brow: 0.2, eyes: 0.25 }, moves: { frown, smile: 0.2, mouth: 0.1 } }) as Omit<Look, "at">;
  const a = film(w, 1000, 20, () => look(0.3));
  assert.ok(!film(w, a.at, 5, () => look(1.2)).said.has("puzzled"));
});

test("the network of the movements gets its 146 points in their order, and three numbers are kept of its 52", () => {
  assert.equal(KNOWN.length, 146);
  assert.deepEqual(KNOWN, [...new Set(KNOWN)].sort((a, b) => a - b));
  const points = Float32Array.from({ length: 478 * 3 }, (_, i) => i), got = chosen(points);
  assert.equal(got.length, 292);
  assert.deepEqual([got[2], got[3], got[290], got[291]], [3, 4, 477 * 3, 477 * 3 + 1]);
  const scores = new Array(52).fill(0);
  [scores[1], scores[2], scores[19], scores[20], scores[44], scores[45], scores[25]] = [0.2, 0.4, 0.1, 0.1, 0.8, 0.6, 0.5];
  const m = moves(scores);
  assert.deepEqual([m.frown, m.smile, m.mouth].map((n) => Math.round(n * 100) / 100), [0.4, 0.7, 0.5]);
});

test("nothing that is said names a feeling, an age, a sex, a health or a person, and nothing is ever certain", () => {
  assert.ok(!NAMES.some((n) => /sad|angry|bored|tired|happy|mood|age|sex|gender|ill|name|who/.test(n)));
  const w = new Watcher();
  for (let at = 1000; at < 30_000; at += 333) for (const s of w.look({ at, ...head(at > 15_000 ? 80 : 0) })) assert.ok(s.sure > 0 && s.sure <= 0.9 && s.since <= at, JSON.stringify(s));
});

test("things, hands and the search for faces take turns, and a raised hand is watched more closely", () => {
  const p = new Pace(1000), all = Array.from({ length: 60 }, (_, i) => p.next(1000 + i * 333));
  assert.ok(all.every((a) => +a.things + +a.search + +a.arms <= 1), "never two of the slow ones in one look");
  assert.ok(all.filter((a) => a.things).length >= 15 && all.filter((a) => a.search).length >= 4);
  const calm = all.filter((a) => a.arms).length;
  p.saw({ at: 21_000, hand: { up: true, x: 1 } });
  assert.ok(Array.from({ length: 6 }, (_, i) => p.next(21_000 + i * 333)).filter((a) => a.arms).length * 10 > calm * 1.5);
});

test("the slow looks wait while the head moves, and an empty chair is looked at soon", () => {
  const heavy = (p: Pace, from: number, seconds: number, look: (s: number) => Omit<Look, "at">) => {
    let n = 0;
    for (let at = from; at < from + seconds * 1000; at += 200) {
      const what = p.next(at);
      if (what.things || what.search || what.arms) n++;
      p.saw({ at, ...look((at - from) / 1000) });
    }
    return n;
  };
  const p = new Pace(), calm = heavy(p, 1000, 20, () => head(0)), moving = heavy(p, 21_000, 20, (s) => head(20 * Math.sin(s * 6)));
  assert.ok(moving < calm * 0.7 && moving > 2, `${moving} against ${calm}: fewer, but never none`);
  const q = new Pace();
  heavy(q, 1000, 3, () => head(0));
  q.saw({ at: 4000, ...gone });
  assert.ok([4200, 4400, 4600, 4800, 5000, 5200].some((at) => q.next(at).things), "after a second at the latest");
});
