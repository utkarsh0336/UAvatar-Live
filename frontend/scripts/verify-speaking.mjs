/**
 * His speaking films in the running lesson, in real time: the film follows the sound, the camera cuts where a turn has no clip, and pause, question, back and the buttons work.
 *
 *   REAL=<data folder> node scripts/verify-speaking.mjs [folder for pictures]      an avatar whose lesson has films (python -m trainer gpu films)
 *   PRACTICE=1 takes also practice films
 */
import { spawn } from "node:child_process";
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";

const { TRAINER_PORT = "8807", TRAINER_PAGE = "5192", REAL, PRACTICE } = process.env, OUT = process.argv[2], BASE = `http://127.0.0.1:${TRAINER_PAGE}/`;
if (!REAL) throw new Error("REAL=<data folder> node scripts/verify-speaking.mjs");
if (OUT) mkdirSync(OUT, { recursive: true });
let failed = 0, browser;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const check = (name, ok, detail = "") => {
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};
const site = spawn("python", ["-m", "trainer", "try", REAL], { cwd: new URL("../..", import.meta.url), stdio: ["pipe", "ignore", "inherit"], env: { ...process.env, TRAINER_PORT, TRAINER_PAGE, TRAINER_UNTIL_CLOSED: "1" } });
try {
  for (let i = 0; !(await fetch(`${BASE}trainer/avatars`).then((r) => r.ok).catch(() => false)); i++) {
    if (i > 240 || site.exitCode !== null) throw new Error("The try-out did not start. Try it by hand: python -m trainer try <data folder>");
    await wait(250);
  }
  browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required", "--mute-audio", "--disable-gpu", "--enable-unsafe-swiftshader"] });
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 1000 } })).newPage(), errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.goto(`${BASE}#teacher/eitan${PRACTICE ? "/clips" : ""}`);
  await page.waitForFunction(() => window.__lesson && window.__teacher, null, { timeout: 60000 });
  await page.evaluate(async () => { await __lesson.ready(); await __lesson.learn(); });
  const shot = (name) => OUT && page.locator(".tc-frame").screenshot({ path: `${OUT}/${name}.png` });
  const now = () => page.evaluate(() => ({ t: __teacher.t, camera: __teacher.camera, film: __teacher.film, asks: __teacher.asks }));
  const click = (name) => page.getByRole("button", { name, exact: true }).click();
  const { films, stretches, length } = await page.evaluate(() => ({ length: __lesson.length, films: __lesson.films.films.map((f) => ({ id: f.id, what: f.what, near: f.near })),
    stretches: __lesson.films.stretches.map((s) => ({ begins: s.film.sentences.map((x) => x.at - s.starts + s.from), id: s.film.id, from: s.from, until: s.until, near: s.near, starts: s.starts })) }));
  check("the lesson has speaking films", stretches.length > 0, stretches.map((s) => `${s.id} ${s.from.toFixed(1)}–${s.until.toFixed(1)} s ${s.near ? "near" : "at the board"}`).join(", "));
  const silent = films.some((f) => f.what !== "speak");

  await wait(1500);
  let is = await now();
  check("before the lesson begins he waits", (is.film?.key ?? "").startsWith("film") && !stretches.some((s) => is.film.key.startsWith(`film ${s.id}`)), is.film?.key);

  // In real time: every picture of the page is asked how far the film is from the sound.
  const follow = async (from, seconds) => {
    await page.evaluate((t) => __lesson.go(t, true), from);
    return page.evaluate(async (seconds) => {
      const out = [], end = performance.now() + seconds * 1000;
      while (performance.now() < end) {
        await new Promise((r) => requestAnimationFrame(r));
        const { t, film, camera } = __teacher, sound = window.__sound?.();
        out.push({ t, camera, key: film?.key ?? "", apart: film?.shows != null ? film.shows - film.wanted : null, sound });
      }
      return out;
    }, seconds);
  };
  const long = stretches.filter((s) => s.until - s.from > 4), first = long.find((s) => !s.near) ?? long[0], near = long.find((s) => s.near); // one of each camera
  for (const s of [first, near].filter(Boolean)) {
    const seconds = Math.min(8, s.until - s.from - 0.6), seen = (await follow(Math.max(0, s.from - 1), seconds + (s.from > 1 ? 1 : 0))).filter((x) => x.t >= s.from && x.t < s.until);
    const mine = seen.filter((x) => x.key.startsWith(`film ${s.id}`)), starts = (x) => s.begins.some((b) => x.t > b - 0.1 && x.t < b + 0.45); // a browser needs a moment to begin a sound
    const settled = mine.filter((x) => x.t > s.from + 1 && !starts(x)), begun = Math.max(0, ...mine.filter((x) => x.t > s.from + 1 && starts(x)).map((x) => Math.abs(x.apart))), far = settled.map((x) => Math.abs(x.apart)).sort((a, b) => a - b);
    check(`${s.id}: his film is there from the cut on`, mine.length > 0 && mine[0].t - s.from < 0.35 && mine.length > 0.9 * seen.length, `${mine.length} of ${seen.length} pictures, the first at ${mine[0]?.t.toFixed(2)} s`);
    check(`${s.id}: the film is at most 0.04 s from the sound`, far.length > 5 && far[Math.floor(far.length * 0.95)] <= 0.04, `in the middle ${(settled.map((x) => x.apart).sort((a, b) => a - b)[Math.floor(settled.length / 2)] ?? NaN).toFixed(3)} s, 19 of 20 pictures within ${(far[Math.floor(far.length * 0.95)] ?? NaN).toFixed(3)} s, the worst ${far.at(-1)?.toFixed(3)} s, ${far.length} pictures`);
    check(`${s.id}: where a sentence begins, at most 0.15 s`, begun <= 0.15, `the worst ${begun.toFixed(3)} s`);
    const off = settled.filter((x) => Math.abs(x.apart) > 0.04);
    if (off.length) console.log(`      further away: ${off.map((x) => `${x.t.toFixed(2)} s ${x.apart.toFixed(3)}`).slice(0, 24).join(", ")}`);
  }
  await follow(first.from + 2, 1.5);
  await shot("1_speaks");
  await click("Pause");
  await wait(120);
  is = await now();
  const stood = is.t;
  check("pause: he stops speaking at once", !is.film?.key.startsWith(`film ${first.id}`), `${is.film?.key || "no film"}, ${is.camera}`);
  if (silent) check("pause: he waits in a film that goes on", await (async () => { const a = (await now()).film; await wait(700); const b = (await now()).film; return b.shows > a.shows; })());
  await wait(400);
  await shot("2_pause");
  await click("Go on");
  await wait(900);
  is = await now();
  check("go on: his film goes on where it stopped", is.film?.key.startsWith(`film ${first.id}`) && Math.abs(is.film.shows - is.film.wanted) < 0.15 && is.t > stood && is.t < stood + 2, `${stood.toFixed(2)} s, now ${is.t.toFixed(2)} s, ${((is.film?.shows ?? 0) - (is.film?.wanted ?? 0)).toFixed(3)} s apart`);
  await page.evaluate((t) => __lesson.go(t, true), first.until - 1);
  await wait(300);
  await click("One step back");
  await wait(150);
  is = await now();
  check("one step back: the film goes back too", is.t < first.until - 1.5 && (is.film?.key ?? "").startsWith("film") && Math.abs(is.film.shows - is.film.wanted) < 0.35, `${(first.until - 1).toFixed(2)} s, then ${is.t.toFixed(2)} s, ${is.film?.key}`);

  // A question in the middle of a sentence. Without the answer model he says that he is not sure: also that is filmed.
  await page.locator("#tc-question").fill("What does three x mean?");
  await page.keyboard.press("Enter");
  await wait(250);
  is = await now();
  check("a question: he is silent at once and listens", is.asks && !is.film?.key.startsWith(`film ${first.id}`), `${is.camera}, ${is.film?.key || "no film"}`);
  await shot("3_question");
  const answers = [];
  for (const end = Date.now() + 40000; Date.now() < end; await wait(100)) {
    const x = await page.evaluate(() => ({ asks: __teacher.asks, key: __teacher.film?.key ?? "", camera: __teacher.camera, says: __lesson.asking.voice?.text ?? "", lasts: __lesson.asking.voice?.lasts, apart: __teacher.film?.shows != null ? __teacher.film.shows - __teacher.film.wanted : null }));
    if (!x.asks) break;
    if (x.says) answers.push(x);
    if (x.says && answers.length === 12) await shot("4_answer");
  }
  const said = [...new Set(answers.map((a) => a.says))], filmed = answers.filter((a) => /^film (q\d|not-sure|always)/.test(a.key));
  console.log(`      he answered: ${said.map((s) => `${s} (${answers.find((a) => a.says === s).lasts.toFixed(2)} s)`).join(" | ") || "nothing"}; ${filmed.length} of ${answers.length} moments in a film of the answer${filmed.length ? `, at most ${Math.max(...filmed.map((a) => Math.abs(a.apart))).toFixed(3)} s apart` : ""}`);
  is = await now();
  check("after the answer the lesson goes on", !is.asks);

  // The buttons.
  await page.evaluate((t) => __lesson.go(t, true), first.from + 2);
  await click("Board");
  await wait(500);
  is = await now();
  check("the button Board shows the board as before", is.camera !== "near", is.camera || "as before");
  await shot("5_board");
  if (near) {
    await page.evaluate((t) => __lesson.go(t, true), near.from + 1.5);
    await wait(700);
    is = await now();
    check("the button Board in a sentence of camera 2 shows him beside the board, in step", is.camera === "board" && is.film?.key.endsWith("-board") && !/film (wait|listen)/.test(is.film.key) && Math.abs((is.film?.shows ?? 0) - (is.film?.wanted ?? 0)) < 0.15, `${is.film?.key || "as before"}, ${((is.film?.shows ?? 0) - (is.film?.wanted ?? 0)).toFixed(3)} s apart`);
  }
  await page.evaluate((t) => __lesson.go(t, true), first.from + 2);
  await click("Close-up");
  await wait(500);
  is = await now();
  check("the button for the close-up shows him near, in his film", is.camera === "near" && is.film?.key.startsWith(`film ${first.id}`));
  await click("As the lesson says");
  const cuts = await page.evaluate(() => {
    const out = [];
    for (const [a, b] of __lesson.films.alone) out.push(`${a.toFixed(1)}–${b.toFixed(1)}`);
    return out;
  });
  console.log(`      the board without him: ${cuts.join(", ") || "never"} (movements without a clip that passed)`);
  await follow(length - 2.5, 3.5);
  is = await now();
  check("after the last sentence he goes on waiting", is.t >= length - 0.05 && (is.film?.key ?? "").startsWith("film"), `${is.t.toFixed(1)} s, ${is.film?.key}`);
  await shot("6_end");
  check("no errors in the page", errors.length === 0, errors.slice(0, 3).join(" | "));
} catch (e) {
  check("the test itself went to the end", false, e.message);
} finally {
  await browser?.close().catch(() => undefined);
  site.stdin.end();
  await Promise.race([new Promise((r) => site.on("exit", r)), wait(15000)]);
  if (site.exitCode === null) site.kill();
}
console.log(failed ? `${failed} check(s) failed` : "All checks passed");
process.exit(failed ? 1 : 0);
