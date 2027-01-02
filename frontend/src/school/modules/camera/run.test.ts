import assert from "node:assert/strict";
import { test } from "node:test";
import { counting, within, type Now, type Numbers, type Run, type Why } from "./run.ts";

const LESSON = { id: "l1", title: "Find the value of x" }, no = (code: string, status = 409) => ({ status, problem: { code } });
const never = () => new Promise<never>(() => {});

/** A class room without a camera, a service or a clock: `wait(seconds)` lets the time pass, a quarter of a second after the other. */
function room(change: { load?: () => Promise<void>; begin?: () => Promise<Run>; life?: (at: number) => Promise<Run>; camera?: () => Promise<void>; picture?: () => Promise<void>; count?: () => Promise<void> } = {}) {
  let time = 1000;
  const zero = time, did: string[] = [], beats: { at: number; seen?: Numbers }[] = [], told: Now[] = [];
  const r = { open: false, openedAt: 0, closedAt: 0, why: "goes on" as Why | "goes on", opened: undefined as boolean | undefined, did, beats, told, sees: { people: 5, hands: 3 }, wait: async (seconds: number) => {
    for (let i = 0; i < seconds * 4; i++) {
      time += 250;
      c.tick();
      for (let k = 0; k < 12; k++) await Promise.resolve();
    }
  }, still: async (seconds: number) => { // the whole page stands still, as on a busy computer or behind a closed lid; then the clock comes first and the answers after it
    time += seconds * 1000;
    c.tick();
    for (let k = 0; k < 12; k++) await Promise.resolve();
  }, pictures: 0, finish: (why?: Why) => c.finish(why) };
  const at = () => (time - zero) / 1000;
  const c = counting<{ close(): void }>({
    now: () => time,
    load: async () => (did.push("load"), await change.load?.()),
    begin: async () => (did.push("begin"), (await change.begin?.()) ?? { run: "r1", lesson: LESSON }),
    life: async (_, seen) => (beats.push({ at: at(), seen }), (await change.life?.(at())) ?? { run: "r1", lesson: LESSON }),
    end: (_, opened) => (did.push("end"), void (r.opened = opened)),
    camera: async () => {
      did.push("camera");
      await change.camera?.();
      (r.open = true), (r.openedAt = at());
      return { picture: async () => (r.pictures++, await change.picture?.(), { close() {} }), close: () => (did.push("closed"), (r.open = false), (r.closedAt = at())) };
    },
    count: async () => (await change.count?.(), { ...r.sees, bodies: [] }),
    tell: (now) => void told.push(now),
    over: (why) => (did.push("words"), (r.why = why)),
  });
  return r;
}

test("the models are there before the service and the camera are asked", async () => {
  let ready = () => {};
  const r = room({ load: () => new Promise((done) => (ready = done)) });
  await r.wait(6);
  assert.deepEqual([r.did, r.open], [["load"], false]);
  ready();
  await r.wait(1);
  assert.deepEqual(r.did.slice(0, 3), ["load", "begin", "camera"]);
  assert.ok(r.open);
});

test("a sign of life every four seconds, also when not one picture is counted", async () => {
  const r = room({ count: never });
  await r.wait(9);
  assert.ok(r.beats.length >= 2, `${r.beats.length} signs of life in 9 seconds`);
  assert.ok(r.beats.every((b, i) => b.at - (r.beats[i - 1]?.at ?? 0) <= 5 && !b.seen));
});

test("a no closes the camera at once, also while the counting hangs: first the camera, then the words", async () => {
  for (const code of ["camera_school_off", "camera_uavatar_off", "camera_no_yes", "camera_lesson_over", "camera_other_place"]) {
    const r = room({ count: never, life: async (at) => (at > 3 ? Promise.reject(no(code)) : { run: "r1", lesson: LESSON }) });
    await r.wait(5);
    assert.deepEqual([r.open, r.did.slice(-3), (r.why as { problem: { code: string } }).problem?.code], [false, ["closed", "end", "words"], code]);
  }
});

test("two signs of life without an answer: the camera closes after twelve seconds, long before the sign of the class goes (30)", async () => {
  for (const life of [never, () => Promise.reject(no("no_line", 0)), () => Promise.reject(no("mistake", 503))]) {
    const r = room({ life });
    await r.wait(20);
    assert.deepEqual([r.open, r.why], [false, "camera_silent"]);
    assert.ok(r.closedAt - r.openedAt <= 12.5 && r.beats.length >= 2, `closed after ${r.closedAt - r.openedAt} s and ${r.beats.length} signs of life`);
  }
});

