/** node --test: the line is judged without jumping, and what a device kept reaches the service once, never twice, never lost, also when the line is cut. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import { BATCH, isDue, Memory, rests, Safe, sendAll, uuid7, type Kept, type Outcome, type Round, type Store, type Taken } from "./outbox.ts";
import { asksFor, nextShown, stateOf, type Arrived, type Questions, type Shown } from "./view.ts";
import { quizzesAhead } from "./ahead.ts";
import { filesOf, keyOf } from "./lesson.ts";
import { WORKS } from "./works.ts";
import { Keys, Sealed, type Entry } from "./seal.ts";
import en from "./texts/en.json" with { type: "json" };
import he from "./texts/he.json" with { type: "json" };
import ar from "./texts/ar.json" with { type: "json" };
import { add, Hold, judge, LIMITS, measure, Pause, practised, PRACTISED, type Probe } from "./watch.ts";
import { clean, Leaving, MINE, nextAsk, OUT, WISH, type Drawer } from "../../kit/leave.ts";

const fine = (ms = 40): Probe => ({ ok: true, ms }), lost: Probe = { ok: false, ms: 2500 };

test("the line: online, weak and offline from there and back, losses and speed", () => {
  assert.equal(judge([]), "online");
  assert.equal(judge(Array(10).fill(fine())), "online");
  assert.equal(judge([fine(), lost, lost]), "offline", "two lost in a row");
  assert.equal(judge(Array(10).fill(fine()), false), "offline", "the browser itself says it has no network");
  assert.equal(judge([fine(), lost, fine(), lost, fine(), fine(), lost, fine(), fine(), fine()]), "weak", "three of ten lost");
  assert.equal(judge(Array(5).fill(fine(LIMITS.slow + 100))), "weak", "slow there and back");
  assert.equal(judge([...Array(4).fill(fine()), { ok: true, ms: 50, kbps: 120 }]), "weak", "too little speed");
  assert.equal(judge([...Array(4).fill(fine(900)), fine(), fine(), fine(), fine(), fine()]), "online", "the middle of the last five counts, not one slow probe");
  assert.deepEqual(measure([fine(30), fine(50), lost, { ok: true, ms: 40, kbps: 9000 }]), { ms: 40, loss: 0.25, kbps: 9000 });
});

test("the sign does not jump: a new mode is shown only when it has held", () => {
  const sign = new Hold("online");
  assert.equal(sign.see("offline", 0), false);
  assert.equal(sign.see("online", 1000), false, "a blip of one second");
  assert.equal(sign.see("offline", 2000), false);
  assert.equal(sign.see("offline", 2000 + LIMITS.hold - 1), false);
  assert.equal(sign.see("offline", 2000 + LIMITS.hold), true);
  assert.equal(sign.shown, "offline");
  assert.equal(sign.see("weak", 9000), false);
  assert.equal(sign.see("online", 9500), false, "weak did not hold; online starts its own time");
  assert.equal(sign.see("online", 9500 + LIMITS.hold), true);
});

test("ids made on the spot grow with time, like those of the database", () => {
  const a = uuid7(1_700_000_000_000), b = uuid7(1_700_000_000_001);
  assert.match(a, /^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  assert.ok(a < b);
  assert.notEqual(uuid7(5), uuid7(5));
});

/** The service as POST /box/answers: it keeps each id once. A cut can come before, in the middle of a round (nothing of it is kept) or after the save.
 * `plan`: the numbers of the calls that are cut, and how. */
function service(plan = new Map<number, string>()) {
  const stored = new Map<string, number>();
  let calls = 0;
  const post = async (round: Round): Promise<Taken> => {
    const cut = plan.get(++calls);
    if (cut === "before") throw new Error("no line");
    const taken: Taken = { saved: [], had: [], later: [], refused: [] }, now = new Map(stored);
    for (const [i, item] of round.items.entries()) {
      if (cut === "middle" && i === Math.floor(round.items.length / 2)) throw new Error("the service stopped: the round is rolled back");
      if (now.has(item.id)) taken.had.push(item.id);
      else (now.set(item.id, 1), taken.saved.push(item.id));
    }
    now.forEach((n, id) => stored.set(id, n));
    if (cut === "after") throw new Error("saved, but the answer was lost on the way");
    return taken;
  };
  return { stored, post, calls: () => calls };
}
const piece = (by: string, n: number): Kept => ({ id: uuid7(1_700_000_000_000 + n), to: "box", by, session_id: null, question: `box-${(n % 6) + 1}`, answer: { choice: n % 3 }, made_at: new Date(1_700_000_000_000 + n).toISOString() });

