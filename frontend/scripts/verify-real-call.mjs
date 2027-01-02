// The whole public 2-minute call, as near to real as a PC without a GPU allows: Chrome, the built page, the real server, the real ear (Whisper)
// and the real voice (Kokoro) on the processor. The caller's lines are spoken by another voice and fed as the microphone; made-up company cards.
//   npm run build; node scripts/verify-real-call.mjs [outDir] [jarvis,nancy,silent,talker,again,two,memory]     (default: the first four)
//   again: Jarvis once more, on a server that had a minute and a half to lay his sentences ready; two: two calls at once; memory: ten short calls
//   LLM=groq UAV_ENV_FILE=<file with the key>: the open question goes to the free model. PORT=8960 (uses PORT to PORT+19). WHISPER_MODEL_DIR as in the server.
import { execFileSync, spawn } from "node:child_process";
import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import http from "node:http";
import net from "node:net";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { chromium } from "playwright-core";

const OUT = resolve(process.argv[2] ?? "verify-out/real-call");
const MODES = (process.argv[3] ?? "jarvis,nancy,silent,talker").split(",");
const PORT = Number(process.env.PORT ?? 8960);
const LLM = process.env.LLM ?? "fixture";
const BACKEND = resolve("../backend");
const PRIVATE = mkdtempSync(join(tmpdir(), "real-call-"));
mkdirSync(OUT, { recursive: true });
mkdirSync(join(PRIVATE, "spm"));
cpSync(join(BACKEND, "tests/fixtures/brain_cards.json"), join(PRIVATE, "spm/cards.json"));
const ENV = {
  ...process.env, CUDA_VISIBLE_DEVICES: "-1", PYTHONIOENCODING: "utf-8", BACKEND_PORT: String(PORT), STATIC_DIR: resolve("dist"), DEPLOY_MODE: "local", ACCESS_OPEN: "1", LIVE_GPU: "none", LIVE_AVATAR: "none",
  VIDEO_RENDERER: "none", SOFIA_LIVE: "0", KNOWLEDGE: "spm", KNOWLEDGE_DIR: PRIVATE, PUBLIC_ORIGINS: `http://127.0.0.1:${PORT}`, PUBLIC_CALLS: "1", PUBLIC_CALL_S: "120", TRUST_PROXY: "1", VISITORS_FILE: join(PRIVATE, "visitors.json"),
  COSTS_FILE: join(PRIVATE, "costs.jsonl"), MEDIA_DIR: "", WHISPER_DEVICE: "cpu", KOKORO_DEVICE: "cpu", MAX_CALLS: process.env.MAX_CALLS ?? (MODES.includes("two") ? "2" : "1"),
  UAV_ENV_FILE: LLM === "groq" ? process.env.UAV_ENV_FILE ?? "" : join(PRIVATE, "none.env"),
};
/** Each line: what the caller says, and after how many ms of the avatar's speech he interrupts (none: he waits). `has`: what the answer must say. */
const SCRIPTS = {
  jarvis: [
    { say: "What sizes does the Brisk Flow come in?", has: /3 ml, 5 ml and 10 ml/ },
    { say: "How is Tilia sterilised?", has: /ethylene oxide/ },
    { say: "What are the codes of the Morra gloves?", has: /./ },
    { say: "Yes, please.", has: /./, table: true },
    { say: "How much does the Brisk Flow cost?", has: /price|quot|sales|team/i },
    { say: "Are you a real person?", has: /AI avatar/ },
    { say: "What do you like about rainy days?", has: /./, open: true },
    { say: "Wait, please. What is the shelf life of Tilia Safe?", cut: 1200, has: /4 years/ },
    { say: "How do I store the Brisk Flow?", has: /5 and 30/ },
    { say: "Sorry, one more thing. How is the Tilia Safe packed?", cut: 900, has: /50 pieces/ },
    { say: "What helps you to relax after a long day?", has: /./, open: true },
  ],
  nancy: [
    { say: "What is the Brisk Flow used for?", has: /flushing infusion lines/ },
    { say: "How much does it cost?", has: /price|quot|sales|team/i },
    { say: "Are you a real person?", has: /AI avatar/ },
    { say: "Hold on. How is Tilia packed?", cut: 900, has: /200 pieces/ },
  ],
  get again() { return this.jarvis; },
  silent: [],
  talker: [],
};
const TALK = "So let me tell you about our hospital, because we have many wards and every ward has its own way of working, and the people there told me last week that they want to change the way they order things, and I said that we should look at it together, and then somebody else said that it was tried before, and so we went on and on about it, and nobody knew what to do next, and that is why I thought I would call you today and explain all of it from the beginning";

