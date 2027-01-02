// Measures SOFIA_INTERACTION in real Chrome: the first attentive picture, the look for a part of a sentence, the silence after an interruption, false stops, pictures a second.
//
//   python scripts/sofia/callers.py <folder>                  makes the voices of ten made-up callers (the voice on this PC, no card), once
//   VOICES=<folder> BASE_URL=http://127.0.0.1:5290 node scripts/verify-sofia-interaction.mjs [stop|nod|listen] [v3]
//   MIC=page ECHO=-25: a microphone made in the page, with her own voice in it as from a loudspeaker. Otherwise a sound file is the microphone.
//   TRIES=20   STRIPS=<folder>: pictures of some tries, to look at
//
// The recognition is a stand-in: when the words come is the script's decision (a guess 350 ms after the word), so "silent" and "attentive" are measured without it, and the look for a clause from the guess on.
// Chrome draws with the processor here: about ten pictures a second. The times of the pictures are those of this drawing and not of a graphics card.
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright-core";
import { lab } from "./sofia/lab.mjs";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:5290", VOICES = process.env.VOICES, MIC = process.env.MIC ?? "file", ECHO = process.env.ECHO ? +process.env.ECHO : null, TRIES = +(process.env.TRIES ?? 20), STRIPS = process.env.STRIPS;
const what = process.argv[2] ?? "stop", old = process.argv[3] === "v3", R = 48000, GAP = what === "listen" ? 14 : 9.5;
if (!VOICES) throw Error("VOICES: the folder of scripts/sofia/callers.py");
const load = (name) => { const b = execFileSync("ffmpeg", ["-v", "error", "-i", join(VOICES, name + ".wav"), "-ac", "1", "-ar", String(R), "-f", "f32le", "-"], { maxBuffer: 1 << 28 }); return new Float32Array(b.buffer, b.byteOffset, b.length >> 2).slice(); };
const noise = (s, f) => Float32Array.from({ length: s * R }, (_, i) => (Math.random() * 2 - 1) * f(i / R));
const MADE = { cough: () => noise(.32, (t) => .5 * Math.min(1, t / .008) * (Math.exp(-t / .05) + .35 * Math.exp(-(((t - .17) / .05) ** 2)))), fan: () => { let y = 0; return noise(5, (t) => .06 * Math.min(1, t / .05)).map((x) => (y = y * .7 + x * .3)); }, keys: () => noise(1.6, (t) => (t % .19 < .012 ? .25 : 0)) };
const TEXT = { wait: "wait", stop: "stop", actually: "actually I wanted to ask something else", price: "what about the price", no: "no not that", sorry: "sorry one question", ruko: "रुको", suno: "suno ek minute", nahi: "nahi woh nahi", haan: "haan", acha: "accha", mmhmm: "mm-hmm", hmm: "hmm", yeah: "yeah", okay: "okay" };
const WHICH = { stop: ["wait", "actually", "ruko", "price", "stop", "no", "suno", "sorry", "nahi", "story"], nod: ["haan", "cough", "mmhmm", "okay", "fan", "acha", "hmm", "keys", "yeah", "haan"], listen: ["story"] }[what];
const items = Array.from({ length: TRIES }, (_, k) => { const name = WHICH[k % WHICH.length], who = (k * 3 + Math.floor(k / WHICH.length)) % 10; return { name, who, x: MADE[name]?.() ?? load(`${name}_${who}`) }; });
// The file: "Hello" as a mark at 3 s, then one sound every GAP seconds.
const wav = (x) => { const b = Buffer.alloc(44 + x.length * 2); b.write("RIFF", 0); b.writeUInt32LE(36 + x.length * 2, 4); b.write("WAVEfmt ", 8); b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22); b.writeUInt32LE(R, 24); b.writeUInt32LE(R * 2, 28); b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34); b.write("data", 36); b.writeUInt32LE(x.length * 2, 40); x.forEach((v, i) => b.writeInt16LE(Math.round(Math.max(-1, Math.min(1, v)) * 32767), 44 + i * 2)); return b; };
const MARK = 3, all = new Float32Array(Math.round((MARK + 6 + GAP * (TRIES + 1)) * R)).map(() => (Math.random() * 2 - 1) * .0006), put = (x, s) => { const at = Math.round(s * R); x.forEach((v, i) => { if (at + i < all.length) all[at + i] += v; }); };
put(load("okay_0"), MARK); items.forEach((it, k) => put(it.x, MARK + 12 + GAP * k)); const file = join(tmpdir(), `sofia-microphone-${process.pid}.wav`); writeFileSync(file, wav(all));