test("1,000 answers, ten cuts at random moments: none lost, none twice", async () => {
  let seed = 7;
  const chance = () => (seed = (seed * 48271) % 2147483647) / 2147483647;
  const plan = new Map<number, string>(), kinds = ["before", "middle", "after"];
  while (plan.size < 10) plan.set(1 + Math.floor(chance() * 50), kinds[plan.size % 3]); // ten of the first fifty rounds are cut
  const store = new Memory(), server = service(plan);
  for (let n = 0; n < 1000; n++) await store.put(piece("S-1", n));
  let tries = 0;
  while ((await store.all()).length && tries++ < 100) await sendAll(store, server.post, "S-1", "d-test", "online"); // the line comes back: it sends again
  assert.equal(tries, 11, "ten cuts, so eleven goes");
  assert.equal((await store.all()).length, 0, "the device is empty: everything is there");
  assert.equal(server.stored.size, 1000, "none lost, none twice");
  assert.equal(server.calls(), 1000 / BATCH + 10, "each cut costs one round more: a round cut after the save comes again and is answered as had");
});

test("two tabs send at the same moment: the service keeps each once", async () => {
  const store = new Memory(), server = service();
  for (let n = 0; n < 100; n++) await store.put(piece("S-1", n));
  await Promise.all([sendAll(store, server.post, "S-1", "d-test", "online"), sendAll(store, server.post, "S-1", "d-test", "online")]);
  assert.equal(server.stored.size, 100);
  assert.equal((await store.all()).length, 0);
});

test("only the pieces of the person signed in now are sent; refused ones stay and say why; one that must wait holds nobody up", async () => {
  const store = new Memory(), sent: string[] = [];
  const mine = [piece("S-1", 1), piece("S-1", 2), piece("S-1", 3)], theirs = piece("S-2", 4);
  for (const k of [...mine, theirs]) await store.put(k);
  const post = async (round: Round): Promise<Taken> => {
    round.items.forEach((i) => sent.push(i.id));
    return { saved: round.items.slice(2).map((i) => i.id), had: [], later: [round.items[0].id], refused: round.items.length > 1 ? [{ id: round.items[1].id, code: "no_session" }] : [] };
  };
  const done = await sendAll(store, post, "S-1", "d-test", "weak");
  assert.ok(!sent.includes(theirs.id), "never as somebody else");
  assert.equal(done.sent, 1);
  const left = await store.all();
  assert.deepEqual(left.map((k) => [k.id, k.refused]).sort(), [[mine[0].id, undefined], [mine[1].id, "no_session"], [theirs.id, undefined]].sort());
});

test("a round the service cannot read is tried piece by piece, and only the bad piece is marked", async () => {
  const store = new Memory(), good = piece("S-1", 1), broken = { ...piece("S-1", 2), answer: { text: "x".repeat(3000) } };
  await store.put(good);
  await store.put(broken);
  const unreadable = new Error("422");
  const post = async (round: Round): Promise<Taken> => {
    if (round.items.some((i) => i.id === broken.id)) throw unreadable;
    return { saved: round.items.map((i) => i.id), had: [], later: [], refused: [] };
  };
  await sendAll(store, post, "S-1", "d-test", "online", { bad: (e) => e === unreadable });
  assert.deepEqual((await store.all()).map((k) => [k.id, k.refused]), [[broken.id, "wrong_input"]]);
});

test("the line breaks: nothing is deleted, and the round says why it stopped", async () => {
  const store = new Memory();
  await store.put(piece("S-1", 1));
  const done = await sendAll(store, async () => Promise.reject(new Error("no line")), "S-1", "d-test", "offline");
  assert.equal(done.sent, 0);
  assert.ok(done.failed);
  assert.equal((await store.all()).length, 1);
});

