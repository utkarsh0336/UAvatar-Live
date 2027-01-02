// A film of a whole call, picture and sound, with a made-up caller: the built page in Chrome, the real server with its real ear and voice, no GPU, no network. The face that speaks is a
// stand-in (FACE_PORT: backend/tests/film_face_server.py or another one that speaks its protocol); without FACE_PORT it is a call by voice.
//   npm run build; node scripts/film-call.mjs <out.mp4> [Jarvis|Nancy]
//   env: READY=<index.json of the recorded face: its sentences lie ready>;  REPO=<folder>  another state of the repo (built there);  CARDS=<folder with the packs>;  LINES=<json file>  other lines;  PORT=8930
// Films show pictures and cards that are private: write them to a private folder, never into git.
import { execFileSync, spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { chromium } from "playwright-core";

const [file = "verify-out/call.mp4", name = "Jarvis"] = process.argv.slice(2);
const OUT = resolve(file), REPO = resolve(process.env.REPO ?? ".."), PORT = Number(process.env.PORT ?? 8930), HERE = resolve(".."), SIZE = { width: 1280, height: 720 };
const TMP = mkdtempSync(join(tmpdir(), "film-"));
mkdirSync(dirname(OUT), { recursive: true });
/** say: what the caller says; a number between two parts is a pause in ms. over: so many ms into the answer. rest: a moment before the caller speaks. */
const LINES = process.env.LINES ? JSON.parse(readFileSync(process.env.LINES, "utf8")) : [
  { say: ["Hi Jarvis, how are you?"], rest: 900 },
  { say: ["What does S P M Medicare do?"], rest: 1000 },
  { say: ["I wanted to ask about", 1100, "the I V cannula.", 350, "Which sizes does it come in?"], rest: 1200 },
  { say: ["Thank you, that is very helpful."], rest: 700 },
  { say: ["We had a problem last week.", 900, "A glove was torn, and one of our nurses is really upset."], rest: 1500 },
  { say: ["Wait."], over: 2600 },
  { say: ["Is the suction catheter sterile?"], rest: 900 },
  { say: ["Okay, thank you. Bye."], rest: 900 }, // a public call ends after two minutes
];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(f, what, ms = 25000) {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(30)) {
    const v = await f();
    if (v) return v;
  }
  throw new Error(`waited in vain: ${what}`);
}
const ENV = {
  ...Object.fromEntries(Object.entries(process.env).filter(([k]) => !/^(LIVE_|MODAL_|RUNPOD_|UAV_|SOFIA_|GROQ_)/i.test(k))), PYTHONUTF8: "1", PYTHONPATH: join(REPO, "backend"), UAV_ENV_FILE: join(TMP, "none.env"), BACKEND_PORT: String(PORT),
  STATIC_DIR: join(REPO, "frontend/dist"), PUBLIC_CALLS: "1", ACCESS_OPEN: "1", PUBLIC_ORIGINS: `http://127.0.0.1:${PORT}`, KNOWLEDGE: "spm,uboss", KNOWLEDGE_DIR: process.env.CARDS ?? "", VISITORS_FILE: join(TMP, "visitors.json"), COSTS_FILE: join(TMP, "costs.jsonl"), SOFIA_LIVE: "0",
  FILM_TALK: JSON.stringify({ thank: "You are welcome.", rainy: "I like them. They are calm, and people take more time to talk." }), LIVE_GPU: "", FILM_READY: process.env.READY ?? "", FILM_VOICE: name === "Nancy" ? "af_heart" : "am_fenrir", ...(process.env.FACE_PORT ? { LIVE_AVATAR: "musetalk", LIVE_AVATAR_PORT: process.env.FACE_PORT, LIVE_LABEL: "rehearsal" } : { LIVE_AVATAR: "" }),
};
const python = (code, ...args) => execFileSync("python", ["-X", "utf8", "-c", code, ...args], { cwd: join(REPO, "backend"), env: ENV, maxBuffer: 1e8 }).toString();
python(`
import json, sys, numpy as np, soundfile as sf
from pathlib import Path
from uav_backend.config import load_settings
from uav_backend.speech import KokoroTTS
s = load_settings(); k = KokoroTTS(s.kokoro_model, s.kokoro_voices)
for i, line in enumerate(json.loads(Path(sys.argv[2]).read_text("utf-8"))):
    out = []
    for part in line["say"]:
        if isinstance(part, str):
            a = k.synthesize_styled(part, voice="bf_emma")[0]; loud = np.flatnonzero(np.abs(a) > 0.02); out.append(a[max(0, loud[0] - 240):loud[-1] + 240] * 0.7)
        else: out.append(np.zeros(part * 24))
    sf.write(Path(sys.argv[1]) / f"{i}.wav", np.concatenate(out), 24000, subtype="PCM_16")
`, TMP, (writeFileSync(join(TMP, "lines.json"), JSON.stringify(LINES)), join(TMP, "lines.json")));

