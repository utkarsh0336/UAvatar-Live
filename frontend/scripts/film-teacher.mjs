/**
 * The first seconds of the sample lesson as a film, drawn picture by picture with the real player: what a class sees, without a graphics card and as often as needed.
 *
 *   REAL=<data folder> node scripts/film-teacher.mjs <film.mp4> [seconds, 24]      Eitan as he is in that folder (a copy is made, the folder stays as it is)
 *   PRACTICE=1 takes also practice films and drawn clips: only to look at the way, never to show
 *   FROM=60 begins at that second of the lesson. PICTURES=1 writes only one picture for each second beside the film, no film
 *   AT_ONCE=2 draws the film on two pages at the same time, each of them one half: faster where the processor has room, and about 0.5 GB more memory
 *
 * 1920 x 1080, 25 pictures a second, with the lesson's own sounds at the seconds at which they are heard, and a quiet room under them (-62 dB), as a recording has it. The label
 * "AI teacher" of the page is drawn into every picture, so it is there wherever the film is shown (the owner's rule of 29 December 2026). Without the label there is no film.
 */
import { spawn, execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { chromium } from "playwright-core";

const { TRAINER_PORT = "8806", TRAINER_PAGE = "5191", REAL, PRACTICE, PICTURES } = process.env, AT_ONCE = Math.max(1, Number(process.env.AT_ONCE ?? 1));
const OUT = process.argv[2] && resolve(process.argv[2]), FROM = Number(process.env.FROM ?? 0), LONG = Number(process.argv[3] ?? 24), RATE = 25;
if (!OUT || !REAL || !(LONG > 0)) {
  console.error("REAL=<data folder> node scripts/film-teacher.mjs <film.mp4> [seconds]");
  process.exit(2);
}
mkdirSync(dirname(OUT), { recursive: true });
const BASE = `http://127.0.0.1:${TRAINER_PAGE}/`, repo = new URL("../..", import.meta.url), wait = (ms) => new Promise((r) => setTimeout(r, ms));
const ask = (exe, ...words) => execFileSync(exe, words, { cwd: repo, encoding: "utf-8" }).trim();
const ffmpeg = ask(ask("python", "-c", "from trainer import prepare; print(prepare.python())"), "-c", "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())");
const site = spawn("python", ["-m", "trainer", "try", REAL], { cwd: repo, stdio: ["pipe", "ignore", "inherit"], env: { ...process.env, TRAINER_PORT, TRAINER_PAGE, TRAINER_UNTIL_CLOSED: "1" } });
const room = mkdtempSync(join(tmpdir(), "film-teacher-"));
let browser, failed = "";

/** A quiet room: more deep than high. */
function quiet(file, seconds) {
  const rate = 48000, n = Math.round(seconds * rate), loud = 10 ** (-62 / 20), x = new Float32Array(n);
  let low = 0, sum = 0;
  for (let i = 0; i < n; i++) sum += (x[i] = low += (Math.random() * 2 - 1 - low) * 0.12) ** 2;
  const data = Buffer.alloc(44 + 2 * n), k = (loud / Math.sqrt(sum / n)) * 32767;
  data.write("RIFF", 0); data.writeUInt32LE(36 + 2 * n, 4); data.write("WAVEfmt ", 8); data.writeUInt32LE(16, 16); data.writeUInt16LE(1, 20); data.writeUInt16LE(1, 22);
  data.writeUInt32LE(rate, 24); data.writeUInt32LE(2 * rate, 28); data.writeUInt16LE(2, 32); data.writeUInt16LE(16, 34); data.write("data", 36); data.writeUInt32LE(2 * n, 40);
  for (let i = 0; i < n; i++) data.writeInt16LE(Math.round(x[i] * k), 44 + 2 * i);
  writeFileSync(file, data);
}

try {
  for (let i = 0; !(await fetch(`${BASE}trainer/avatars`).then((r) => r.ok).catch(() => false)); i++) {
    if (i > 240 || site.exitCode !== null) throw new Error("The try-out did not start. Try it by hand: python -m trainer try <data folder>");
    await wait(250);
  }
  browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required", "--mute-audio", "--disable-gpu", "--enable-unsafe-swiftshader"] });
  const errors = [];
  const open = async () => {
    const page = await (await browser.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto(`${BASE}#teacher/eitan${PRACTICE ? "/clips" : ""}`);
    await page.waitForFunction(() => window.__lesson && window.__teacher, null, { timeout: 60000 });
    await page.evaluate(async () => { await __lesson.ready(); await __lesson.learn(); __lesson.exactly(true); await __lesson.filmsReady(); __lesson.exactly(true); });
    return page;
  };
  const page = await open();
  const { cues, length, films, stretches } = await page.evaluate(() => ({ cues: __lesson.cues, length: __lesson.length, films: __lesson.films.films.length,
    stretches: __lesson.films.stretches.map((s) => `${s.film.id} ${s.from.toFixed(1)}–${s.until.toFixed(1)} ${s.film.near ? "head and chest, laid on his body" : "whole body"}${s.film.practice ? " (practice)" : ""}`) }));
  const until = Math.min(length, FROM + LONG), many = Math.round((until - FROM) * RATE);
  console.log(films ? `his films: ${stretches.join(", ")}` : "no speaking films in this lesson: he is shown as the live lesson shows him, without the live face");

  /** The canvas at this second, when everything in it has been found. */
  const picture = (t, on = page) => on.evaluate(async (t) => {
    const until = performance.now() + 8000, frame = () => new Promise((r) => requestAnimationFrame(r));
    await __lesson.loaded(t);
    const jump = Math.abs(__teacher.t - t) > 0.5;
    __lesson.go(t, false);
    do await frame(); while ((Math.abs(__teacher.t - t) > 1e-6 || !__lesson.found(t)) && performance.now() < until);
    if (jump) __lesson.exactly(true); // nothing of the second before the jump is mixed into this picture
    await frame(); // the picture that was found is on the canvas now
    await frame();
    const from = document.querySelector(".tc-frame canvas"), says = document.querySelector(".tc-frame .tc-ai-tag")?.textContent?.trim();
    if (!says) throw new Error("The page has no label that he is an AI teacher: no film is made");
    const all = Object.assign(document.createElement("canvas"), { width: from.width, height: from.height }), on = all.getContext("2d"), k = from.width / 1200; // as teacher.css has it on a page 1200 wide
    on.drawImage(from, 0, 0);
    on.font = `600 ${15 * k}px ${getComputedStyle(document.body).fontFamily}`;
    on.fillStyle = "rgba(0, 0, 0, 0.62)";
    on.beginPath();
    on.roundRect(14 * k, 14 * k, on.measureText(says).width + 24 * k, 28 * k, 14 * k);
    on.fill();
    Object.assign(on, { fillStyle: "#fff", textBaseline: "middle" });
    on.fillText(says, 26 * k, 28.5 * k);
    return [all.toDataURL("image/jpeg", 0.96), __teacher.camera || "as before", performance.now() < until];
  }, t);

  let late = [], cuts = [], was = "";
  const parts = (n, [data, camera, found]) => {
    if (!found) late.push((FROM + n / RATE).toFixed(2));
    if (camera !== "as before" && camera !== was) cuts.push(`${(FROM + n / RATE).toFixed(2)} s ${camera}`);
    if (camera !== "as before") was = camera;
    return Buffer.from(data.slice(data.indexOf(",") + 1), "base64");
  };
  if (PICTURES) {
    for (let n = 0; n < many; n += RATE) writeFileSync(OUT.replace(/\.mp4$/, `-${String(Math.round(FROM + n / RATE)).padStart(3, "0")}.jpg`), parts(n, await picture(FROM + n / RATE)));
  } else {
    // The sounds: each sentence where the timeline has it.
    const avatar = await (await fetch(`${BASE}trainer/avatars/eitan`)).json(), at = avatar.others.find((r) => r.id === "lesson").file, folder = at.replace(/[^/]+$/, "");
    const lesson = await (await fetch(`${BASE}trainer/avatars/eitan/files/${at}`)).json(), sounds = [];
    for (const c of cues.filter((c) => c.what === "say" && c.at < until && c.at + c.seconds > FROM)) {
      const step = lesson.steps.find((s) => s.id === c.step), file = join(room, `${c.step}.wav`);
      if (!step?.audio) continue;
      writeFileSync(file, Buffer.from(await (await fetch(`${BASE}trainer/avatars/eitan/files/${folder}${step.audio}`)).arrayBuffer()));
      sounds.push({ file, at: c.at - FROM });
    }
    quiet(join(room, "room.wav"), until - FROM);
    const cut = (s, i) => `[${i + 2}:a]aresample=48000,aformat=channel_layouts=mono${s.at < 0 ? `,atrim=start=${-s.at},asetpts=PTS-STARTPTS` : `,adelay=${Math.round(s.at * 1000)}`}[s${i}]`;
    const mix = `[1:a]anull[r];${sounds.map((s, i) => `${cut(s, i)};`).join("")}[r]${sounds.map((_, i) => `[s${i}]`).join("")}amix=inputs=${sounds.length + 1}:normalize=0:duration=first[a]`;
    const film = spawn(ffmpeg, ["-v", "error", "-y", "-f", "image2pipe", "-c:v", "mjpeg", "-r", String(RATE), "-i", "-", "-i", join(room, "room.wav"), ...sounds.flatMap((s) => ["-i", s.file]),
      "-filter_complex", `[0:v]scale=1920:1080:flags=lanczos:in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p[v];${mix}`, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "16",
      "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-c:a", "aac", "-b:a", "192k", "-t", String(many / RATE), "-movflags", "+faststart", OUT], { stdio: ["pipe", "ignore", "pipe"] });
    let said = "";
    film.stderr.on("data", (d) => (said += d));
    film.stdin.on("error", () => undefined); // ffmpeg gave up: its own words say why
    const over = new Promise((r) => film.on("close", r)), began = performance.now();
    // Every page draws one part of the film into files. It begins a second earlier, so that a soft change at the seam is drawn as in one run.
    const seam = (k) => Math.round((many * k) / AT_ONCE), all = Array.from({ length: many }, () => { const x = {}; x.is = new Promise((r) => (x.drawn = r)); return x; }), file = (n) => join(room, `${n}.jpg`);
    let drawn = 0;
    const draw = async (k) => {
      const on = k ? await open() : page;
      for (let n = Math.max(0, seam(k) - (k ? RATE : 0)); n < seam(k + 1) && film.exitCode === null; n++) {
        let got = await picture(FROM + n / RATE, on);
        for (let again = 0; !got[2] && again < 3; again++) got = await picture(FROM + n / RATE, on); // the PC is busy: once more
        const [data, ...rest] = got;
        if (n < seam(k)) continue;
        writeFileSync(file(n), data);
        all[n].drawn(rest);
        if (++drawn % (5 * RATE) === 0) console.log(`${drawn / RATE} of ${(many / RATE).toFixed(0)} s are drawn, after ${((performance.now() - began) / 1000).toFixed(0)} s`);
      }
    };
    const pages = Promise.all(Array.from({ length: AT_ONCE }, (_, k) => draw(k)));
    for (let n = 0; n < many && film.exitCode === null; n++) {
      const rest = await Promise.race([all[n].is, over, pages.then(() => all[n].is)]);
      if (film.exitCode !== null) break;
      if (!film.stdin.write(parts(n, [readFileSync(file(n), "utf-8"), ...rest]))) await Promise.race([new Promise((r) => film.stdin.once("drain", r)), over]);
      rmSync(file(n));
    }
    await pages;
    film.stdin.end();
    if (await over) throw new Error(`The film could not be written: ${said.trim().split("\n").pop()}`);
  }
  console.log(cuts.length > 1 ? `the camera: ${cuts.join(", ")}` : "the camera: one, and it never moves");
  if (late.length) failed = `${late.length} pictures were not found within 8 seconds, the film is not right there: ${late.join(", ")} s`;
  if (errors.length) failed ||= `the page says: ${errors[0]}`;
  if (!failed) console.log(`${PICTURES ? "The pictures are" : "The film is"} ready: ${OUT}`);
} catch (e) {
  failed = e.message;
} finally {
  await browser?.close().catch(() => undefined);
  site.stdin.end();
  await Promise.race([new Promise((r) => site.on("exit", r)), wait(15000)]);
  if (site.exitCode === null) site.kill();
  rmSync(room, { recursive: true, force: true });
}
if (failed) console.error(failed);
process.exit(failed ? 1 : 0);