test("a piece the service cannot take yet rests longer each time; \"Send now\" wakes it, and it is known to have waited", async () => {
  const store = new Memory(), one = piece("S-1", 1);
  await store.put(one);
  let now = 1_000_000, calls = 0;
  const post = async (round: Round): Promise<Taken> => (calls++, { saved: [], had: [], later: round.items.map((i) => i.id), refused: [] });
  const go = (all = false) => sendAll(store, post, "S-1", "d-test", "online", { all, clock: () => now });
  await go();
  for (let s = 0; s < 25; s++) (now += 1000), await go(); // a probe every second for 25 seconds
  assert.equal(calls, 1, "not at every probe");
  now += 10_000;
  await go();
  assert.equal(calls, 2, "after half a minute once more");
  now += 45_000;
  await go();
  assert.equal(calls, 2, "then after a minute");
  await go(true);
  assert.equal(calls, 3, "the person pressed the button");
  const kept = (await store.all())[0];
  assert.equal(kept.waited, true);
  assert.equal(kept.later?.n, 3);
  assert.equal(isDue(kept, now), false);
  assert.ok(rests(1) < rests(2) && rests(50) <= 3_600_000, "never longer than an hour");
});

test("a sending that broke is marked as waited, and the round says so to the service with the clock of the device", async () => {
  const store = new Memory();
  await store.put(piece("S-1", 1));
  await sendAll(store, async () => Promise.reject(new Error("no line")), "S-1", "d-test", "online");
  assert.equal((await store.all())[0].waited, true);
  let got: Round | undefined;
  await sendAll(store, async (round) => ((got = round), { saved: round.items.map((i) => i.id), had: [], later: [], refused: [] }), "S-1", "d-test", "online", { practice: "cut", clock: () => 5000 });
  assert.equal(got?.items[0].waited, true);
  assert.equal(got?.now, new Date(5000).toISOString());
  assert.equal(got?.practice, "cut");
});

test("a sending ends by itself after its time, so that one page never holds up the others", async () => {
  const store = new Memory();
  for (let n = 0; n < BATCH * 5; n++) await store.put(piece("S-1", n));
  let now = 0;
  const post = async (round: Round): Promise<Taken> => ((now += 9000), { saved: round.items.map((i) => i.id), had: [], later: [], refused: [] });
  const done = await sendAll(store, post, "S-1", "d-test", "weak", { until: 20_000, clock: () => now });
  assert.equal(done.sent, BATCH * 3);
  assert.equal((await store.all()).length, BATCH * 2, "the rest is still there for the next go");
});

test("a piece with the call of its own module goes there, once; its no stays with its words, and no line keeps it", async () => {
  const store = new Memory(), quiz = (n: number): Kept => ({ ...piece("S-1", n), to: "learning", call: "/learning/quizzes/q/answers" });
  const [a, b, c] = [quiz(1), quiz(2), quiz(3)];
  for (const k of [a, b, c]) await store.put(k);
  const asked: string[] = [];
  let line = false;
  const own = async (k: Kept): Promise<Outcome> => {
    asked.push(k.id);
    if (!line) throw new Error("no line");
    return k.id === a.id ? { state: "saved" } : k.id === b.id ? { state: "had" } : { state: "refused", code: "too_late", say: "The time was over." };
  };
  const nobody = async () => Promise.reject(new Error("the box itself is not asked"));
  assert.ok((await sendAll(store, nobody, "S-1", "d-test", "online", { own })).failed);
  assert.equal((await store.all()).length, 3);
  line = true;
  const done = await sendAll(store, nobody, "S-1", "d-test", "online", { own });
  assert.equal(done.sent, 2);
  assert.deepEqual((await store.all()).map((k) => [k.id, k.refused, k.say]), [[c.id, "too_late", "The time was over."]]);
  assert.deepEqual(asked, [a.id, a.id, b.id, c.id]);
});

test("a browser that cannot write loses nothing: the answer is held in the page, is sent, and the page knows that it is not lasting", async () => {
  for (const way of ["throws", "hangs"]) {
    const never = () => (way === "throws" ? Promise.reject(new Error("QuotaExceededError")) : new Promise<never>(() => undefined));
    const disk: Store = { all: async () => [], put: never, drop: never }, store = new Safe(disk, 20), one = piece("S-1", 1);
    await store.put(one);
    assert.equal(store.lasting, false, way);
    assert.deepEqual((await store.all()).map((k) => k.id), [one.id], way);
    const server = service();
    await sendAll(store, server.post, "S-1", "d-test", "online");
    assert.equal(server.stored.size, 1, way);
    assert.equal((await store.all()).length, 0, way);
  }
  const whole = new Safe(new Memory(), 20);
  await whole.put(piece("S-1", 1));
  assert.equal(whole.lasting, true);
});

