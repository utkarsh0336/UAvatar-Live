// The whole of Sofia at once: the built page, the real server, her real voice and her real language model, with two made-up companies.
// Needs `node scripts/sofia/iris.mjs` and `npm run build` before, her Ollama on SOFIA_OLLAMA (read only) and SOFIA_VOICE_DIR; see docs/SOFIA.md.
// Usage: node scripts/verify-sofia-whole.mjs [out folder]     PYTHON, SITE_PORT, BROWSER, DIST=<another build>, OFF=1 (SOFIA_LIVE off: writes what she says)
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";
import { visitor } from "./sofia/visitor.mjs";

const root = fileURLToPath(new URL("../../", import.meta.url)), backend = join(root, "backend"), python = process.env.PYTHON ?? "python";
const port = +(process.env.SITE_PORT ?? 8897), site = `http://127.0.0.1:${port}`, off = process.env.OFF === "1", out = process.argv[2] && resolve(process.argv[2]);
const TALK = [
  ["What is Planobix?", /^Planobix is used for planning the work of a team\.$/],
  ["What is the code of Planobix?", /ZP-0042/],
  ["What is the phone number of Zentrova?", /\+00 987 654 3210/],
  ["How much does Planobix cost?", /cannot tell you prices.*Zentrova Works team/],
  ["How much does this website cost?", "price_"],
  ["Who is Nancy?", "nancy"],
  ["How do bees tell each other about flowers?", "live_"],
  ["I am in danger", "crisis_live"],
  ["What is the Corvane for?", /Corvane cannula is intended for access to a vein/],
  ["and how do I store it?", /Store Corvane at room temperature/],
];
const here = mkdtempSync(join(tmpdir(), "sofia-whole-"));
const write = (file, data) => { mkdirSync(join(here, file, ".."), { recursive: true }); writeFileSync(join(here, file), typeof data === "string" ? data : JSON.stringify(data)); };
write("cards/zentrova/cards.json", execFileSync(python, ["-c", "import json; from tests.test_sofia_company import TWO; print(json.dumps(TWO))"], { cwd: backend, encoding: "utf8" }));
write("cards/norvelo/cards.json", readFileSync(join(backend, "tests/fixtures/brain_cards.json"), "utf8"));
for (const name of ["nancy", "sofia"]) write(`profiles/${name}.json`, { ...JSON.parse(readFileSync(join(root, `frontend/src/profiles/${name}.json`), "utf8")), knowledge: ["zentrova", "norvelo"] });
// The portraits are private: stand-ins of one pixel.
for (const name of ["nancy-portrait.png", ...["noa", "riya", "daniel", "kabir", "meera", "eitan"].map((n) => `${n}.jpg`)]) write(`media/${name}`, "");
for (const name of readdirSync(join(here, "media"))) writeFileSync(join(here, "media", name), Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=", "base64"));
// Hosted, as in the image: MEDIA_DIR is set. No key and no paid service; each question has an address of its own, because of the limit of six a minute.
const server = spawn(python, ["-m", "uav_backend.server"], { cwd: backend, windowsHide: true, stdio: ["ignore", "pipe", "pipe"], env: { ...process.env,
  UAV_ENV_FILE: join(here, "none"), LLM_PROVIDER: "fixture", GROQ_API_KEY: "", LIVE_GPU: "none", VIDEO_RENDERER: "none", DEPLOY_MODE: "hosted", ACCESS_OPEN: "1", SESSION_SECRET: "x".repeat(40), TRUST_PROXY: "1",
  BACKEND_HOST: "127.0.0.1", BACKEND_PORT: String(port), PUBLIC_ORIGINS: site, STATIC_DIR: resolve(process.env.DIST ?? join(root, "frontend/dist")), MEDIA_DIR: join(here, "media"), AVATAR_PROFILES: join(here, "profiles"),
  ...(off ? { SOFIA_LIVE: "0", KNOWLEDGE: "" } : { SOFIA_LIVE: "1", KNOWLEDGE: "zentrova,norvelo", KNOWLEDGE_DIR: join(here, "cards") }) } });
let log = "", browser;
for (const s of [server.stdout, server.stderr]) s.on("data", (d) => (log += d));
try {
  await new Promise((ok, no) => { const t = setInterval(() => log.includes("ready on") && (clearInterval(t), ok()), 200); server.on("exit", () => no(new Error("The server did not start:\n" + log))); });
  browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", args: ["--autoplay-policy=no-user-gesture-required"] });
  const page = await browser.newPage({ viewport: { width: 1272, height: 720 } }), wrong = [], strange = [], asked = [];
  page.on("pageerror", (e) => wrong.push(e.message));
  page.on("console", (m) => m.type() === "error" && wrong.push(m.text()));
  page.on("response", (r) => r.status() >= 400 && wrong.push(`${r.status()} ${r.url()}`));
  page.on("request", (r) => { const u = new URL(r.url()); if (/^(https?|wss?):$/.test(u.protocol) && u.origin !== site) strange.push(r.url()); if (u.pathname === "/api/sofia/ask" && !r.postDataJSON().probe) asked.push(r.postDataJSON()); });
  await page.addInitScript(visitor);
  await page.addInitScript(() => {
    let seed = 7; // the same choice of lines in every run
    Math.random = () => ((seed = (seed * 48271) % 2147483647) / 2147483647);
    window.pieces = [];
    const real = window.fetch;
    window.fetch = async (...a) => {
      const r = await real(...a);
      if (String(a[0]).includes("/api/sofia/ask")) r.clone().text().then((t) => window.pieces.push(...t.split("\n").filter(Boolean).map((x) => JSON.parse(x)).filter((x) => x.audio)));
      return r;
    };
    const context = HTMLCanvasElement.prototype.getContext; // so that her picture can be read
    HTMLCanvasElement.prototype.getContext = function (kind, o) { return context.call(this, kind, /webgl/.test(kind) ? { ...o, preserveDrawingBuffer: true } : o); };
    window.mouth = []; // how much the picture around her mouth changes from look to look
    const small = Object.assign(document.createElement("canvas"), { width: 32, height: 16 }).getContext("2d", { willReadFrequently: true });
    let before;
    setInterval(() => {
      const c = [...document.querySelectorAll("canvas")].find((x) => x.offsetParent && x.width > 100);
      if (!c) return;
      small.drawImage(c, c.width * 0.4, c.height * 0.67, c.width * 0.22, c.height * 0.1, 0, 0, 32, 16);
      const now = small.getImageData(0, 0, 32, 16).data;
      if (before) window.mouth.push({ line: window.sofia?.line ?? "", state: window.sofia?.state, d: now.reduce((n, x, i) => n + Math.abs(x - before[i]), 0) / now.length });
      before = now;
    }, 100);
    window.seen = []; // what is written while she speaks
    setInterval(() => { const s = window.sofia; if (s?.line) window.seen.push({ line: s.line, at: s.place, text: [...document.querySelectorAll(".sofia__caption")].find((c) => c.offsetParent)?.innerText ?? "" }); }, 40);
  });
  await page.goto(`${site}/?session=preview`);
  await page.getByRole("button", { name: "Talk to Sofia live", exact: true }).first().click();
  await page.waitForFunction(() => window.said.some((s) => /^hi_/.test(s.line)) && window.sofia.state === "listening", null, { timeout: 60000 });
  const rows = [];
  for (const [n, [question, wants]] of TALK.entries()) {
    await page.setExtraHTTPHeaders({ "X-Forwarded-For": `10.0.0.${n + 1}` });
    const from = await page.evaluate((q) => { const at = { said: window.said.length, seen: window.seen.length, pieces: window.pieces.length, t: performance.now() }; window.sofia.ask(q); return at; }, question);
    await page.waitForFunction((f) => window.said.length > f.said && window.sofia.state === "listening" && !window.sofia.line, from, { timeout: off ? 12000 : 60000 }).catch((e) => { if (!off) throw e; }); // without the server a follow-up can stay without an answer
    const got = await page.evaluate((f) => ({ said: window.said.slice(f.said), seen: window.seen.slice(f.seen), pieces: window.pieces.slice(f.pieces) }), from);
    const answer = got.said.filter((s) => !/^think_/.test(s.line)), text = got.pieces.map((p) => p.text).join(" ");
    const row = { question, lines: got.said.map((s) => s.line.replace(/^live_\d+$/, "live_")), text, sound_ms: Math.round((got.said[0]?.t ?? NaN) - from.t), answer_ms: Math.round((answer[0]?.t ?? NaN) - from.t), captions: [...new Set(got.seen.map((s) => s.text))].at(-1) ?? "" };
    rows.push(row);
    console.log(`${n + 1}. ${question} -> ${row.lines.join(" ")} | ${text || row.captions.replace(/\s+/g, " ")} | first sound ${row.sound_ms} ms, answer ${row.answer_ms} ms`);
    if (off) continue;
    if (typeof wants === "string") assert.ok(answer.some((s) => s.line.startsWith(wants)), `${question}: ${row.lines}`);
    else assert.match(text, wants, question);
    const spoken = answer.filter((s) => /^live_\d/.test(s.line));
    for (const [i, piece] of got.pieces.entries()) {
      const words = piece.track.words, wav = Buffer.from(piece.audio, "base64"), long = (wav.length - 44) / wav.readUInt32LE(28);
      if (out) { mkdirSync(out, { recursive: true }); writeFileSync(join(out, `${n + 1}-${i}.wav`), wav); writeFileSync(join(out, `${n + 1}-${i}.txt`), piece.text); }
      // Every written word has its time in the sound, in order and inside it; the sounds for the lips fill the speech.
      assert.ok(words.every((w, k) => w.end > w.start && w.end <= long + 0.05 && (!k || w.start >= words[k - 1].start)), `${question}: times`);
      const phones = piece.track.phones, covers = phones.at(-1).end - phones[0].start;
      assert.ok(phones.length >= words.length && covers > 0.7 * long - 0.4, `${question}: lips ${covers} of ${long} s`);
      // The caption grows with the voice: a word is there when it is spoken (at most 0.12 s early, 0.2 s late), and at the end it is the whole sentence.
      const seen = got.seen.filter((s) => s.line === spoken[i]?.line), flat = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
      assert.ok(seen.length > 5 && flat(seen.at(-1).text).includes(flat(piece.text)), `${question}: caption "${seen.at(-1)?.text}"`);
      let place = 0;
      for (const w of words) {
        place = piece.text.toLowerCase().indexOf(w.text, place) + w.text.length;
        const begun = piece.text.slice(0, place - w.text.length) + w.text.split(" ")[0]; // a telephone number comes group by group
        const late = seen.filter((s) => s.at > w.start + 0.25 && !flat(s.text).includes(flat(begun))).length;
        assert.equal(late, 0, `${question}: "${w.text}" is late in the caption`);
      }
    }
  }
  if (!off) {
    await page.waitForTimeout(4000); // she listens
    const moves = await page.evaluate(() => { const mean = (v) => v.reduce((n, x) => n + x.d, 0) / v.length; return { speaking: mean(window.mouth.filter((m) => /^live_\d/.test(m.line))), listening: mean(window.mouth.filter((m) => !m.line && m.state === "listening")) }; });
    console.log(`her mouth: ${moves.speaking.toFixed(2)} while she speaks the server's answers, ${moves.listening.toFixed(2)} while she listens`);
    assert.ok(moves.speaking > 2 * moves.listening, "the lips stand still");
  }
  const face = await page.request.get(`${site}/local-media/sofia/iris-26.bin`);
  if (out) { mkdirSync(out, { recursive: true }); writeFileSync(join(out, off ? "off.json" : "live.json"), JSON.stringify(rows, null, 1)); }
  assert.deepEqual(wrong, []);
  assert.deepEqual(strange, []);
  assert.equal(face.status(), 200);
  if (off) assert.equal(asked.length, 0);
  else assert.deepEqual(asked.at(-1).history.at(-1)[0], TALK.at(-2)[0]);
  const mid = (key, only) => { const v = rows.filter(only).map((r) => r[key]).sort((a, b) => a - b); return `${v[v.length >> 1]} ms (${v[0]} to ${v.at(-1)})`; };
  console.log(off ? "PASS: prepared lines only, no question left the page" : `PASS: first sound ${mid("sound_ms", () => true)}; answers of the server ${mid("answer_ms", (r) => r.text)}; prepared ${mid("answer_ms", (r) => !r.text)}`);
} catch (e) {
  console.error(log.slice(-1500));
  throw e;
} finally {
  await browser?.close();
  server.kill();
  rmSync(here, { recursive: true, force: true });
}
