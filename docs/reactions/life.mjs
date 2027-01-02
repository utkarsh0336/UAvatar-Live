// The part of measure.py with the face of the page: plays the calls through Life and looks at the poses, as an eye would see them, not at what was ordered.
import { readFileSync } from "node:fs";
import { Life } from "../../frontend/src/visit/alive.ts";

const calls = JSON.parse(readFileSync(process.argv[2], "utf8")), RATE = 30, GRAVE = ["bad_news", "trouble", "mixed", "after_serious"];
const seeded = (s) => () => ((s = (s * 16807) % 2147483647) - 1) / 2147483646;

/** The reactions that begin in the poses, each with its time in seconds. A head to the side cannot be told from its usual settling, so it is not counted. */
function seen(x) {
  const out = [], up = (of, least, name) => {
    let low = of(x[0]), on = false;
    x.forEach((p, i) => {
      const v = of(p);
      if (!on && v > low + least) (on = true), out.push([i / RATE, name]);
      if (on && v < low + least / 2) (on = false), (low = v);
      if (!on) low = Math.min(low + 0.002, v);
    });
  };
  up((p) => p.glad, 0.25, "warm_smile");
  up((p) => Math.max(0, p.serious - 0.36), 0.06, "serious_look"); // concern or firm. Up to 0.36 his resting mouth goes by itself
  up((p) => p.brows, 0.2, "brow_raise");
  for (let i = 6, last = -9; i < x.length; i++) {
    if (x[i].down - x[i - 6].down <= 1.2) continue;
    const t = i / RATE;
    if (t - last > 1.3) out.push([t, "nod"]);
    else if (t - last > 0.3 && out.at(-1)[1] === "nod") out.at(-1)[1] = "double_nod";
    last = t;
  }
  for (let i = 0, down = 0; i < x.length; i++) {
    down = x[i].lids > 0.5 ? down + 1 : 0;
    if (down === 6) out.push([i / RATE, "slow_lids"]); // a blink is over after five pictures
  }
  return out.sort((a, b) => a[0] - b[0]);
}

const sum = { off: null, on: null };
for (const way of ["off", "on"]) {
  const s = (sum[way] = { reactions: 0, listens: 0, fits: 0, never: 0, all: 0, smiles: 0, grave: 0, answered: 0, lines: 0, still: 0, thrice: 0, kinds: {} });
  for (const call of calls) {
    const life = new Life(seeded(call.seed)), cues = call.cues.filter(([, c]) => way === "on" || c.type !== "reaction"), x = [], open = [], states = [[0, "listening"], ...call.states];
    if (way === "on") life.take({ type: "reacts" });
    let state = "listening";
    for (let i = 0; i < call.seconds * RATE; i++) {
      const t = i / RATE;
      while (states.length && states[0][0] <= t) state = states.shift()[1];
      while (cues.length && cues[0][0] <= t) life.take(cues.shift()[1]);
      const talks = state === "speaking";
      x.push(life.step(100 + t, { speaking: talks, covered: talks, state }));
      open.push(!talks);
    }
    const all = seen(x).filter(([t]) => open[Math.round(t * RATE)]);
    s.reactions += all.length;
    s.listens += open.filter(Boolean).length / RATE / 60;
    for (const [, name] of all) s.kinds[name] = (s.kinds[name] ?? 0) + 1;
    s.thrice += all.filter(([, n], i) => i > 1 && all[i - 1][1] === n && all[i - 2][1] === n).length;
    for (const line of call.lines) {
      const here = all.filter(([t]) => t >= line.from && t < line.to).map(([, n]) => n);
      s.lines++;
      s.answered += here.length ? 1 : 0;
      s.all += here.length;
      s.fits += here.filter((n) => (n === "serious_look" ? line.grave : line.may.includes(n) || (n === "brow_raise" && line.may.includes("brief_surprise")))).length;
      s.never += here.filter((n) => (n === "serious_look" ? !line.grave : line.never.includes(n))).length;
      if (GRAVE.includes(line.kind)) (s.grave++, (s.smiles += here.includes("warm_smile") ? 1 : 0));
    }
    // The longest time in which neither head nor eyelids nor mouth visibly change.
    for (let a = 0, i = 1; i < x.length; i++) {
      const moved = ["down", "turn", "tilt"].some((k) => Math.abs(x[i][k] - x[a][k]) > 0.5) || x[i].lids > 0.3 || Math.abs(x[i].glad - x[a].glad) > 0.1 || Math.abs(x[i].serious - x[a].serious) > 0.1;
      if (moved || !open[i]) a = i;
      else s.still = Math.max(s.still, (i - a) / RATE);
    }
  }
}
const row = (what, of) => console.log(`| ${what} | ${of(sum.off)} | ${of(sum.on)} |`), share = (a, b) => `${Math.round((100 * a) / b)} % (${a} of ${b})`;
console.log(`${calls.length} calls of ${calls[0].seconds / 60} minutes, ${sum.on.lines} judged lines\n\n| | off | on |\n|---|---|---|`);
row("reactions in a minute of listening", (s) => (s.reactions / s.listens).toFixed(1));
row("reactions after a line that fit it", (s) => share(s.fits, s.all));
row("reactions after a line that never fit it", (s) => share(s.never, s.all));
row("lines with a reaction before the answer", (s) => share(s.answered, s.lines));
row("smiles at bad news, a trouble or soon after", (s) => share(s.smiles, s.grave));
row("longest stillness while he listens", (s) => `${s.still.toFixed(1)} s`);
row("the same reaction three times in a row", (s) => s.thrice);
console.log("\n" + ["off", "on"].map((w) => `${w}: ${Object.entries(sum[w].kinds).map(([k, n]) => `${k} ${n}`).join(", ")}`).join("\n"));