test("after a sending that broke the next goes wait longer, never over a minute, and a good one ends the wait", () => {
  const pause = new Pause();
  const waits: number[] = [];
  for (let n = 0; n < 8; n++) (pause.failed(0, 0.5), waits.push(pause.until));
  assert.ok(waits[0] >= 1000 && waits[0] <= 3000);
  assert.ok(waits.every((w, i) => i === 0 || w >= waits[i - 1]), "it grows");
  assert.ok(waits[7] <= 72_000);
  pause.good();
  assert.equal(pause.until, 0);
});

test("a practised cut is held for a quarter of an hour, also after a reload, and what is no practice is none", () => {
  assert.deepEqual(practised(JSON.stringify({ what: "cut", until: 5000 }), 4000), { what: "cut", until: 5000 });
  assert.equal(practised(JSON.stringify({ what: "cut", until: 5000 }), 5000).what, "", "it ends by itself");
  assert.equal(practised(JSON.stringify({ what: "cut", until: 5000 + 10 * PRACTISED }), 5000).what, "", "a clock that was put back does not make it endless");
  for (const nothing of [null, "", "{", "7", JSON.stringify({ what: "fire", until: 9e15 })]) assert.equal(practised(nothing, 0).what, "");
});

test("the line is back: the probes lost during the cut do not make it look weak", () => {
  const probes: Probe[] = Array(10).fill(lost);
  add(probes, fine(), "offline");
  add(probes, fine(), "offline");
  assert.equal(judge(probes), "online");
});

// ---- signing out without a line

class Drawers implements Drawer {
  rows = new Map<string, string>();
  broken: boolean;
  constructor(broken = false) {
    this.broken = broken;
  }
  getItem(key: string) {
    return this.rows.get(key) ?? null;
  }
  setItem(key: string, value: string) {
    if (this.broken) throw new Error("QuotaExceededError");
    this.rows.set(key, value);
  }
  removeItem(key: string) {
    this.rows.delete(key);
  }
}

test("signing out without a line: the wish stays on the device, also after a reload, until the service has ended the session", async () => {
  const drawer = new Drawers();
  let status = 0, asked = 0;
  const ask = async () => (asked++, status ? status : Promise.reject(new Error("no line")));
  const page = new Leaving(() => drawer, ask);
  assert.equal(page.wished, false);
  page.wish();
  assert.equal(await page.tell(), false, "no line");
  const reloaded = new Leaving(() => drawer, ask);
  assert.equal(reloaded.wished, true, "the page that opens next shows nobody's pages");
  for (status of [500, 502, 429]) assert.equal(await reloaded.tell(), false, String(status));
  assert.ok(drawer.rows.has(WISH));
  status = 204;
  assert.equal(await reloaded.tell(), true);
  assert.equal(drawer.rows.has(WISH), false);
  const before = asked;
  assert.equal(await reloaded.tell(), true);
  assert.equal(asked, before, "said once");
});

test("signing out takes what a person wrote and loaded from the device, and leaves what belongs to the browser", () => {
  class Shelf extends Drawers {
    get length() {
      return this.rows.size;
    }
    key(at: number) {
      return [...this.rows.keys()][at] ?? null;
    }
  }
  const all = new Shelf();
  for (const key of ["uav-learning-H-1-q1", "uav-school-language", "uav-st-things-H-1", "uav-learning-H-1-q2", "uav-school-device"]) all.setItem(key, "x");
  new Leaving(() => all, async () => 0).wish();
  assert.deepEqual([...all.rows.keys()].sort(), [WISH, OUT, "uav-school-device", "uav-school-language"].sort());
  for (const [file, name] of [["st/paper.ts", "uav-learning-$"], ["learning/student.tsx", "uav-learning-$"], ["st/kept.ts", "uav-st-things-$"]]) assert.ok(readFileSync(join(import.meta.dirname, "..", file), "utf8").includes(name), `${file} keeps it under another name now`);
});