const results = { passed: 0, failed: [] };
const check = (what, ok, extra = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${what}${extra !== "" ? `: ${extra}` : ""}`);
  ok ? results.passed++ : results.failed.push(what);
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(f, what, ms = 15000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const v = await f();
    if (v) return v;
    await sleep(40);
  }
  throw new Error(`waited in vain: ${what}`);
}
const middle = (a) => [...a].sort((x, y) => x - y)[Math.floor(a.length / 2)];
const python = (code, ...args) => execFileSync("python", ["-c", code, ...args], { cwd: BACKEND, env: { ...ENV, UAV_ENV_FILE: join(PRIVATE, "none.env") }, maxBuffer: 1e8 }).toString();

/** The visitor's address, as the edge proxy of the real server adds it. */
function edge(port, ip) {
  const head = (q) => ({ ...q.headers, "x-forwarded-for": ip, host: `127.0.0.1:${PORT}`, ...(q.headers.origin ? { origin: `http://127.0.0.1:${PORT}` } : {}) });
  const s = http.createServer((q, a) => {
    const up = http.request({ port: PORT, host: "127.0.0.1", path: q.url, method: q.method, headers: { ...head(q), connection: "close" } }, (r) => { a.writeHead(r.statusCode, r.headers); r.pipe(a); });
    up.on("error", () => a.destroy());
    q.pipe(up);
  });
  s.on("upgrade", (q, sock, rest) => {
    const up = net.connect(PORT, "127.0.0.1", () => {
      up.write(`GET ${q.url} HTTP/1.1\r\n${Object.entries(head(q)).map(([k, v]) => `${k}: ${v}\r\n`).join("")}\r\n`);
      up.write(rest);
      sock.pipe(up).pipe(sock);
    });
    for (const [x, y] of [[up, sock], [sock, up]]) x.on("error", () => y.destroy()).on("close", () => y.destroy());
    up.setNoDelay(true), sock.setNoDelay(true);
  });
  return new Promise((r) => s.listen(port, "127.0.0.1", () => r(s)));
}

