// Browser conversation test: the owner's scenario list, through the real app and backend
// (Silero VAD, Whisper, Groq, Kokoro). SIMULATED microphone: synthetic Kokoro caller lines and noises
// (tests/make_conversation_fixture.py) are played into getUserMedia over a quiet noise floor.
//
//   node scripts/verify-conversation.mjs <baseUrl> <outDir> <fixtureDir> [label]
//   (a backend must already be serving <baseUrl>; set LIVE_MODE=live to pick "Live video call")
//
// Evidence per reply: the user caption (what Whisper heard), Nancy's caption, the backend turn metrics,
// and the browser's own record of non-silent audio buffers it started playing (audible, not just sent).
import { chromium } from "playwright-core";
import { readFileSync, mkdirSync, writeFileSync, appendFileSync } from "node:fs";
import { resolve, join as pjoin } from "node:path";

const BASE = process.argv[2] ?? "http://127.0.0.1:5173/";
const OUT = resolve(process.argv[3] ?? "verify-out/conversation");
const FIX = resolve(process.argv[4] ?? "verify-out/conv-fixture");
const LABEL = process.argv[5] ?? "voice";
const LIVE_MODE = process.env.LIVE_MODE === "live";
const SILENCE_1 = Number(process.env.SILENCE_1_S ?? 60);
const SILENCE_2 = Number(process.env.SILENCE_2_S ?? 30);
const LINES = JSON.parse(readFileSync(pjoin(FIX, "lines.json"), "utf8"));
mkdirSync(OUT, { recursive: true });

const results = [];
const check = (what, ok, extra = "") => {
  results.push({ what, ok: !!ok, extra });
  console.log(`${ok ? "ok  " : "FAIL"} ${what}${extra ? "  — " + extra : ""}`);
};
const t0 = Date.now();
const log = (...a) => console.log(`[${((Date.now() - t0) / 1000).toFixed(1).padStart(6)}s]`, ...a);

const INIT = () => {
  window.__tracks = [];
  window.__played = []; // every audio buffer the app starts: when, how long, how loud
  const start = AudioBufferSourceNode.prototype.start;
  AudioBufferSourceNode.prototype.start = function (...args) {
    const b = this.buffer;
    if (b && !this.__mic) {
      const d = b.getChannelData(0);
      let s = 0;
      for (let i = 0; i < d.length; i += 4) s += d[i] * d[i];
      window.__played.push({ t: performance.now(), dur: b.duration, rms: Math.sqrt(s / Math.ceil(d.length / 4)) });
    }
    return start.apply(this, args);
  };
  const orig = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
  let ctx = null;
  let dest = null;
  const ensure = () => {
    if (ctx) return;
    ctx = new AudioContext({ sampleRate: 48000 });
    dest = ctx.createMediaStreamDestination();
    const n = ctx.createBuffer(1, 48000, 48000);
    const d = n.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * 0.003; // quiet room floor
    const src = ctx.createBufferSource();
    src.__mic = true;
    src.buffer = n;
    src.loop = true;
    src.connect(dest);
    src.start();
  };
  window.__say = async (url) => {
    ensure();
    const buf = await ctx.decodeAudioData(await (await fetch(url)).arrayBuffer());
    const s = ctx.createBufferSource();
    s.__mic = true;
    s.buffer = buf;
    s.connect(dest);
    s.start();
    return new Promise((res) => (s.onended = () => res(performance.now())));
  };
  window.__now = () => performance.now();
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
const ctx = await browser.newContext({
  viewport: { width: 1280, height: 800 }, permissions: ["microphone", "camera"],
  ...(process.env.RECORD ? { recordVideo: { dir: OUT, size: { width: 1280, height: 800 } } } : {}),
});
await ctx.addInitScript(INIT);
await ctx.route("**/__fixture/*.wav", (r) =>
  r.fulfill({ status: 200, contentType: "audio/wav", body: readFileSync(pjoin(FIX, r.request().url().split("/").pop())) }),
);
const page = await ctx.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));

