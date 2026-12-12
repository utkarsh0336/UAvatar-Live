// Browser end-to-end check of the voice preview in the installed Chrome (headless).
// Starts the local backend with the offline fixture LLM (no Groq call, no key needed), replaces the
// microphone with a synthetic one that plays scripted English caller lines, and drives a real call:
// question → spoken reply → second question → barge-in while Nancy speaks → reply to the interruption.
//
// Usage: npm run verify:voice -- [outDir]   (Vite dev server must be running on 127.0.0.1:5173)
import { chromium } from "playwright-core";
import { spawn, execFileSync } from "node:child_process";
import { mkdirSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:5173/";
const OUT = resolve(process.argv[2] ?? "verify-out");
const BACKEND = resolve("..", "backend");
const FIX = resolve(OUT, "voice-fixture");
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

// Synthetic microphone: getUserMedia({audio}) returns a stream the test can "speak" into.
const FAKE_MIC = () => {
  window.__tracks = [];
  const orig = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
  let ctx = null;
  let dest = null;
  const ensure = () => {
    if (ctx) return;
    ctx = new AudioContext({ sampleRate: 48000 });
    dest = ctx.createMediaStreamDestination();
    // Quiet room noise so the level meter and VAD see a realistic floor.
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
    const t = performance.now();
    s.start();
    return new Promise((res) => (s.onended = () => res({ startedAt: t, endedAt: performance.now() })));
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
  const proc = spawn("python", ["-u", "-m", "uav_backend.server", "--llm", "fixture"], { cwd: BACKEND });
  const lines = [];
  let buf = ""; // stdout chunks can end mid-line: keep the partial line until its newline arrives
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
  console.log("generating caller lines (local Kokoro voice am_michael)…");
  execFileSync("python", ["-m", "tests.make_voice_fixture", FIX], { cwd: BACKEND, stdio: "inherit" });

  const be = startBackend();
  let browser;
  try {
    const h = await waitFor(health, 60000, "backend health");
    check("backend up with offline fixture LLM", h.llm_provider === "fixture", `llm=${h.llm_provider}`);
    check("health endpoint exposes no key", !JSON.stringify(h).toLowerCase().includes("gsk_") && h.groq_key_configured !== undefined);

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
    await page.getByRole("button", { name: "Join the call" }).click();
    await page.locator(".uav-room").waitFor();

    const state = () => page.locator(".uav-room").getAttribute("data-state");
    await waitFor(async () => (await state()) === "listening", 15000, "listening");
    check("call connects to the voice backend and listens", true);
    check('"Voice preview" label shown', await page.locator(".uav-badge--on-dark", { hasText: "Voice preview" }).isVisible());
    check("notice says stock voice, still portrait", await page.getByText(/stock AI voice, not Nancy's own/).isVisible());
    check("captions control enabled", await page.getByRole("button", { name: "Hide captions" }).isEnabled());

    // Turn 1
    await page.evaluate(() => window.__say("/__fixture/q1.wav"));
    await waitFor(() => page.getByText(/what can you help me with today/i).isVisible(), 15000, "user caption 1");
    check("turn 1: your words appear as a caption", true);
    await waitFor(async () => (await state()) === "thinking" || (await state()) === "speaking", 10000, "thinking/speaking");
    await waitFor(async () => (await state()) === "speaking", 15000, "speaking 1");
    check("turn 1: Nancy speaks (playback started in the browser)", true);
    await page.screenshot({ path: `${OUT}/voice_1_speaking.png` });
    await waitFor(async () => (await state()) === "listening", 40000, "back to listening after reply");
    const m1 = await waitFor(() => metricsFrom(be.lines).find((m) => m.turn_id === 1), 5000, "turn 1 metrics");
    check("turn 1: full reply played, back to listening", m1.eos_to_first_audible_ms > 0, `end of speech → first audio ${m1.eos_to_first_audible_ms} ms`);

    // Turn 2 + barge-in
    await page.evaluate(() => window.__say("/__fixture/q2.wav"));
    await waitFor(async () => (await state()) === "speaking", 20000, "speaking 2");
    await page.waitForTimeout(1200);
    await page.evaluate(() => window.__say("/__fixture/int.wav"));
    const m2 = await waitFor(() => metricsFrom(be.lines).find((m) => m.turn_id === 2), 10000, "turn 2 metrics");
    check("turn 2: barge-in cancels Nancy's reply", m2.interrupted === "barge_in");
    check(
      "turn 2: browser stopped playback and reported it",
      m2.barge_onset_to_playback_stop_ms != null,
      `interruption → playback stop ${m2.barge_onset_to_playback_stop_ms} ms; discarded queued chunks ${m2.discarded_chunks}`,
    );
    await waitFor(() => page.getByText(/keep it short/i).isVisible(), 15000, "user caption 3");
    check("turn 3: the interruption is answered as the next turn", true);
    const m3 = await waitFor(() => metricsFrom(be.lines).find((m) => m.turn_id === 3), 40000, "turn 3 metrics");
    check("turn 3: reply played", m3.eos_to_first_audible_ms > 0, `${m3.eos_to_first_audible_ms} ms`);

    await page.locator("summary", { hasText: "Voice timings" }).click();
    await page.waitForTimeout(300);
    const timingsText = await page.locator('[data-testid="voice-timings"]').innerText();
    check("timings panel shows measured values", /\d+ ms/.test(timingsText));
    await page.screenshot({ path: `${OUT}/voice_2_timings.png` });

    await page.getByRole("button", { name: "End call" }).click();
    await page.getByRole("heading", { name: "Call ended" }).waitFor();
    const live = await page.evaluate(() => window.__tracks.filter((t) => t.readyState === "live").length);
    check("end call: microphone tracks stopped", live === 0, `${live} live`);
    await waitFor(() => be.lines.some((l) => l.includes("call ended")), 5000, "backend call ended");
    check("end call: backend session closed", true);
    check("no page errors", errors.length === 0, errors.slice(0, 3).join(" | "));

    // Backend down: the call fails with a clear message.
    be.proc.kill();
    await waitFor(async () => !(await health()), 10000, "backend stopped");
    await page.getByRole("button", { name: /Call Nancy again/ }).click();
    if (await page.getByRole("button", { name: "Test microphone" }).isVisible().catch(() => false)) {
      await page.getByRole("button", { name: "Test microphone" }).click();
      await page.getByRole("meter", { name: "Microphone input level" }).waitFor();
      await page.getByRole("button", { name: "Join the call" }).click();
    }
    const failMsg = await page
      .getByText(/voice backend isn't running/i)
      .waitFor({ timeout: 15000 })
      .then(() => true, () => false);
    check("backend not running: clear failure message", failMsg);
    await page.screenshot({ path: `${OUT}/voice_3_backend_down.png` });

    console.log("\nturn metrics (ms):");
    for (const m of metricsFrom(be.lines)) console.log(" ", JSON.stringify(m));
  } catch (e) {
    check("voice flow completed", false, String(e));
    console.log(be.lines.slice(-15).join("\n"));
  } finally {
    await browser?.close();
    be.proc.kill();
  }
  const failed = results.filter((r) => !r.ok).length;
  console.log(`\n${results.length - failed}/${results.length} checks passed. Screenshots: ${OUT}`);
  process.exit(failed ? 1 : 0);
}

main();
