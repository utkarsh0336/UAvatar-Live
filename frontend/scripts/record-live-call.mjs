// Records ONE real call in the UAvatar-Live web app (Point 19 live-call recording).
// SIMULATED microphone: the user's lines are pre-made WAV files played into getUserMedia; everything after the mic
// (VAD, Whisper, Groq, Kokoro, live avatar, browser playback) is the real app. Nancy's replies are NOT scripted.
//   node scripts/record-live-call.mjs <baseUrl> <outDir> <wavDir> [voice|live]
// wavDir holds t0_user.wav (q1), t2_user.wav (q2), t4_user.wav (interruption), t6_user.wav (closing).
// Output in outDir: frames/*.jpg + frames.json (CDP screencast, wall-clock timestamps), nancy_audio.webm (tap of the
// page's AudioContext destination), events.json (wall-clock times of every user line, state change and metric),
// metrics.jsonl, page.log. Compose the MP4 afterwards with compose-live-call.py.
import { chromium } from "playwright-core";
import { readFileSync, mkdirSync, writeFileSync, appendFileSync } from "node:fs";
import { resolve, join as pjoin } from "node:path";

const BASE = process.argv[2] ?? "http://localhost:8795/";
const OUT = resolve(process.argv[3] ?? "verify-out/live-call-rec");
const WAV = resolve(process.argv[4] ?? ".");
const MODE = process.argv[5] ?? "live";
const INTERRUPT_AFTER_MS = Number(process.env.INTERRUPT_AFTER_MS ?? 4500);
mkdirSync(pjoin(OUT, "frames"), { recursive: true });
const ev = [];
const mark = (what, extra = {}) => { const e = { t: Date.now() / 1000, what, ...extra }; ev.push(e); console.log(new Date().toISOString().slice(11, 23), what, JSON.stringify(extra)); };
const MFILE = pjoin(OUT, "metrics.jsonl"); writeFileSync(MFILE, "");

const INIT = () => {
  // fake microphone (same approach as verify-live-avatar.mjs)
  window.__tracks = [];
  const orig = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
  let mctx = null, mdest = null;
  const ensure = () => {
    if (mctx) return;
    mctx = new AudioContext({ sampleRate: 48000 }); mdest = mctx.createMediaStreamDestination();
    const n = mctx.createBuffer(1, 48000, 48000); const d = n.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * 0.003;
    const s = mctx.createBufferSource(); s.buffer = n; s.loop = true; s.connect(mdest); s.start();
  };
  window.__say = async (url) => {
    ensure();
    const buf = await mctx.decodeAudioData(await (await fetch(url)).arrayBuffer());
    const s = mctx.createBufferSource(); s.buffer = buf; s.connect(mdest);
    const t = Date.now() / 1000; s.start();
    return { t, dur: buf.duration };
  };
  navigator.mediaDevices.getUserMedia = async (c) => {
    if (c && c.audio && !c.video) {
      ensure(); await mctx.resume();
      const s = new MediaStream(mdest.stream.getAudioTracks().map((t) => t.clone()));
      s.getTracks().forEach((t) => window.__tracks.push(t)); return s;
    }
    const s = await orig(c); s.getTracks().forEach((t) => window.__tracks.push(t)); return s;
  };
  // audio tap: everything the app sends to an AudioContext's speakers is also recorded
  const taps = new WeakMap();
  const conn = AudioNode.prototype.connect;
  AudioNode.prototype.connect = function (dst, ...rest) {
    const r = conn.call(this, dst, ...rest);
    try {
      if (dst instanceof AudioDestinationNode && this.context !== mctx) {
        let tap = taps.get(this.context);
        if (!tap) {
          const md = this.context.createMediaStreamDestination();
          // keep the tap stream continuously active (-100 dBFS DC), otherwise Chrome drops the silent gaps
          // between replies and the recorded track drifts earlier than wall-clock time
          const keep = this.context.createConstantSource(); keep.offset.value = 0.00001; conn.call(keep, md); keep.start();
          const rec = new MediaRecorder(md.stream, { mimeType: "audio/webm;codecs=opus", audioBitsPerSecond: 192000 });
          rec.ondataavailable = async (e) => {
            if (!e.data.size) return;
            const b = new Uint8Array(await e.data.arrayBuffer()); let s = "";
            for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
            window.__audioChunk(btoa(s));
          };
          rec.onstart = () => window.__audioStart(Date.now() / 1000, this.context.sampleRate);
          rec.start(1000); tap = { md, rec }; taps.set(this.context, tap); window.__taps = (window.__taps || []).concat([rec]);
        }
        conn.call(this, tap.md, ...rest);
      }
    } catch (e) { console.log("tap error " + e); }
    return r;
  };
  window.__stopTaps = () => Promise.all((window.__taps || []).map((r) => new Promise((res) => { r.onstop = () => setTimeout(res, 300); r.state !== "inactive" ? r.stop() : res(); })));
};

async function waitFor(fn, timeoutMs, what) {
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) { const v = await fn(); if (v) return v; await new Promise((r) => setTimeout(r, 50)); }
  throw new Error(`timed out waiting for ${what}`);
}

