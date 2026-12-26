/**
 * The live face of the teacher (prompt 12), in a real browser with the stand-in "Practice face": no graphics card, nothing is rented.
 *
 *   node scripts/verify-face.mjs [folder for pictures and recordings] [--quick] [--no-questions] [--part=1|2]
 *
 * The whole lesson with five questions, once for each setting ("face on the body", "close-up; the board view only to write and point"). Chrome records its own tab with
 * its sound meanwhile, and `python -m trainer lips` measures on that recording how far the lips are from the voice, for each view on its own. Then: the mood of the face
 * follows the rules, a serious lesson stays serious, late pictures are dropped, without pictures his calm picture takes over, the width of a phone.
 * The answers are the prepared ones of the stand-in for the knowledge base. Needs the voice (envs/speech): the desktop only. `--quick`: half a minute of each lesson. `--no-questions`: nothing is asked; that is not the whole test. `--part=1`: the setting "face on the body" and everything after it, `--part=2`: the setting "close-up"; one after the other, together they are the whole test.
 */
import { execFileSync, spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { freemem, tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright-core";

const QUICK = process.argv.includes("--quick"), ASKED = process.argv.includes("--no-questions") ? [] : null, PART = process.argv.find((a) => a.startsWith("--part="))?.slice(7), DONE = new Error("This part is done."), given = process.argv.slice(2).find((a) => !a.startsWith("--"));
const { TRAINER_PORT = "8793", TRAINER_PAGE = "5178", TRAINER_ANSWERS = "8802", TRAINER_PYTHON = "python" } = process.env;
const BASE = `http://127.0.0.1:${TRAINER_PAGE}/`, ROOT = new URL("../..", import.meta.url);
if (freemem() < 6e9) {
  console.log(`This test needs 6 GB of free main memory, ${(freemem() / 1e9).toFixed(1)} GB are free. Close other programs and try again.`);
  process.exit(1);
}
const TEMP = mkdtempSync(join(tmpdir(), "verify-face-")), OUT = given ?? join(TEMP, "out");
mkdirSync(OUT, { recursive: true });
const MOST_APART = 0.1; // seconds between the lips and the voice (prompt 12)
/** The page never shows a picture that is too old. So this says whether enough of them come in time: in percent of his speaking in the lesson. */
const MOST_WITHOUT = 5;
let failed = 0;
const began = Date.now(), wait = (ms) => new Promise((r) => setTimeout(r, ms));
const check = (name, ok, detail = "") => {
  console.log(`${ok ? "PASS" : "FAIL"} ${((Date.now() - began) / 1000).toFixed(0).padStart(3)} s  ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};
// Two about the lesson, one about something else, two that he does not know.
const QUESTIONS = ["What does three x mean?", "Who will win the football game tonight?", "Why do we have to do it on both sides?", "What is the capital of France?", "Will this be in our next test?"];
const CHEERFUL = JSON.parse(readFileSync(new URL("trainer/data/expressions.json", ROOT), "utf-8")).expressions.filter((e) => !e.serious_lesson).map((e) => e.id);

const answers = spawn(TRAINER_PYTHON, ["-X", "utf8", "-m", "trainer.live.knowledge_server", TRAINER_ANSWERS], { cwd: ROOT, stdio: ["ignore", "ignore", "inherit"] });
const site = spawn("python", ["-m", "trainer", "try"], {
  cwd: ROOT, stdio: ["pipe", "ignore", "inherit"],
  env: { TRAINER_PRACTICE_PACE: "0.1", ...process.env, TRAINER_PORT, TRAINER_PAGE, TRAINER_UNTIL_CLOSED: "1", TRAINER_KNOWLEDGE: `http://127.0.0.1:${TRAINER_ANSWERS}`, TRAINER_FACE: "", TRAINER_EAR: "off", TMP: TEMP, TEMP, TMPDIR: TEMP },
});
const api = async (path, body) => {
  const r = await fetch(`${BASE}trainer${path}`, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  if (!r.ok) throw new Error(`${path}: ${r.status} ${await r.text()}`);
  return r.json();
};
const until = async (state) => {
  for (let i = 0; i < 600; i++) {
    const a = await api("/avatars/eitan");
    if (a.state === state) return a;
    if (["stopped", "failed"].includes(a.state)) throw new Error(`Eitan: ${a.state}: ${a.problem?.say}`);
    await wait(500);
  }
  throw new Error(`Eitan did not come to “${state}”.`);
};

let browser;
try {
  for (let i = 0; !(await api("/avatars").catch(() => null)); i++) {
    if (i > 240 || site.exitCode !== null) throw new Error("The try-out did not start. Try it by hand: python -m trainer try");
    await wait(250);
  }
  await api("/avatars/eitan/check", { place: "practice", limit_inr: 5000 });
  const checked = await until("first_yes");
  await api("/avatars/eitan/approve", { which: "first", voice: checked.voices[0].id });
  await api("/avatars/eitan/train", { place: "practice", gpus: 6, limit_inr: 50000 });
  const eitan = await until("second_yes");
  const folder = join(TEMP, readdirSync(TEMP).find((n) => n.startsWith("trainer-try-")), "avatars/eitan"), lessonFile = join(folder, eitan.others.find((r) => r.id === "lesson").file);
  if (process.env.TRAINER_POSES) for (const p of eitan.poses.filter((p) => p.file)) { // other pictures of the poses, to look at: <folder>/<pose>.png
    try { writeFileSync(join(folder, p.file), readFileSync(join(process.env.TRAINER_POSES, `${p.id}.png`))); } catch { /* this one stays */ }
  }

  // The tab is recorded with its sound: so Chrome must not be mute. The loudspeakers of this PC stay silent all the same, and the voice is very quiet.
  browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, ignoreDefaultArgs: ["--mute-audio"], args: ["--autoplay-policy=no-user-gesture-required", "--auto-accept-this-tab-capture",
    ...(process.env.BROWSER_CARD ? [] : ["--disable-gpu", "--enable-unsafe-swiftshader"])] }); // the graphics card belongs to the models; BROWSER_CARD=1 draws with it
  const errors = [];
  const open = async (viewport, setting = "body", more = "") => {
    const context = await browser.newContext({ viewport, deviceScaleFactor: 1, acceptDownloads: true });
    await context.addInitScript((setting) => {
      if (!sessionStorage.getItem("set")) localStorage.setItem("uavatar-trainer-speaks", setting);
      sessionStorage.setItem("set", "1");
      const play = HTMLMediaElement.prototype.play;
      HTMLMediaElement.prototype.play = function () {
        this.volume = 0.05;
        return play.call(this);
      };
      // What is shown at each moment: one row for each picture of the page.
      window.rows = [];
      const row = () => {
        const s = window.__teacher, a = window.__lesson?.asking;
        if (s) window.rows.push({ now: performance.now() / 1000, t: s.t, view: s.view, pose: s.pose, head: !!window.__lesson.poses[s.shown?.k >= 0.5 ? s.shown.to : s.shown?.from]?.head, asking: s.asks, answer: a.active && !!a.view, voice: !!a.voice, face: s.face?.expression ?? "", share: s.face?.share ?? 0 });
        requestAnimationFrame(row);
      };
      requestAnimationFrame(row);
    }, setting);
    const page = await context.newPage();
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => m.type() === "error" && errors.push(`${m.text()} ${m.location().url}`));
    page.on("response", (r) => r.status() >= 400 && errors.push(`${r.status()} ${r.url()}`));
    await page.goto(`${BASE}#teacher/eitan${more}`);
    await page.waitForFunction(() => window.__lesson && window.__teacher, null, { timeout: 30000 });
    await page.evaluate(() => window.__lesson.ready());
    await page.waitForFunction(() => window.__lesson.face.counts.came > 0, null, { timeout: 60000 }); // the face is ready
    return page;
  };
  const picture = (page, name) => page.locator(".tc-frame").screenshot({ path: `${OUT}/face_${name}.png` });

  /** The recording of the tab: only the picture of the lesson, with the sound of the page. */
  const record = (page) => page.evaluate(async () => {
    const stream = await navigator.mediaDevices.getDisplayMedia({
      video: { frameRate: 50 }, audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false, suppressLocalAudioPlayback: true }, preferCurrentTab: true, selfBrowserSurface: "include",
    });
    await stream.getVideoTracks()[0].cropTo?.(await window.CropTarget.fromElement(document.querySelector(".tc-frame")));
    const recorder = new MediaRecorder(stream, { mimeType: "video/webm;codecs=vp8,opus", videoBitsPerSecond: 3e6 }), parts = [];
    recorder.ondataavailable = (e) => parts.push(e.data);
    await new Promise((r) => { recorder.onstart = r; recorder.start(1000); });
    window.recording = { since: performance.now() / 1000, end: async () => {
      recorder.stop();
      await new Promise((r) => (recorder.onstop = r));
      stream.getTracks().forEach((t) => t.stop());
      Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob(parts)), download: "lesson.webm" }).click();
    } };
  });
  const save = async (page, name) => {
    const [file] = await Promise.all([page.waitForEvent("download"), page.evaluate(() => void window.recording.end())]);
    await file.saveAs(`${OUT}/${name}.webm`);
    return `${OUT}/${name}.webm`;
  };
  /** The seconds of the recording in which this is true, as "0-12.5,40-61": 25 seconds at most, the measurement takes its time. */
  const spans = (rows, since, is) => {
    const out = [];
    let rest = 25;
    for (const r of rows) {
      const at = r.now - since;
      if (!is(r) || at < 0) { out.open = false; continue; }
      if (out.open) out.at(-1)[1] = at;
      else out.push([at, at]);
      out.open = true;
    }
    const some = out.filter(([a, b]) => b - a > 0.4).map(([a, b]) => { const long = Math.min(rest, b - a); rest -= long; return [a, a + long]; }).filter(([a, b]) => b > a);
    return some.map(([a, b]) => `${a.toFixed(2)}-${b.toFixed(2)}`).join(",");
  };
  /** How much of the sentences of the lesson he speaks without the live face; its soft beginning does not count. */
  const withoutFace = (rows, cues) => {
    const say = cues.filter((c) => c.what === "say"), of = rows.filter((r) => !r.asking && say.some((c) => c.at + 0.3 < r.t && r.t < c.at + c.seconds));
    return ((100 * of.filter((r) => r.share < 1).length) / of.length).toFixed(1);
  };
  const lips = (file, only) => only ? JSON.parse(execFileSync("python", ["-m", "trainer", "lips", file, "--only", only], { cwd: ROOT, encoding: "utf-8", maxBuffer: 1 << 24 }).trim().split("\n").at(-1)) : { seconds: 0, match: 0, seen: 0 };

  const ask = async (page, text, clear) => {
    await page.evaluate(() => { // what comes for this answer, and when: said if the answer has no end
      const a = __lesson.asking, take = Object.getPrototypeOf(a).take, since = performance.now();
      window.came = [];
      a.take = (m, sound) => { if (m.type !== "face") window.came.push(`${((performance.now() - since) / 1000).toFixed(1)} s ${m.type} ${m.now ?? ""}${m.say ?? m.text ?? m.problem?.say ?? ""}${m.seconds ? ` (${m.seconds} s)` : ""}`); return take.call(a, m, sound); };
    });
    await page.getByLabel("or type it").fill(text);
    await page.evaluate(() => document.querySelector(".tc-ask form").requestSubmit());
    await page.waitForFunction(() => __lesson.asking.active, null, { timeout: 5000 });
    const faces = page.waitForFunction(() => window.rows.at(-1).answer && window.rows.at(-1).share === 1, null, { timeout: 30000 }).then(() => true).catch(() => false);
    for (const end = Date.now() + 60000; await page.evaluate(() => __lesson.asking.active); await wait(50)) {
      if (Date.now() > end) throw new Error(`No end of the answer to “${text}”. ${await page.evaluate(() => JSON.stringify({ now: __lesson.asking.now, clear: __lesson.asking.clear, says: __lesson.asking.caption, at: __lesson.asking.voice?.seconds(), came: window.came }))}`);
      const button = page.getByRole("button", { name: clear ? "Yes, it is clear" : "Not yet" });
      if (await button.isVisible().catch(() => false)) await button.click({ timeout: 500 }).catch(() => undefined);
    }
    return faces;
  };

  for (const [setting, name] of [["body", "face on the body"], ["close", "close-up, the board only to write and point"]].filter((_, i) => !PART || +PART === i + 1)) {
    const page = await open({ width: 1440, height: 1000 }, setting);
    const length = await page.evaluate(() => __lesson.length), end = QUICK ? 32 : length;
    await record(page);
    await page.evaluate(() => { window.rows.length = 0; __lesson.go(0, true); });
    const turns = [];
    for (const [i, q] of (ASKED ?? QUESTIONS).entries()) {
      await page.waitForFunction((t) => window.__teacher.t >= t, (end * (i + 0.6)) / QUESTIONS.length, { timeout: 120000 });
      turns.push(await ask(page, q, i !== 0));
    }
    await page.waitForFunction((t) => window.__teacher.t >= t - 0.05, end, { timeout: 120000 });
    const { rows, since, counts, cues, label } = await page.evaluate(() => ({ rows: window.rows, since: window.recording.since, counts: __lesson.face.counts, cues: __lesson.cues, label: __lesson.face.label }));
    const film = await save(page, `lesson_${setting}`);
    writeFileSync(`${OUT}/rows_${setting}.json`, JSON.stringify({ since, counts, cues, rows }));
    const perSecond = rows.length / (rows.at(-1).now - rows[0].now);
    // He goes on at the second at which he was asked.
    const jumps = rows.slice(1).flatMap((r, i) => (rows[i].asking && !r.asking ? [Math.abs(r.t - rows[i].t)] : []));
    if (ASKED) check(`${name}: the lesson runs to the end`, jumps.length === 0, `NO question was asked in this run; ${perSecond.toFixed(0)} pictures of the page a second`);
    else check(`${name}: the lesson and five questions run to the end`, turns.length === 5 && turns.every(Boolean) && jumps.length === 5 && Math.max(...jumps) < 0.2,
      `${turns.filter(Boolean).length} of 5 answers with the live face; he went on where he was, ${Math.max(...jumps).toFixed(2)} s beside it at most; ${perSecond.toFixed(0)} pictures of the page a second`);
    check(`${name}: labelled as a stand-in`, label === "Practice face" && (await page.getByText("Practice face: only the mouth moves").isVisible()));

    // The lips and the voice, on the recording: in the close-up, and with the face on the body (only where he looks into the camera).
    const speaking = (r) => r.share === 1 && (r.asking ? r.voice : true);
    for (const [view, only] of [["in the close-up", spans(rows, since, (r) => r.view === "close" && speaking(r))], ["on the body", spans(rows, since, (r) => r.view === "board" && (r.answer || (!r.asking && r.head)) && speaking(r))]]) {
      if (setting === "body" && view === "in the close-up") {
        check(`${name}: he stands before the board all the time, also in an answer`, rows.every((r) => r.view === "board"), `${rows.filter((r) => r.view !== "board").length} of ${rows.length} pictures show the large face`);
        continue;
      }
      const m = lips(film, only);
      if (setting === "close" && view === "on the body" && m.seen < 5) console.log(`     ${name}: ${view} he is seen speaking for only ${m.seen} s: too short to measure`);
      else check(`${name}: ${view} the lips follow the voice within ${MOST_APART} s`, Math.abs(m.seconds) <= MOST_APART && m.match >= 0.3 && m.seen >= 5, `${(m.seconds * 1000).toFixed(0)} ms after the voice, match ${m.match.toFixed(2)}, measured over ${m.seen} s of the recording`);
    }
    check(`${name}: no picture was shown more than 0.1 s after its sound`, counts.behind <= 0.1, `${(counts.behind * 1000).toFixed(0)} ms at most; ${counts.came} came, ${counts.shown} shown, ${counts.late} too late and dropped, ${counts.old} times only an old one was there and was not shown`);
    const without = Number(withoutFace(rows, cues));
    check(`${name}: he speaks with the live face nearly all the time`, without <= MOST_WITHOUT, `${without} % of the lesson's speaking without it, ${MOST_WITHOUT} % allowed`);

    // The mood of the face, against the plan of the rules. A change may lie one picture beside it.
    const planned = (t) => cues.filter((c) => c.what === "expression" && c.at <= t && t < c.at + c.seconds).at(-1)?.id ?? "neutral";
    const lesson = rows.filter((r) => !r.asking && r.face && r.share === 1), wrong = lesson.filter((r) => ![-0.12, 0, 0.12].some((d) => planned(r.t + d) === r.face));
    const moods = [...new Set(lesson.map((r) => r.face))];
    check(`${name}: the mood of the face follows the rules`, wrong.length <= lesson.length * 0.005 && moods.length > 1, `${moods.join(", ")}; ${wrong.length} of ${lesson.length} pictures differ${wrong[0] ? `, the first at ${wrong[0].t.toFixed(1)} s: ${wrong[0].face}, planned ${planned(wrong[0].t)}` : ""}`);
    if (setting === "close") {
      const busy = cues.filter((c) => ["write", "point"].includes(c.what) && c.at + c.seconds < end), at = (t) => rows.find((r) => !r.asking && r.t >= t);
      const talking = rows.filter((r) => !r.asking && r.share === 1);
      check(`${name}: he writes in the board view`, busy.every((c) => at(c.at + c.seconds / 2)?.view === "board"), `${busy.length} times; ${((100 * talking.filter((r) => r.view === "close").length) / talking.length).toFixed(0)} % of his speaking is in the close-up`);
    }
    await page.context().close();
  }

  // Pictures to look at: both views of the lesson and an answer, on a desktop and on a phone.
  if (PART === "2") {
    check("no errors in the page", errors.length === 0, errors.slice(0, 3).join(" | "));
    throw DONE;
  }
  const look = await open({ width: 1440, height: 1000 });
  const speaksAt = async (page, t) => {
    await page.evaluate((t) => __lesson.go(t, true), t);
    await page.waitForFunction((t) => window.__teacher.t >= t + 1.2 && window.rows.at(-1).share === 1, t, { timeout: 30000 }).catch(() => null);
  };
  const facing = await look.evaluate(async () => { await __lesson.learn(); return __lesson.cues.filter((c) => c.what === "say" && c.seconds > 2.5 && [0.3, 0.5, 0.7].every((k) => { const s = __lesson.scene(c.at + c.seconds * k); return s.view === "board" && s.shown.k >= 1 && __lesson.poses[s.shown.to]?.head; })).map((c) => c.at); });
  await look.getByRole("button", { name: "Close-up", exact: true }).click();
  await speaksAt(look, 0.2);
  await picture(look, "1_close_up");
  await look.getByRole("button", { name: "Board", exact: true }).click();
  await speaksAt(look, facing[0] ?? 27);
  await picture(look, "2_on_the_body");

  // Late pictures are dropped, and when none comes for a second his calm picture takes over.
  const lost = await look.evaluate(async (t) => {
    const f = __lesson.face, take = f.take.bind(f), held = [], frame = () => new Promise((r) => requestAnimationFrame(r));
    f.dispose(); // what it has in its hand from before
    f.take = (m, jpeg) => held.push([m, jpeg]);
    __lesson.go(t, true);
    const until = async (is, most) => { const b = performance.now(); while (!is() && performance.now() - b < most) await frame(); return (performance.now() - b) / 1000; };
    await until(() => __teacher.t < t + 1, 2000); // the page has gone there
    await until(() => __teacher.t > t + 2.2, 8000);
    const without = { face: __teacher.face, mood: __teacher.mood };
    const before = f.counts.late;
    f.counts.behind = 0;
    held.splice(0).forEach(([m, jpeg]) => take(m, jpeg));
    delete f.take;
    const back = await until(() => __teacher.face?.share === 1, 5000);
    return { without, late: f.counts.late - before, behind: f.counts.behind, back, held: held.length };
  }, 0.2);
  check("without a picture for a second his calm picture takes over", !lost.without.face && lost.without.mood === "neutral", JSON.stringify(lost.without));
  check("what comes too late is dropped, and the face is back at the right moment", lost.late > 0 && lost.behind <= 0.1 && lost.back < 2, `${lost.late} dropped, back after ${lost.back.toFixed(2)} s, ${(lost.behind * 1000).toFixed(0)} ms behind at most`);
  await look.context().close();

  // The clip of his mood in the close-up (drawn ones here): it runs on evenly while the lesson stands still and all other clips rest at their beginning.
  const waits = await open({ width: 1440, height: 1000 }, "body", "/clips");
  await waits.getByRole("button", { name: "Close-up", exact: true }).click();
  await waits.evaluate(() => __lesson.go(5, false));
  await waits.waitForFunction(() => __lesson.mood()?.shown >= 0, null, { timeout: 20000 });
  const runs = await waits.evaluate(async () => {
    const at = [], out = { on: 0, back: 0 };
    await new Promise((r) => setTimeout(r, 700));
    for (const end = performance.now() + 2500; performance.now() < end; at.push(__lesson.mood().at)) await new Promise((r) => requestAnimationFrame(r));
    for (let i = 1; i < at.length; i++) at[i] < at[i - 1] - 0.02 ? out.back++ : (out.on += at[i] - at[i - 1]);
    return out;
  });
  check("the clip of his mood runs on evenly while the lesson stands still", runs.on > 2 && runs.on < 3 && runs.back <= 1, `${runs.on.toFixed(1)} s on in 2.5 s, ${runs.back} times back`);
  await waits.context().close();

  const phone = await open({ width: 390, height: 844 });
  await speaksAt(phone, 0.2);
  await phone.screenshot({ path: `${OUT}/face_3_phone.png`, fullPage: true });
  check("at the width of a phone nothing is too wide", (await phone.evaluate(() => document.documentElement.scrollWidth - innerWidth)) <= 0);
  await phone.context().close();

  // The same lesson, but serious: at the places where he smiles in the friendly one.
  const smiles = JSON.parse(readFileSync(`${OUT}/rows_body.json`, "utf-8")).cues.filter((c) => c.what === "expression" && CHEERFUL.includes(c.id));
  writeFileSync(lessonFile, JSON.stringify({ ...JSON.parse(readFileSync(lessonFile, "utf-8")), mood: "serious" }));
  const serious = await open({ width: 1440, height: 1000 });
  await serious.evaluate(() => __lesson.learn());
  for (const c of smiles) {
    await serious.evaluate((t) => __lesson.go(t, true), Math.max(0, c.at - 1));
    await serious.waitForFunction((t) => window.__teacher.t >= t || !window.rows.at(-1), Math.min(c.at + c.seconds + 0.5, await serious.evaluate(() => __lesson.length - 0.1)), { timeout: 40000 });
  }
  const { faces: seen, plan } = await serious.evaluate(() => ({ faces: [...new Set(window.rows.map((r) => r.face).filter(Boolean))], plan: [...new Set(__lesson.cues.filter((c) => c.what === "expression").map((c) => c.id))] }));
  check("nothing cheerful in a serious lesson", seen.length > 0 && seen.includes("serious") && ![...seen, ...plan].some((id) => CHEERFUL.includes(id)), `the face: ${seen.join(", ")}; the plan: ${plan.join(", ")}; ${smiles.length} places where the friendly lesson smiles`);
  await picture(serious, "4_serious");
  check("no errors in the page", errors.length === 0, errors.slice(0, 3).join(" | "));
} catch (e) {
  if (e !== DONE) check("the test itself went to the end", false, e.message);
} finally {
  await browser?.close();
  answers.kill();
  site.stdin.end();
  await new Promise((done) => (site.exitCode !== null ? done() : site.on("exit", done)));
  try { rmSync(TEMP, { recursive: true, force: true }); } catch { /* Windows still holds a file: it lies in the folder for such things */ }
}
console.log((failed ? `${failed} check(s) failed` : "All checks passed") + (ASKED ? ", but NO question was asked: this is not the whole test" : "") + (PART ? ` (part ${PART} of 2)` : ""));
process.exit(failed ? 1 : 0);