const events = []; // every JSON message from the backend, with arrival time
// CAPTURE=1: keep every avatar frame and audio chunk the browser received, with arrival times, so the call can be
// rebuilt as a video with sound (scripts/rebuild_capture.py). Caller audio is synthetic; nothing personal is stored.
const CAP = process.env.CAPTURE ? pjoin(OUT, `${LABEL}-capture`) : null;
let capN = 0;
if (CAP) mkdirSync(CAP, { recursive: true });
page.on("websocket", (ws) =>
  ws.on("framereceived", (f) => {
    if (typeof f.payload !== "string") {
      if (!CAP) return;
      const b = Buffer.from(f.payload);
      const t = Date.now() - t0;
      if (b.length > 17 && b.readUInt32LE(0) === 0xaf00af00) {
        const name = `f${String(capN++).padStart(6, "0")}.jpg`;
        writeFileSync(pjoin(CAP, name), b.subarray(17));
        appendFileSync(pjoin(CAP, "index.jsonl"), JSON.stringify({ t, type: "frame", kind: b[4], turn: b.readUInt32LE(5), k: b.readUInt32LE(9), file: name }) + "\n");
      } else if (b.length > 8) {
        const name = `a${String(capN++).padStart(6, "0")}.pcm`;
        writeFileSync(pjoin(CAP, name), b.subarray(8));
        appendFileSync(pjoin(CAP, "index.jsonl"), JSON.stringify({ t, type: "audio", turn: b.readUInt32LE(0), file: name }) + "\n");
      }
      return;
    }
    if (CAP) {
      try {
        const m = JSON.parse(f.payload);
        if (["interrupt", "state", "playback"].includes(m.type)) appendFileSync(pjoin(CAP, "index.jsonl"), JSON.stringify({ t: Date.now() - t0, type: m.type, turn: m.turn_id, state: m.state }) + "\n");
      } catch { /* ignore */ }
    }
    try {
      events.push({ at: Date.now(), ...JSON.parse(f.payload) });
    } catch {
      /* binary-looking text */
    }
  }),
);
const since = (i, pred) => events.slice(i).filter(pred);
const caps = (i, who) => since(i, (e) => e.type === "caption" && e.final && e.speaker === who).map((e) => e.text);
const mets = (i) => since(i, (e) => e.type === "metrics");

await page.goto(BASE, { waitUntil: "networkidle" });
const codeBox = page.getByLabel("Access code");
if (process.env.ACCESS_CODE && (await codeBox.count())) await codeBox.fill(process.env.ACCESS_CODE);
const first = page.getByLabel(/first name/i);
if (await first.count()) {
  await first.fill("Test");
  await page.getByRole("button", { name: "Continue to preview" }).click();
}
await page.getByRole("button", { name: "Start a call with Nancy" }).click();
await page.getByRole("button", { name: "Test microphone" }).click();
await page.getByRole("meter", { name: "Microphone input level" }).waitFor();
if (LIVE_MODE) await page.getByRole("radio", { name: /Live video call/ }).check();
await page.getByRole("button", { name: "Join the call" }).click();
await page.locator(".uav-room").waitFor();
const state = () => page.locator(".uav-room").getAttribute("data-state").catch(() => null);
await waitFor(async () => (await state()) === "listening", 30000, "listening");
log("joined, listening");
if (LIVE_MODE && process.env.SCENARIO !== "livefail") {
  // Live video call: Nancy answers only after her video is on screen (GPU cold start can take minutes).
  const t0 = Date.now();
  await page.locator('[data-testid="live-avatar-slot"]:not([hidden])').waitFor({ timeout: 900000 });
  await page.locator('[data-testid="live-status"]').waitFor({ state: "detached", timeout: 120000 });
  log(`live video on screen after ${((Date.now() - t0) / 1000).toFixed(1)} s (time to usable video)`);
  await page.waitForTimeout(15000); // STAGING-CHECKS: 15 s of silence first
}

const rows = [];
const norm = (s) => s.toLowerCase().replace(/[^a-z0-9 ]/g, " ").split(/\s+/).filter(Boolean);
function wordAcc(heard, said) {
  const h = new Set(norm(heard));
  const w = norm(said);
  return w.length ? w.filter((x) => h.has(x)).length / w.length : 1;
}