const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: ["--autoplay-policy=no-user-gesture-required", "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", `--use-file-for-fake-audio-capture=${file}%noloop`, "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
const context = await browser.newContext({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: +(process.env.SCALE ?? 1), permissions: ["microphone"] }); await context.addInitScript(lab, { mic: MIC, echo: ECHO });
const page = await context.newPage(), errors = []; page.on("pageerror", (e) => errors.push(String(e)));
const PARTS = process.env.PARTS ?? "listen stop pause languages manner";
await page.route("**/api/sofia/ask", (r) => r.fulfill({ json: { live: false, ...(old ? {} : { interaction: PARTS.split(" ") }) } })); await page.route("**/api/access", (r) => r.fulfill({ json: { required: false, ok: true, video_replies: false } }));
if (old) await page.route("**/assets/sofia/v4/sofia.js", (r) => r.fulfill({ contentType: "text/javascript", body: 'import "../v3/sofia.js";' }));
await page.goto(BASE + "/?session=preview"); await page.evaluate(() => window.lab.watch());
await page.getByRole("button", { name: "Talk to Sofia live" }).first().click();
if (MIC === "page") await page.waitForFunction(() => window.sofia?.on && window.recognition);
const marked = MIC === "file" ? await page.evaluate(() => window.lab.onset(30000)) : await page.evaluate(() => window.lab.ctx.currentTime + 1);
if (marked === null) throw Error("the mark in the microphone was not heard");
const QUESTIONS = ["tell me about the teachers", "who is nancy", "what about my privacy", "what is uavatar", "how does it work", "why are you building this"], results = [];
for (const [k, it] of items.entries()) {
  const at = marked + 12 + GAP * k; if (MIC === "page") await page.evaluate(([w, at]) => window.lab.play(w, at), [wav(it.x).toString("base64"), at]);
  const words = what === "listen" ? [[.22, "we got"], [.42, "we got the order"], [.58, "we got the order but"], [.75, "we got the order but delivery"], [1, "we got the order but delivery is a problem"]] : TEXT[it.name] ? [[1, TEXT[it.name]]] : it.name === "story" ? [[.25, "we got the order"], [1, "we got the order but delivery is a problem"]] : [];
  const strip = STRIPS && k < 4;
  const run = page.evaluate(async ({ at, words, long, what, q }) => {
    const L = window.lab, { sofia } = window, until = (t) => L.sleep(Math.max(0, (t - L.ctx.currentTime) * 1000)); sofia.interrupt(); await until(at - 2.6); if (what !== "listen") { sofia.ask(q); } await until(at - .05); const speaking = sofia.state === "speaking", line = sofia.line;
    await until(at); const last = words.length - 1;
    await Promise.all(words.map(async ([part, text], i) => { await until(at + long * part + .35); window.words(text, false); if (i === last) { await L.sleep(450); window.words(text, true); } }));
    await until(at + Math.max(long + 2.2, 5)); return { speaking, line, after: sofia.line, state: sofia.state, on: sofia.on, tongue: sofia.tongue };
  }, { at, words, long: it.x.length / R, what, q: QUESTIONS[k % QUESTIONS.length] });
  if (strip) { mkdirSync(STRIPS, { recursive: true }); const box = await page.locator("canvas").first().boundingBox(); await page.evaluate((t) => window.lab.sleep((t - window.lab.ctx.currentTime) * 1000), at - .3); for (let n = 0; n < 12; n++) { const t = await page.evaluate(() => window.lab.ctx.currentTime); await page.screenshot({ path: join(STRIPS, `${what}-${k}-${String(n).padStart(2, "0")}-${Math.round((t - at) * 1000)}.png`), clip: box }); } }
  results.push({ name: it.name, who: it.who, at, long: it.x.length / R, ...(await run) });
}
const L = await page.evaluate(() => { const { mic, out, frames, drawn, trace, says, clocks } = window.lab; return { mic, out, frames, drawn, trace, says, clocks, parts: window.sofia.parts ?? [] }; });
await browser.close();
if (!old && L.parts.length !== PARTS.split(" ").length) throw Error("the page did not get the switch in time (a very busy computer): nothing was measured");

// ---------- what was measured, in ms on the clock of the sound
const clock = L.clocks.map(([t], i) => [t, Math.max(...L.clocks.slice(Math.max(0, i - 2), i + 3).map((x) => x[1]))]), T = (t) => { let a = 0, b = clock.length - 1; while (a < b) { const m = (a + b + 1) >> 1; if (clock[m][0] <= t) a = m; else b = m - 1; } return t + clock[a][1]; }, q = (a, p) => { const s = a.filter((x) => x !== null).sort((x, y) => x - y); return s.length ? Math.round(s[Math.min(s.length - 1, Math.ceil(p * s.length) - 1)]) : null; }, row = (name, a, goal) => { const miss = a.filter((x) => x === null).length, p95 = miss ? null : q(a, .95); console.log(`${goal === undefined ? "    " : p95 !== null && p95 <= goal ? "PASS" : "FAIL"}  ${name}: n ${a.length - miss} of ${a.length}, p50 ${q(a, .5)}, p95 ${q(a, .95)}, most ${q(a, 1)} ms${goal === undefined ? "" : ` (p95 ${goal} or less)`}`); return p95 !== null && p95 <= goal; };
const frames = L.frames.map(T), drawn = L.drawn.map(([t, x]) => [T(t), x]), trace = L.trace.map(([w, t, m]) => [w, T(t), m]), shown = (t) => frames.find((f) => f >= t) ?? null;
for (const r of results) {
  const mic = L.mic.filter(([t]) => t > r.at - .12 && t < r.at + .5), on = mic.find(([, v]) => v > .008); r.onset = on ? on[0] * 1000 : null; if (!on) continue;
  const from = r.onset, near = (w, ms = 3000) => trace.find(([x, t]) => x === w && t > from - 60 && t < from + ms)?.[1] ?? null, out = L.out.map(([t, v]) => [t * 1000, v]).filter(([t]) => t > from - 300 && t < from + 5000);
  const usual = Math.max(...out.filter(([t]) => t < from).map(([, v]) => v)), loud = out.filter(([, v]) => v > .004).map(([t]) => t); let last = null, next = null;
  const before = loud.filter((t) => t < from).at(-1) ?? from, first = loud.find((t) => t >= from);
  if (first === undefined || first - before > 200) { last = from; next = first ?? null; }            // he began in a pause between her words, and no sound of hers followed
  else for (let i = 0; i < loud.length; i++) if (loud[i] >= from && (i === loud.length - 1 || loud[i + 1] - loud[i] > 200)) { last = loud[i]; next = loud[i + 1] ?? null; break; }
  r.softer = near("maybe") === null ? null : near("maybe") - from; r.silent = last === null ? null : last - from; r.again = next === null ? null : next - last; r.usual = usual; r.held = near("held") !== null; r.stopped = near("stopped", 4700) !== null; r.quit = Math.min(near("held") ?? 1e9, near("stopped", 4700) ?? 1e9) - from; if (r.quit > 1e8) r.quit = null;             // the next try begins with an interrupt() of its own, 5 s after the sound
  r.goes_on = near("goes on", 6000) !== null;
  const eyes = drawn.find(([t, x]) => t > from && x.xEyesWide > .04); r.attentive = eyes ? shown(eyes[0]) - from : null; r.decided = near("maybe");
  const guess = (text) => trace.find(([w, t, m]) => w === "words" && t > from && t < from + 7000 && m.text === text)?.[1] ?? null, move = (t, f) => { if (t === null) return null; const before = drawn.filter(([x]) => x < t).at(-1)?.[1] ?? {}; const d = drawn.find(([x, o]) => x > t && x < t + 2500 && f(o, before)); return d ? shown(d[0]) - t : null; };
  if (what === "listen") { r.smile = move(guess("we got the order but"), (o, b) => o.smile > b.smile + .04); r.focus = move(guess("we got the order but delivery") , (o, b) => o.furrow > b.furrow + .05); r.end = from + r.long * 1000; r.early = r.focus !== null && guess("we got the order but delivery") + r.focus < trace.find(([w, t, m]) => w === "words" && t > from && m.final)[1]; }
  r.fps = frames.filter((t) => t > from - 1500 && t < from + 3500).length / 5;
  if (process.env.DUMP) r.at_ms = { held: near("held"), stopped: near("stopped", 5000), subtitles: L.says.filter(([t, w]) => w === "Sofia" && T(t) > from && T(t) < from + 2000).map(([t, , x]) => [Math.round(T(t) - from), x?.split?.(" ").at(-1)]) }, r.at_ms.held &&= r.at_ms.held - from, r.at_ms.stopped &&= r.at_ms.stopped - from;
  if (process.env.DUMP) r.levels = out.map(([t, v]) => [Math.round(t - from), +v.toFixed(4)]);
  r.captions = L.says.filter(([t, w]) => w === "Sofia" && T(t) > from + Math.max(r.silent ?? 1e9, r.quit ?? 0) + 30 && T(t) < (near("goes on", 6000) ?? from + 1400)).length;
}
{ const gaps = frames.map((t, i) => [t, i ? t - frames[i - 1] : 0]).filter(([, d]) => d > 700); console.log(`      the picture stood still for more than 0.7 s: ${gaps.length} times ${gaps.map(([t, d]) => `${Math.round(d)} ms at ${Math.round(t / 1000)} s`).join(", ")}`); }
if (errors.length) console.log(`      errors on the page: ${[...new Set(errors)].join("; ").slice(0, 400)}`);
if (process.env.DUMP) writeFileSync(process.env.DUMP, JSON.stringify(results));
if (process.env.ROWS) for (const r of results) console.log(JSON.stringify(Object.fromEntries(Object.entries(r).filter(([k]) => k !== "levels").map(([k, v]) => [k, typeof v === "number" ? Math.round(v * 100) / 100 : v]))));
console.log(`${old ? "v3" : "v4 with " + L.parts.join(", ")}; microphone: ${MIC}${ECHO === null ? "" : `, her echo ${ECHO} dB`}; ${results.length} tries; ${L.frames.length} pictures, ${(results.reduce((a, r) => a + (r.fps ?? 0), 0) / results.length).toFixed(1)} a second (drawn by the processor)`);
let good = !errors.length; if (errors.length) console.log("FAIL  errors in the page:", errors.slice(0, 3));
if (what === "stop") {
  const valid = results.filter((r) => r.speaking && r.onset !== null); console.log(`      she was speaking in ${valid.length} of ${results.length}`); row("first loud sample -> softer", valid.map((r) => r.softer), 60);
  good = row("first loud sample -> her last sound", valid.map((r) => r.silent), 250) && good; row("first loud sample -> first attentive picture", valid.map((r) => r.attentive), 200); const late = valid.filter((r) => r.captions).length; row("first loud sample -> she is stopped, by the length of the voice or by his words", valid.map((r) => r.quit)); console.log(`${late ? "FAIL" : "PASS"}  subtitles went on after the silence in ${late} tries`);
  const wrong = valid.filter((r) => r.goes_on).length; console.log(`      went on by mistake for a moment (the words came later than she waits): ${wrong}`);
} else if (what === "nod") {
  const valid = results.filter((r) => r.speaking && r.onset !== null), ended = valid.filter((r) => r.stopped), paused = valid.filter((r) => r.held);
  console.log(`      she was speaking in ${valid.length} of ${results.length}`); console.log(`${ended.length ? "FAIL" : "PASS"}  ended by a nod or a noise (false stops): ${ended.length} of ${valid.length} ${ended.map((r) => r.name).join()}`); console.log(`      fell silent for a moment and went on: ${paused.length} of ${valid.length} (${paused.map((r) => `${r.name} ${Math.round(r.again ?? -1)}`).join(", ")})`); good = good && !ended.length;
} else {
  good = row("first loud sample -> first attentive picture", results.map((r) => r.attentive), 200) && good; row("first loud sample -> noticed", results.map((r) => (r.decided === null || r.onset === null ? null : r.decided - r.onset)));
  good = row("the guess with the order -> smile seen", results.map((r) => r.smile), 800) && good; good = row("the guess with the delivery -> the look for a difficulty seen", results.map((r) => r.focus), 800) && good; console.log(`      before the last text came: ${results.filter((r) => r.early).length} of ${results.length}`);
}
process.exit(good ? 0 : 1);