/** In the page: the caller's lines as the microphone, everything that sounds is kept, and what the page shows is noted with its time. */
const PAGE = () => {
  const Real = window.AudioContext, link = AudioNode.prototype.connect;
  let mic, out;
  const lines = {};
  navigator.mediaDevices.getUserMedia = async () => {
    if (!mic) {
      mic = new Real({ sampleRate: 48000 });
      out = mic.createMediaStreamDestination();
      const n = mic.createBuffer(1, 48000, 48000), d = n.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * 0.002;
      const s = mic.createBufferSource();
      s.buffer = n, s.loop = true;
      link.call(s, out);
      s.start();
    }
    await mic.resume();
    return new MediaStream(out.stream.getAudioTracks().map((t) => t.clone()));
  };
  window.__load = async (name, url) => void (lines[name] = await mic.decodeAudioData(await (await fetch(url)).arrayBuffer()));
  window.__say = (name, endless = false) => new Promise((r) => {
    const s = mic.createBufferSource(), from = performance.now();
    s.buffer = lines[name];
    s.loop = endless;
    link.call(s, out);
    s.start();
    s.onended = () => r({ from, to: from + s.buffer.duration * 1000 });
  });
  const heard = (window.__heard = { rate: 0, blocks: [], offset: Infinity });
  const module = URL.createObjectURL(new Blob([`registerProcessor("keep", class extends AudioWorkletProcessor {
    constructor() { super(); this.b = new Float32Array(2048); this.n = 0; }
    process([i]) { const c = i[0]; for (let k = 0; k < 128; k++) this.b[this.n++] = c ? c[k] : 0;
      if (this.n === 2048) { this.port.postMessage({ end: currentTime + 128 / sampleRate, b: this.b }); this.n = 0; } return true; } })`], { type: "text/javascript" }));
  window.AudioContext = class extends Real {
    constructor(...a) {
      super(...a);
      this.tap = this.createGain();
      void this.audioWorklet.addModule(module).then(() => {
        const k = new AudioWorkletNode(this, "keep", { channelCount: 1, channelCountMode: "explicit" });
        k.port.onmessage = ({ data }) => {
          heard.rate = this.sampleRate;
          heard.offset = Math.min(heard.offset, performance.now() - data.end * 1000);
          heard.blocks.push({ end: data.end, b: Int16Array.from(data.b, (x) => Math.max(-1, Math.min(1, x)) * 32767) });
        };
        link.call(this.tap, k);
        link.call(k, this.destination);
      });
    }
  };
  AudioNode.prototype.connect = function (to, ...a) {
    if (to instanceof AudioDestinationNode && this.context.tap) link.call(this, this.context.tap);
    return link.call(this, to, ...a);
  };
  window.__shown = [];
  setInterval(() => {
    const c = document.querySelector(".vs-call");
    const now = { state: c?.dataset.state ?? "", clock: c?.querySelector(".vs-clock")?.textContent ?? "", words: [...document.querySelectorAll(".vs-call__words .vs-caption")].map((x) => x.textContent).join(" | ") };
    const was = window.__shown.at(-1);
    if (!was || was.state !== now.state || was.clock !== now.clock || was.words !== now.words) window.__shown.push({ t: performance.now(), ...now });
  }, 20);
};

let server;
const log = [];
async function start() {
  server = spawn("python", ["-u", "-m", "uav_backend.server", "--llm", LLM], { cwd: BACKEND, env: ENV });
  for (const s of [server.stdout, server.stderr]) s.on("data", (d) => log.push(...String(d).split(/\r?\n/).filter(Boolean)));
  await until(() => log.some((l) => l.includes("ready on")), "the server", 90000);
}
const memory = () => Math.round(Number(execFileSync("powershell", ["-NoProfile", "-Command", `(Get-Process -Id ${server.pid}).PrivateMemorySize64`]).toString()) / 1048576);
const active = async () => JSON.stringify(await (await fetch(`http://127.0.0.1:${PORT}/api/health`)).json()).match(/"active_calls":\s*(\d+)/)?.[1];

const browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required", "--disable-background-timer-throttling", "--disable-renderer-backgrounding"] });
const errors = [];
const edges = [];
async function visitor(n, avatar, size) {
  edges.push(await edge(PORT + n, `203.0.113.${n}`));
  const ctx = await browser.newContext({ viewport: size ?? { width: 1280, height: 800 } });
  await ctx.addInitScript(PAGE);
  await ctx.addInitScript(() => localStorage.setItem("uav-room-sound", "off")); // here every sound that is heard is his voice
  await ctx.route("**/__line/*.wav", (r) => r.fulfill({ contentType: "audio/wav", body: readFileSync(join(PRIVATE, r.request().url().split("/").pop())) }));
  const page = await ctx.newPage();
  const told = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("websocket", (w) => w.on("framereceived", ({ payload }) => typeof payload === "string" && told.push({ at: Date.now(), ...JSON.parse(payload) })));
  await page.goto(`http://127.0.0.1:${PORT + n}/`);
  await page.locator("#modules .hm-module, .vs-card").getByRole("button", { name: `Talk to ${avatar}` }).click();
  await page.locator(".uav-dialog").getByRole("button", { name: "Start the call" }).click();
  const go = page.getByRole("button", { name: "Join the call", exact: true });
  await until(() => go.isEnabled(), "the microphone");
  const name = Object.keys(wavs);
  await page.evaluate((all) => Promise.all(all.map((x) => window.__load(x, `/__line/${x}.wav`))), name);
  await go.click();
  return { page, told, avatar };
}
const wavs = {};
function makeLines() {
  for (const m of MODES) (SCRIPTS[m] ?? []).forEach((l, i) => (wavs[`${m}${i}`] = l.say));
  if (MODES.includes("two")) SCRIPTS.nancy.forEach((l, i) => (wavs[`nancy${i}`] = l.say)), SCRIPTS.jarvis.forEach((l, i) => (wavs[`jarvis${i}`] = l.say));
  if (MODES.includes("talker")) wavs.talk = TALK;
  if (!Object.keys(wavs).length) return;
  writeFileSync(join(PRIVATE, "lines.json"), JSON.stringify(wavs));
  python(`
import json, sys, numpy as np, soundfile as sf
from pathlib import Path
from uav_backend.config import load_settings
from uav_backend.speech import KokoroTTS
s = load_settings(); k = KokoroTTS(s.kokoro_model, s.kokoro_voices); d = Path(sys.argv[1])
for n, t in json.loads((d / "lines.json").read_text("utf-8")).items():
    a = np.concatenate([k.synthesize_styled(p, voice="bf_emma")[0] for p in t.split(", and ")]) if n == "talk" else k.synthesize_styled(t, voice="bf_emma")[0]
    loud = np.flatnonzero(np.abs(a) > 0.02)
    sf.write(d / f"{n}.wav", a[max(0, loud[0] - 240):loud[-1] + 240] * 0.8, 24000, subtype="PCM_16")  # ends with the last word
`, PRIVATE);
}