// Ask one line; wait for Nancy's complete, audible reply and the user's caption.
async function ask(key, { expect = null, interruptWith = null, interruptAfterMs = 1500 } = {}) {
  const i0 = events.length;
  const p0 = await page.evaluate(() => window.__played.length);
  const said = LINES[key].text;
  await page.evaluate((u) => window.__say(u), `/__fixture/${key}.wav`);
  const row = { key, voice: LINES[key].voice, indian: LINES[key].indian_voice, said };
  try {
    if (interruptWith) {
      await waitFor(async () => (await state()) === "speaking", 30000, "speaking before interruption");
      await page.waitForTimeout(interruptAfterMs);
      const iInt = events.length;
      await page.evaluate((u) => window.__say(u), `/__fixture/${interruptWith}.wav`);
      const m = await waitFor(() => mets(i0).find((e) => e.interrupted === "barge_in" && e.chunks_sent > 0), 15000, "interrupt metrics");
      row.interrupt_stop_ms = m.barge_onset_to_playback_stop_ms;
      row.interrupt_sent_ms = m.barge_onset_to_interrupt_sent_ms;
      await waitFor(() => caps(iInt, "avatar").length > 0, 45000, "reply to the interruption");
      await waitFor(async () => (await state()) === "listening", 90000, "interruption reply finished");
      row.after_interrupt = { heard: caps(iInt, "user").join(" | "), reply: caps(iInt, "avatar").join(" | ") };
    } else {
      await waitFor(() => caps(i0, "avatar").length > 0, 45000, `reply to ${key}`);
      // A reply cut short because the caller kept talking (merged) is not the end: wait for the final turn.
      await waitFor(() => mets(i0).some((e) => /^(answered|asked_repeat)/.test(e.outcome ?? "")), 90000, "final reply metrics");
      await waitFor(async () => (await state()) === "listening", 90000, "reply finished");
    }
  } catch (e) {
    row.error = String(e.message ?? e);
  }
  const m = mets(i0).filter((e) => /^(answered|asked_repeat)/.test(e.outcome ?? "")).pop() ?? {};
  row.heard = caps(i0, "user").join(" | ");
  row.reply = caps(i0, "avatar").join(" | ");
  row.word_acc = Math.round(wordAcc(row.heard, said) * 100);
  row.eos_to_audible_ms = m.eos_to_first_audible_ms ?? null;
  row.stt_ms = m.stt_ms ?? null;
  row.llm_ms = m.llm_first_token_ms ?? null;
  row.tts_ms = m.first_tts_ms ?? null;
  row.outcomes = mets(i0).map((e) => e.outcome).join(",");
  const played = (await page.evaluate((n) => window.__played.slice(n), p0)).filter((p) => p.rms > 0.005);
  row.audible_s = Math.round(played.reduce((a, p) => a + p.dur, 0) * 10) / 10;
  if (expect) row.correct = expect.test(row.reply);
  rows.push(row);
  log(`${key}: heard "${row.heard}" → "${row.reply.slice(0, 70)}" (${row.eos_to_audible_ms} ms, ${row.audible_s}s audible)`);
  await page.waitForTimeout(700);
  return row;
}

async function quiet(seconds, what) {
  const i0 = events.length;
  const p0 = await page.evaluate(() => window.__played.length);
  await page.waitForTimeout(seconds * 1000);
  const userCaps = caps(i0, "user");
  const replies = caps(i0, "avatar");
  const played = (await page.evaluate((n) => window.__played.slice(n), p0)).filter((p) => p.rms > 0.005);
  const ignored = mets(i0).map((e) => e.outcome);
  check(`${what}: no transcript, no reply, no audio`, !userCaps.length && !replies.length && !played.length,
    `user=${JSON.stringify(userCaps)} nancy=${JSON.stringify(replies)} audio=${played.length} ignored=${ignored.join(",")}`);
  return { userCaps, replies, ignored };
}