test("two tabs: after a sign-out in one the other knows nobody, whether the line came back before or after, also when it slept", async () => {
  class Tab extends Drawers {
    get length() {
      return this.rows.size;
    }
    key(at: number) {
      return [...this.rows.keys()][at] ?? null;
    }
  }
  for (const back of ["before", "after"]) {
    const all = new Drawers(), one = new Tab(), two = new Tab();
    let status = 0;
    const leaving = new Leaving(() => all, async () => status || Promise.reject(new Error("no line")));
    for (const tab of [one, two]) assert.equal(clean(() => tab, () => all), false, "nobody has signed out yet"), tab.setItem(`${MINE}me`, "Yusuf"), tab.setItem("uav-school-language", "en");
    leaving.wish();
    if (back === "before") (status = 204), assert.equal(await leaving.tell(), true), assert.equal(all.getItem(WISH), null, "the service knows it: the wish is gone");
    assert.ok(all.getItem(OUT), "and the mark stays");
    assert.equal(clean(() => two, () => all), true, `line back ${back}: the second tab hears of it, or is loaded again`);
    assert.deepEqual([...two.rows.keys()].filter((k) => k !== `${MINE}out`), ["uav-school-language"], "nothing of him is left, what is of the browser stays");
    two.setItem(`${MINE}me`, "Maya"); // the next sign-in
    assert.equal(clean(() => two, () => all), false, "what belongs to the person who is signed in now stays");
    assert.equal(two.getItem(`${MINE}me`), "Maya");
    assert.equal(clean(() => one, () => all), true, "a tab that slept through all of it: its memory is his, not hers");
    assert.equal(one.getItem(`${MINE}me`), null);
  }
});

test("a browser that keeps nothing still signs out in this page", async () => {
  const page = new Leaving(() => new Drawers(true), async () => Promise.reject(new Error("no line")));
  page.wish();
  assert.equal(page.wished, true);
  assert.equal(await page.tell(), false);
  assert.deepEqual([0, 1, 2, 9].map(nextAsk), [1000, 2000, 4000, 10_000]);
});

// ---- what the page of the student shows

const NOW = Date.parse("2026-12-27T10:00:00Z"), LESSON = { id: "L1", class_name: "8A", ended_at: null };
const said = (more: Partial<Questions>): Questions => ({ lesson: null, ended: null, questions: [], mine: [], ...more });
const came = (id: string, question: string, choice: number, session_id: string | null, after: string | null = null): Arrived => ({ id, question, choice, session_id, after, came_at: new Date(NOW - 5000).toISOString() });
const kept = (n: number, choice: number, session_id: string | null, more: Partial<Kept> = {}): Kept => ({ ...piece("S-1", n), question: `box-${n}`, answer: { choice }, session_id, ...more });

test("what had waited and has arrived is counted for the person: not what was sent at once, and not a change of the line", async () => {
  const store = new Memory();
  for (const k of [{ ...piece("S-1", 1), waited: true }, { ...piece("S-1", 2), waited: true }, piece("S-1", 3), { ...piece("S-1", 4), waited: true, to: "line" }]) await store.put(k);
  const all = async (round: { items: { id: string }[] }) => ({ saved: round.items.map((i) => i.id), had: [], later: [], refused: [] });
  const done = await sendAll(store, all, "S-1", "d-test", "online");
  assert.deepEqual([done.sent, done.came], [4, 2]);
});

test("the page was opened before the lesson: it names the lesson when it starts and says when it has ended", () => {
  let shown: Shown | null = nextShown(null, said({}));
  assert.equal(shown, null);
  shown = nextShown(shown, said({ lesson: LESSON }));
  assert.deepEqual(shown, { id: "L1", class_name: "8A", over: false, ended_at: null });
  const ended = said({ ended: { ...LESSON, ended_at: "2026-12-27T09:59:00Z" } });
  shown = nextShown(shown, ended);
  assert.equal(shown?.over, true);
  assert.equal(nextShown(shown, ended)?.id, "L1", "it stays on the page until the student goes on");
  assert.equal(nextShown(shown, said({ lesson: { ...LESSON, id: "L2" } }))?.id, "L2", "the next lesson takes its place");
});

test("the line was cut before the page knew of the lesson: afterwards it asks for the lesson of its answers", () => {
  assert.equal(asksFor(null, null, [], [], NOW), null);
  assert.equal(asksFor(null, said({ mine: [came("a", "box-1", 0, "L1")] }), [], [], NOW), "L1");
  assert.equal(asksFor(null, said({ mine: [came("a", "box-1", 0, "L1")] }), [], ["L1"], NOW), null, "the student put it aside");
  assert.equal(asksFor(null, said({ mine: [came("a", "box-1", 0, "L1")] }), [], [], NOW + 3_600_000), null, "an old lesson does not come back");
  assert.equal(asksFor({ id: "L2", class_name: "", over: false, ended_at: null }, said({ mine: [came("a", "box-1", 0, "L1")] }), [], [], NOW), "L2");
});