const state = (p) => p.locator(".vs-call").getAttribute("data-state", { timeout: 1000 }).catch(() => "gone");
async function talk(v, script, name) {
  const { page, told } = v, asked = [];
  await until(async () => (await state(page)) === "speaking", "the welcome", 20000);
  for (const [i, l] of script.entries()) {
    if (l.cut) {
      await until(async () => (await state(page)) === "speaking", `an answer to interrupt before "${l.say}"`, 20000);
      await sleep(l.cut);
    } else {
      await until(async () => (await state(page)) === "listening", "his turn is over", 25000);
      await sleep(500);
    }
    if (told.some((m) => m.type === "goodbye")) break;
    const was = Math.max(0, ...told.filter((m) => m.type === "caption" && m.speaker === "avatar").map((m) => m.turn_id));
    const at = await page.evaluate((n) => window.__say(n), `${name}${i}`);
    const turn = await until(() => told.find((m) => m.type === "caption" && m.speaker === "avatar" && m.turn_id > was)?.turn_id, `an answer to "${l.say}"`, 20000);
    asked.push({ ...l, ...at, turn, was });
    await until(async () => (await state(page)) !== "listening" || told.some((m) => m.type === "metrics" && m.turn_id >= turn), "he begins", 20000).catch(() => undefined);
  }
  return asked;
}

