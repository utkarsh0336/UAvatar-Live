/** node --test: how the help of a person is kept. Every case here was a fault of the first version, found in the review of 27 December 2026, or could become one. */
import assert from "node:assert/strict";
import test, { type TestContext } from "node:test";
import { difference, keeper, KEPT, merge, part, same, STANDARD, tidy, UNUSED, type Mine, type Part, type Settings } from "./help.ts";

/** The storage of a tab or of a browser. */
function storage(broken = false) {
  const all = new Map<string, string>();
  const no = () => { throw new Error("this browser keeps nothing"); };
  return { all, getItem: (k: string) => (broken ? no() : (all.get(k) ?? null)), setItem: (k: string, v: string) => (broken ? no() : void all.set(k, v)), removeItem: (k: string) => (broken ? no() : void all.delete(k)) };
}
/** The service: a row for each person; `wait`, `down` and `hangs` make it slow, away, or silent for ever. `cookie`: who is signed in on this computer. */
function service() {
  const rows = new Map<string, Settings>(), calls: [string, string, Part?][] = [];
  const it = {
    rows, calls, wait: 0, down: false, hangs: false, refuses: 0, cookie: "",
    call(method: "GET" | "PATCH" | "DELETE", who: string, body?: Part): Promise<Mine> {
      const uid = it.cookie || who;
      calls.push([method, who, body]);
      if (it.hangs) return new Promise(() => undefined);
      return new Promise((done, no) => setTimeout(() => {
        if (it.down) return no({ status: 0 });
        if (it.refuses) return no({ status: it.refuses });
        if (method !== "GET" && uid !== who) return no({ status: 409 });
        if (method === "PATCH") rows.set(uid, merge(rows.get(uid) ?? STANDARD, body!));
        if (method === "DELETE") rows.delete(uid);
        done({ uid, settings: rows.get(uid) ?? STANDARD, saved: rows.has(uid), kept: uid.startsWith("P-") ? "browser" : "account" });
      }, it.wait));
    },
  };
  return it;
}
/** A tab of a browser; the same storages again: the tab after a reload. */
function page(world: ReturnType<typeof service>, tab = storage(), browser = storage()) {
  const told: boolean[] = [];
  let shown: Settings = STANDARD;
  const kept = keeper({ call: world.call, tab: () => tab, browser: () => browser, show: (s) => (shown = s), told: (d) => told.push(d) });
  return Object.assign(kept, { told, tab, browser, on: () => shown });
}
const clocks = (t: TestContext) => t.mock.timers.enable({ apis: ["setTimeout", "Date"], now: 1_800_000_000_000 });
/** Time goes on, step by step, so that every promise in between is heard. */
async function pass(t: TestContext, ms: number) {
  for (let left = ms, step = Math.max(1, Math.min(500, ms / 4)); left > 0; left -= step) {
    t.mock.timers.tick(Math.min(step, left));
    for (let i = 0; i < 12; i++) await Promise.resolve();
  }
  for (let i = 0; i < 12; i++) await Promise.resolve();
}

test("a choice made before the first answer of the service is kept, sent, and called kept only then", async (t) => {
  clocks(t);
  const world = service(), p = page(world);
  world.rows.set("S-1", merge(STANDARD, { text_size: 1.5 }));
  world.wait = 4000; // the slow line of the review
  p.sits("S-1");
  assert.equal(p.now().standing, "asking");
  await pass(t, 1000);
  p.change({ text_size: 2 });
  p.change({ contrast: true });
  assert.deepEqual([p.on().text_size, p.on().contrast, p.now().standing], [2, true, "saving"], "on the page at once, and not yet called kept");
  await pass(t, 3500); // the first answer comes: 150 %
  assert.deepEqual([p.on().text_size, p.now().standing], [2, "saving"], "the older 150 % does not jump back over his 200 %");
  await pass(t, 4500);
  assert.equal(p.now().standing, "kept");
  assert.deepEqual([world.rows.get("S-1")!.text_size, world.rows.get("S-1")!.contrast], [2, true]);
  assert.deepEqual(world.calls.map((c) => c[0]), ["GET", "PATCH"]);
  assert.deepEqual(p.told, [true]);
});