test("an answer is never blank again: kept on the device, on its way, saved, or saved after the end", () => {
  const lesson: Shown = { id: "L1", class_name: "8A", over: false, ended_at: null };
  assert.deepEqual(stateOf("box-1", lesson, [], [], []), { is: "open" });
  assert.deepEqual(stateOf("box-1", lesson, [], [kept(1, 2, "L1")], []), { is: "waits", choice: 2 });
  assert.deepEqual(stateOf("box-1", lesson, [], [kept(1, 2, null)], []), { is: "waits", choice: 2 }, "kept before the page knew of the lesson");
  assert.deepEqual(stateOf("box-1", lesson, [], [], [{ id: "x", question: "box-1", choice: 1 }]), { is: "on_way", choice: 1 });
  assert.deepEqual(stateOf("box-1", lesson, [came("x", "box-1", 1, "L1")], [], [{ id: "x", question: "box-1", choice: 1 }]), { is: "saved", choice: 1 });
  assert.deepEqual(stateOf("box-1", { ...lesson, over: true }, [came("x", "box-1", 1, null, "L1")], [], []), { is: "after", choice: 1 }, "it does not count in the lesson, and the page says so");
  assert.deepEqual(stateOf("box-1", null, [came("x", "box-1", 1, "L1")], [], []), { is: "open" }, "another lesson's answer is not this one's");
  const old = [came("x", "box-1", 1, null)], way = [{ id: "x", question: "box-1", choice: 1 }];
  assert.deepEqual(stateOf("box-1", null, old, [], way, NOW - 60_000), { is: "saved", choice: 1 });
  assert.deepEqual(stateOf("box-1", null, old, [], way, NOW), { is: "open" }, "without a lesson the questions can be tried again");
  const no = kept(1, 2, "L1", { refused: "not_your_lesson" });
  assert.deepEqual(stateOf("box-1", lesson, [], [no], []), { is: "refused", choice: 2, piece: no }, "also after a reload");
});

test("the files of a lesson: his voice first, then pictures, clips, where his pen is, and the films; each once and no empty name", () => {
  const script = {
    steps: [{ audio: "lesson/a.wav" }, { audio: "" }, { audio: "lesson/b.wav" }, { audio: "lesson/a.wav" }],
    not_sure: { audio: "lesson/no.wav" },
    films: [{ file: "lesson/speaking/1/clip.mp4" }],
    still: {},
    teacher: { clips: { talk_open: "clips/talk_open/try-01/clip.mp4", write2_1: "clips/write2_1/try-02/clip.mp4" }, poses: { ready: "poses/ready/try-01/pose.webp" } },
  } as unknown as Parameters<typeof filesOf>[0];
  assert.deepEqual(filesOf(script), ["lesson/a.wav", "lesson/b.wav", "lesson/no.wav", "poses/ready/try-01/pose.webp", "clips/talk_open/try-01/clip.mp4", "clips/write2_1/try-02/clip.mp4", "clips/write2_1/try-02/clip.json", "lesson/speaking/1/clip.mp4"]);
  assert.deepEqual(filesOf({ ...script, films: undefined } as unknown as typeof script).filter((f) => f.includes("speaking")), []);
});

test("two practice people in one browser do not share a lesson", () => {
  assert.notEqual(keyOf("/x", "student1@haifa"), keyOf("/x", "student2@haifa"));
  assert.equal(keyOf("/x", ""), "/x");
});

test("loaded before: open quizzes for at home without a time limit, and nothing that is handed in, closed or done in class", () => {
  const q = (id: string, more = {}) => ({ id, state: "open", place: "home", minutes: null, sent: false, ...more });
  assert.deepEqual(quizzesAhead([q("a"), q("b", { sent: true }), q("c", { state: "closed" }), q("d", { place: "class" }), q("e", { minutes: 20 })]), ["/learning/quizzes/a/play"]);
});