/** What was heard, against what was shown and what the server measured. */
async function judge(v, name, asked, whole = true) {
  const { page, told } = v;
  const { rate, offset, sound, ends } = await page.evaluate(() => {
    const h = window.__heard, all = new Int16Array(h.blocks.length * 2048);
    h.blocks.forEach((x, i) => all.set(x.b, i * 2048));
    const bytes = new Uint8Array(all.buffer);
    let s = "";
    for (let i = 0; i < bytes.length; i += 32768) s += String.fromCharCode(...bytes.subarray(i, i + 32768));
    return { rate: h.rate, offset: h.offset, sound: btoa(s), ends: h.blocks.map((x) => x.end) };
  });
  const shown = await page.evaluate(() => window.__shown);
  const raw = Buffer.from(sound, "base64"), pcm = new Int16Array(raw.buffer, raw.byteOffset, raw.length >> 1);
  const step = Math.round(rate / 100); // 10 ms
  const loud = [];
  for (let i = 0; i + step <= pcm.length; i += step) {
    let sum = 0;
    for (let k = i; k < i + step; k++) sum += pcm[k] * pcm[k];
    if (Math.sqrt(sum / step) > 60) {
      const b = Math.floor(i / 2048);
      loud.push(offset + (ends[b] - 2048 / rate + (i - b * 2048) / rate) * 1000);
    }
  }
  const metrics = told.filter((m) => m.type === "metrics");
  const says = (t) => told.filter((m) => m.type === "caption" && m.speaker === "avatar" && m.turn_id === t).at(-1)?.text ?? "";
  const first = [], cuts = [], rows = [];
  for (const [i, q] of asked.entries()) {
    const m = metrics.find((x) => x.turn_id === q.turn) ?? {}, begun = loud.find((t) => t > q.to);
    const quiet = q.cut ? Math.max(...loud.filter((t) => t >= q.from - 100 && t < q.to + 250), q.from) - q.from : null;
    const heard = told.filter((x) => x.type === "caption" && x.speaker === "user" && x.turn_id === q.turn).at(-1)?.text ?? "";
    first.push(begun - q.to);
    if (quiet !== null) cuts.push(quiet);
    rows.push({ asked: q.say, heard, said: says(q.turn), lane: m.model, first_sound_ms: Math.round(begun - q.to), server_ms: m.eos_to_first_audible_ms, stt_ms: m.stt_ms, tts_ms: m.first_tts_ms, llm_ms: m.llm_first_text_ms, endpoint_ms: m.endpoint_wait_ms, quiet_after_ms: quiet && Math.round(quiet), gap_max_ms: m.playback_gap_max_ms });
    check(`${name} ${i + 1}: "${q.say}" is answered`, q.has.test(says(q.turn)), `"${says(q.turn)}" after ${Math.round(begun - q.to)} ms${quiet !== null ? `, quiet ${Math.round(quiet)} ms after the interruption` : ""}`);
    if (q.table) check(`${name}: the table of the codes is there`, told.some((x) => x.type === "table" && x.turn_id >= q.turn - 1));
  }
  console.table(rows.map(({ asked: a, heard: h, said, ...r }) => ({ asked: a.slice(0, 34), ...r })));
  const open = asked.filter((q) => q.open).map((q) => q.turn); // after the short word before an open answer he waits for the language model
  const pause = metrics.filter((m) => open.includes(m.turn_id) && m.playback_gap_max_ms !== undefined).map((m) => m.playback_gap_max_ms);
  if (pause.length) check(`${name}: the pause after the short word of an open answer`, Math.max(...pause) < 1500, `${pause.join(", ")} ms`);
  const gaps = metrics.filter((m) => m.playback_gap_count && !open.includes(m.turn_id));
  check(`${name}: no gap while he speaks`, gaps.every((m) => m.playback_gap_max_ms <= 60), gaps.map((m) => `turn ${m.turn_id} ${m.playback_gap_count}x, longest ${m.playback_gap_max_ms} ms`).join("; ") || "0");
  // Each whole answer: written down again by the ear, against the caption.
  const spans = metrics.filter((m) => !m.interrupted && m.chunks_sent).flatMap((m) => {
    const audio = told.find((x) => x.type === "caption" && x.speaker === "avatar" && x.turn_id === m.turn_id && x.final);
    return audio ? [{ turn: m.turn_id, text: says(m.turn_id) }] : [];
  });
  const speaking = [];
  shown.forEach((s, i) => s.state === "speaking" && shown[i - 1]?.state !== "speaking" && speaking.push({ from: s.t, to: (shown.slice(i).find((x) => x.state !== "speaking")?.t ?? shown.at(-1).t) }));
  const order = [...new Set(metrics.filter((m) => m.chunks_sent).sort((a, b) => a.turn_id - b.turn_id).map((m) => m.turn_id))];
  const wavFile = join(PRIVATE, `${name}.wav`), h = Buffer.alloc(44);
  h.write("RIFF"), h.writeUInt32LE(36 + raw.length, 4), h.write("WAVEfmt ", 8), h.writeUInt32LE(16, 16), h.writeUInt16LE(1, 20), h.writeUInt16LE(1, 22), h.writeUInt32LE(rate, 24), h.writeUInt32LE(rate * 2, 28), h.writeUInt16LE(2, 32), h.writeUInt16LE(16, 34), h.write("data", 36), h.writeUInt32LE(raw.length, 40);
  writeFileSync(wavFile, Buffer.concat([h, raw]));
  const start0 = offset + (ends[0] - 2048 / rate) * 1000;
  const parts = spans.flatMap((s) => {
    const w = speaking[order.indexOf(s.turn)];
    return w ? [{ ...s, from: (w.from - 250 - start0) / 1000, to: (w.to + 150 - start0) / 1000 }] : [];
  });
  writeFileSync(join(PRIVATE, "parts.json"), JSON.stringify(parts));
  const back = JSON.parse(python(`
import json, re, sys, difflib, numpy as np, soundfile as sf
from pathlib import Path
from uav_backend.brain import spoken
from uav_backend.config import load_settings
from uav_backend.speech import WhisperSTT, clean_for_speech
s = load_settings(); ear = WhisperSTT(str(Path(s.whisper_model_dir).parent / "small.en")); a, sr = sf.read(sys.argv[1]); out = []
def words(t):
    t = t.lower()
    for i, w in enumerate("zero one two three four five six seven eight nine".split()): t = re.sub(rf"\\b{w}\\b", str(i), t)
    return "".join(re.findall(r"[a-z0-9]", t))
for p in json.loads(Path(sys.argv[2]).read_text("utf-8")):
    x = a[max(0, int(p["from"] * sr)):int(p["to"] * sr)]; n = int(len(x) * 16000 / sr)
    y = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x)
    t = ear.transcribe((y * 32767).astype("<i2").tobytes(), 16000).text
    u, w = words(clean_for_speech(spoken(p["text"]))), words(t)
    out.append({"turn": p["turn"], "shown": p["text"], "sounded": t, "same": round(difflib.SequenceMatcher(None, u, w, False).ratio(), 2), "end": round(difflib.SequenceMatcher(None, u[-12:], w[-12:], False).ratio(), 2)})
print(json.dumps(out))
`, wavFile, join(PRIVATE, "parts.json")).trim().split("\n").at(-1));
  for (const b of back.filter((x) => x.same < 0.9 || x.end < 0.8)) console.log("     differs:", JSON.stringify(b));
  check(`${name}: what sounds is what is shown, to the last word`, back.length > 0 && back.every((x) => x.same >= 0.8 && x.end >= 0.6), `${back.length} answers, lowest ${Math.min(...back.map((x) => x.same))}, last words ${Math.min(...back.map((x) => x.end))}`);
  const report = { rows, back, first: first.map(Math.round), cuts: cuts.map(Math.round) };
  if (whole) {
    const began = shown.find((s) => s.clock && s.clock !== "2:00")?.t - 1000; // the first second is over
    const sec = (s) => s.clock.split(":").reduce((a, b) => a * 60 + Number(b), 0);
    const wrong = shown.filter((s, i) => s.clock && s.clock !== shown[i - 1]?.clock && s.clock !== "2:00").map((s) => (s.t - began) / 1000 - (120 - sec(s)));
    check(`${name}: the clock is right to the second`, Math.max(...wrong.map(Math.abs)) < 1, `${wrong.length} seconds shown, at most ${Math.max(...wrong.map(Math.abs)).toFixed(2)} s off`);
    const clockAt = told.find((m) => m.type === "clock").at, bye = told.find((m) => m.type === "goodbye")?.at;
    const last = says(metrics.find((m) => m.outcome === "local_goodbye")?.turn_id);
    report.goodbye_s = (bye - clockAt) / 1000;
    check(`${name}: the goodbye comes at about 1:40, whole`, report.goodbye_s >= 99 && report.goodbye_s <= 113 && /(Goodbye|day)\.$/.test(last), `after ${report.goodbye_s.toFixed(1)} s, "${last}"`);
    report.over_s = (v.over - clockAt) / 1000;
    check(`${name}: then the call ends by itself, before 2:01`, report.over_s <= 121, `after ${report.over_s.toFixed(1)} s`);
  }
  writeFileSync(join(OUT, `${name}.json`), JSON.stringify(report, null, 1));
  return report;
}
async function ended(v, name, ms = 125000) {
  await v.page.getByRole("heading", { name: "Thank you for the call" }).waitFor({ timeout: ms });
  v.over = Date.now();
  check(`${name}: the page after the call says why`, await v.page.getByText("The time is over.").isVisible());
  await until(async () => (await active()) === "0", "no active call", 6000).then(() => check(`${name}: active calls 0`, true), () => check(`${name}: active calls 0`, false));
  await sleep(900);
  await v.page.screenshot({ path: `${OUT}/${name}-after.png` });
}

