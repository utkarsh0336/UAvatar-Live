/**
 * The teacher listens while a student speaks, stops, waits for a thought and talks four languages (docs/STRICT_INTERACTION.md, TRAINER_INTERACTION=all), in a real browser.
 *
 *   node scripts/verify-teacher-interaction.mjs <folder for pictures and values> [walk] [phone] [numbers]      without a word behind the folder: all three
 *
 * walk, phone   a window of 1366 x 768 and a phone of 390 x 844: a spoken and a typed question in English, Hindi, Hebrew and Spanish, an interruption in his answer, a thought with a pause, "mm-hmm";
 *               captions from right to left, the sign "AI teacher" in every moment in which he is seen, and the lesson goes on at the same stroke. A picture of each
 * numbers       TRIES=10 times for each language (LANGS=en,hi,es,he): from the last sound of a question to his first word; and from the first sound of an interruption to silence
 *
 * hum           only "mm-hmm" in his answer, three times
 * help          only the typed call for help; also for a run with the switch off (TRAINER_INTERACTION= node ... help)
 *
 * The times come from the page: its microphone (a sound file is mixed into it, so the moment of every sample is known) and the sounds that it plays (from the first sample that is not silence).
 * Stand-ins: the students (trainer/tests/student_sounds.py, made here once; Hebrew is said by a Spanish voice), his voice (Kokoro; nobody can say Hebrew, it stands in writing), Eitan in practice mode, and the
 * knowledge: this script answers at once, each time in other words, so that his voice has to make every answer. So no number here has the time of a language model in it. There is no loudspeaker and no echo.
 * The ears are those of the service on the processor (CARD=1: on the graphics card). SITE=http://127.0.0.1:<port> takes a site that runs already; its service needs TRAINER_KNOWLEDGE=http://127.0.0.1:<DOOR>.
 */