test("a slow service that does answer does not close the camera", async () => {
  const late: { due: number; answer: () => void }[] = [], r = room({ life: (at) => new Promise((done) => late.push({ due: at + 6, answer: () => done({ run: "r1", lesson: LESSON }) })) });
  for (let s = 1; s <= 60; s++) {
    await r.wait(1);
    while (late.length && late[0].due <= s) late.shift()!.answer();
  }
  assert.ok(r.open && r.why === "goes on");
});

test("a page that stood still itself asks at once, and does not take its own sleep for the silence of the service", async () => {
  for (const seconds of [13, 60]) {
    const r = room();
    await r.wait(5);
    const before = r.beats.length;
    await r.still(seconds);
    assert.deepEqual([r.open, r.why, r.beats.length], [true, "goes on", before + 1], `after ${seconds} seconds`);
    await r.wait(20);
    assert.deepEqual([r.open, r.why], [true, "goes on"]);
  }
});

test("after such a sleep the camera counts nothing until the service has said yes again: a no closes it, and so does silence", async () => {
  let asleep = false, answer: undefined | (() => void), refuse: undefined | ((e: unknown) => void);
  const yes = { run: "r1", lesson: LESSON }, sleeper = () => room({ life: () => (asleep ? new Promise<Run>((done, failed) => ((answer = () => done(yes)), (refuse = failed))) : Promise.resolve(yes)) });
  for (const how of ["yes", "no", "silence"]) {
    asleep = false;
    const r = sleeper();
    await r.wait(5);
    asleep = true;
    await r.still(13);
    const counted = r.pictures;
    await r.wait(3);
    assert.deepEqual([r.pictures, r.open], [counted, true], "the sign of the class may be gone by now: no picture is taken");
    if (how === "yes") answer!(), (asleep = false), await r.wait(3), assert.ok(r.open && r.pictures > counted, "and it goes on");
    if (how === "no") refuse!(no("camera_lesson_over")), await r.wait(0.25), assert.ok(!r.open && r.pictures === counted);
    if (how === "silence") await r.wait(10), assert.deepEqual([r.open, r.why, r.pictures], [false, "camera_silent", counted]);
  }
});

test("the camera answers when all is over: it is closed at once", async () => {
  let given = () => {};
  const r = room({ camera: () => new Promise((done) => (given = done)) });
  await r.wait(1);
  r.finish("stopped");
  given();
  await r.wait(1);
  assert.deepEqual([r.open, r.did.at(-1), r.why], [false, "closed", "stopped"]);
});

test("new numbers go out after two seconds, the same ones with the next sign of life, and none without a lesson", async () => {
  const r = room();
  await r.wait(3);
  assert.deepEqual(r.beats.map((b) => [b.at <= 2.5, b.seen]), [[true, { people: 5, hands: 3 }]]);
});

test("nothing is waited for without an end: loading 20 seconds, one count 10, and then the camera is off with a word", async () => {
  const loading = room({ load: never });
  await loading.wait(19);
  assert.equal(loading.why, "goes on");
  await loading.wait(2);
  assert.deepEqual([loading.why, loading.did], ["camera_loading", ["load", "words"]], "no camera was opened and the service was not asked");
  const asking = room({ begin: never });
  await asking.wait(16);
  assert.deepEqual([asking.why, asking.did.includes("camera")], ["camera_silent", false]);
  for (const change of [{ count: never }, { picture: never }]) {
    const first = room(change);
    await first.wait(11);
    assert.deepEqual([first.open, first.why], [false, "camera_loading"]);
  }
  let hangs = false;
  const later = room({ count: () => (hangs ? never() : Promise.resolve()) });
  await later.wait(5);
  hangs = true;
  await later.wait(12);
  assert.deepEqual([later.open, later.why], [false, "camera_stuck"]);
});

test("the question of the browser for the camera may take as long as the teacher needs", async () => {
  const r = room({ camera: never });
  await r.wait(90);
  assert.ok(r.why === "goes on" && r.beats.length >= 20);
});

test("the service hears whether a camera was open at all", async () => {
  const refused = room({ camera: () => Promise.reject(no("camera_closed", 400)) });
  await refused.wait(1);
  assert.deepEqual([(refused.why as { problem: { code: string } }).problem.code, refused.opened], ["camera_closed", false]);
  const counted = room();
  await counted.wait(3);
  counted.finish("stopped");
  assert.equal(counted.opened, true);
});

test("the practice picture has an end too", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const failed = assert.rejects(within(never(), 20_000, "camera_practice"), { status: 400, problem: { code: "camera_practice" } });
  t.mock.timers.tick(20_000);
  await failed;
  assert.equal(await within(Promise.resolve(5), 20_000, "camera_practice"), 5);
});
