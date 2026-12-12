// Live avatar (MuseTalk benchmark) call test. SIMULATED microphone: scripted English WAVs into getUserMedia.
// Runs one browser call against a backend (voice-only or LIVE_AVATAR=musetalk) and records every turn's metrics.
//   ACCESS_CODE=... node scripts/verify-live-avatar.mjs <baseUrl> <outDir> <fixtureDir> <initial|repeat> [turns] [label]
//   initial: turn 1 = full reply (with its sentence pause); turn 2 = reply interrupted 1.2 s after it starts speaking.
//   repeat:  <turns> full replies (q1/q2 alternating), every 4th one interrupted, for the timing distributions.
import { chromium } from "playwright-core";
import { readFileSync, mkdirSync, writeFileSync, appendFileSync } from "node:fs";
import { resolve, join as pjoin } from "node:path";

const BASE = process.argv[2] ?? "http://localhost:8796/";
const OUT = resolve(process.argv[3] ?? "verify-out/live-avatar");
const FIX = resolve(process.argv[4] ?? "verify-out/voice-fixture");
const MODE = process.argv[5] ?? "initial";
const TURNS = Number(process.argv[6] ?? 10);
const LABEL = process.argv[7] ?? "run";
const CODE = process.env.ACCESS_CODE ?? "";
const LIVE_MODE = process.env.LIVE_MODE === "live"; // pick "Live video call" (otherwise the default voice call)
mkdirSync(OUT, { recursive: true });
const MFILE = pjoin(OUT, `${LABEL}-metrics.jsonl`);
writeFileSync(MFILE, "");
let passed = 0;
const failures = [];
const check = (what, ok, extra = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${what}${extra ? "  — " + extra : ""}`);
  ok ? passed++ : failures.push(what);
};
const log = (...a) => console.log(new Date().toISOString().slice(11, 23), ...a);

const FAKE_MIC = () => {
  window.__tracks = [];
  const orig = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
  let ctx = null;
  let dest = null;
  const ensure = () => {
    if (ctx) return;
    ctx = new AudioContext({ sampleRate: 48000 });
    dest = ctx.createMediaStreamDestination();
    const n = ctx.createBuffer(1, 48000, 48000);
    const d = n.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * 0.003;
    const src = ctx.createBufferSource();
    src.buffer = n;
    src.loop = true;
    src.connect(dest);
    src.start();
  };
  window.__say = async (url) => {
    ensure();
    const buf = await ctx.decodeAudioData(await (await fetch(url)).arrayBuffer());
    const s = ctx.createBufferSource();
    s.buffer = buf;
    s.connect(dest);
    s.start();
    return new Promise((res) => (s.onended = () => res(true)));
  };
  navigator.mediaDevices.getUserMedia = async (c) => {
    if (c && c.audio && !c.video) {
      ensure();
      await ctx.resume();
      const s = new MediaStream(dest.stream.getAudioTracks().map((t) => t.clone()));
      s.getTracks().forEach((t) => window.__tracks.push(t));
      return s;
    }
    const s = await orig(c);
    s.getTracks().forEach((t) => window.__tracks.push(t));
    return s;
  };
};



async function waitFor(fn, timeoutMs, what) {
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) {
    const v = await fn();
    if (v) return v;
    await new Promise((r) => setTimeout(r, 50));
  }
  throw new Error(`timed out waiting for ${what}`);
}

const browser = await chromium.launch({
  channel: "chrome",
  headless: true,
  args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required"],
});
const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, permissions: ["microphone"] });
await ctx.addInitScript(FAKE_MIC);
await ctx.route("**/__fixture/*.wav", (r) =>
  r.fulfill({ status: 200, contentType: "audio/wav", body: readFileSync(pjoin(FIX, r.request().url().split("/").pop())) }),
);
const page = await ctx.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
const metrics = new Map();
let avatarMsg = null;
let frameMsgs = 0;
page.on("websocket", (ws) => {
  ws.on("framereceived", (f) => {
    if (typeof f.payload !== "string") {
      frameMsgs++;
      return;
    }
    let m;
    try {
      m = JSON.parse(f.payload);
    } catch {
      return;
    }
    if (m.type === "metrics") {
      metrics.set(m.turn_id, m);
      appendFileSync(MFILE, JSON.stringify(m) + "\n");
    } else if (m.type === "avatar") avatarMsg = m;
  });
});
await page.goto(BASE, { waitUntil: "networkidle" });
const code = page.getByLabel("Access code");
if (await code.count()) await code.fill(CODE);
await page.getByLabel(/first name/i).fill("Bench");
await page.getByRole("button", { name: "Continue to preview" }).click();
await page.getByRole("button", { name: "Start a call with Nancy" }).click();
await page.getByRole("button", { name: "Test microphone" }).click();
await page.getByRole("meter", { name: "Microphone input level" }).waitFor();
if (LIVE_MODE) await page.getByRole("radio", { name: /Live video call/ }).check();
await page.getByRole("button", { name: "Join the call" }).click();
await page.locator(".uav-room").waitFor();
const state = () => page.locator(".uav-room").getAttribute("data-state").catch(() => null);
await waitFor(async () => (await state()) === "listening", 20000, "listening");
if (LIVE_MODE) await waitFor(async () => !!avatarMsg, 60000, "live video ready");
await page.waitForTimeout(1500);
const live = !!avatarMsg;
log("joined; live avatar:", live ? avatarMsg.renderer : "off (voice only)");
if (live) {
  check("live avatar canvas visible", await page.getByTestId("live-avatar-slot").isVisible());
  check("idle avatar frames streaming", frameMsgs > 20, `${frameMsgs} frame messages in the first 1.5 s`);
}

let turnNo = 0;
async function turn(wav, interruptAfterMs = 0) {
  const before = metrics.size;
  await page.evaluate((u) => window.__say(u), `/__fixture/${wav}`);
  await waitFor(async () => (await state()) === "speaking", 30000, "speaking");
  turnNo++;
  const cv = page.locator("[data-testid=live-avatar-slot] canvas");
  if (live && (await cv.isVisible())) await cv.screenshot({ path: pjoin(OUT, `${LABEL}-t${turnNo}-speaking.png`) });
  else await page.screenshot({ path: pjoin(OUT, `${LABEL}-t${turnNo}-speaking-page.png`) });
  if (interruptAfterMs) {
    await page.waitForTimeout(interruptAfterMs);
    await page.evaluate((u) => window.__say(u), "/__fixture/int.wav");
  }
  // wait for the reply (and, when interrupting, the reply to the interruption) to finish
  await waitFor(async () => metrics.size >= before + (interruptAfterMs ? 2 : 1) && (await state()) === "listening", 90000, "turn done");
  await page.waitForTimeout(1200);
}

function row(m) {
  const la = m.live_avatar?.client ?? {};
  const pod = m.live_avatar?.pod?.first_frame ?? {};
  return {
    turn: m.turn_id, interrupted: !!m.interrupted, eos_to_av_ms: m.eos_to_first_audible_ms, stt_ms: m.stt_ms,
    llm_ms: m.llm_first_token_ms, tts_ms: m.first_tts_ms, eos_to_audio_sent_ms: m.eos_to_first_audio_sent_ms,
    hold_ms: la.hold_ms ?? null, released_by: la.released_by ?? null, fps: la.fps_delivered ?? null,
    drawn: la.frames_drawn ?? null, expected: la.expected_frames ?? null, late: la.late_draws ?? null,
    off_mean: la.offset_ms_mean_abs ?? null, off_p95: la.offset_ms_p95_abs ?? null,
    pod_first_frame_ms: pod.audio_rx_to_first_frame_ms ?? null,
    barge_to_stop_ms: m.barge_onset_to_playback_stop_ms ?? null, barge_to_interrupt_ms: m.barge_onset_to_interrupt_sent_ms ?? null,
    video_stop_ms: la.video_stop_ms ?? null, rtt: m.live_avatar?.rtt?.median_ms ?? null,
  };
}

if (MODE === "initial") {
  await turn("q1.wav");
  await turn("q2.wav", 1200);
} else {
  for (let i = 0; i < TURNS; i++) {
    await turn(i % 2 ? "q2.wav" : "q1.wav", i % 4 === 3 ? 1200 : 0);
    log(`turn ${i + 1}/${TURNS} done`);
  }
}
await page.getByRole("button", { name: "End call" }).click();
await page.waitForTimeout(1000);
const rows = [...metrics.values()].map(row);
console.table(rows);
writeFileSync(pjoin(OUT, `${LABEL}-rows.json`), JSON.stringify(rows, null, 1));
const full = rows.filter((r) => !r.interrupted);
check("all replies played", full.length >= 1 && full.every((r) => r.eos_to_av_ms != null));
if (live) {
  check("every full reply released by its first frame (not the 3 s fallback)", full.every((r) => r.released_by === "frame"),
    full.map((r) => r.released_by).join(","));
  check("frames drawn >= 90% of expected", full.every((r) => r.drawn >= 0.9 * r.expected), full.map((r) => `${r.drawn}/${r.expected}`).join(" "));
}
const cut = rows.filter((r) => r.interrupted);
if (MODE === "initial") check("interruption happened", cut.length >= 1, cut.map((r) => `stop ${r.barge_to_stop_ms} ms`).join(" "));
check("no page errors", errors.length === 0, errors.join(" | "));
console.log(`\n${LABEL} ${MODE}: ${passed} passed, ${failures.length} failed (SIMULATED microphone)`);
await browser.close();
process.exit(failures.length ? 1 : 0);