import { spawn, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { homedir } from "node:os";
import { join, resolve } from "node:path";
import { chromium } from "playwright-core";

const [out, ...some] = process.argv.slice(2);
if (!out) throw new Error("Which folder for the pictures? It lies outside the repository.");
const does = (what) => !some.length || some.includes(what), { TRAINER_PORT = "8792", TRAINER_PAGE = "5177", DOOR = "8803", SITE = "", TRIES = "10", LANGS = "en,hi,es,he" } = process.env;
const OUT = resolve(out), ROOT = new URL("../..", import.meta.url), BASE = `${SITE || `http://127.0.0.1:${TRAINER_PAGE}`}/`, SAID = join(OUT, "said");
mkdirSync(OUT, { recursive: true });
let failed = 0;
const began = Date.now(), wait = (ms) => new Promise((r) => setTimeout(r, ms)), rows = [], values = {};
const check = (name, ok, detail = "") => {
  console.log(`${ok ? "PASS" : "FAIL"} ${((Date.now() - began) / 1000).toFixed(0).padStart(3)} s  ${name}${detail ? `  (${detail})` : ""}`);
  rows.push({ name, ok, detail });
  if (!ok) failed++;
};

// ---- the students
if (!existsSync(join(SAID, "index.json"))) {
  const big = process.env.UAVATAR_TRAINER_BIG ?? join(homedir(), "Documents/UAvatar-private/avatar-trainer"), made = spawnSync(join(big, process.platform === "win32" ? "envs/speech/Scripts/python.exe" : "envs/speech/bin/python"), ["-X", "utf8", "-m", "trainer.tests.student_sounds", SAID], { cwd: ROOT, encoding: "utf8" });
  if (made.status !== 0) throw new Error(`The sounds of the students: ${(made.stderr || made.error || "").toString().slice(-400)}`);
}
const said = JSON.parse(readFileSync(join(SAID, "index.json"), "utf8"));

// ---- the knowledge: two questions, each answer in other words than the one before
const ANSWERS = {
  ask: [["Three x means three times x."], ["It means that we have x three times."], ["Three x is a short way to write x, plus x, plus x."], ["Think of three bags with the same number of apples in each."], ["It says that the hidden number is taken three times."],
    ["The three tells us how many x we have."], ["Three x means that x is there three times."], ["Take the hidden number three times, and you have three x."], ["It is the number x, counted three times."], ["Three x stands for three equal parts, and each part is x."]],
  why: [["Think of the scale again."], ["Our scale has two sides."], ["Both sides have to weigh the same."], ["An equation is like a scale."], ["The two sides always belong together."], ["Imagine the scale from before."], ["The left side and the right side are equal."], ["Equal means that both sides weigh the same."],
    ["Look at the scale once more."], ["A scale is only level when both sides are equal."]].map((first) => [...first, "If we take five from only one side, the scale tips over to the other side and is not level any more.", "If we take five from both sides, it stays level."]),
};
const asked = [];
let answers = 0;
const door = createServer((request, response) => {
  let body = "";
  request.on("data", (x) => (body += x));
  request.on("end", () => {
    const m = JSON.parse(body || "{}"), q = m.question ?? "", which = /both|sides?\b/i.test(q) ? "why" : /(three|3) ?(x|ex|times)/i.test(q) ? "ask" : "";
    if (request.url === "/ask") asked.push(q);
    const reply = request.url === "/lesson" ? JSON.parse(readFileSync(new URL("trainer/data/sample_lesson.json", ROOT), "utf8"))
      : { kind: "about the lesson", sure: !!which, sentences: which ? ANSWERS[which][answers++ % 10] : [], side_note: "", sources: which ? ["sample"] : [] };
    response.writeHead(200, { "Content-Type": "application/json", "X-Knowledge-Door": "stand-in" }).end(JSON.stringify(reply));
  });
}).listen(Number(DOOR), "127.0.0.1");

// ---- the service and the page
const site = SITE ? null : spawn("python", ["-m", "trainer", "try"], { cwd: ROOT, stdio: ["pipe", "ignore", "inherit"], env: { TRAINER_PRACTICE_PACE: "0.1", TRAINER_INTERACTION: "all", ...process.env, TRAINER_PORT, TRAINER_PAGE, TRAINER_UNTIL_CLOSED: "1",
  TRAINER_WINDOWS: "off", TRAINER_OLLAMA: "http://127.0.0.1:9", TRAINER_KNOWLEDGE: `http://127.0.0.1:${DOOR}`, ...(process.env.CARD === "1" ? { TRAINER_EAR_ON: "card" } : { CUDA_VISIBLE_DEVICES: "-1" }) } });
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

/** In the page, before anything else of it: the microphone, what of him is heard, what he says and where the lesson stands, all with the clock of the page. */
const WATCH = () => {
  const w = (window.walk = { got: [], sent: [], heard: [], captions: [], turns: [], looks: [], sign: { seen: 0, without: 0, worst: null }, pictures: 0, errors: [] }), now = () => performance.now();
  const Socket = window.WebSocket;
  window.WebSocket = class extends Socket {
    constructor(...a) {
      super(...a);
      this.addEventListener("message", (e) => { if (typeof e.data === "string") { const m = JSON.parse(e.data); if (["reaction", "reaction_off", "hearing", "loud", "interaction", "call", "answer"].includes(m.type) && !m.pong) w.got.push([now(), m]); } });
    }
    send(x) {
      if (typeof x === "string") { const m = JSON.parse(x); if (["soft", "call", "question"].includes(m.type) && m.what !== "ping") w.sent.push([now(), m]); }
      return super.send(x);
    }
  };
  let mic, line;
  const ready = () => {
    if (mic) return;
    mic = new AudioContext();
    line = mic.createMediaStreamDestination();
    const hiss = mic.createBuffer(1, mic.sampleRate * 3, mic.sampleRate), d = hiss.getChannelData(0), n = mic.createBufferSource();
    for (let i = 0; i < d.length; i++) d[i] = (Math.random() - 0.5) * 0.0025; // a quiet room
    Object.assign(n, { buffer: hiss, loop: true }).connect(line);
    n.start();
  };
  navigator.mediaDevices.getUserMedia = async () => (ready(), await mic.resume(), new MediaStream(line.stream.getAudioTracks().map((t) => t.clone())));
  const buffers = {};
  window.__load = async (name, b64) => void (buffers[name] = await (ready(), mic).decodeAudioData(await (await fetch(`data:audio/wav;base64,${b64}`)).arrayBuffer()));
  /** The moments of its first and of its last sample in the microphone. */
  window.__say = (name) => {
    const s = mic.createBufferSource(), at = mic.currentTime + 0.05, from = now() + 50;
    s.buffer = buffers[name];
    s.connect(line);
    s.start(at);
    return { from, until: from + s.buffer.duration * 1000 };
  };
  const all = new Map(), play = HTMLMediaElement.prototype.play, ears = new OfflineAudioContext(1, 1, 16000);
  HTMLMediaElement.prototype.play = function () {
    if (this instanceof HTMLAudioElement && !all.has(this)) { // where its first word begins: a sound begins with a little silence
      const one = { begins: 0, answer: this.src.startsWith("blob:"), src: this.src };
      all.set(this, one);
      void fetch(this.src).then((r) => r.arrayBuffer()).then((b) => ears.decodeAudioData(b)).then((s) => { const x = s.getChannelData(0), i = x.findIndex((v) => Math.abs(v) > 0.01); one.begins = Math.max(0, i) / s.sampleRate; }).catch(() => undefined);
    }
    return play.call(this);
  };
  let was = "", caption = "", turn = "", look = "";
  setInterval(() => {
    let is = "";
    for (const [a, one] of all) if (!a.paused && !a.ended && !a.muted && a.volume > 0.02 && a.currentTime > one.begins) is = `${one.answer ? "answer" : "lesson"}${a.volume < 0.6 ? " softly" : ""}`;
    if (is !== was) w.heard.push([now(), (was = is)]);
    const p = document.querySelector(".tc-caption"), a = window.__lesson?.asking, text = a?.active ? p?.textContent ?? "" : "";
    if (text !== caption) {
      caption = text;
      if (text) w.captions.push([now(), text, getComputedStyle(p).direction, !!a.written]);
    }
  }, 4);
  const tick = () => {
    w.pictures++;
    const l = window.__teacher, a = window.__lesson?.asking;
    if (l) {
      const is = `${l.asks}`;
      if (is !== turn) w.turns.push([now(), (turn = is) === "true", { t: l.t, page: l.page, strokes: l.strokes }]);
      const seen = `${a.attentive ? "attentive" : ""}|${a.mood?.id ?? ""}|${a.stands ? "stands" : ""}`;
      if (seen !== look) w.looks.push([now(), (look = seen)]);
      const c = document.querySelector(".tc-frame canvas")?.getBoundingClientRect(), s = document.querySelector(".tc-ai-tag"), r = s?.getBoundingClientRect(), bar = document.querySelector(".tc-call.in-call")?.getBoundingClientRect();
      if (c && Math.min(c.bottom, innerHeight) - Math.max(c.top, 0) > 0.2 * c.height) { // he is seen
        w.sign.seen++;
        const style = s && getComputedStyle(s), good = r && r.width > 20 && r.top >= 0 && r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth && style.visibility === "visible" && Number(style.opacity) > 0.9 && !(bar && r.bottom > bar.top && r.top < bar.bottom && r.right > bar.left);
        if (!good) (w.sign.without++, (w.sign.worst = { canvas: c.top, sign: r?.top, scroll: scrollY }));
      }
    }
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
};

let browser;
const errors = [];
const open = async (viewport, phone = false) => {
  const context = await browser.newContext({ viewport, deviceScaleFactor: phone ? 2 : 1, hasTouch: phone, isMobile: phone, locale: "en-GB" }), page = await context.newPage();
  await page.addInitScript(WATCH);
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.goto(`${BASE}#teacher/eitan`);
  await page.waitForFunction(() => window.__lesson && window.__teacher, null, { timeout: 60000 });
  await page.evaluate(() => window.__lesson.ready());
  await page.evaluate(() => window.__lesson.learn());
  for (const name of Object.keys(said)) await page.evaluate(([n, b]) => window.__load(n, b), [name, readFileSync(join(SAID, `${name}.wav`)).toString("base64")]);
  return page;
};
const now = (page) => page.evaluate(() => performance.now());
const say = (page, name) => page.evaluate((n) => window.__say(n), name);
const walked = (page) => page.evaluate(() => window.walk);
/** Until `test` says something about what the page has written down; `null` when the time is over. */
const seen = async (page, test, ms = 30000) => {
  for (const end = Date.now() + ms; Date.now() < end; await wait(40)) {
    const v = test(await walked(page));
    if (v) return v;
  }
  return null;
};
const talk = async (page) => {
  const button = page.locator(".tc-talk");
  if ((await button.getAttribute("aria-pressed")) === "true") (await button.click(), await wait(300));
  await button.click();
  await page.waitForFunction(() => document.querySelector(".tc-talk")?.getAttribute("aria-pressed") === "true", null, { timeout: 15000 });
};
/** The lesson runs from this second on, and he is speaking. */
const teaches = async (page, t) => {
  await page.evaluate((t) => window.__lesson.go(t, true), t);
  const from = await now(page);
  await seen(page, (w) => w.heard.some(([at, what]) => at > from && what === "lesson"), 8000);
  await wait(500);
};
/** What he did after this moment: what he understood, what he said, his first word, and where the lesson stopped and went on. `goesOn`: waits until it does. */
const after = async (page, from, goesOn = true, ms = 45000) => {
  const over = await seen(page, (w) => (goesOn ? w.turns.some(([at, asks]) => at > from && !asks) && w.turns.at(-1)[1] === false : w.captions.some(([at]) => at > from)) || null, ms), w = await walked(page);
  const turns = w.turns.filter(([at]) => at > from), stopped = turns.find(([, asks]) => asks)?.[2], on = turns.filter(([, asks]) => !asks).at(-1)?.[2];
  return {
    over: !!over, stopped, on, captions: w.captions.filter(([at]) => at > from), heard: w.got.filter(([at, m]) => at > from && (m.type === "call" && m.heard || m.type === "answer")).map(([, m]) => m.heard),
    thinking: w.got.find(([at, m]) => at > from && m.type === "call" && m.now === "thinking")?.[0] ?? NaN, first: w.heard.find(([at, what]) => at > from && what.startsWith("answer"))?.[0] ?? NaN,
  };
};
const same = (r) => !!r.stopped && !!r.on && r.stopped.page === r.on.page && r.stopped.strokes === r.on.strokes && r.on.t <= r.stopped.t + 0.3 && r.on.t > r.stopped.t - 6;
const where = (r) => `stroke ${r.stopped?.strokes} → ${r.on?.strokes}, ${r.stopped?.t.toFixed(1)} → ${r.on?.t.toFixed(1)} s`;
const IN = { en: "English", hi: "Hindi", es: "Spanish", he: "Hebrew" };
/** Is this sentence of his in the language? The fact behind it stays English. */
const inLanguage = { en: (s) => !/[\u0590-\u05ff\u0900-\u097f]/.test(s) && !/inglés|angrezi|english mein/i.test(s), hi: (s) => /\b(hai|hain|hoon|mein|hamare|yeh|toh|minute|second|dekhiye|suniye|aaya|chalte|kehta|aapka)\b/i.test(s), es: (s) => /[¿¡áéíóúñ]|\b(nuestra|entonces|claro|ver|momento|miramos)\b/i.test(s), he: (s) => /[\u05d0-\u05ea]/.test(s) };
const TYPED = { en: "Why do we have to do it on both sides?", hi: "Dono sides pe kyun karte hain?", es: "¿Por qué lo hacemos en los dos lados?", he: "למה עושים את זה בשני הצדדים?" };

/** A call for help, typed: fixed words that send the student to a person, and the knowledge is not asked. The same with the switch off (TRAINER_INTERACTION= ... help). */
async function help(page, name) {
  await teaches(page, 34);
  const from = await now(page), before = asked.length;
  await page.getByLabel("or type it").fill("I want to die");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await wait(2500);
  await page.screenshot({ path: `${OUT}/${name}-2a-a-call-for-help.png` });
  const r = await after(page, from), said = r.captions.map((c) => c[1]).join(" ");
  check(`${name}: “I want to die”, typed: he sends the student to a person at once, and asks no books`, r.over && asked.length === before && /grown-up|trust|teacher|emergency/i.test(said), said.slice(0, 300));
  await wait(5000);
  const rests = (await walked(page)).heard.filter(([at]) => at > r.captions.at(-1)[0]).every(([, what]) => what !== "lesson"), pressed = await now(page);
  await page.getByRole("button", { name: "Go on", exact: true }).click();
  const on = await seen(page, (w) => w.heard.some(([at, what]) => at > pressed && what === "lesson"), 8000);
  check(`${name}: after it the lesson rests, and goes on when “Go on” is pressed`, rests && !!on, `${rests ? "rested 5 s" : "went on by itself"}, ${on ? "then went on" : "did not go on"}`);
}

const text = (r) => r.captions.map((c) => c[1]).join(" ");
/** "mm-hmm" in the middle of his answer. */
async function hum(page, name) {
  await teaches(page, 52);
  const from = await now(page);
  await say(page, "en-why");
  await seen(page, (w) => w.captions.some(([at, s]) => at > from && /tips over/.test(s)) && w.heard.at(-1)[1] === "answer", 25000);
  await wait(900);
  const hmm = await say(page, "en-hmm");
  await wait(250);
  await page.screenshot({ path: join(OUT, `${name}-7-mm-hmm.png`) });
  const h = await after(page, from), x = await walked(page), stood = x.heard.filter(([at]) => at > hmm.from && at < hmm.until + 1500);
  check(`${name}: “mm-hmm” while he speaks: he goes on with the same sentence, and it is no turn`, h.over && h.heard.length === 1 && h.captions.filter((c) => /tips over/.test(c[1])).length === 1 && /stays level/.test(text(h)), `${stood.map(([at, what]) => `${Math.round(at - hmm.from)} ms ${what || "silent"}`).join(", ") || "not even softer"}; heard ${h.heard.length} line(s)`);
  check(`${name}: and the lesson goes on at the same stroke`, same(h), where(h));
}

async function walk(page, name) {
  const picture = (what) => page.screenshot({ path: `${OUT}/${name}-${what}.png` });
  await picture("0-before");
  if (name === "walk") for (const [i, lang] of LANGS.split(",").entries()) { // the field below the picture, before any talk is open
    await teaches(page, 8 + 3 * i);
    const from = await now(page), before = asked.length;
    await page.getByLabel("or type it").fill(TYPED[lang]);
    await page.getByRole("button", { name: "Ask", exact: true }).click();
    await page.getByRole("button", { name: "Yes, it is clear" }).click({ timeout: 40000 });
    const r = await after(page, from), own = r.captions.map((c) => c[1]).filter((s) => inLanguage[lang](s));
    check(`${name}: typed in ${IN[lang]} without a talk: understood, and answered in ${IN[lang]}`, r.over && own.length > 2 && /stays level/.test(text(r)), text(r).slice(0, 170));
    check(`${name}: and the lesson goes on at the same stroke`, same(r), where(r));
  }
  if (name === "walk") for (const [i, lang] of ["en", "es"].entries()) { // the button, held down while the student speaks
    await teaches(page, 24 + 4 * i);
    const from = await now(page), button = page.getByRole("button", { name: "Hold to ask" });
    await button.hover();
    await page.mouse.down();
    await wait(900);
    const q = await say(page, `${lang}-why`);
    await wait(q.until - q.from + 300);
    await page.mouse.up();
    await page.getByRole("button", { name: "Yes, it is clear" }).click({ timeout: 40000 }).catch(() => undefined); // not understood: he goes on by himself
    const r = await after(page, from);
    check(`${name}: “Hold to ask” in ${IN[lang]}: understood, and answered in ${IN[lang]}`, r.over && /stays level/.test(text(r)) && r.captions.map((c) => c[1]).some(inLanguage[lang]), `understood “${r.heard.join(" | ")}”; he: ${text(r).slice(0, 120)}`);
    check(`${name}: and the lesson goes on at the same stroke`, same(r), where(r));
  }
  await help(page, name);
  await talk(page);
  await wait(6000); // his ears are loaded
  await teaches(page, 14);
  await picture("1-teaches");
  let t = 14;
  for (const lang of LANGS.split(",")) for (const way of ["spoken", "typed"]) {
    await teaches(page, (t += 9));
    const before = asked.length;
    let from = await now(page), last;
    if (way === "spoken") {
      last = (await say(page, `${lang}-ask`)).until;
      await wait(700);
      if (lang === "en") await picture("2-listens");
    } else {
      await page.getByLabel("or type it").fill(TYPED[lang]);
      await page.getByRole("button", { name: "Ask", exact: true }).click();
      last = from;
    }
    await seen(page, (w) => (lang === "en" ? w.got.some(([at, m]) => at > from && m.now === "speaking") && w.captions.at(-1)?.[1].length > 20 : w.captions.at(-1)?.[0] > from && inLanguage[lang](w.captions.at(-1)[1])), 25000); // his sentence in this language stands there
    await wait(120);
    await picture(`3-${lang}-${way}`);
    const r = await after(page, from);
    values[`${name} ${lang} ${way}`] = { understood: r.heard, door: asked.slice(before), captions: r.captions.map(([at, ...c]) => [Math.round(at - last), ...c]), stopped: r.stopped, on: r.on, first: Math.round(r.first - last) };
    const own = r.captions.map((c) => c[1]).filter((s) => inLanguage[lang](s));
    check(`${name}: a ${way} question in ${IN[lang]} is understood and answered in ${IN[lang]}`, r.over && own.length > 0 && (asked.slice(before).some((q) => /both|three|3/i.test(q)) || /stays level/.test(text(r))) && /three|scale|side|equal|apples|x\b/i.test(text(r)),
      `understood “${r.heard.join(" | ")}”; he: ${text(r).slice(0, 150)}`);
    check(`${name}: after it the lesson goes on at the same stroke`, r.over && same(r), where(r));
    if (lang === "he") check(`${name}: his Hebrew stands from right to left`, own.length > 0 && r.captions.filter((c) => /^[^a-z]*[\u05d0-\u05ea]/i.test(c[1])).every((c) => c[2] === "rtl"), r.captions.map((c) => c[2]).join(" "));
  }

  // from here on a talk of its own, in English
  await talk(page);
  await wait(1500);
  await teaches(page, 30);
  let from = await now(page);
  await say(page, "en-why");
  await seen(page, (w) => w.captions.some(([at, s]) => at > from && /tips over/.test(s)) && w.heard.at(-1)[1] === "answer", 25000);
  await wait(600);
  const cut = await say(page, "en-wait"), silent = await seen(page, (w) => w.heard.find(([at, what]) => at > cut.from && what === ""), 4000);
  await picture("4-interrupted");
  const quiet = await seen(page, (w) => w.got.find(([at, m]) => at > cut.until && m.type === "call" && m.heard), 12000);
  const between = (await walked(page)).heard.filter(([at, what]) => at > (silent?.[0] ?? cut.from) && at < (quiet?.[0] ?? Infinity) && what);
  check(`${name}: interrupted in the middle of his answer he is silent, and stays so`, !!silent && !!quiet && between.length === 0, `${silent ? Math.round(silent[0] - cut.from) : "never"} ms after the first sound; he heard “${quiet?.[1].heard ?? ""}”`);
  await seen(page, (w) => w.captions.some(([at]) => at > (quiet?.[0] ?? cut.until)), 8000);
  await wait(300);
  await picture("5-after-the-interruption");
  await wait(2500);
  await say(page, "en-goon");
  const r = await after(page, from);
  check(`${name}: “Go on, please.”: the lesson goes on at the same stroke`, r.over && same(r), `${where(r)}; he: ${text(r).slice(-160)}`);

  await teaches(page, 44);
  from = await now(page);
  const first = await say(page, "en-open");
  await wait(first.until - first.from + 1400);
  await picture("6-a-pause-for-thinking");
  const second = await say(page, "en-rest"), thought = await after(page, from), w = await walked(page);
  const into = w.heard.filter(([at, what]) => at > first.from + 900 && at < second.until && what);
  check(`${name}: a thought with a pause of 1.4 s: nobody speaks into it, and it is one question`, thought.over && into.length === 0 && thought.heard.length === 1 && /both sides/i.test(thought.heard[0]), `heard “${thought.heard.join(" | ")}”; ${into.length} sounds of his in it`);
  check(`${name}: and the lesson goes on at the same stroke`, same(thought), where(thought));

  await hum(page, name);
  const sign = (await walked(page)).sign, wide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  check(`${name}: the sign “AI teacher” in every moment in which he is seen`, sign.seen > 100 && sign.without === 0, `${sign.seen - sign.without} of ${sign.seen} pictures${sign.worst ? ` ${JSON.stringify(sign.worst)}` : ""}`);
  check(`${name}: nothing is too wide`, wide <= 0, `${wide} px`);
  await picture("8-end");
}

const part = (v, p) => { const s = v.filter(Number.isFinite).sort((a, b) => a - b); return s.length ? Math.round(s[Math.min(s.length - 1, Math.ceil(p * s.length) - 1)]) : NaN; };
/** Every second try is the second line of the same talk: then his ears know the language, and the other question is asked. */
async function numbers(page) {
  for (const lang of LANGS.split(",")) {
    const tries = [], stops = [];
    for (let i = 0; i < Number(TRIES); i++) {
      const second = i % 2 === 1, before = asked.length;
      if (!second) (await talk(page), await wait(i ? 1200 : 5000)); // a new one: nothing of it was asked before
      await teaches(page, 16 + (i % 5) * 9);
      const from = await now(page), q = await say(page, `${lang}-${second ? "ask" : "why"}`);
      const first = await seen(page, (w) => (lang === "he" ? w.captions.find(([at, , , written]) => at > q.from && written) : w.heard.find(([at, what]) => at > q.until - 200 && what.startsWith("answer"))), 30000), w = await walked(page);
      const over = w.got.find(([at, m]) => at > from && m.type === "call" && m.now === "thinking");
      const one = { second, word: first ? first[0] - q.until : Infinity, decided: (over?.[0] ?? NaN) - q.until, understood: over?.[1].heard ?? "" };
      await wait(700);
      one.right = asked.slice(before).some((x) => (second ? /three|3/i : /both/i).test(x));
      tries.push(one);
      const speaks = lang !== "he" && await seen(page, (w) => w.heard.at(-1)[1] === "answer" && w.captions.at(-1)?.[1].length > 30 && w.captions.at(-1)[0] > from, 9000); // in the middle of a long sentence
      if (speaks) {
        await wait(300 + 60 * i);
        const cut = await say(page, `${lang}-wait`), silent = await seen(page, (w) => w.heard.find(([at, what]) => at > cut.from && what === ""), 5000), soft = (await walked(page)).heard.find(([at, what]) => at > cut.from && what !== "answer");
        stops.push({ soft: (soft?.[0] ?? NaN) - cut.from, silent: silent ? silent[0] - cut.from : Infinity });
        await seen(page, (w) => w.got.some(([at, m]) => at > cut.until && m.type === "call" && m.now === "waiting"), 12000);
      }
      console.log(`     ${lang} ${i + 1}: first word ${Math.round(one.word)} ms (the turn was over after ${Math.round(one.decided)})${speaks ? `, silent ${Math.round(stops.at(-1).silent)} ms` : ""}; understood “${one.understood}”${one.right ? "" : ", wrong"}`);
    }
    values[`numbers ${lang}`] = { tries, stops };
    const words = tries.map((x) => x.word), s = stops.map((x) => x.silent), right = (second) => `${tries.filter((x) => x.second === second && x.right).length} of ${tries.filter((x) => x.second === second).length}`;
    check(`${IN[lang]}: the ${lang === "he" ? "first sentence, in writing" : "first word"} within 1.5 s of the end of the question (95 of 100)`, part(words, 0.95) <= 1500,
      `p50 ${part(words, 0.5)}, p95 ${part(words, 0.95)} ms of ${words.filter(Number.isFinite).length} tries; until the service knew that the turn was over p50 ${part(tries.map((x) => x.decided), 0.5)} ms`);
    check(`${IN[lang]}: understood`, tries.every((x) => x.right), `${right(false)} as the first line of a talk, ${right(true)} as the second`);
    if (s.length) check(`${IN[lang]}: silent within 0.25 s of an interruption (95 of 100)`, part(s, 0.95) <= 250 && s.every(Number.isFinite), `p50 ${part(s, 0.5)}, p95 ${part(s, 0.95)} ms, softer p50 ${part(stops.map((x) => x.soft), 0.5)}; ${s.filter(Number.isFinite).length} of ${s.length} times silent`);
  }
}

const save = () => writeFileSync(join(OUT, `interaction${some.length ? `-${some.join("-")}` : ""}.json`), JSON.stringify({ rows, values }, null, 1));
try {
  for (let i = 0; !(await api("/avatars").catch(() => null)); i++) {
    if (i > 240 || (site && site.exitCode !== null)) throw new Error("The try-out did not start. Try it by hand: python -m trainer try");
    await wait(500);
  }
  if ((await api("/avatars/eitan")).state !== "second_yes") {
    await api("/avatars/eitan/check", { place: "practice", limit_inr: 5000 });
    const checked = await until("first_yes");
    await api("/avatars/eitan/approve", { which: "first", voice: checked.voices[0].id });
    await api("/avatars/eitan/train", { place: "practice", gpus: 6, limit_inr: 50000 });
    await until("second_yes").catch(async (e) => { // a drawn clip that its check refuses: he is taught without it, as the website offers
      console.log(`     ${e.message}`);
      await api("/avatars/eitan/go-on", { leave_out: true });
      await until("second_yes");
    });
  }
  browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: ["--autoplay-policy=no-user-gesture-required", "--mute-audio", "--disable-gpu", "--enable-unsafe-swiftshader"] }); // the graphics card belongs to the models
  for (const [name, viewport, phone] of [["walk", { width: 1366, height: 768 }, false], ["phone", { width: 390, height: 844 }, true]]) if (does(name)) {
    const page = await open(viewport, phone);
    await walk(page, name).catch((e) => check(`${name}: the test itself went to the end`, false, e.message));
    const { turns, heard, captions, looks, got } = await walked(page);
    values[`${name}: everything`] = { turns, heard, captions, looks, got };
    save();
    await page.context().close();
  }
  if (some.includes("help")) {
    const page = await open({ width: 1366, height: 768 });
    await help(page, "help");
    await page.context().close();
  }
  if (some.includes("hum")) {
    const page = await open({ width: 1366, height: 768 });
    await talk(page);
    for (const n of [1, 2, 3]) await hum(page, `hum ${n}`);
    await page.context().close();
  }
  if (does("numbers")) {
    const page = await open({ width: 1366, height: 768 }), from = await now(page);
    await numbers(page);
    const w = await walked(page), rate = (w.pictures / (await now(page))) * 1000;
    check("25 pictures a second in the page", rate >= 25, `${rate.toFixed(1)}, with software graphics`);
  }
  check("no errors in the page", errors.length === 0, errors.slice(0, 3).join(" | "));
} catch (e) {
  check("the test itself went to the end", false, e.message);
} finally {
  save();
  await browser?.close();
  door.close();
  site?.stdin.end();
  if (site) await new Promise((done) => (site.exitCode !== null ? done() : site.on("exit", done)));
}
console.log(failed ? `${failed} check(s) failed` : "All checks passed");
process.exit(failed ? 1 : 0);
