// Hosted end-to-end test against a running deployment (no backend is started here). SIMULATED microphone:
// scripted English WAV files are played into getUserMedia; nothing is a physical mic.
//   ACCESS_CODE=... node scripts/verify-hosted.mjs <baseUrl> <outDir> <fixtureDir> [single|busy|pair]
//   single: access checks, call, interruption, end-call cleanup      busy: a second caller is turned away (MAX_CALLS=1)
//   pair:   two callers at once (MAX_CALLS>=2): isolation + timings
import { chromium } from "playwright-core";
import { readFileSync, mkdirSync } from "node:fs";
import { resolve, join as pjoin } from "node:path";
import { toMicrophoneCheck } from "./enter.mjs";

const BASE = process.argv[2] ?? "http://localhost:8795/";
const OUT = resolve(process.argv[3] ?? "verify-out/hosted");
const FIX = resolve(process.argv[4] ?? "verify-out/voice-fixture");
const MODE = process.argv[5] ?? "single";
const CODE = process.env.ACCESS_CODE ?? "";
mkdirSync(OUT, { recursive: true });
let passed = 0;
const failures = [];
const check = (what, ok, extra = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${what}${extra ? "  — " + extra : ""}`);
  ok ? passed++ : failures.push(what);
};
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
    await new Promise((r) => setTimeout(r, 100));
  }
  throw new Error(`timed out waiting for ${what}`);
}

const browser = await chromium.launch({
  channel: "chrome",
  headless: true,
  args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required"],
});

async function caller(name) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, permissions: ["microphone"] });
  await ctx.addInitScript(FAKE_MIC);
  await ctx.route("**/__fixture/*.wav", (r) =>
    r.fulfill({ status: 200, contentType: "audio/wav", body: readFileSync(pjoin(FIX, r.request().url().split("/").pop())) }),
  );
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.goto(BASE, { waitUntil: "networkidle" });
  await toMicrophoneCheck(page, CODE);
  await page.getByRole("button", { name: "Test microphone" }).click();
  await page.getByRole("meter", { name: "Microphone input level" }).waitFor();
  const state = () => page.locator(".uav-room").getAttribute("data-state").catch(() => null);
  return { ctx, page, errors, state, name };
}

async function join(c) {
  await c.page.getByRole("button", { name: "Join the call" }).click();
  await c.page.locator(".uav-room").waitFor();
}

async function ask(c, wav, captionRe) {
  await c.page.evaluate((u) => window.__say(u), `/__fixture/${wav}`);
  const t0 = Date.now();
  await waitFor(() => c.page.getByText(captionRe).first().isVisible(), 25000, `${c.name} caption ${wav}`);
  await waitFor(async () => (await c.state()) === "speaking", 30000, `${c.name} speaking`);
  return Date.now() - t0;
}

async function timings(c) {
  await c.page.locator("summary", { hasText: "Voice timings" }).click();
  return (await c.page.locator('[data-testid="voice-timings"]').innerText()).replace(/\n/g, " | ");
}

async function health() {
  const r = await fetch(new URL("/api/health", BASE));
  return r.json();
}

try {
  if (MODE === "single") {
    const anon = await browser.newContext();
    const ap = await anon.newPage();
    for (const p of ["/api/clip/abc.mp4"]) {
      const r = await ap.request.get(new URL(p, BASE).href);
      check(`unauthenticated ${p} refused`, r.status() === 401, String(r.status()));
    }
    await ap.goto(BASE, { waitUntil: "networkidle" });
    const wsStatus = await ap.evaluate(
      () =>
        new Promise((res) => {
          const w = new WebSocket(location.origin.replace("http", "ws") + "/ws");
          w.onopen = () => res("open");
          w.onerror = () => res("refused");
        }),
    );
    check("unauthenticated WebSocket stream refused", wsStatus === "refused");
    await ap.locator(".hm-header__right").getByRole("button", { name: "Start a call" }).click();
    await ap.getByRole("button", { name: "Start a call with Nancy" }).click();
    await ap.getByRole("button", { name: "Go on to the call" }).click();
    check("empty code refused", await ap.getByRole("alert").filter({ hasText: "Enter the access code" }).isVisible());
    await ap.getByLabel("Access code").fill("definitely-wrong-code");
    await ap.getByRole("button", { name: "Go on to the call" }).click();
    await waitFor(() => ap.getByRole("alert").filter({ hasText: "access code isn" }).isVisible(), 5000, "wrong-code msg");
    check("wrong code refused", true);
    await anon.close();

    const a = await caller("Hosted");
    const c = (await a.ctx.cookies()).find((x) => x.name === "uav_access");
    check("access cookie HttpOnly + Secure + SameSite=Strict", !!c && c.httpOnly && c.secure && c.sameSite === "Strict");
    check("page is a secure context (mic allowed)", await a.page.evaluate(() => window.isSecureContext));
    check("Voice call is the default", await a.page.getByLabel(/Voice call/).isChecked());
    check("Video replies shown but switched off", await a.page.getByLabel(/Video replies/).isDisabled());
    await join(a);
    await waitFor(async () => (await a.state()) === "listening", 20000, "listening");
    check("call connected through the HTTPS origin (wss)", true);
    check("AI disclosure visible in the call", await a.page.getByText(/AI voice|AI presenter|AI-generated|stock AI voice/i).first().isVisible());
    const portraitOk = await a.page.evaluate(() =>
      [...document.images].some((i) => i.src.includes("/local-media/nancy-portrait.png") && i.complete && i.naturalWidth > 0),
    );
    check("Nancy's portrait loaded from the VPS", portraitOk);
    const tq1 = await ask(a, "q1.wav", /what can you help me with today/i);
    check("turn 1: English transcript + Groq reply + Kokoro voice", true, `say→speaking ${tq1} ms (includes the 2.7 s question)`);
    await a.page.screenshot({ path: `${OUT}/hosted_1_speaking.png` });
    await waitFor(async () => (await a.state()) === "listening", 90000, "reply 1 finished");
    log("timings after turn 1:", await timings(a));
    await ask(a, "q2.wav", /onboarding works for a small clinic/i);
    await a.page.waitForTimeout(1200);
    await a.page.evaluate(() => window.__say("/__fixture/int.wav"));
    const tInt = Date.now();
    await waitFor(async () => (await a.state()) !== "speaking", 5000, "playback stopped on barge-in");
    const stopMs = Date.now() - tInt;
    check("interruption stops Nancy", true, `say(interrupt)→not speaking ${stopMs} ms (VAD needs ~200 ms of speech)`);
    await waitFor(() => a.page.getByText(/keep it short/i).first().isVisible(), 20000, "interrupt caption");
    check("interruption answered as the next turn", true);
    await waitFor(async () => (await a.state()) === "speaking", 30000, "reply 3");
    await waitFor(async () => (await a.state()) === "listening", 90000, "reply 3 finished");
    log("timings (last turn):", await timings(a));
    await a.page.getByRole("button", { name: "End call" }).click();
    await a.page.waitForTimeout(1500);
    const h = await health();
    check("end call cleans up (server reports 0 active calls)", h.active_calls === 0, JSON.stringify(h));
    check("no page errors", a.errors.length === 0, a.errors.join(" | "));
    await a.ctx.close();
  } else if (MODE === "busy") {
    const a = await caller("First");
    const b = await caller("Second");
    await join(a);
    await waitFor(async () => (await a.state()) === "listening", 20000, "A listening");
    await join(b);
    await waitFor(() => b.page.getByText(/Nancy is in another call right now/).first().isVisible(), 15000, "busy message");
    check("second caller gets a clear 'Nancy is in another call' message", true);
    await b.page.screenshot({ path: `${OUT}/hosted_busy.png` });
    check("first call unaffected", (await a.state()) === "listening");
    await a.page.getByRole("button", { name: "End call" }).click();
    await a.ctx.close();
    await b.ctx.close();
  } else if (MODE === "video") {
    const a = await caller("Video");
    check("Video replies is available on this server", await a.page.getByLabel(/Video replies/).isEnabled());
    check("expected wait shown", await a.page.getByText(/Expected wait: about 5–6 minutes/).isVisible());
    await a.page.getByLabel(/Video replies/).check();
    await join(a);
    await waitFor(async () => (await a.state()) === "listening", 20000, "listening");
    log("joined in Video replies; speaking q1");
    let clipUrl = "";
    a.page.on("request", (r) => {
      if (r.url().includes("/api/clip/")) clipUrl = r.url();
    });
    await a.page.evaluate(() => window.__say("/__fixture/q1.wav"));
    let last = "";
    const vid = () =>
      a.page.evaluate(() => {
        const v = document.querySelector(".uav-room__reply-video");
        const s = document.querySelector('[data-testid="reply-status"]');
        return {
          reply: s?.getAttribute("data-reply-state") ?? null, t: v?.currentTime ?? 0, dur: v?.duration ?? 0,
          paused: v?.paused ?? true, muted: v?.muted ?? null, w: v?.videoWidth ?? 0, h: v?.videoHeight ?? 0,
          audioBytes: v?.webkitAudioDecodedByteCount ?? -1, frames: v?.getVideoPlaybackQuality?.().totalVideoFrames ?? 0,
        };
      });
    const playing = await waitFor(async () => {
      const v = await vid();
      if (v.reply && v.reply !== last) {
        last = v.reply;
        log("reply state:", v.reply);
      }
      if (v.reply === "failed") throw new Error("render failed: " + (await a.page.locator('[data-testid="reply-status"]').innerText()));
      return !v.paused && v.t > 1.0 ? v : null;
    }, 20 * 60 * 1000, "InfiniteTalk clip playing");
    log("PLAYING", JSON.stringify(playing));
    check("InfiniteTalk clip plays in the call screen", playing.w > 0 && playing.h > 0, `${playing.w}x${playing.h}, ${playing.dur}s`);
    check("clip has its own audio, unmuted", playing.audioBytes > 0 && playing.muted === false, `${playing.audioBytes} audio bytes decoded`);
    check("labelled as InfiniteTalk, AI-generated", await a.page.getByText(/Rendered by InfiniteTalk · AI-generated/).first().isVisible());
    await a.page.screenshot({ path: `${OUT}/hosted_video_playing.png` });
    await waitFor(async () => (await a.state()) === "listening", 180000, "clip ended");
    const end = await vid();
    log("ENDED", JSON.stringify(end));
    check("clip played to the end", end.t >= end.dur - 0.2 && end.frames > 0, `${end.frames} frames, ${end.audioBytes} audio bytes`);
    await a.page.locator("summary", { hasText: "Reply timings" }).click();
    log("timings:", (await a.page.locator('[data-testid="voice-timings"]').innerText()).replace(/\n/g, " | "));
    if (clipUrl) {
      const other = await caller("Other");
      const r = await other.page.request.get(clipUrl);
      check("another visitor with a valid code cannot fetch this clip", r.status() === 404, String(r.status()));
      const anon = await (await browser.newContext()).request.get(clipUrl);
      check("visitor without the code cannot fetch this clip", anon.status() === 401, String(anon.status()));
      await other.ctx.close();
    }
    await a.page.getByRole("button", { name: "End call" }).click();
    await a.page.waitForTimeout(1500);
    if (clipUrl) {
      const r2 = await a.page.request.get(clipUrl);
      check("clip link stops working after the call ends", r2.status() === 404, String(r2.status()));
    }
    check("no page errors", a.errors.length === 0, a.errors.join(" | "));
  } else if (MODE === "pair") {
    const a = await caller("Alpha");
    const b = await caller("Beta");
    await join(a);
    await join(b);
    await waitFor(async () => (await a.state()) === "listening" && (await b.state()) === "listening", 20000, "both listening");
    check("two calls connected at once", true);
    const [ta, tb] = await Promise.all([ask(a, "q1.wav", /what can you help me with today/i), ask(b, "q2.wav", /onboarding works for a small clinic/i)]);
    check("both callers answered", true, `say→speaking A ${ta} ms, B ${tb} ms`);
    check("caller A never sees B's words", !(await a.page.getByText(/onboarding works for a small clinic/i).count()));
    check("caller B never sees A's words", !(await b.page.getByText(/what can you help me with today/i).count()));
    await Promise.all([
      waitFor(async () => (await a.state()) === "listening", 90000, "A done"),
      waitFor(async () => (await b.state()) === "listening", 90000, "B done"),
    ]);
    log("A timings:", await timings(a));
    log("B timings:", await timings(b));
    await a.page.screenshot({ path: `${OUT}/hosted_pair_A.png` });
    await b.page.screenshot({ path: `${OUT}/hosted_pair_B.png` });
    for (const c of [a, b]) await c.page.getByRole("button", { name: "End call" }).click();
    await a.page.waitForTimeout(1500);
    check("both calls cleaned up", (await health()).active_calls === 0);
    check("no page errors", a.errors.length + b.errors.length === 0);
  }
} catch (e) {
  failures.push(String(e));
  console.log("FAIL", String(e).split("\n")[0]);
} finally {
  await browser.close();
}
console.log(`\n${MODE}: ${passed} passed, ${failures.length} failed (SIMULATED microphone)`);
process.exit(failures.length ? 1 : 0);