/** In the page: the caller's lines are the microphone; everything that sounds is kept with its time. */
const PAGE = () => {
  const Real = window.AudioContext, link = AudioNode.prototype.connect, lines = {};
  let mic, out;
  navigator.mediaDevices.getUserMedia = async () => {
    if (!mic) {
      mic = new Real({ sampleRate: 48000 });
      out = mic.createMediaStreamDestination();
      const n = mic.createBuffer(1, 48000 * 3, 48000), d = n.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * 0.0015; // a quiet room
      const s = mic.createBufferSource();
      s.buffer = n, s.loop = true;
      link.call(s, out);
      s.start();
    }
    await mic.resume();
    return new MediaStream(out.stream.getAudioTracks().map((t) => t.clone()));
  };
  window.__load = async (k, url) => void (lines[k] = await mic.decodeAudioData(await (await fetch(url)).arrayBuffer()));
  window.__say = (k) => new Promise((r) => {
    const s = mic.createBufferSource(), from = performance.timeOrigin + performance.now();
    s.buffer = lines[k];
    link.call(s, out);
    s.start();
    s.onended = () => r({ from, to: from + s.buffer.duration * 1000 });
  });
  const heard = (window.__heard = { rate: 0, blocks: [] });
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
          heard.blocks.push({ end: data.end, at: performance.timeOrigin + performance.now(), b: Int16Array.from(data.b, (x) => Math.max(-1, Math.min(1, x)) * 32767) });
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
};