const browser = await chromium.launch({ channel: "chrome", headless: true,
  args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required"] });
const ctx = await browser.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1, permissions: ["microphone"] });
await ctx.addInitScript(INIT);
await ctx.route("**/__fixture/*.wav", (r) => r.fulfill({ status: 200, contentType: "audio/wav", body: readFileSync(pjoin(WAV, r.request().url().split("/").pop())) }));
const page = await ctx.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
page.on("console", (m) => appendFileSync(pjoin(OUT, "page.log"), `${new Date().toISOString()} ${m.type()} ${m.text()}\n`));
const audio = []; let audioStart = null;
await page.exposeFunction("__audioChunk", (b64) => audio.push(Buffer.from(b64, "base64")));
await page.exposeFunction("__audioStart", (t, sr) => { audioStart = { t, sr }; mark("audio tap started", { sr }); });
const metrics = new Map(); let avatarMsg = null; let liveFailed = null;
page.on("websocket", (ws) => ws.on("framereceived", (f) => {
  if (typeof f.payload !== "string") return;
  let m; try { m = JSON.parse(f.payload); } catch { return; }
  if (m.type === "metrics") { metrics.set(m.turn_id, m); appendFileSync(MFILE, JSON.stringify(m) + "\n"); mark("metrics", { turn: m.turn_id }); }
  else if (m.type === "avatar") { if (m.live) avatarMsg = m; mark("avatar", { live: !!m.live, renderer: m.renderer ?? null }); }
  else if (m.type === "live_status") { mark("live_status", { state: m.state, message: m.message ?? "", code: m.code ?? null }); if (m.state === "failed") liveFailed = m; }
}));

// screencast
const cdp = await ctx.newCDPSession(page);
const frames = []; let recording = false;
cdp.on("Page.screencastFrame", async (f) => {
  cdp.send("Page.screencastFrameAck", { sessionId: f.sessionId }).catch(() => {});
  if (!recording) return;
  const n = frames.length; const name = `f${String(n).padStart(6, "0")}.jpg`;
  writeFileSync(pjoin(OUT, "frames", name), Buffer.from(f.data, "base64"));
  frames.push({ name, t: f.metadata.timestamp });
});

await page.goto(BASE, { waitUntil: "networkidle" });
const code = page.getByLabel("Access code");
if (await code.count()) await code.fill(process.env.ACCESS_CODE ?? "");
await page.getByLabel(/first name/i).fill("Alex");
await page.getByRole("button", { name: "Continue to preview" }).click();
await page.getByRole("button", { name: "Start a call with Nancy" }).click();
await page.getByRole("button", { name: "Test microphone" }).click();
await page.getByRole("meter", { name: "Microphone input level" }).waitFor();
if (MODE === "live") await page.getByRole("radio", { name: /Live video call/ }).check();
await page.getByRole("button", { name: "Join the call" }).click();
mark("join clicked");
await page.locator(".uav-room").waitFor();
const state = () => page.locator(".uav-room").getAttribute("data-state").catch(() => null);
let lastState = null;
const stTimer = setInterval(async () => { const s = await state(); if (s && s !== lastState) { lastState = s; mark("state", { s }); } }, 40);
await waitFor(async () => (await state()) === "listening", 900000, "listening");
if (MODE === "live") {
  await waitFor(async () => !!avatarMsg || !!liveFailed, 900000, "live video ready");
  if (!avatarMsg) {
    mark("live video failed, ending the call", liveFailed);
    await page.getByRole("button", { name: "End call" }).click().catch(() => {});
    await page.waitForTimeout(1500);
    writeFileSync(pjoin(OUT, "events.json"), JSON.stringify({ events: ev, errors, liveFailed }, null, 1));
    await browser.close(); process.exit(3);
  }
}
mark("call ready", { live: !!avatarMsg });
await page.waitForTimeout(1500);
await cdp.send("Page.startScreencast", { format: "jpeg", quality: 92, maxWidth: 1920, maxHeight: 1080, everyNthFrame: 1 });
recording = true; mark("recording started");
await page.waitForTimeout(2500);

async function say(wav) { const r = await page.evaluate((u) => window.__say(u), `/__fixture/${wav}`); mark("user line", { wav, start: r.t, dur: r.dur }); return r; }
async function turnDone(nBefore, n = 1) {
  await waitFor(async () => metrics.size >= nBefore + n && (await state()) === "listening", 120000, "turn done");
  await page.waitForTimeout(1800);
}
let n0 = metrics.size; await say("t0_user.wav"); await turnDone(n0);
n0 = metrics.size; await say("t2_user.wav");
await waitFor(async () => (await state()) === "speaking", 60000, "speaking");
mark("nancy speaking (q2)"); await page.waitForTimeout(INTERRUPT_AFTER_MS);
await say("t4_user.wav"); await turnDone(n0, 2);
n0 = metrics.size; await say("t6_user.wav"); await turnDone(n0);
await page.getByRole("button", { name: "End call" }).click(); mark("end call clicked");
await page.waitForTimeout(3500);
clearInterval(stTimer);
recording = false; await cdp.send("Page.stopScreencast").catch(() => {});
await page.evaluate(() => window.__stopTaps()); await page.waitForTimeout(800);
writeFileSync(pjoin(OUT, "nancy_audio.webm"), Buffer.concat(audio));
writeFileSync(pjoin(OUT, "frames.json"), JSON.stringify(frames));
writeFileSync(pjoin(OUT, "events.json"), JSON.stringify({ audioStart, events: ev, errors, renderer: avatarMsg?.renderer ?? null,
  metrics: [...metrics.values()] }, null, 1));
console.log(`frames ${frames.length}, audio ${audio.reduce((a, b) => a + b.length, 0)} bytes, metrics ${metrics.size}, errors ${errors.length}`);
await browser.close();
