// SELF-TEST (not the user's acceptance test): drives the RUNNING backend (VIDEO_RENDERER=infinitetalk) in headless
// Chrome. A synthetic microphone speaks one scripted English question; the reply is real (Groq + Kokoro +
// InfiniteTalk on the pod). Checks that the InfiniteTalk clip plays inside the call room with its own audio.
//   node scripts/selftest-video.mjs <outDir> <question.wav>
import { chromium } from "playwright-core";
import { readFileSync, mkdirSync } from "node:fs";
import { resolve } from "node:path";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:5173/";
const OUT = resolve(process.argv[2] ?? "selftest-out");
const WAV = resolve(process.argv[3]);
mkdirSync(OUT, { recursive: true });
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);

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
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`timed out waiting for ${what}`);
}

const browser = await chromium.launch({
  channel: "chrome",
  headless: true,
  args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required"],
});
let code = 1;
try {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, permissions: ["microphone"] });
  await ctx.addInitScript(FAKE_MIC);
  await ctx.route("**/__q.wav", (r) => r.fulfill({ status: 200, contentType: "audio/wav", body: readFileSync(WAV) }));
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.getByLabel(/first name/i).fill("Selftest");
  await page.getByRole("button", { name: "Continue to preview" }).click();
  await page.getByRole("button", { name: "Start a call with Nancy" }).click();
  await page.getByRole("button", { name: "Test microphone" }).click();
  await page.getByRole("meter", { name: "Microphone input level" }).waitFor();
  await page.getByLabel(/Video replies/).check();
  await page.getByRole("button", { name: "Join the call" }).click();
  await page.locator(".uav-room").waitFor();
  const state = () => page.locator(".uav-room").getAttribute("data-state");
  await waitFor(async () => (await state()) === "listening", 20000, "listening");
  log("joined (Video replies); speaking the question");
  await page.evaluate(() => window.__say("/__q.wav"));
  let last = "";
  const vid = () =>
    page.evaluate(() => {
      const v = document.querySelector(".uav-room__reply-video");
      const s = document.querySelector('[data-testid="reply-status"]');
      return {
        reply: s?.getAttribute("data-reply-state") ?? null,
        t: v?.currentTime ?? 0, dur: v?.duration ?? 0, paused: v?.paused ?? true, muted: v?.muted ?? null,
        w: v?.videoWidth ?? 0, h: v?.videoHeight ?? 0, audioBytes: v?.webkitAudioDecodedByteCount ?? -1,
        frames: v?.getVideoPlaybackQuality?.().totalVideoFrames ?? 0, src: v?.currentSrc ?? "",
      };
    });
  const playing = await waitFor(async () => {
    const v = await vid();
    if (v.reply && v.reply !== last) { last = v.reply; log("reply state:", v.reply); }
    if (v.reply === "failed") throw new Error("render failed: " + (await page.locator('[data-testid="reply-status"]').innerText()));
    return !v.paused && v.t > 1.0 ? v : null;
  }, 15 * 60 * 1000, "InfiniteTalk clip playing");
  log("PLAYING", JSON.stringify(playing));
  await page.screenshot({ path: `${OUT}/selftest_playing.png` });
  await waitFor(async () => (await state()) === "listening", 120000, "clip ended");
  const end = await vid();
  log("ENDED", JSON.stringify(end));
  await page.locator("summary", { hasText: "Reply timings" }).click();
  log("timings:", (await page.locator('[data-testid="voice-timings"]').innerText()).replace(/\n/g, " | "));
  await page.getByRole("button", { name: "End call" }).click();
  log("page errors:", errors.length ? errors.join(" | ") : "none");
  code = playing.audioBytes > 0 && !playing.muted && playing.w > 0 ? 0 : 1;
} catch (e) {
  log("SELFTEST FAILED:", String(e));
} finally {
  await browser.close();
}
process.exit(code);