test("the table of what works in which mode: a word for everything in three languages, and no promise that needs the line", () => {
  assert.equal(new Set(WORKS.map((w) => w.what)).size, WORKS.length);
  for (const { what, in: modes } of WORKS) {
    assert.deepEqual(Object.keys(modes).sort(), ["box", "offline", "online", "weak"], what);
    for (const texts of [en, he, ar] as Record<string, string>[]) for (const key of [`box.works.${what}`, ...Object.values(modes).map(([, word]) => `box.state.${word}`)]) assert.ok(texts[key], key);
  }
  const without = (what: string) => WORKS.find((w) => w.what === what)!.in;
  for (const what of ["begin", "teacher"]) assert.deepEqual(without(what).offline, ["bad", "needs_line"], `${what} does not work without the line`);
  for (const { what, in: modes } of WORKS) assert.ok(!["works", "at_once"].includes(modes.offline[1]), `${what}: nothing is called "works" without the line and without a classroom PC`);
  assert.deepEqual(without("teacher").box, ["bad", "needs_line"], "a live face needs a rented computer, also in a room with a classroom PC");
  assert.deepEqual(without("ai").box, ["info", "prepared_only"]);
});

// ---- what waits in the browser is sealed

/** A browser: its two stores outlive the page, and a key that lies there cannot be read out. */
function browser() {
  const disk = new Memory(), shelf = new Map<string, Entry>(), OF: Record<string, string[]> = { yusuf: [btoa("1".repeat(32))], maya: [btoa("2".repeat(32))] };
  const b = { disk, shelf, OF, mark: "", signedIn: "yusuf", line: true, asked: 0, page: () => {
    const keys = new Keys({ get: async (uid) => shelf.get(uid), set: async (uid, e) => void shelf.set(uid, e), clear: async () => shelf.clear() }, () => b.mark, async () => {
      if (!b.line) throw new Error("no line");
      b.asked++;
      return { uid: b.signedIn, keys: OF[b.signedIn] };
    });
    return { keys, store: new Sealed(disk, keys) };
  } };
  return b;
}
const waits = (by: string, n: number): Kept => ({ id: `p-${n}`, to: "learning", by, session_id: "s-1", question: `q-${n}`, answer: { text: `my secret ${n}` }, made_at: "2027-01-02T09:00:00Z", call: "/learning/quizzes/1/answers" });
const onDisk = (b: ReturnType<typeof browser>) => JSON.stringify([...b.disk.rows.values()].map((r) => { const s = (r as { sealed?: { data: ArrayBuffer } }).sealed; return { ...r, sealed: s && new TextDecoder("latin1").decode(s.data) }; }));

test("sealed: nothing of an answer can be read on the device, and a page that is loaded again without a line opens it", async () => {
  const b = browser(), first = b.page();
  assert.equal(await first.keys.fetch("yusuf"), true);
  await first.store.put(waits("yusuf", 1));
  assert.doesNotMatch(onDisk(b), /secret|q-1|s-1|quizzes/, "neither the answer nor the question nor the class");
  await assert.rejects(crypto.subtle.exportKey("raw", b.shelf.get("yusuf")!.keys[0]), "no page can read the key out");
  b.line = false;
  const again = b.page();
  assert.deepEqual(await again.store.all(), [{ ...waits("yusuf", 1), say: undefined }].map(({ say: _, ...k }) => k), "the same piece");
  await again.store.put({ ...(await again.store.all())[0], waited: true });
  assert.equal((await again.store.all())[0].waited, true);
  assert.equal(b.asked, 1);
});

test("sealed: after a sign-out nobody reads it, the next person neither; its own person signs in again and nothing is lost", async () => {
  const b = browser(), page = b.page(), sent: string[] = [];
  const post = async (r: Round): Promise<Taken> => (sent.push(...r.items.map((i) => (i.answer as { text: string }).text)), { saved: r.items.map((i) => i.id), had: [], later: [], refused: [] });
  await page.keys.fetch("yusuf");
  await page.store.put({ ...waits("yusuf", 1), call: undefined });
  b.mark = "a sign-out in another tab";
  b.signedIn = "maya";
  for (const other of [page, b.page()]) {
    await other.keys.fetch("maya");
    const [k] = await other.store.all();
    assert.deepEqual([k.by, k.locked, k.question, k.answer, k.refused], ["yusuf", true, "", {}, undefined], "it is counted as his, and says nothing");
    await sendAll(other.store, post, "maya", "d", "online");
    await sendAll(other.store, post, "yusuf", "d", "online");
    await other.store.put(k);
  }
  assert.equal(b.shelf.has("yusuf"), false, "his key is gone from the browser");
  assert.deepEqual(sent, [], "and nothing was sent empty");
  b.mark = "her sign-out";
  b.signedIn = "yusuf";
  const back = b.page();
  await back.keys.fetch("yusuf");
  await sendAll(back.store, post, "yusuf", "d", "online");
  assert.deepEqual(sent, ["my secret 1"]);
  assert.equal(b.disk.rows.size, 0);
});