let said = "", browser;
const server = spawn("python", ["-X", "utf8", "-u", join(HERE, "backend/tests/film_server.py")], { cwd: join(REPO, "backend"), env: ENV });
for (const s of [server.stdout, server.stderr]) s.on("data", (d) => (said += d));
try {
  await until(() => said.includes("ready on"), "the server", 180000);
  browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required", "--mute-audio", "--enable-gpu", "--ignore-gpu-blocklist", "--disable-background-timer-throttling"] });
  const ctx = await browser.newContext({ viewport: SIZE });
  await ctx.addInitScript(PAGE);
  await ctx.route("**/__line/*.wav", (r) => r.fulfill({ contentType: "audio/wav", body: readFileSync(join(TMP, r.request().url().split("/").pop())) }));
  const page = await ctx.newPage(), told = [], shots = [], asked = [];
  page.on("websocket", (w) => w.on("framereceived", ({ payload }) => typeof payload === "string" && told.push({ at: Date.now(), ...JSON.parse(payload) })));
  await page.goto(`http://127.0.0.1:${PORT}/`);
  await page.locator("#modules .hm-module, .vs-card").getByRole("button", { name: `Talk to ${name}` }).click();
  await page.locator(".uav-dialog").getByRole("button", { name: "Start the call" }).click();
  const go = page.getByRole("button", { name: "Join the call", exact: true });
  await until(() => go.isEnabled(), "the microphone");
  if (process.env.READY_S) await sleep(process.env.READY_S * 1000);
  await page.evaluate((n) => Promise.all(Array.from({ length: n }, (_, i) => window.__load(i, `/__line/${i}.wav`))), LINES.length);
  await go.click();
  const state = () => page.locator(".vs-call").getAttribute("data-state", { timeout: 500 }).catch(() => "gone");
  await until(async () => (await state()) !== "gone" && (await state()) !== null, "the call");
  if (process.env.FACE_PORT) await until(async () => (await page.locator(".vs-call").getAttribute("data-picture")) === "live", "the picture", 30000);
  const cdp = await ctx.newCDPSession(page);
  cdp.on("Page.screencastFrame", (f) => {
    shots.push([f.metadata.timestamp * 1000, f.data]);
    void cdp.send("Page.screencastFrameAck", { sessionId: f.sessionId }).catch(() => undefined);
  });
  await cdp.send("Page.startScreencast", { format: "jpeg", quality: 92, everyNthFrame: 1 });
  await until(async () => (await state()) === "speaking", "the welcome", 25000);
  for (const [i, l] of LINES.entries()) {
    if (told.some((m) => m.type === "goodbye")) break;
    if (l.over) {
      await until(async () => (await state()) === "speaking", "an answer to speak over");
      await sleep(l.over);
    } else {
      await until(async () => (await state()) === "listening", "the end of an answer", 30000);
      await sleep(l.rest ?? 900);
    }
    const before = told.length, at = await page.evaluate((k) => window.__say(k), i);
    asked.push({ say: l.say.filter((x) => typeof x === "string").join(" ... "), over: !!l.over, ...at, index: before });
    if (!LINES[i + 1]?.over) await until(async () => (await state()) === "speaking" || told.slice(before).some((m) => m.type === "goodbye"), "an answer", 15000).catch(() => undefined);
  }
  await sleep(700);
  await until(async () => (await state()) !== "speaking", "the last word", 15000).catch(() => undefined);
  await sleep(900);
  await cdp.send("Page.stopScreencast");
  const { rate, sound, ends, ats } = await page.evaluate(() => {
    const h = window.__heard, all = new Int16Array(h.blocks.length * 2048);
    h.blocks.forEach((x, i) => all.set(x.b, i * 2048));
    const bytes = new Uint8Array(all.buffer);
    let s = "";
    for (let i = 0; i < bytes.length; i += 32768) s += String.fromCharCode(...bytes.subarray(i, i + 32768));
    return { rate: h.rate, sound: btoa(s), ends: h.blocks.map((x) => x.end), ats: h.blocks.map((x) => x.at) };
  });
  // ---- the numbers: from the caller's last sound to the first sound of the avatar
  const pcm = Buffer.from(sound, "base64"), wave = new Int16Array(pcm.buffer, pcm.byteOffset, pcm.length >> 1), step = Math.round(rate / 100), loud = [];
  // When did a block begin, by the clock of the wall? The clock of the sound stands still when the computer is too slow, so only the blocks around it count: the one that was told soonest.
  const own = ends.map((end, b) => ats[b] - end * 1000), near = Math.round((1.5 * rate) / 2048);
  const starts = own.map((_, b) => ends[b] * 1000 + Math.min(...own.slice(Math.max(0, b - near), b + near + 1)) - 2048000 / rate);
  for (let i = 0; i + step <= wave.length; i += step) {
    let sum = 0;
    for (let k = i; k < i + step; k++) sum += wave[k] * wave[k];
    const b = Math.floor(i / 2048);
    if (Math.sqrt(sum / step) > 150) loud.push(starts[b] + ((i - b * 2048) / rate) * 1000);
  }
  const rows = asked.map((q, i) => {
    const next = asked[i + 1]?.from ?? Infinity, first = loud.find((t) => t > (q.over ? q.to + 200 : q.from + 200) && t < next + 200), m = told.slice(q.index).filter((x) => x.at < next + 100);
    return { asked: q.say, "first sound (ms)": first ? Math.round(first - q.to) : null, "spoke into the line": !q.over && loud.some((t) => t > q.from + 100 && t < q.to), "quiet after (ms)": q.over ? Math.round(Math.max(q.from, ...loud.filter((t) => t >= q.from - 100 && t < q.from + 1500)) - q.from) : null,
      said: m.filter((x) => x.type === "caption" && x.speaker === "avatar").at(-1)?.text ?? "", mood: m.filter((x) => x.type === "mood").map((x) => x.mood).join(",") };
  });
  console.table(rows.map((r) => ({ ...r, asked: r.asked.slice(0, 44), said: r.said.slice(0, 60) })));
  // ---- the film
  shots.sort((a, b) => a[0] - b[0]); // Chrome gives them now and then in the wrong order
  const t0 = shots[0][0], list = [];
  shots.forEach(([t, s], i) => {
    writeFileSync(join(TMP, `f${i}.jpg`), Buffer.from(s, "base64"));
    list.push(`file 'f${i}.jpg'`, `duration ${(((shots[i + 1]?.[0] ?? t + 40) - t) / 1000).toFixed(4)}`);
  });
  writeFileSync(join(TMP, "list.txt"), list.join("\n"));
  writeFileSync(join(TMP, "avatar.raw"), pcm);
  writeFileSync(join(TMP, "sound.json"), JSON.stringify({ rate, starts: starts.map((x) => x - t0), lines: asked.map((q, i) => [i, q.from - t0]), length: shots.at(-1)[0] - t0 }));
  python(`
import json, sys, numpy as np, soundfile as sf
from pathlib import Path
d = Path(sys.argv[1]); j = json.loads((d / "sound.json").read_text()); n = int(j["length"] * 48) + 48000; out = np.zeros(n + 480000)
def put(a, rate, ms):
    b = np.interp(np.arange(int(len(a) * 48000 / rate)) * rate / 48000, np.arange(len(a)), a); at = int(ms * 48); b = b[max(0, -at):]; at = max(0, at); b = b[:max(0, len(out) - at)]; out[at:at + len(b)] += b
a, s, i = np.frombuffer((d / "avatar.raw").read_bytes(), "<i2") / 32768, j["starts"], 0
while i < len(s):  # as long as the clock of the sound ran on, in one piece
    k = i + 1
    while k < len(s) and abs(s[k] - s[i] - (k - i) * 2048000 / j["rate"]) < 15: k += 1
    put(a[i * 2048:k * 2048], j["rate"], s[i]); i = k
for i, ms in j["lines"]: put(*sf.read(d / f"{i}.wav"), ms)
sf.write(d / "sound.wav", np.clip(out[:n], -1, 1), 48000)
`, TMP);
  execFileSync("ffmpeg", ["-loglevel", "error", "-y", "-f", "concat", "-i", "list.txt", "-i", "sound.wav", "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", OUT], { cwd: TMP });
  writeFileSync(OUT.replace(/\.\w+$/, ".json"), JSON.stringify({ rows, metrics: told.filter((m) => m.type === "metrics"), lines: asked.map(({ index, ...q }) => ({ ...q, from: (q.from - t0) / 1000, to: (q.to - t0) / 1000 })), pictures: shots.length, seconds: (shots.at(-1)[0] - t0) / 1000 }, null, 1));
  console.log(`${OUT}: ${((shots.at(-1)[0] - t0) / 1000).toFixed(1)} s, ${(shots.length / ((shots.at(-1)[0] - t0) / 1000)).toFixed(1)} pictures a second`);
} catch (e) {
  console.log("FAIL", String(e), said.slice(-1500));
  await browser?.contexts()[0]?.pages()[0]?.screenshot({ path: OUT.replace(/\.\w+$/, "-fail.png") }).catch(() => undefined);
  process.exitCode = 1;
} finally {
  await browser?.close();
  server.kill();
  await sleep(300);
  if (!process.env.KEEP) rmSync(TMP, { recursive: true, force: true });
}
