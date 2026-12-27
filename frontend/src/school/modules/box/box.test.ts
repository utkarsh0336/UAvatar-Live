/** node --test: the line is judged without jumping, and what a device kept reaches the service once, never twice, never lost, also when the line is cut. */
import assert from "node:assert/strict";
import test from "node:test";
import { BATCH, Memory, sendAll, uuid7, type Kept, type Round, type Taken } from "./outbox.ts";
import { Hold, judge, LIMITS, measure, type Probe } from "./watch.ts";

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
  await sendAll(store, post, "S-1", "d-test", "online", (e) => e === unreadable);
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
