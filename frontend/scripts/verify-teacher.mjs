/**
 * The page "#teacher" of the Avatar Trainer (prompt 6), in a real browser: Eitan is trained in practice mode, then he teaches the sample lesson.
 *
 *   node scripts/verify-teacher.mjs [folder for pictures]
 *
 * It starts `python -m trainer try` (a copy of the sample files, deleted at the end). Checked: the length of the lesson, the label of practice mode,
 * every part appears with its word, the tip on the stroke at ten moments, the face inside the picture, every finished line readable,
 * twenty random stops and go-ons in real time, six pictures of the lesson and one at the width of a phone.
 */
import { spawn } from "node:child_process";
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";

const { TRAINER_PORT = "8796", TRAINER_PAGE = "5181" } = process.env;
const BASE = `http://127.0.0.1:${TRAINER_PAGE}/`;
const OUT = process.argv[2];
if (OUT) mkdirSync(OUT, { recursive: true });
let failed = 0;
const began = Date.now(), seconds = () => ((Date.now() - began) / 1000).toFixed(0).padStart(3);
const check = (name, ok, detail = "") => {
  console.log(`${ok ? "PASS" : "FAIL"} ${seconds()} s  ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

const site = spawn("python", ["-m", "trainer", "try"], {
  cwd: new URL("../..", import.meta.url), stdio: ["pipe", "ignore", "inherit"], env: { TRAINER_PRACTICE_PACE: "0.1", ...process.env, TRAINER_PORT, TRAINER_PAGE, TRAINER_UNTIL_CLOSED: "1" },
});
const api = async (path, body) => {
  const r = await fetch(`${BASE}trainer${path}`, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  const answer = await r.json().catch(() => null);
  if (!r.ok) throw new Error(`${path}: ${r.status} ${JSON.stringify(answer)}`);
  return answer;
};
const until = async (state, most = 600) => {
  for (let i = 0; i < most; i++) {
    const a = await api("/avatars/eitan");
    if (a.state === state) return a;
    if (["stopped", "failed"].includes(a.state)) throw new Error(`Eitan: ${a.state}: ${a.problem?.say}`);
    await wait(1000);
  }
  throw new Error(`Eitan did not come to “${state}”.`);
};

let browser;
try {
  for (let i = 0; !(await api("/avatars").catch(() => null)); i++) {
    if (i > 160 || site.exitCode !== null) throw new Error("The try-out did not start. Try it by hand: python -m trainer try");
    await wait(250);
  }
  // Eitan in practice mode: the pictures and voices, the first yes, the training. Nothing is rented or charged.
  await api("/avatars/eitan/check", { place: "practice", limit_inr: 5000 });
  const checked = await until("first_yes");
  await api("/avatars/eitan/approve", { which: "first", voice: checked.voices[0].id });
  await api("/avatars/eitan/train", { place: "practice", gpus: 6, limit_inr: 50000 });
  await until("second_yes");
  check("Eitan is trained in practice mode", true);

  browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: ["--autoplay-policy=no-user-gesture-required", "--mute-audio"] });
  const errors = [];
  const open = async (viewport, learn = true) => {
    const context = await browser.newContext({ viewport, deviceScaleFactor: 1 });
    await context.addInitScript(() => {
      const play = HTMLMediaElement.prototype.play;
      window.sounds = [];
      HTMLMediaElement.prototype.play = function () {
        if (!window.sounds.includes(this)) window.sounds.push(this);
        return play.call(this);
      };
    });
    const page = await context.newPage();
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => m.type() === "error" && errors.push(`${m.text()} ${m.location().url}`));
    page.on("response", (r) => r.status() >= 400 && errors.push(`${r.status()} ${r.url()}`));
    await page.goto(`${BASE}#teacher/eitan`);
    await page.waitForFunction(() => window.__lesson && window.__teacher, null, { timeout: 30000 });
    await page.evaluate(() => window.__lesson.ready());
    if (learn) await page.evaluate(() => window.__lesson.learn()); // the whole plan from the session, for the checks of the whole lesson
    return page;
  };
  const page = await open({ width: 1440, height: 1000 });
  const L = await page.evaluate(() => ({ length: __lesson.length, cues: __lesson.cues, groups: __lesson.groups, lines: __lesson.lines, all: __lesson.all }));
  check("the lesson runs about two minutes", L.length > 90 && L.length < 130, `${L.length.toFixed(1)} s`);
  check("practice mode says so", await page.getByText("Practice: still pictures and a stand-in voice").isVisible());
  check("an AI teacher is not shown as a real person", await page.getByText("an AI teacher, not a real person").isVisible());

  // Each part appears with its word: its strokes begin while its words are spoken (or within 0.6 s after, coming from another line).
  const late = await page.evaluate(() => {
    const said = Object.fromEntries(__lesson.cues.filter((c) => c.what === "say").map((c) => [c.step, c]));
    return __lesson.cues.filter((c) => c.what === "write" && /^\d+$/.test(c.id)).map((c) => ({ step: c.step, id: c.id, from: c.at - said[c.step].at }));
  });
  const lesson = await api("/avatars/eitan").then((a) => a.others.find((r) => r.id === "lesson").file).then((f) => api(`/avatars/eitan/files/${f}`));
  const off = late.filter(({ step, id, from }) => {
    const s = lesson.steps.find((x) => x.id === step), p = s.parts[Number(id)];
    return s.event === "board.write" && (from < p.at - 0.01 || from > p.at + p.speech_seconds + 0.61);
  });
  check("each part appears with its word", off.length === 0, off.map((o) => `${o.step}/${o.id}`).join(", "));
  const silent = (() => {
    const said = L.cues.filter((c) => c.what === "say").sort((a, b) => a.at - b.at), waits = L.cues.filter((c) => c.what === "wait");
    return said.slice(1).map((c, i) => [said[i].at + said[i].seconds, c.at]).filter(([a, b]) => b - a > 1 && !waits.some((w) => w.at <= a + 0.05 && w.at + w.seconds + 1.4 >= b));
  })();
  check("no silence longer than a second without a reason", silent.length === 0, silent.map(([a, b]) => `${a.toFixed(1)}–${b.toFixed(1)}`).join(", "));

  // The tip on the stroke, at ten moments while he writes.
  const tips = await page.evaluate(() => {
    const writing = __lesson.groups.filter((g) => !__lesson.cues.some((c) => c.step === g.step && c.id === "glow"));
    const ten = Array.from({ length: 10 }, (_, i) => writing[Math.floor(((i + 0.5) * writing.length) / 10)]);
    return ten.map((g) => {
      const t = (g.start + g.end) / 2, s = __lesson.scene(t);
      return { t, pose: s.pose, far: s.tip && s.pen ? Math.hypot(s.tip[0] - s.pen.at[0], s.tip[1] - s.pen.at[1]) : null };
    });
  });
  check("the tip lies on the stroke at ten moments (6 px at most)", tips.every((x) => x.far !== null && x.far <= 6), tips.map((x) => `${x.t.toFixed(1)} s ${x.far?.toFixed(1)}`).join(", "));

  // His face never leaves the picture: the head stays below the upper edge, and he never goes more than 150 pixels to the left.
  const outside = await page.evaluate(() => {
    const out = [];
    for (let t = 0; t < __lesson.length; t += 0.2) {
      const s = __lesson.scene(t), shown = s.shown.k >= 0.5 ? s.shown.to : s.shown.from, top = __lesson.poses[shown]?.top;
      if ((top != null && top + s.offset[1] < 0) || s.offset[0] < -150) out.push(t.toFixed(1));
    }
    return out;
  });
  check("the face never leaves the picture", outside.length === 0, outside.slice(0, 5).join(", "));

  // He is always in the picture of the board: at every fifth of a second some of him is drawn.
  const gone = await page.evaluate(() => {
    const out = [];
    for (let t = 0; t < __lesson.length; t += 0.2) if (__lesson.drawn(t) === 0) out.push(t.toFixed(1));
    return out;
  });
  check("he is always in the picture", gone.length === 0, gone.slice(0, 5).join(", "));

  // A finished line can be read: after it, before the next line or page, there is a moment in which he covers none of it.
  const unread = await page.evaluate(() => {
    const bad = [];
    const writing = __lesson.groups;
    for (const [n, page] of __lesson.lines.entries()) for (const line of page) {
      const end = Math.max(...writing.filter((g) => g.step === line.step).map((g) => g.end));
      const next = writing.find((g) => g.start > end + 0.01 && g.step !== line.step)?.start ?? __lesson.length;
      const pageTurn = __lesson.cues.find((c) => c.what === "page" && c.at > end)?.at ?? Infinity;
      let seen = false;
      for (let t = end; t < Math.min(next, pageTurn); t += 0.25) if (__lesson.covered(t).find((x) => x.step === line.step)?.hidden === 0) { seen = true; break; }
      if (!seen) bad.push(`page ${n + 1} line ${line.line} “${line.text}”`);
    }
    return bad;
  });
  check("every finished line can be read", unread.length === 0, unread.join("; "));

  // Six pictures of the lesson, as the board shows them.
  const at = async (t, name) => {
    await page.evaluate((t) => __lesson.go(t, false), t);
    await page.waitForFunction((t) => Math.abs(window.__teacher.t - t) < 0.01, t);
    await wait(150);
    if (OUT) await page.locator(".tc-frame").screenshot({ path: `${OUT}/teacher_${name}.png` });
  };
  const when = (step, what, k = 0.5) => { const c = L.cues.find((c) => c.step === step && c.what === what); return c.at + c.seconds * k; };
  await at(1, "1_close_up_hello");
  await at(when("s04", "say", 0.55), "2_writes_line_1");
  await at(when("s08", "say", 0.6), "3_points");
  await at(when("s09", "say", 0.7), "4_writes_line_2");
  await at(when("s16", "say", 0.9), "5_underlines_the_answer");
  await at(when("s20", "say", 0.5), "6_new_page_faces_the_class");
  check("six pictures of the lesson", true, OUT ? `in ${OUT}` : "no folder given");

  // Twenty random stops and go-ons while it plays in real time: no stroke lost or doubled.
  await page.evaluate(() => __lesson.go(0, true));
  let random = 11;
  const next = () => (random = (random * 16807) % 2147483647) / 2147483647;
  const wrong = [];
  for (let i = 0; i < 20; i++) {
    await wait(1500 + next() * 3500);
    await page.getByRole("button", { name: "Pause" }).click();
    await wait(200);
    const { t, strokes, page: shown } = await page.evaluate(() => ({ ...window.__teacher }));
    const expected = await page.evaluate(([t, shown]) => window.__lesson.counted(t) - (shown > 0 ? window.__lesson.counted((__lesson.cues.find((c) => c.what === "page")?.at ?? 0) - 1e-3) : 0), [t, shown]);
    if (strokes !== expected) wrong.push(`${t.toFixed(1)} s: ${strokes} strokes, ${expected} expected`);
    await page.getByRole("button", { name: "Go on" }).click();
  }
  await page.evaluate(() => __lesson.go(__lesson.length, false));
  await wait(200);
  const end = await page.evaluate(() => ({ strokes: __lesson.counted(__lesson.length), all: __lesson.all }));
  check("twenty random stops and go-ons: no stroke lost or doubled", wrong.length === 0 && end.strokes === end.all, wrong.join("; ") || `${end.all} strokes`);
  check("one step back goes to the beginning of the step", await (async () => {
    await page.evaluate(() => __lesson.go(40, false));
    await page.getByRole("button", { name: "One step back" }).click();
    await wait(200);
    const t = await page.evaluate(() => window.__teacher.t);
    return t < 40 && L.cues.some((c) => Math.abs(c.at - t) < 0.06);
  })());
  check("the earlier page comes back", await (async () => {
    await page.evaluate(() => __lesson.go(__lesson.length - 2, false));
    await page.getByRole("button", { name: "Page 1" }).click();
    await wait(200);
    return (await page.evaluate(() => window.__teacher.page)) === 0;
  })());

  const phone = await open({ width: 390, height: 844 });
  await phone.evaluate((t) => __lesson.go(t, false), when("s09", "say", 0.7));
  await wait(300);
  const wide = await phone.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  if (OUT) await phone.screenshot({ path: `${OUT}/teacher_7_phone.png`, fullPage: true });
  check("at the width of a phone nothing is too wide", wide <= 0, `${wide} px`);

  for (const p of [page, phone]) await p.context().close(); // each page holds its sounds and pictures

  // The live session: the whole lesson in real time from the beginning, with the plan as the server sends it, and the connection cut ten times.
  const live = await open({ width: 1440, height: 1000 }, false);
  const delay = Number(process.env.TRAINER_LIVE_DELAY ?? 0);
  await live.evaluate(() => __lesson.go(0, true));
  let luck = 5;
  const chance = () => (luck = (luck * 16807) % 2147483647) / 2147483647;
  const cuts = Array.from({ length: 10 }, () => 4 + chance() * (L.length - 12)).sort((a, b) => a - b);
  const back = [], lostStrokes = [], first = await live.evaluate(() => performance.now());
  for (const [i, at] of cuts.entries()) {
    await live.waitForFunction((at) => window.__teacher.t >= at, at, { timeout: 120000 });
    const before = await live.evaluate(() => ({ strokes: __lesson.counted(window.__teacher.t), stroke: __lesson.live().stroke, t: window.__teacher.t }));
    const cutAt = Date.now();
    await live.evaluate(() => __lesson.cut());
    await live.waitForFunction((n) => __lesson.live().back >= n && __lesson.live().open, i + 1, { timeout: 30000 }).catch(() => null);
    const after = await live.evaluate(() => ({ ...__lesson.live(), t: window.__teacher.t, strokes: __lesson.counted(window.__teacher.t) }));
    back.push({ seconds: (Date.now() - cutAt) / 1000, ok: after.open && after.back >= i + 1 && after.t >= before.t && after.strokes >= before.strokes });
    if (after.strokes < before.strokes) lostStrokes.push(`${before.t.toFixed(1)} s`);
  }
  await live.waitForFunction((end) => window.__teacher.t >= end - 0.05, L.length, { timeout: 120000 }).catch(() => null);
  const ended = await live.evaluate(() => ({ t: window.__teacher.t, strokes: __lesson.counted(window.__teacher.t), all: __lesson.all, ...__lesson.live(), took: (performance.now()) / 1000 }));
  const took = ended.took - first / 1000;
  check("the sample lesson runs through the live session, with the plan a few seconds ahead", ended.t >= L.length - 0.05 && ended.strokes === L.all,
    `${ended.strokes} of ${L.all} strokes, ${took.toFixed(0)} s for a lesson of ${L.length.toFixed(0)} s, ${delay * 1000} ms on each way of the line`);
  check("the connection cut ten times: each time the lesson goes on at the right stroke within 30 s", back.length === 10 && back.every((b) => b.ok) && !lostStrokes.length,
    `back after ${back.map((b) => b.seconds.toFixed(1)).join(", ")} s${lostStrokes.length ? `; strokes lost at ${lostStrokes.join(", ")}` : ""}`);

  // Stop happens in the browser at once: the voice and the pen within a quarter of a second, whatever the line does.
  await live.evaluate(() => __lesson.go(30, true));
  await wait(2500);
  const stop = await live.evaluate(async () => {
    const sounding = window.sounds.filter((s) => !s.paused && s.tagName === "AUDIO").length;
    const began = performance.now();
    [...document.querySelectorAll("button")].find((b) => b.textContent === "Pause").click();
    let last = window.__teacher.t, still = 0;
    while (still < 3) {
      await new Promise((r) => requestAnimationFrame(r));
      const t = window.__teacher.t;
      still = t === last ? still + 1 : 0;
      last = t;
    }
    return { sounding, playing: window.sounds.filter((s) => !s.paused && s.tagName === "AUDIO").length, seconds: (performance.now() - began) / 1000 };
  });
  check(`"stop" works within 0.25 seconds, with ${delay * 1000} ms of delay on the line`, stop.sounding > 0 && stop.playing === 0 && stop.seconds <= 0.25,
    `${(stop.seconds * 1000).toFixed(0)} ms until the clock stood still (3 pictures); sounds playing before ${stop.sounding}, after ${stop.playing}`);
  await live.context().close();
  // Clips mode: the drawn clips of practice mode play during the movements, cut out by their masks.
  const clips = await (await browser.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
  clips.on("pageerror", (e) => errors.push(e.message));
  clips.on("response", (r) => r.status() >= 400 && errors.push(`${r.status()} ${r.url()}`));
  await clips.goto(`${BASE}#teacher/eitan/clips`);
  await clips.waitForFunction(() => window.__lesson, null, { timeout: 30000 });
  await clips.evaluate(() => window.__lesson.learn());
  const moved = L.cues.filter((c) => c.what === "movement").slice(0, 4);
  const cut = [];
  for (const m of moved) cut.push({ id: m.id, ...(await clips.evaluate((t) => __lesson.opaque(t), m.at + m.seconds / 2)) });
  check("clips mode plays the clips of the movements, cut out by their masks", cut.every((c) => c.clip && c.share > 0.05 && c.share < 0.6), cut.map((c) => `${c.id} ${c.clip ? "clip" : "still"} ${(c.share * 100).toFixed(0)} %${c.share > 0.05 ? "" : ` ${JSON.stringify(c.state)}`}`).join(", "));
  const onBoard = await clips.evaluate(() => __lesson.cues.filter((c) => c.what === "movement").map((c) => c.at + c.seconds * 0.4).find((t) => __lesson.scene(t).view === "board"));
  await clips.evaluate((t) => __lesson.go(t, false), onBoard);
  await wait(800);
  if (OUT) await clips.locator(".tc-frame").screenshot({ path: `${OUT}/teacher_8_clip.png` });
  check("no errors in the page", errors.length === 0, errors.slice(0, 3).join(" | "));
} catch (e) {
  check("the test itself went to the end", false, e.message);
} finally {
  await browser?.close();
  site.stdin.end();
  await new Promise((done) => (site.exitCode !== null ? done() : site.on("exit", done)));
}
console.log(failed ? `${failed} check(s) failed` : "All checks passed");
process.exit(failed ? 1 : 0);
