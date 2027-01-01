import assert from "node:assert/strict";
import { test } from "node:test";
import { EVERY, helper, helping, PATIENCE, telling, word, type How, type Word } from "./attention.ts";

const signs = (...names: string[]) => names.map((name) => ({ name }));
test("one word out of the signs: what is good for the student wins when it is not clear", () => {
  const says: [string[], Word][] = [
    [["here", "screen"], "lesson"], [["here", "down"], "down"], [["here", "away"], "away"], [["gone"], "gone"], [["here"], "unknown"], [[], "unknown"],
    [["here", "screen", "phone"], "lesson"], [["here", "down", "phone"], "phone"], [["here", "phone"], "phone"], [["here", "away", "phone"], "phone"], [["here", "screen", "several"], "lesson"],
  ];
  for (const [seen, said] of says) assert.equal(word(signs(...seen)), said, seen.join(" "));
  for (const feeling of ["smile", "puzzled", "surprised", "nod"]) assert.equal(word(signs("here", "screen", feeling)), "lesson", "an expression would not change the word");
});

function tried(answers: (what: Word) => Promise<unknown> = async () => undefined) {
  let at = 0;
  const said: [number, Word][] = [], ended: unknown[] = [];
  const tells = telling({ now: () => at, say: (what) => (said.push([at, what]), answers(what)), over: (why) => ended.push(why) });
  const until = async (end: number) => {
    for (; at <= end; at += 250) {
      tells.tick();
      await new Promise((done) => setImmediate(done));
    }
  };
  return { tells, said, ended, until };
}

test("a new word goes out at once, the same one every five seconds", async () => {
  const { tells, said, until } = tried();
  await until(EVERY + 100);
  assert.deepEqual(said, [[0, "unknown"], [EVERY, "unknown"]]);
  tells.is("away");
  await until(EVERY + 1000);
  assert.deepEqual(said.at(-1), [EVERY + 1000, "away"]);
  await until(2 * EVERY + 1000);
  assert.equal(said.length, 4);
});

test("a no of the service closes the camera at once, and nothing goes out afterwards", async () => {
  const no = { status: 409, problem: { code: "camera_attention_off" } }, { said, ended, until } = tried(() => Promise.reject(no));
  await until(30_000);
  assert.deepEqual([said.length, ended], [1, [no]]);
});

test("without an answer the camera goes off after twelve seconds; a line that comes back in time keeps it on", async () => {
  const lost = tried(() => Promise.reject({ status: 0 }));
  await lost.until(PATIENCE - 250);
  assert.deepEqual(lost.ended, []);
  await lost.until(PATIENCE);
  assert.deepEqual(lost.ended, ["camera_silent"]);
  let n = 0;
  const back = tried(() => (n++ < 3 ? Promise.reject({ status: 0 }) : Promise.resolve()));
  await back.until(40_000);
  assert.deepEqual(back.ended, []);
});

test("switched off by the student: once, and without a reason", async () => {
  const { tells, ended, said, until } = tried();
  await until(1000);
  tells.finish();
  tells.finish("camera_gone");
  await until(20_000);
  assert.deepEqual([ended, said.length], [[undefined], 1]);
});

const how = (is: Partial<How> = {}): How => ({ live: true, camera: false, room: false, own: false, student: true, may: false, why: "", front: null, notes: [], ...is });
test("the helper says only what is really on, in every one of its states", () => {
  assert.deepEqual(helping(how(), false), ["off"], "the normal case: live, and the camera is off");
  assert.deepEqual(helping(how({ live: false }), false), ["quiet"], "LIVE only while the class runs");
  assert.deepEqual(helping(how({ camera: true }), false), ["counts"]);
  assert.deepEqual(helping(how({ camera: true, room: true }), false), ["room"]);
  assert.deepEqual(helping(how({ may: true, own: true }), true), ["own"]);
  assert.deepEqual(helping(how({ may: true, own: true }), false), ["off"], "the camera of this device has just gone off: the page knows it before the service");
  assert.deepEqual(helping(how({ may: false, why: "camera_eu" }), true), ["off"], "a yes that is missing is never shown as on");
  assert.deepEqual(helping(how({ own: true, student: false }), false), ["devices"], "on the big screen it is not about whoever reads it");
  assert.deepEqual(helping(how({ own: true, camera: true, room: true, may: true }), true), ["own", "room"]);
  assert.deepEqual(helping(undefined, true), ["line"], "without a line nothing is claimed");
});

test("the helper never has the face or the name of the teacher", () => {
  for (const teacher of ["Sofia", "Ms. SOFIA", "Iris", "סופיה", "صوفيا"]) assert.equal(helper(teacher), "mira", teacher);
  for (const teacher of ["Eitan", "Jarvis", "", "Mira"]) assert.equal(helper(teacher), "sofia", teacher);
});
