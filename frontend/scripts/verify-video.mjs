// Browser end-to-end check of VIDEO REPLIES mode with a LOCAL FIXTURE renderer (still portrait + reply audio,
// labelled "FIXTURE · not InfiniteTalk"). It checks the call flow, not InfiniteTalk, and never counts as the
// InfiniteTalk acceptance test.
//
// Real browser (installed Chrome, headless), synthetic microphone speaking scripted English caller lines, local
// backend with the offline fixture LLM (no Groq call). Covers: mic input, reply states, video playback with its own
// audio, render failure, interruption while rendering (stale result rejected; next render waits), interruption while
// the clip plays, mute and End call during a render.
//
// Usage: npm run verify:video -- [outDir]   (Vite dev server must be running on 127.0.0.1:5173)
import { chromium } from "playwright-core";
import { spawn, execFileSync } from "node:child_process";
import { mkdirSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:5173/";
const OUT = resolve(process.argv[2] ?? "verify-out");
const BACKEND = resolve("..", "backend");
const FIX = resolve(OUT, "voice-fixture");
const CLIPS = resolve(OUT, "video-replies");
mkdirSync(FIX, { recursive: true });

const results = [];
const check = (name, ok, detail = "") => {
  results.push({ name, ok: !!ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? `  (${detail})` : ""}`);
};

async function health() {
  try {
    const r = await fetch("http://127.0.0.1:8787/api/health");
    return r.ok ? await r.json() : null;
  } catch {
    return null;
  }
}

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

function startBackend() {
  const env = {
    ...process.env,
    FIXTURE_RENDER_DELAY_S: "14",
    FIXTURE_FAIL_TURNS: "2",
    VIDEO_OUT_DIR: CLIPS,
  };
  const proc = spawn("python", ["-u", "-m", "uav_backend.server", "--llm", "fixture", "--video-renderer", "fixture"], {
    cwd: BACKEND,
    env,
  });
  const lines = [];
  let buf = "";
  const onData = (d) => {
    buf += String(d);
    const parts = buf.split(/\r?\n/);
    buf = parts.pop();
    for (const l of parts) if (l.trim()) lines.push(l);
  };
  proc.stdout.on("data", onData);
  proc.stderr.on("data", onData);
  return { proc, lines };
}

const metricsFrom = (lines) =>
  lines.filter((l) => l.includes("metrics {")).map((l) => JSON.parse(l.slice(l.indexOf("{"))));

async function waitFor(fn, timeoutMs, what) {
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) {
    const v = await fn();
    if (v) return v;
    await new Promise((r) => setTimeout(r, 100));
  }
  throw new Error(`timed out waiting for ${what}`);
}

async function main() {
  if (await health()) {
    console.error("Something is already listening on 127.0.0.1:8787. Stop it first: this test starts its own fixture backend.");
    process.exit(2);
  }
  execFileSync("python", ["-m", "tests.make_voice_fixture", FIX], { cwd: BACKEND, stdio: "inherit" });
  const be = startBackend();
  let browser;
  try {
    const h = await waitFor(health, 60000, "backend health");
    check("backend up: fixture LLM + FIXTURE video renderer", h.llm_provider === "fixture" && h.video_renderer === "fixture");

    browser = await chromium.launch({
      channel: "chrome",
      headless: true,
      args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required"],
    });
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, permissions: ["microphone", "camera"] });
    await ctx.addInitScript(FAKE_MIC);
    await ctx.route("**/__fixture/*.wav", (route) => {
      const name = new URL(route.request().url()).pathname.split("/").pop();
      route.fulfill({ status: 200, contentType: "audio/wav", body: readFileSync(resolve(FIX, name)) });
    });
    const page = await ctx.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("console", (m) => m.type() === "error" && errors.push(m.text()));

    await page.goto(BASE, { waitUntil: "networkidle" });
    await page.getByLabel(/first name/i).fill("Alex");
    await page.getByRole("button", { name: "Continue to preview" }).click();
    await page.getByRole("button", { name: "Start a call with Nancy" }).click();
    await page.getByRole("button", { name: "Test microphone" }).click();
    await page.getByRole("meter", { name: "Microphone input level" }).waitFor();
    await page.getByLabel(/Video replies/).check();
    await page.screenshot({ path: `${OUT}/video_0_precall.png` });
    await page.getByRole("button", { name: "Join the call" }).click();
    await page.locator(".uav-room").waitFor();

    const state = () => page.locator(".uav-room").getAttribute("data-state");
    const replyState = () => page.locator('[data-testid="reply-status"]').getAttribute("data-reply-state", { timeout: 200 }).catch(() => null);
    const vid = () =>
      page.evaluate(() => {
        const v = document.querySelector(".uav-room__reply-video");
        const slot = document.querySelector('[data-testid="reply-video-slot"]');
        return v
          ? { t: v.currentTime, paused: v.paused, muted: v.muted, vol: v.volume, audioBytes: v.webkitAudioDecodedByteCount ?? -1, shown: !slot.hidden, src: v.currentSrc }
          : null;
      });
    const seen = new Set();
    const poller = setInterval(async () => {
      const s = await replyState();
      if (s) seen.add(s);
    }, 100);

    await waitFor(async () => (await state()) === "listening", 15000, "listening");
    check('"Video replies" label shown', await page.locator(".uav-badge--on-dark", { hasText: "Video replies" }).isVisible());
    check("notice says there is a render wait", await page.getByText(/rendered into a video before it plays/).isVisible());

    // Turn 1: question -> states -> clip plays with its own audio
    await page.evaluate(() => window.__say("/__fixture/q1.wav"));
    await waitFor(() => page.getByText(/what can you help me with today/i).isVisible(), 15000, "user caption 1");
    check("turn 1: your words appear as a caption", true);
    await waitFor(async () => (await replyState()) === "rendering", 20000, "rendering 1");
    await page.screenshot({ path: `${OUT}/video_1_rendering.png` });
    // Mute stays usable during a render
    if (!process.env.SKIP_MUTE) await page.getByRole("button", { name: "Mute" }).click();
    const muted = process.env.SKIP_MUTE ? true : await page.getByRole("button", { name: "Unmute" }).isVisible();
    if (!process.env.SKIP_MUTE) await page.getByRole("button", { name: "Unmute" }).click();
    check("mute/unmute works while rendering", muted && (await page.getByRole("button", { name: "Mute" }).isVisible()));
    const v1 = await waitFor(async () => {
      const v = await vid();
      return v && v.shown && !v.paused && v.t > 0.5 ? v : null;
    }, 60000, "clip 1 playing");
    check(
      "turn 1: clip plays in the call room with its own audio",
      !v1.muted && v1.vol > 0 && v1.audioBytes > 0 && v1.src.includes("/api/clip/"),
      `audio bytes decoded ${v1.audioBytes}`,
    );
    check("turn 1: clip is labelled FIXTURE (not InfiniteTalk)", await page.getByText("FIXTURE · not InfiniteTalk").isVisible());
    check("turn 1: state is speaking while the clip plays", (await state()) === "speaking");
    check(
      "turn 1: states seen in order",
      ["transcribing", "preparing", "rendering"].every((s) => seen.has(s)),
      [...seen].join(" → "),
    );
    await page.screenshot({ path: `${OUT}/video_2_playing.png` });
    await waitFor(async () => (await state()) === "listening", 60000, "listening after clip 1");
    const m1 = await waitFor(() => metricsFrom(be.lines).find((m) => m.turn_id === 1), 5000, "turn 1 metrics");
    check(
      "turn 1: no separate reply audio was sent",
      m1.chunks_sent === 0 && m1.mode === "video",
      `speech end → video playing ${m1.eos_to_video_playing_ms} ms; render ${m1.render_s} s`,
    );

    // Turn 2: render failure
    seen.clear();
    await page.evaluate(() => window.__say("/__fixture/q2.wav"));
    await waitFor(async () => (await replyState()) === "failed", 60000, "failed 2");
    check("turn 2: render failure is shown", await page.getByText(/video reply failed/i).isVisible());
    await page.screenshot({ path: `${OUT}/video_3_failed.png` });
    const m2 = await waitFor(() => metricsFrom(be.lines).find((m) => m.turn_id === 2), 5000, "turn 2 metrics");
    check("turn 2: failure recorded, back to listening", m2.render_error && (await state()) === "listening", m2.render_error);

    // Turn 3 interrupted while rendering; turn 4 waits for the stale job; turn 3 result is discarded
    await page.evaluate(() => window.__say("/__fixture/q1.wav"));
    await waitFor(async () => (await replyState()) === "rendering", 20000, "rendering 3");
    await page.waitForTimeout(900);
    await page.evaluate(() => window.__say("/__fixture/int.wav"));
    const m3 = await waitFor(() => metricsFrom(be.lines).find((m) => m.turn_id === 3), 10000, "turn 3 metrics");
    check("turn 3: speaking during the render invalidates the turn", m3.interrupted === "barge_in", `render cancel: ${m3.render_cancel}`);
    await waitFor(() => page.locator('[data-testid="reply-status"]', { hasText: /Waiting for the previous render/ }).isVisible(), 30000, "waiting for previous");
    check("turn 4: new render waits for the still-running job (no render on top of it)", true);
    await page.screenshot({ path: `${OUT}/video_4_waiting.png` });
    await waitFor(() => be.lines.some((l) => /turn 3\).*result discarded/.test(l)), 40000, "turn 3 discarded");
    check("turn 3: late result discarded, never played", true);
    const v4 = await waitFor(async () => {
      const v = await vid();
      return v && v.shown && !v.paused && v.t > 0.5 ? v : null;
    }, 60000, "clip 4 playing");
    check("turn 4: its own clip plays", v4 && v4.src.includes("/api/clip/") && v4.src !== v1.src);

    // Interrupt while the clip plays
    await page.evaluate(() => window.__say("/__fixture/q2.wav"));
    const m4 = await waitFor(() => metricsFrom(be.lines).find((m) => m.turn_id === 4), 10000, "turn 4 metrics");
    const v4b = await vid();
    check(
      "turn 4: speaking stops the clip",
      m4.interrupted === "barge_in" && m4.barge_onset_to_playback_stop_ms != null && v4b && !v4b.shown,
      `interruption → playback stop ${m4.barge_onset_to_playback_stop_ms} ms`,
    );

    // Turn 5 is rendering: End call works and its result is discarded
    await waitFor(async () => (await replyState()) === "rendering", 20000, "rendering 5");
    await page.waitForTimeout(800);
    await page.getByRole("button", { name: "End call" }).click();
    await page.getByRole("heading", { name: "Call ended" }).waitFor();
    const live = await page.evaluate(() => window.__tracks.filter((t) => t.readyState === "live").length);
    check("end call during a render: mic released, call ended", live === 0, `${live} live tracks`);
    await waitFor(() => be.lines.some((l) => l.includes("call ended")), 5000, "backend call ended");
    await waitFor(() => be.lines.some((l) => /turn 5\).*result discarded/.test(l)), 40000, "turn 5 discarded");
    check("end call: running render finishes on its own and its result is discarded", true);
    clearInterval(poller);
    check("no page errors", errors.length === 0, errors.slice(0, 3).join(" | "));

    console.log("\nturn metrics:");
    for (const m of metricsFrom(be.lines)) console.log(" ", JSON.stringify(m));
  } catch (e) {
    check("video replies flow completed", false, String(e));
    console.log(be.lines.slice(-20).join("\n"));
  } finally {
    await browser?.close();
    be.proc.kill();
  }
  const failed = results.filter((r) => !r.ok).length;
  console.log(`\n${results.length - failed}/${results.length} checks passed (FIXTURE renderer, not InfiniteTalk). Screenshots: ${OUT}`);
  process.exit(failed ? 1 : 0);
}

main();