test("sealed: what was kept before the key came is sealed when it comes, and without any key it is kept as before", async () => {
  const b = browser(), page = b.page();
  b.line = false;
  await assert.rejects(page.keys.fetch("yusuf"));
  await page.store.put(waits("yusuf", 1));
  await page.store.put(waits("maya", 2));
  assert.equal((await page.store.all())[0].answer.text, "my secret 1", "no answer waits for a key");
  b.line = true;
  assert.equal(await page.keys.fetch("yusuf"), true);
  await page.store.sealOpenOnes("yusuf");
  assert.doesNotMatch(onDisk(b), /secret 1/);
  assert.match(onDisk(b), /secret 2/, "hers waits for her own key");
  b.signedIn = "maya";
  assert.equal(await b.page().keys.fetch("zoe"), false, "a key for somebody else is not taken");
});

test("sealed: who only closes the page, or whose time ran out, leaves no key for the next person who signs in", async () => {
  const b = browser(), page = b.page();
  await page.keys.fetch("yusuf");
  await page.store.put(waits("yusuf", 1));
  b.signedIn = "maya"; // no sign-out in between: the mark is the same
  const next = b.page();
  await next.keys.fetch("maya");
  assert.deepEqual([...b.shelf.keys()], ["maya"], "one browser, one person, one key");
  assert.deepEqual((await next.store.all()).map((k) => [k.by, k.locked, k.question]), [["yusuf", true, ""]]);
  b.signedIn = "yusuf";
  const back = b.page();
  await back.keys.fetch("yusuf");
  assert.equal((await back.store.all())[0].answer.text, "my secret 1", "and nothing is lost");
});

test("sealed: a tab that slept through a sign-out does not take the key of the next person away", async () => {
  const b = browser(), slept = b.page();
  await slept.keys.fetch("yusuf");
  b.mark = "a sign-out in another tab";
  b.signedIn = "maya";
  const hers = b.page();
  await hers.keys.fetch("maya");
  await hers.store.put(waits("maya", 2));
  assert.deepEqual(await slept.keys.get("yusuf"), []);
  b.line = false;
  assert.equal((await b.page().store.all())[0].answer.text, "my secret 2", "her page opens it again without a line");
});

test("sealed: the service changes its key while he stays signed in: what waits is sealed anew, so the old key may go", async () => {
  const b = browser(), page = b.page();
  await page.keys.fetch("yusuf");
  await page.store.put(waits("yusuf", 1));
  b.OF.yusuf = [btoa("3".repeat(32))]; // `python -m school seal new-key`: the old one is gone at once
  b.shelf.set("yusuf", { ...b.shelf.get("yusuf")!, at: 0 }); // some day later
  const later = b.page();
  await later.keys.fetch("yusuf");
  await later.store.sealOpenOnes("yusuf");
  await later.store.put(waits("yusuf", 2));
  b.mark = "signed out before they were sent";
  const back = b.page();
  await back.keys.fetch("yusuf");
  assert.deepEqual((await back.store.all()).map((k) => [k.answer.text, k.refused]), [["my secret 1", undefined], ["my secret 2", undefined]]);
  b.line = false;
  b.shelf.set("yusuf", { ...b.shelf.get("yusuf")!, at: 0 });
  assert.equal(await b.page().keys.fetch("yusuf"), true, "without a line the key that is here counts");
});

test("sealed: an older key of the service still opens; a changed piece and a lost key are said, not waited for", async () => {
  const b = browser(), page = b.page();
  await page.keys.fetch("yusuf");
  await page.store.put(waits("yusuf", 1));
  b.mark = "signed out";
  b.OF.yusuf = [btoa("3".repeat(32)), ...b.OF.yusuf];
  const later = b.page();
  await later.keys.fetch("yusuf");
  assert.equal((await later.store.all())[0].answer.text, "my secret 1");
  const row = b.disk.rows.get("p-1") as Kept & { sealed: { data: ArrayBuffer } };
  b.disk.rows.set("p-2", { ...row, id: "p-2" });
  assert.deepEqual((await later.store.all()).map((k) => [k.id, k.locked, k.refused]), [["p-1", undefined, undefined], ["p-2", true, "wrong_input"]], "the seal belongs to this one piece");
});
