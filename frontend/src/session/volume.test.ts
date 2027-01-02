import assert from "node:assert/strict";
import { test } from "node:test";
import { SILENT_S, SOFT, Volume, WAITS_S } from "./volume.ts";

/** The part of an AudioParam that is used, as the standard describes it. */
class Param {
  list: { to: number; at: number; tau: number }[] = [];
  setTargetAtTime(to: number, at: number, tau: number) {
    this.list.push({ to, at, tau });
    this.list.sort((a, b) => a.at - b.at);
    return this as never;
  }
  cancelScheduledValues(at: number) {
    this.list = this.list.filter((e) => e.at < at);
    return this as never;
  }
  value(t: number) {
    let v = 1;
    this.list.forEach((e, i) => {
      const end = Math.min(t, this.list[i + 1]?.at ?? t);
      if (end > e.at) v = e.to + (v - e.to) * Math.exp(-(end - e.at) / e.tau);
    });
    return v;
  }
}
const desk = () => {
  const d = { now: 10, params: [] as Param[], gone: 0 };
  return Object.assign(d, { all: new Volume(() => (d.params.push(new Param()), { node: { disconnect: () => d.gone++ } as unknown as AudioNode, gain: d.params.at(-1)! }), () => d.now) });
};

test("softer within 40 ms, never in one step, and by itself back when nobody says anything", () => {
  const d = desk();
  d.all.of(3);
  d.all.soft(3);
  const p = d.params[0];
  assert.ok(p.value(10.04) < SOFT + 0.05);
  for (let t = 10; t < 11.5; t += 1 / 24000) assert.ok(Math.abs(p.value(t + 1 / 24000) - p.value(t)) < 0.004, `a click at ${t}`);
  assert.ok(Math.abs(p.value(10.8) - SOFT) < 0.001);
  assert.equal(d.all.waited(3), false);
  d.now = 10 + WAITS_S;
  assert.deepEqual([d.all.waited(3), d.all.waited(3), d.all.isSoft(3)], [true, false, false]);
  assert.ok(p.value(11.1) > 0.98);
});

test("it was nothing: back at once; twice in a row, and another answer, change nothing", () => {
  const d = desk();
  d.all.of(3);
  assert.equal(d.all.loud(3), false);
  d.all.soft(3);
  d.now = 10.2;
  assert.deepEqual([d.all.loud(4), d.all.loud(3), d.all.loud(3)], [false, true, false]);
  assert.ok(d.params[0].value(10.35) > 0.97);
  assert.ok(d.params[0].value(12) > 0.999);
});

test("interrupted: silent within 45 ms, also when he was soft, and the next answer is as loud as ever", () => {
  for (const before of [false, true]) {
    const d = desk();
    d.all.of(3);
    if (before) d.all.soft(3), (d.now = 10.1);
    const at = d.all.silence(3), p = d.params[0];
    assert.ok(at - d.now <= 0.06 && at - d.now >= SILENT_S - 1e-9);
    assert.ok(p.value(at) < 0.004);
    assert.ok(p.value(at + 3) < 1e-6, "it must not come back by itself");
    d.all.of(4);
    assert.equal(d.params[1].value(d.now + 1), 1);
  }
});
