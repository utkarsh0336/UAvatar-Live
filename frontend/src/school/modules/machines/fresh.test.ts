/** node --test: an open page never says "Works" about something that nobody has heard of for a while. */
import assert from "node:assert/strict";
import test from "node:test";
import { apart, ASK_EVERY, heardGood, heardNothing, lineOf, OLD_AFTER, shown, tabIn, troubles, unsure, type StateWord, type Thing } from "./fresh.ts";

const T = Date.parse("2026-12-27T10:00:00Z");
const thing = (what: string, state: StateWord = "works", group: Thing["group"] = "school"): Thing =>
  ({ what, group, state, why: "", since: "2026-12-27T09:00:00Z", checked_at: "2026-12-27T10:00:00Z", answered_at: "2026-12-27T10:00:00Z", practice: false, numbers: {} });
const all = [thing("school"), thing("database"), thing("pages"), thing("trainer", "off", "module1"), thing("runpod", "not_set_up", "gpu"), thing("memory", "works", "pc")];
const words = (things: Thing[]) => Object.fromEntries(things.map((x) => [x.what, x.state]));

test("a fresh answer stands as the service said it", () => {
  const heard = heardGood(all, T);
  assert.equal(lineOf(heard, T + ASK_EVERY), "fresh");
  assert.deepEqual(shown(heard, T + ASK_EVERY), all);
});

test("without an answer everything is not checked, within a minute and without a new answer from anywhere", () => {
  const heard = heardGood(all, T); // the service is gone, and the question that is on its way never comes back
  assert.ok(OLD_AFTER + 5_000 < 60_000);
  const seen = words(shown(heard, T + OLD_AFTER + 1));
  assert.deepEqual(seen, { school: "not_checked", database: "not_checked", pages: "not_checked", trainer: "not_checked", runpod: "not_set_up", memory: "not_checked" });
  assert.equal(shown(heard, T + OLD_AFTER + 1)[0].answered_at, "2026-12-27T10:00:00Z", "the time of the last answer stays beside it");
});

test("one failed question is enough: the page does not wait until the old answer is old", () => {
  const heard = heardNothing(heardGood(all, T), "no_line", T + ASK_EVERY);
  assert.equal(lineOf(heard, T + ASK_EVERY), "silent");
  assert.ok(!Object.values(words(shown(heard, T + ASK_EVERY))).includes("works"));
});

test("the database is gone: the service answers, the database is down since the first failed question, the rest nobody knows", () => {
  let heard = heardNothing(heardGood(all, T), "no_database", T + 15_000);
  heard = heardNothing(heard, "no_database", T + 30_000);
  const now = shown(heard, T + 31_000), by = Object.fromEntries(now.map((x) => [x.what, x]));
  assert.deepEqual(words(now), { school: "works", database: "down", pages: "not_checked", trainer: "not_checked", runpod: "not_set_up", memory: "not_checked" });
  assert.equal(by.database.since, new Date(T + 15_000).toISOString());
  assert.equal(by.school.answered_at, new Date(T + 30_000).toISOString());
  assert.equal(lineOf(heard, T + 30_000 + OLD_AFTER + 1), "silent", "and when the service falls silent too, that word gets old as well");
});

test("something may still run stays, whatever happens to the line", () => {
  const heard = heardGood([{ ...thing("modal", "down", "gpu"), why: "something_runs" }], T);
  assert.equal(shown(heardNothing(heard, "no_line", T), T + 600_000)[0].why, "something_runs");
});

test("after a good answer everything is as before", () => {
  const heard = heardGood(all, T + 90_000);
  assert.equal(lineOf(heard, T + 91_000), "fresh");
  assert.equal(heard.failed, undefined);
});

test("a name in a sentence of the other direction stands apart", () => {
  assert.equal(apart("Platform Practice"), "\u2068Platform Practice\u2069");
  assert.equal(apart(""), "");
});

test("the sentence on top: what needs a look, the worst first, with its tab", () => {
  assert.deepEqual(troubles(all), []);
  const busy = { ...thing("processor", "slow", "pc"), why: "processor_busy" }, gone = { ...thing("pages", "down"), why: "pages_off" };
  assert.deepEqual(troubles([...all, busy, gone]), [{ what: "pages", why: "pages_off", bad: true, tab: "services" }, { what: "processor", why: "processor_busy", bad: false, tab: "pc" }]);
  assert.deepEqual(troubles(all, { why: "near" }).map((x) => x.tab), ["money"]);
  assert.equal(unsure(all), false);
  assert.equal(unsure([{ ...thing("pages", "not_checked"), why: "old_look" }]), true, "an old look is no 'everything works'");
});

test("the tab stands in the address", () => {
  assert.equal(tabIn("/machines?tab=alarms"), "alarms");
  assert.equal(tabIn("/machines"), "services");
  assert.equal(tabIn("/machines?tab=nothing"), "services");
});