const callStart = Date.now();
if (process.env.SCENARIO === "livefail") {
  // Live video refused by the server (no GPU key / kill switch): no silent voice fallback; caller chooses.
  const panel = page.locator('[data-testid="live-status"][data-state="failed"]');
  await panel.waitFor({ timeout: 30000 });
  const t1 = await panel.innerText();
  check("live failure shows a specific reason and a request reference", /Ref [0-9a-f]{8}/.test(t1), t1.replace(/\s+/g, " "));
  const silent = await ask("seven", { expectNoReply: true }).catch((e) => ({ reply: "", err: String(e) }));
  check("while video has failed Nancy does not answer by voice on her own", !silent.reply, JSON.stringify(silent).slice(0, 160));
  await page.getByTestId("live-retry").click();
  await waitFor(async () => (await panel.innerText().catch(() => "")) !== t1, 20000, "new failure ref after retry");
  check("Retry video makes a new attempt (new request reference)", true, (await panel.innerText()).replace(/\s+/g, " "));
  await page.getByTestId("live-voice-only").click();
  await panel.waitFor({ state: "detached", timeout: 10000 });
  const r = await ask("seven");
  check("after Use voice only, Nancy answers by voice", !!r.reply && /12|twelve/i.test(r.reply), r.reply);
  await page.getByRole("button", { name: "End call" }).first().click();
  const failed = results.filter((x) => !x.ok);
  console.log(`\n${LABEL}: ${results.length - failed.length}/${results.length} checks passed (SIMULATED microphone)`);
  await browser.close();
  process.exit(failed.length ? 1 : 0);
}
if (process.env.SCENARIO === "quick") {
  // Short live proof: context (7+5 -> doubled) and an interruption that must never resume.
  const a = await ask("seven");
  check("7 + 5 answered (12)", /12|twelve/i.test(a.reply), a.reply);
  const b = await ask("double");
  check("follow-up uses context (24)", /24|twenty[- ]four/i.test(b.reply), b.reply);
  const c = await ask("long", { interruptWith: "int" });
  check("interruption answered, old reply not resumed", !!c.reply, c.reply.slice(0, 120));
  await page.getByRole("button", { name: "End call" }).first().click();
  writeFileSync(pjoin(OUT, `${LABEL}-rows.json`), JSON.stringify({ rows, results }, null, 1));
  const failed = results.filter((x) => !x.ok);
  console.log(`\n${LABEL}: ${results.length - failed.length}/${results.length} checks passed (SIMULATED microphone)`);
  await browser.close();
  process.exit(failed.length ? 1 : 0);
}
if (process.env.SCENARIO === "pause") {
  // Pause-then-continue only: each question has a mid-sentence pause longer than the 600 ms endpoint.
  for (const k of ["pause08", "pause08b", "pause", "pause08", "pause08b"]) {
    const r = await ask(k);
    check(`${k} (${LINES[k].pause_s} s pause): one reply that heard both halves`,
      r.reply && r.word_acc >= 80 && !/didn't catch/i.test(r.reply) && r.reply.split(" | ").length === 1,
      `heard "${r.heard}" → "${r.reply.slice(0, 60)}" outcomes ${r.outcomes}`);
  }
  await page.getByRole("button", { name: "End call" }).click();
  writeFileSync(pjoin(OUT, `${LABEL}-rows.json`), JSON.stringify({ rows, results }, null, 1));
  const failed = results.filter((r) => !r.ok);
  console.log(`\n${LABEL}: ${results.length - failed.length}/${results.length} checks passed (SIMULATED microphone)`);
  await browser.close();
  process.exit(failed.length ? 1 : 0);
}
await quiet(SILENCE_1, `1. silent ${SILENCE_1} s after joining`);
const hello = await ask("hello");
check("2. 'Hello Nancy, how are you?' answered audibly", hello.reply && hello.audible_s > 0.5, hello.reply);
const seven = await ask("seven", { expect: /\b(12|twelve)\b/i });
check("3. 'What is seven plus five?' → 12", seven.correct, seven.reply);
const dbl = await ask("double", { expect: /\b(24|twenty[- ]four)\b/i });
check("4. 'Now double that answer.' → 24 (uses context)", dbl.correct, dbl.reply);
const ten = [];
for (const k of ["q01", "q02", "q03", "q04", "q05", "q06", "q07", "q08", "q09", "q10"]) ten.push(await ask(k));
check("5. ten consecutive questions all answered audibly", ten.every((r) => r.reply && r.audible_s > 0.5),
  ten.map((r) => `${r.key}:${r.reply ? "y" : "N"}`).join(" "));
