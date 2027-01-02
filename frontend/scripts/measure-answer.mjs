// How long the caller waits for the first sound with lips, and where the time goes: a real browser, the real page and server, spoken questions, and a made-up face server that keeps the
// times of the real one (backend/tests/late_face_server.py). No GPU, no network. Three kinds of answers, some rounds each: a card that lies ready, a card said for the first time, open talk.
//     npm run build; node scripts/measure-answer.mjs [outDir] [rounds] [Jarvis|Nancy] [dist]
//   env: LATE_LINE=4000,270  the line to the face server (kbit/s, ms there and back);  BACKEND=<folder>  another copy of the backend, to compare
//        LATE_KEEP=1  the face server has the first pictures of every card already (fh_stream_server.py --keep);  LATE_EAR=0.35  seconds of its ear
//        REAL_SPEECH=1  a call by voice with the real ear and voice of this computer, no face
import { spawn, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { chromium } from "playwright-core";

const [out = "verify-out/answer", many = "4", name = "Jarvis", dist = "dist"] = process.argv.slice(2);
const OUT = resolve(out), ROUNDS = Number(many), PORT = Number(process.env.PORT ?? 8941), VOICE = process.env.REAL_SPEECH === "1";
const BACKEND = resolve(process.env.BACKEND ?? "../backend"), python = process.env.PYTHON ?? "python";
const CARDS = ["What sizes does the Brisk Flow come in?", "What is the shelf life of the Tilia?", "How is the Drennel catheter packed?", "What sizes does the Corvane come in?", "Are the Morra gloves sterile?", "What is the shelf life of the Corvane?"];
const OPEN = ["Why is the sky so blue today?", "What do you like about the summer?", "Tell me something nice about music."];
const KINDS = { "card laid ready": (r) => CARDS[r % CARDS.length], "card first time": (r) => CARDS[r % CARDS.length], "open talk": (r) => OPEN[r % OPEN.length] };
mkdirSync(OUT, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(f, what, ms = 20000) {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(20)) {
    const v = await f().catch(() => null);
    if (v) return v;
  }
  throw new Error(`waited in vain: ${what}`);
}

// ---- the questions, spoken once by another voice ----
const file = (words) => `${OUT}/${words.toLowerCase().replaceAll(/[^a-z]+/g, "-")}.wav`;
const missing = [...CARDS, ...OPEN].filter((q) => !existsSync(file(q)));
if (missing.length) {
  const make = `
import json, sys, wave
import numpy as np
from uav_backend.config import load_settings
from uav_backend.speech import KokoroTTS
s = load_settings()
tts = KokoroTTS(s.kokoro_model, s.kokoro_voices)
for words, path in json.loads(sys.argv[1]):
    with wave.open(path, "wb") as w:
        w.setparams((1, 2, 24000, 0, "NONE", ""))
        w.writeframes((np.clip(tts.synthesize_styled(words, voice="bf_emma")[0], -1, 1) * 32767).astype("<i2").tobytes())
`;
  const r = spawnSync(python, ["-X", "utf8", "-c", make, JSON.stringify(missing.map((q) => [q, file(q)]))], { cwd: BACKEND, encoding: "utf8", env: { ...process.env, UAV_ENV_FILE: "none" } });
  if (r.status) throw new Error(r.stderr);
}

/** In the page: the numbers of every answer, and a microphone that says what it is given. */
const WATCH = () => {
  const w = (window.__w = { metrics: {}, last: 0 });
  const Socket = window.WebSocket;
  window.WebSocket = class extends Socket {
    constructor(...a) {
      super(...a);
      this.addEventListener("message", (e) => {
        if (typeof e.data !== "string" || !e.data.includes('"metrics"')) return;
        const m = JSON.parse(e.data);
        if (m.type === "metrics" && m.chunks_sent) w.metrics[(w.last = m.turn_id)] = m;
      });
    }
  };
  let mic, line;
  navigator.mediaDevices.getUserMedia = async () => {
    if (!mic) {
      mic = new AudioContext();
      line = mic.createMediaStreamDestination();
    }
    await mic.resume();
    return new MediaStream(line.stream.getAudioTracks().map((t) => t.clone()));
  };
  window.__speak = async (url) => {
    const s = mic.createBufferSource();
    s.buffer = await mic.decodeAudioData(await (await fetch(url)).arrayBuffer());
    s.connect(line);
    s.start();
  };
};

const server = spawn(python, ["-X", "utf8", "-m", "tests.late_face_server", String(PORT), resolve(dist), "600"], { cwd: BACKEND, stdio: ["pipe", "pipe", "pipe"], env: { ...process.env, LATE: "", UAV_ENV_FILE: "none" } });
let said = "", browser;
server.stdout.on("data", (d) => (said += d));
server.stderr.on("data", (d) => (said += d));
try {
  await until(async () => said.includes("ready"), "the server", 90000);
  browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required", "--mute-audio"] });
  const page = await (await browser.newContext({ viewport: { width: 1000, height: 640 } })).newPage();
  await page.addInitScript(WATCH);
  await page.goto(`http://127.0.0.1:${PORT + 1}/`);
  await page.locator("#modules .hm-module, .vs-card").getByRole("button", { name: `Talk to ${name}` }).click();
  await page.locator(".uav-dialog").getByRole("button", { name: "Start the call" }).click();
  const join = page.getByRole("button", { name: "Join the call", exact: true });
  await until(() => join.isEnabled(), "the microphone");
  await join.click();
  if (!VOICE) await until(async () => (await page.locator(".vs-call").getAttribute("data-picture")) === "live", "the live picture");
  let last = await until(() => page.evaluate(() => window.__w.last), "the greeting", 40000);
  const got = Object.fromEntries(Object.keys(KINDS).map((k) => [k, []]));
  for (let r = 0; r < ROUNDS; r++) {
    // by voice nothing is laid ready by an order (it would take a minute): what was said for the first time lies ready the second time
    for (const kind of VOICE ? ["card first time", "card laid ready", "open talk"] : Object.keys(KINDS)) {
      const words = KINDS[kind];
      if (kind === "card first time") server.stdin.write("!new\n");
      server.stdin.write(`${words(r)}\n`);
      await sleep(500);
      await page.evaluate((u) => window.__speak(u), `data:audio/wav;base64,${readFileSync(file(words(r))).toString("base64")}`);
      last = await until(() => page.evaluate((n) => window.__w.last > n && window.__w.last, last), `the answer to "${words(r)}"`, 40000);
      got[kind].push(await page.evaluate((n) => window.__w.metrics[n], last));
      if (kind === "card first time" && !VOICE) { // laid ready again for the next round
        server.stdin.write("!lay\n");
      }
    }
  }
  const middle = (xs) => (xs.length ? xs.sort((a, b) => a - b)[Math.floor(xs.length / 2)] : null);
  const parts = ["pause", "ear", "brain", "voice", "commit", "line", "face", "page"];
  const rows = Object.fromEntries(Object.entries(got).map(([kind, ms]) => [kind, {
    "whole (ms)": Math.round(middle(ms.map((m) => m.eos_to_first_audible_ms))), worst: Math.round(Math.max(...ms.map((m) => m.eos_to_first_audible_ms))),
    ...Object.fromEntries(parts.map((p) => [p, middle(ms.map((m) => m.wait_ms?.[p]).filter((x) => x != null))])),
    "stood still": middle(ms.map((m) => Math.round(m.playback_gap_ms ?? 0))), dropped: ms.at(-1).spec_dropped_total,
  }]));
  console.log(`${name}, ${VOICE ? "by voice, real ear and voice of this computer" : `made-up face server, line ${process.env.LATE_LINE ?? "4000,270"}`}, ${ROUNDS} rounds, middle values`);
  console.table(rows);
  writeFileSync(`${OUT}/${VOICE ? "voice" : `${name}-${(process.env.LATE_LINE ?? "4000,270").replace(",", "-")}`}.json`, JSON.stringify({ rows, got }, null, 1));
} catch (e) {
  console.log("FAIL", String(e), said.slice(-1500));
  process.exitCode = 1;
} finally {
  await browser?.close();
  server.kill();
}
