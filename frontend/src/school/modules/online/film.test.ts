import assert from "node:assert/strict";
import { test } from "node:test";
import { fieldsOf, FIELDS, Film, numberOf, SILENT, STRIP, TEACHER, type Needs, type Room, type Seat } from "./film.ts";

/** The fields as picture.py draws them (tests/test_picture.py has the same numbers). */
function fields(n: number): boolean[] {
  const bits = Array.from({ length: 16 }, (_, k) => !!((n >> (15 - k)) & 1));
  return [true, false, ...bits, bits.filter(Boolean).length % 2 === 1, false];
}

test("a number is read from its strip, also small and in grey", () => {
  for (const n of [0, 1, 2, 255, 256, 40_000, 65_535])
    for (const width of [512, 256, 128]) {
      const rows = (STRIP * width) / 512, points = new Uint8ClampedArray(width * rows * 4);
      for (let i = 0; i < width * rows; i++) points.fill(fields(n)[Math.floor(((i % width) * FIELDS) / width)] ? 210 : 35, i * 4, i * 4 + 4);
      assert.equal(numberOf(fieldsOf(points, width, rows)), n);
    }
  const broken = fields(77);
  broken[9] = !broken[9];
  assert.equal(numberOf(broken), null);
  assert.equal(numberOf(Array(20).fill(true)), null);
  assert.equal(numberOf([]), null);
});

const SEAT: Seat = { line: "livekit", url: "wss://x/school-line", token: "pass", seconds: 90, speaks: false, again: 0 };

/** A made-up room in the place of the library that is not installed. */
function made(change: Partial<Needs> & { connect?: () => Promise<void> } = {}) {
  const on: Record<string, (...a: any[]) => void> = {}, took: [Record<string, unknown>, string][] = [], did: string[] = [];
  let picture: (n: number | null, jpeg: () => Promise<ArrayBuffer | null>) => void = () => {};
  const it = { now: 100, on, took, did, show: async (n: number | null, what = "jpeg") => (picture(n, async () => new TextEncoder().encode(what).buffer as ArrayBuffer), await new Promise((r) => setTimeout(r))),
    say: (w: unknown, who = TEACHER, topic = "picture") => on.dataReceived(new TextEncoder().encode(typeof w === "string" ? w : JSON.stringify(w)), { identity: who }, 0, topic) };
  const room = { on: (what: string, does: () => void) => (on[what] = does), connect: change.connect ?? (async () => void did.push("connect")), disconnect: () => void did.push("disconnect"),
    localParticipant: { setMicrophoneEnabled: async (x: boolean) => void did.push(`mic ${x}`) } } as unknown as Room;
  const film = new Film({ room: async () => room, watch: (_, does) => ((picture = does), () => void did.push("stop")), take: (w, j) => void took.push([w, new TextDecoder().decode(j)]), clock: () => it.now, ...change });
  const element = { remove: () => void did.push("sound gone") };
  const track = (kind: string) => ({ kind, attach: () => element, detach: () => [element] });
  return Object.assign(it, { film, track });
}

test("a picture finds its words, whatever comes first or is lost", async () => {
  const m = made();
  assert.equal(await m.film.join(SEAT), true);
  m.on.trackSubscribed(m.track("video"), null, { identity: TEACHER });
  assert.equal(m.film.carries, false, "joined is not yet seen");
  m.say({ n: 1, sound: "a", at: 0 });
  m.say({ n: 2, sound: "a", at: 0.04 });
  m.say({ n: 3, sound: "a", at: 0.08 });
  await m.show(1, "one");
  await m.show(3, "three");
  await m.show(3, "three again");
  await m.show(null);
  await m.show(9);
  assert.deepEqual(m.took, [[{ sound: "a", at: 0 }, "one"], [{ sound: "a", at: 0.08 }, "three"]]);
  assert.equal(m.film.carries, true);
  m.now += SILENT + 0.1;
  assert.equal(m.film.carries, false, "then the own line takes over");
});

test("only the teacher brings pictures and words", async () => {
  const m = made();
  await m.film.join(SEAT);
  m.on.trackSubscribed(m.track("video"), null, { identity: "s-1" });
  m.say({ n: 1, sound: "a", at: 0 }, "s-1");
  m.say({ n: 1, sound: "a", at: 0 }, TEACHER, "other");
  m.say("{half");
  m.say({ sound: "a" });
  await m.show(1);
  assert.deepEqual(m.took, []);
});

test("without the library, without the server, and when it is gone: the own line", async () => {
  for (const m of [made({ room: () => Promise.reject(new Error("no file")) }), made({ connect: () => Promise.reject(new Error("no server")) })]) {
    assert.equal(await m.film.join(SEAT), false);
    assert.equal(m.film.carries, false);
    assert.equal(await m.film.microphone(true), false);
  }
  const m = made();
  let gone = 0;
  m.film.onGone = () => gone++;
  await m.film.join(SEAT);
  m.on.trackSubscribed(m.track("video"), null, { identity: TEACHER });
  m.on.trackSubscribed(m.track("audio"), null, { identity: "s-1" });
  m.say({ n: 1, sound: "a", at: 0 });
  await m.show(1);
  m.on.disconnected();
  assert.equal(m.film.carries, false);
  assert.equal(gone, 1);
  assert.deepEqual(m.did, ["connect", "stop", "sound gone", "mic false"]);
});

test("the microphone opens only by its own call, and the page leaves cleanly", async () => {
  const m = made();
  await m.film.join(SEAT);
  assert.deepEqual(m.did, ["connect"]);
  assert.equal(await m.film.microphone(true), true);
  m.film.leave();
  assert.deepEqual(m.did, ["connect", "mic true", "mic false", "disconnect"], "it never stays open behind a page that is gone");
});