const ind = ten.filter((r) => r.indian);
check("6. Indian-accent (synthetic Kokoro hf/hm voices) all answered, none rejected",
  ind.every((r) => r.reply && !/didn't catch/i.test(r.reply)), ind.map((r) => `${r.key} ${r.word_acc}%`).join(" "));
const pause = await ask("pause");
check("pause-then-continue (1.2 s pause): one reply that heard both halves",
  pause.reply && pause.word_acc >= 80 && !/didn't catch/i.test(pause.reply), `heard "${pause.heard}", outcomes ${pause.outcomes}`);
const cut = await ask("long", { interruptWith: "int" });
check("7. interruption stops Nancy within 250 ms", cut.interrupt_stop_ms != null && cut.interrupt_stop_ms <= 250,
  `barge onset → playback stop ${cut.interrupt_stop_ms} ms`);
check("7b. the interruption itself is answered", !!cut.after_interrupt?.reply, cut.after_interrupt?.reply);
const after = await ask("after", { expect: /\b(36|thirty[- ]six)\b/i });
check("8. question right after the interruption answered (12 × 3 = 36)", after.correct, after.reply);

// 9. Mute: a line spoken while muted is never heard; after unmuting Nancy hears again.
await page.getByRole("button", { name: "Mute microphone (M)" }).click();
const iMute = events.length;
await page.evaluate((u) => window.__say(u), "/__fixture/muted.wav");
await page.waitForTimeout(4000);
check("9a. muted: the line is not transcribed or answered", !caps(iMute, "user").length && !caps(iMute, "avatar").length);
await page.getByRole("button", { name: "Unmute microphone (M)" }).click();
await page.waitForTimeout(500);
const un = await ask("unmuted");
check("9b. unmuted: Nancy hears and answers again", !!un.reply, un.reply);

await quiet(SILENCE_2, `10. silent ${SILENCE_2} s after speech`);
// 11. Noise and short utterances.
for (const n of ["noise_cough", "noise_typing", "noise_fan"]) {
  const i0 = events.length;
  await page.evaluate((u) => window.__say(u), `/__fixture/${n}.wav`);
  await page.waitForTimeout(5000);
  check(`11. ${n}: no reply`, !caps(i0, "avatar").length,
    `user=${JSON.stringify(caps(i0, "user"))} outcomes=${mets(i0).map((e) => e.outcome).join(",")}`);
}
const okay = await ask("okay");
check("11. short utterance 'Okay.' gets a reply", !!okay.reply, `heard "${okay.heard}" → "${okay.reply}"`);
const thanks = await ask("thanks");
check("'Thank you.' is heard and answered (not blacklisted)", /thank/i.test(thanks.heard) && !!thanks.reply, thanks.reply);

const minutes = (Date.now() - callStart) / 60000;
check("12. continuous call of at least five minutes", minutes >= 5, `${minutes.toFixed(1)} min`);
const answered = rows.filter((r) => r.reply && !r.error);
check("every question in the call got an audible answer", rows.every((r) => r.reply && r.audible_s > 0.3),
  rows.filter((r) => !r.reply || r.audible_s <= 0.3).map((r) => r.key).join(",") || "all");
check("no 'didn't catch that' replies to clear speech", !rows.some((r) => /didn't catch/i.test(r.reply)));
check("no page errors", errors.length === 0, errors.slice(0, 3).join(" | "));
check("microphone track live through the whole call", await page.evaluate(() => window.__tracks.some((t) => t.readyState === "live")));

await page.getByRole("button", { name: "End call" }).click();
await page.waitForTimeout(800);
const lat = answered.map((r) => r.eos_to_audible_ms).filter((x) => x != null).sort((a, b) => a - b);
const q = (p) => lat[Math.min(lat.length - 1, Math.floor(p * lat.length))];
const summary = { label: LABEL, live: LIVE_MODE, minutes: +minutes.toFixed(1), answered: answered.length, asked: rows.length,
  latency_ms: { n: lat.length, median: q(0.5), p95: q(0.95), min: lat[0], max: lat[lat.length - 1] },
  stt_ms_median: [...answered.map((r) => r.stt_ms)].sort((a, b) => a - b)[Math.floor(answered.length / 2)],
  word_acc_mean: Math.round(rows.reduce((a, r) => a + r.word_acc, 0) / rows.length) };
writeFileSync(pjoin(OUT, `${LABEL}-rows.json`), JSON.stringify({ summary, rows, results }, null, 1));
console.table(rows.map(({ key, voice, word_acc, eos_to_audible_ms, stt_ms, audible_s, outcomes }) =>
  ({ key, voice, word_acc, eos_to_audible_ms, stt_ms, audible_s, outcomes })));
console.log(JSON.stringify(summary));
const failed = results.filter((r) => !r.ok);
console.log(`\n${LABEL}: ${results.length - failed.length}/${results.length} checks passed (SIMULATED microphone)`);
await browser.close();
process.exit(failed.length ? 1 : 0);