test("only what he changed is sent: an old device does not put its old choices over newer ones", async (t) => {
  clocks(t);
  const world = service(), phone = page(world), laptop = page(world);
  phone.sits("S-1");
  laptop.sits("S-1");
  await pass(t, 10);
  laptop.change({ text_size: 2, captions: { colour: "yellow" } });
  await pass(t, 10);
  phone.change({ captions: { size: 1.5 } }); // the phone never heard of the 200 %
  await pass(t, 10);
  assert.deepEqual(world.calls.at(-1), ["PATCH", "S-1", { captions: { size: 1.5 } }]);
  const now = world.rows.get("S-1")!;
  assert.deepEqual([now.text_size, now.captions.colour, now.captions.size], [2, "yellow", 1.5]);
  assert.ok(same(phone.on(), now), "and the phone has the newer choices now too");
});

test("another device chose something: seen when the page is looked at again", async (t) => {
  clocks(t);
  const world = service(), p = page(world);
  p.sits("S-1");
  await pass(t, 10);
  assert.equal(p.now().standing, "standard");
  world.rows.set("S-1", merge(STANDARD, { simple: true }));
  p.look();
  await pass(t, 10);
  assert.equal(p.on().simple, false, "not at every blink");
  await pass(t, 11_000);
  p.look();
  await pass(t, 10);
  assert.deepEqual([p.on().simple, p.now().standing], [true, "kept"]);
  world.down = true;
  await pass(t, 11_000);
  p.look();
  await pass(t, 10);
  assert.deepEqual([p.on().simple, p.now().standing, p.told], [true, "kept", []], "no line just then: nothing changes and nobody is disturbed");
});

test("a failed first call is asked again by itself, and what was chosen meanwhile goes with it", async (t) => {
  clocks(t);
  const world = service(), p = page(world);
  world.rows.set("S-1", merge(STANDARD, { more_time: 2 }));
  world.down = true;
  p.sits("S-1");
  await pass(t, 10);
  assert.equal(p.now().standing, "not_there");
  p.change({ contrast: true });
  await pass(t, 10);
  assert.equal(p.now().standing, "not_saved", "never \"kept\" while the service has nothing");
  world.down = false;
  await pass(t, 70_000);
  assert.equal(p.now().standing, "kept");
  assert.deepEqual([p.on().more_time, p.on().contrast, world.rows.get("S-1")!.contrast], [2, true, true]);
});

test("the service goes away: the change waits, survives a reload of the page, and is sent when the line is back", async (t) => {
  clocks(t);
  const world = service(), p = page(world);
  p.sits("S-1");
  await pass(t, 10);
  world.down = true;
  p.change({ text_size: 1.5 });
  await pass(t, 10);
  assert.deepEqual([p.now().standing, p.told], ["not_saved", [false]]);
  await pass(t, 9000);
  assert.deepEqual(p.told, [false], "said once, not at each try");
  const after = page(world, p.tab, p.browser); // a reload
  assert.equal(after.on().text_size, 1.5, "there before the first picture");
  world.down = false;
  after.sits("S-1");
  await pass(t, 10);
  assert.deepEqual([after.now().standing, world.rows.get("S-1")!.text_size], ["kept", 1.5]);
});

test("a call that never gets an answer does not hold up the next one", async (t) => {
  clocks(t);
  const world = service(), p = page(world);
  world.hangs = true;
  p.sits("S-1");
  p.change({ contrast: true });
  await pass(t, 11_000);
  assert.equal(p.now().standing, "not_saved");
  world.hangs = false;
  p.line();
  await pass(t, 10);
  assert.equal(p.now().standing, "kept");
});