try {
  makeLines();
  await start();
  let n = 0;
  console.log(`model: ${LLM}, memory of the server after the start: ${memory()} MB`);
  for (const mode of MODES) {
    const phone = mode === "nancy" ? { width: 390, height: 844 } : undefined;
    if (mode === "again") {
      const v = await visitor(++n, "Jarvis");
      await until(async () => (await state(v.page)) === "speaking", "the welcome", 20000);
      await v.page.getByRole("button", { name: "End", exact: true }).click();
      await sleep(90000);
      await v.page.context().close();
    }
    if (mode === "again" || mode === "jarvis" || mode === "nancy" || mode === "silent" || mode === "talker") {
      const v = await visitor(++n, mode === "nancy" ? "Nancy" : "Jarvis", phone);
      const shot = sleep(mode === "talker" ? 103000 : 24000).then(() => v.page.screenshot({ path: `${OUT}/${mode}-call.png` })).catch(() => undefined);
      let asked = [];
      if (mode === "talker") {
        await until(() => v.told.find((m) => m.type === "clock"), "the clock", 20000);
        const zero = v.told.find((m) => m.type === "clock").at;
        await sleep(zero + 88000 - Date.now()); // he talks from 1:28 and never stops
        await v.page.evaluate(() => void window.__say("talk", true));
      } else asked = await talk(v, SCRIPTS[mode], mode);
      await shot;
      await ended(v, mode);
      if (mode === "silent" || mode === "talker") check(`${mode}: he does not talk to himself`, new Set(v.told.filter((m) => m.type === "caption" && m.speaker === "avatar").map((m) => m.turn_id)).size <= 3);
      await judge(v, mode, asked);
      await v.page.context().close();
    } else if (mode === "two") {
      const [a, b] = await Promise.all([visitor(++n, "Jarvis"), visitor(++n, "Nancy")]);
      const [x, y] = await Promise.all([talk(a, SCRIPTS.jarvis, "jarvis"), talk(b, SCRIPTS.nancy, "nancy")]);
      check("two calls at once", (await active()) === "2", await active());
      await until(async () => (await state(a.page)) === "listening" && (await state(b.page)) === "listening", "both have ended", 20000).catch(() => undefined);
      await judge(a, "two-jarvis", x, false);
      await judge(b, "two-nancy", y, false);
      for (const v of [a, b]) await v.page.context().close();
      await until(async () => (await active()) === "0", "no active call", 6000);
    } else if (mode === "memory") {
      const before = memory(), all = [];
      for (let i = 0; i < 10; i++) {
        const v = await visitor(++n, i % 2 ? "Nancy" : "Jarvis");
        await until(async () => (await state(v.page)) === "speaking", "the welcome", 20000);
        await sleep(1500);
        await v.page.getByRole("button", { name: "End", exact: true }).click();
        await v.page.getByRole("heading", { name: "Thank you for the call" }).waitFor();
        await v.page.context().close();
        all.push(memory());
      }
      check("ten short calls: active calls 0", (await active()) === "0");
      check("the memory of the server does not grow from call to call", all[9] - all[4] < 60, `${before} MB before, then ${all.join(", ")}`);
    }
  }
  check("no error on any page", errors.length === 0, errors.join(" | "));
  const bad = log.filter((l) => /Traceback|Error/.test(l));
  check("no error in the server", bad.length === 0, bad.slice(0, 3).join(" | "));
} catch (e) {
  check(String(e), false);
  for (const [i, p] of browser.contexts().flatMap((c) => c.pages()).entries()) await p.screenshot({ path: `${OUT}/fail-${i}.png` }).catch(() => undefined);
} finally {
  await browser.close();
  server?.kill();
  edges.forEach((s) => s.close());
  writeFileSync(join(OUT, `server-${MODES.join("-")}.log`), log.join("\n"));
  await sleep(500);
  rmSync(PRIVATE, { recursive: true, force: true });
}
console.log(`\n${results.passed} passed, ${results.failed.length} failed`);
process.exit(results.failed.length ? 1 : 0);