test("a change that the service will never take is not tried for ever", async (t) => {
  clocks(t);
  const world = service(), p = page(world);
  p.sits("S-1");
  await pass(t, 10);
  world.refuses = 422;
  p.change({ contrast: true });
  await pass(t, 100_000);
  assert.deepEqual([p.on().contrast, p.now().standing, p.told, world.calls.length], [false, "standard", [false], 2]);
});

test("the next person on this computer starts plain, whatever the first one left", async (t) => {
  clocks(t);
  const world = service(), p = page(world);
  p.sits("S-1");
  await pass(t, 10);
  p.change({ contrast: true });
  await pass(t, 10);
  world.down = true;
  p.change({ text_size: 2 }); // never reached the service
  await pass(t, 10);
  world.down = false;
  const signedOut = page(world, p.tab, p.browser); // signing out loads the page again
  signedOut.sits(null);
  assert.deepEqual([same(signedOut.on(), STANDARD), signedOut.now().standing], [true, "signed_out"]);
  assert.equal(p.tab.all.size + p.browser.all.size, 0, "and nothing of it is left in the browser");
  signedOut.sits("S-2");
  await pass(t, 100);
  assert.deepEqual([same(signedOut.on(), STANDARD), signedOut.now().standing, world.rows.has("S-2")], [true, "standard", false]);
  assert.equal(world.rows.get("S-1")!.contrast, true);
});

test("another person without signing out in between (another tab, a practice person): nothing of the first one", async (t) => {
  clocks(t);
  const world = service(), p = page(world);
  world.wait = 100;
  p.sits("S-1");
  p.change({ contrast: true }); // on its way, or not even that
  await pass(t, 50);
  p.sits("S-2");
  assert.ok(same(p.on(), STANDARD), "at once");
  await pass(t, 1000);
  assert.ok(same(p.on(), STANDARD) && !world.rows.has("S-2"));
});

test("an old page is still open when the next one signs in on this computer: what stands there is never written for him", async (t) => {
  clocks(t);
  const world = service(), old = page(world);
  world.cookie = "S-1";
  old.sits("S-1");
  await pass(t, 10);
  world.cookie = "S-2"; // in another tab
  old.change({ text_size: 2 });
  await pass(t, 100);
  assert.deepEqual([world.rows.size, same(old.on(), STANDARD)], [0, true]);
  const again = page(world); // an old page that only looks
  world.rows.set("S-2", merge(STANDARD, { contrast: true }));
  again.sits("S-1");
  await pass(t, 100);
  assert.ok(same(again.on(), STANDARD), "nor does the page of the first one show what the second chose");
});

test("chosen on the sign-in page: it belongs to the person who signs in and has nothing saved, and to nobody after him", async (t) => {
  clocks(t);
  const world = service(), p = page(world);
  p.sits(null);
  p.change({ text_size: 1.5 });
  p.change({ simple: true });
  p.change({ simple: false }); // taken back before signing in: no choice
  assert.deepEqual([p.on().text_size, p.now().standing, world.calls.length], [1.5, "signed_out", 0]);
  p.sits("S-1");
  assert.equal(p.on().text_size, 1.5);
  await pass(t, 10);
  assert.deepEqual(world.calls.at(-1), ["PATCH", "S-1", { text_size: 1.5 }]);
  assert.deepEqual([p.on().text_size, p.now().standing], [1.5, "kept"]);
  p.sits(null);
  p.sits("S-2");
  await pass(t, 10);
  assert.ok(same(p.on(), STANDARD) && !world.rows.has("S-2"));
});

test("who has saved help of his own keeps his own: what somebody else left on the sign-in page changes nothing of it", async (t) => {
  clocks(t);
  const world = service(), his = merge(STANDARD, { text_size: 1.25, more_time: 2 });
  for (const reload of [false, true]) {
    world.rows.set("S-1", his);
    world.calls.length = 0;
    world.wait = 100;
    let p = page(world);
    p.sits(null);
    p.change({ text_size: 2, contrast: true, more_time: 1.5 });
    p.sits("S-1");
    await pass(t, 20);
    if (reload) (p = page(world, p.tab, p.browser)).sits("S-1"); // the page is loaded again before the service has answered
    p.change({ captions: { size: 1.5 } }); // his own, already before the first answer
    await pass(t, 1000);
    const now = merge(his, { captions: { size: 1.5 } });
    assert.deepEqual([p.on(), world.rows.get("S-1"), p.now().standing], [now, now, "kept"]);
    assert.ok(world.calls.every((c) => c[0] !== "PATCH" || JSON.stringify(c[2]) === '{"captions":{"size":1.5}}'), "and nothing of the other one was ever sent");
  }
  // a person of UAvatar itself, whom this browser knows
  const p = page(world);
  p.sits("P-1");
  p.change({ text_size: 1.25 });
  await pass(t, 200);
  p.sits(null);
  p.change({ text_size: 2, contrast: true });
  p.sits("P-1");
  await pass(t, 200);
  assert.deepEqual([p.on().text_size, p.on().contrast], [1.25, false]);
  p.sits(null);
  p.change({ contrast: true });
  p.sits("P-2"); // nothing kept for him: it is his
  await pass(t, 200);
  const again = page(world, storage(), p.browser);
  again.sits("P-2");
  await pass(t, 200);
  assert.equal(again.on().contrast, true);
});

test("15 minutes by the clock, not by the timer: after the computer slept no key, no change and no sign-in brings the old choice back", async (t) => {
  clocks(t);
  const slept = () => t.mock.timers.setTime(Date.now() + UNUSED + 1000); // the clock went on, no timer was heard
  for (const first of ["key", "change", "sign in"]) {
    const world = service(), p = page(world);
    p.sits(null);
    p.change({ contrast: true, text_size: 2 });
    slept();
    if (first === "key") p.used();
    if (first === "change") p.change({ simple: true });
    p.sits("S-1");
    await pass(t, 10);
    assert.deepEqual(world.rows.get("S-1") ?? STANDARD, first === "change" ? merge(STANDARD, { simple: true }) : STANDARD, first);
    p.sits(null);
  }
});

test("chosen on the sign-in page and left: after 15 minutes without use it is gone, also from a page that was closed over it", async (t) => {
  clocks(t);
  const world = service(), p = page(world);
  p.sits(null);
  p.change({ contrast: true });
  await pass(t, UNUSED - 60_000);
  p.used(); // he still types his password, slowly
  await pass(t, UNUSED - 60_000);
  assert.equal(p.on().contrast, true);
  await pass(t, 120_000);
  assert.ok(same(p.on(), STANDARD) && p.tab.all.size === 0);
  p.change({ contrast: true });
  t.mock.timers.setTime(Date.now() + UNUSED + 1);
  const later = page(world, p.tab, p.browser);
  assert.ok(same(later.on(), STANDARD));
});

test("signing out while it still says \"Saving\": what he just chose goes first, but a dead line holds nobody up", async (t) => {
  clocks(t);
  const world = service(), p = page(world);
  p.sits("S-1");
  await pass(t, 10);
  world.wait = 800;
  p.change({ contrast: true });
  let gone = false;
  void p.leaves().then(() => (gone = true));
  await pass(t, 500);
  assert.equal(gone, false);
  await pass(t, 500);
  assert.deepEqual([gone, world.rows.get("S-1")!.contrast], [true, true]);
  world.hangs = true;
  p.change({ text_size: 2 });
  gone = false;
  void p.leaves().then(() => (gone = true));
  await pass(t, 3200);
  assert.equal(gone, true);
});

test("a person of UAvatar itself: this browser keeps it for him, not for the next one", async (t) => {
  clocks(t);
  const world = service(), p = page(world);
  p.sits("P-1");
  p.change({ contrast: true });
  await pass(t, 10);
  assert.deepEqual([p.now().standing, world.calls.map((c) => c[0])], ["browser", ["GET"]]);
  p.change({ text_size: 1.25 });
  assert.equal(p.now().standing, "browser");
  const out = page(world, p.tab, p.browser);
  out.sits(null);
  assert.ok(same(out.on(), STANDARD));
  out.sits("S-2");
  await pass(t, 10);
  assert.ok(same(out.on(), STANDARD) && !world.rows.has("S-2"));
  out.sits("P-1");
  await pass(t, 10);
  assert.deepEqual([out.on().contrast, out.on().text_size], [true, 1.25], "and he finds it again");
  out.standard();
  assert.equal(out.browser.all.size, 0);
});

test("back to the standard: his row goes, also when the service is away for a moment, and a change after it holds", async (t) => {
  clocks(t);
  const world = service(), p = page(world);
  world.rows.set("S-1", merge(STANDARD, { text_size: 2, contrast: true }));
  p.sits("S-1");
  await pass(t, 10);
  world.down = true;
  p.standard();
  assert.deepEqual([same(p.on(), STANDARD), p.now().standing], [true, "saving"]);
  p.change({ simple: true });
  await pass(t, 10);
  assert.equal(world.rows.get("S-1")!.contrast, true);
  world.down = false;
  await pass(t, 70_000);
  assert.deepEqual(world.rows.get("S-1"), merge(STANDARD, { simple: true }));
  p.standard();
  await pass(t, 10);
  assert.deepEqual([world.rows.has("S-1"), p.now().standing, p.now().chosen], [false, "standard", false]);
});

test("more_time null means no time limit: it is a choice, not a missing one", async (t) => {
  clocks(t);
  const world = service(), p = page(world);
  p.sits("S-1");
  p.change({ more_time: null });
  await pass(t, 10);
  assert.deepEqual([world.calls.at(-1)![2], p.on().more_time], [{ more_time: null }, null]);
  assert.equal(page(world, p.tab).on().more_time, null, "also after a reload");
});

test("broken copies, and a browser that keeps nothing, never break the page", async (t) => {
  clocks(t);
  for (const broken of ["{", "null", "7", "[]", '"x"', "{}", '{"of":5,"kept":{"contrast":true}}', '{"of":"S-1","kept":7,"change":[1],"back":"yes"}',
    '{"of":"S-1","kept":{"text_size":9,"contrast":"on","captions":{"size":"big","colour":"red"},"answer_by":["dance"]},"change":{"speech":0,"captions":null,"__proto__":{"x":1}}}']) {
    const tab = storage();
    tab.all.set(KEPT, broken);
    const world = service(), p = page(world, tab);
    assert.ok(same(p.on(), STANDARD), broken);
    p.sits("S-1");
    p.change({ contrast: true });
    await pass(t, 10);
    assert.deepEqual([world.rows.get("S-1"), p.now().standing], [merge(STANDARD, { contrast: true }), "kept"], broken);
  }
  const world = service(), p = page(world, storage(true), storage(true));
  p.sits("S-1");
  p.change({ text_size: 2 });
  await pass(t, 10);
  assert.deepEqual([p.on().text_size, p.now().standing], [2, "kept"]);
});

test("the pieces: a part is only what is right, a difference only what is new", () => {
  assert.deepEqual(part({ text_size: 2, contrast: "x", speech: 7, more_time: null, captions: { size: 1.5, place: "left" }, person_id: "x" }), { text_size: 2, more_time: null, captions: { size: 1.5 } });
  assert.deepEqual(part({ answer_by: ["text", "text"] }), {});
  assert.deepEqual(tidy({ captions: { on: false } }), merge(STANDARD, { captions: { on: false } }));
  assert.deepEqual(difference({ contrast: true, text_size: 2, captions: { on: true, size: 2 } }, STANDARD), { contrast: true, text_size: 2, captions: { size: 2 } });
  assert.deepEqual(difference(STANDARD, STANDARD), {});
});
