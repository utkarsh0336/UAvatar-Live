// Measures how fast Sofia answers and stops, for the numbers in the "Speed" part of the home page.
// Usage: node scripts/verify-sofia-speed.mjs    (npm run dev or npm run preview must be running on BASE_URL)
//
// Answer: from the end of the simulated voice to the first sound of her voice. Stop: from the visitor's first word to silence.
// The visitor is simulated (see sofia/visitor.mjs), the files come from this computer, and her face is drawn with the graphics card.
// What the browser needs to turn a voice into text is not part of the numbers.
import { chromium } from "playwright-core";
import { visitor } from "./sofia/visitor.mjs";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:5290/?session=preview";
const QUESTIONS = ["What is UAvatar?", "Who is Nancy?", "What does it cost?", "How do I start a call?", "Are you a real person?", "Which languages do you speak?", "Do you save my voice?", "Tell me about the AI teachers", "Can I have an avatar of my own?", "How does your face work?", "Tell me a joke", "What can you do?"];

const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: ["--autoplay-policy=no-user-gesture-required", "--enable-gpu", "--ignore-gpu-blocklist", ...(process.platform === "win32" ? ["--use-angle=d3d11"] : [])] });
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, permissions: ["microphone"] });
await ctx.addInitScript(visitor);
await ctx.addInitScript(() => {
  // The moment at which a line can be heard: when its sound is due, plus the way to the loudspeaker.
  window.sounds = [];
  window.stops = [];
  window.frameTimes = [];
  const stop = AudioBufferSourceNode.prototype.stop;
  AudioBufferSourceNode.prototype.stop = function (when = 0) {
    const c = this.context;
    if (!this.loop) window.stops.push(performance.now() + (Math.max(0, when - c.currentTime) + c.baseLatency + (c.outputLatency || 0)) * 1000);
    return stop.call(this, when);
  };
  const start = AudioBufferSourceNode.prototype.start;
  AudioBufferSourceNode.prototype.start = function (when = 0, ...rest) {
    const c = this.context;
    if (!this.loop) {
      const samples = this.buffer.getChannelData(0), rate = this.buffer.sampleRate;
      const first = samples.findIndex((v, i) => i >= (rest[0] || 0) * rate && Math.abs(v) > .01);
      const silence = Math.max(0, first / rate - (rest[0] || 0));
      window.sounds.push(performance.now() + (Math.max(0, when - c.currentTime) + silence + c.baseLatency + (c.outputLatency || 0)) * 1000);
    }
    return start.call(this, when, ...rest);
  };
});
const page = await ctx.newPage();
await page.route("**/api/access", (r) => r.fulfill({ json: { required: false, ok: true, video_replies: false } }));
// Count completed viewer frames, not monitor refreshes.
await page.route("**/sofia/*/face.js", async (route) => {
  const response = await route.fetch();
  const body = (await response.text()).replace("quietViewer(v);", `quietViewer(v);
    v.on("frame", () => {
      if (window.sofia?.state === "speaking") window.frameTimes.push(performance.now());
    });`);
  await route.fulfill({ response, body });
});
await page.goto(BASE);
await page.locator(".sofia-slot .sofia canvas").waitFor();
const drawn = await page.waitForFunction(() => document.querySelector('.sofia__still[data-shown="false"]'), null, { timeout: 60000 }).then(() => true, () => false);
await page.getByRole("button", { name: "Talk to Sofia live" }).first().click();
await page.waitForFunction(() => window.sofia?.state === "listening", null, { timeout: 30000 });
await page.getByRole("button", { name: "Make the talk small" }).click();
const answers = [], stops = [], fps = [];
for (const q of QUESTIONS) {
  await page.waitForTimeout(500);
  answers.push(
    await page.evaluate(async (q) => {
      const w = q.split(" "), wait = (ms) => new Promise((r) => setTimeout(r, ms));
      window.voice(true);
      for (let i = 1; i <= w.length; i++) {
        window.words(w.slice(0, i).join(" "), false);
        await wait(120);
      }
      window.voice(false);
      const n = window.sounds.length, t = performance.now();
      await wait(700); // the recognition sends the final text a moment after the last word
      window.words(q, true);
      while (window.sounds.length === n && performance.now() - t < 5000) await wait(4);
      if (!window.sounds[n]) throw new Error("Missing reply to " + q);
      return window.sounds[n] - t;
    }, q),
  );
  await page.evaluate(() => { window.frameTimes.length = 0; });
  await page.waitForTimeout(1500);
  fps.push(await page.evaluate(() => {
    const times = window.frameTimes;
    return times.length < 2 ? 0 : 1000 * (times.length - 1) / (times.at(-1) - times[0]);
  }));
  stops.push(
    await page.evaluate(async () => {
      if (window.sofia.state !== "speaking") return null;
      const t = performance.now(), n = window.stops.length;
      window.voice(true);
      await new Promise((r) => setTimeout(r, 260));
      window.words("wait", false);
      window.voice(false);
      while (window.sofia.state === "speaking" && performance.now() - t < 5000) await new Promise((r) => setTimeout(r, 2));
      const ms = window.stops[n] - t;
      if (!Number.isFinite(ms)) throw new Error("No stop on the audio clock");
      window.words("wait", true);
      return ms;
    }),
  );
  await page.waitForFunction(() => window.sofia.state === "listening", null, { timeout: 15000 });
}
await browser.close();
const report = (name, list) => {
  const s = list.filter((x) => x !== null).sort((a, b) => a - b);
  console.log(`${name}: median ${Math.round(s[Math.floor(s.length / 2)])} ms, from ${Math.round(s[0])} to ${Math.round(s.at(-1))} ms (${s.length} times)`);
};
console.log(`Her face was ${drawn ? "" : "not "}drawn during the measurement.`);
report("Answer", answers);
report("Stop", stops);
console.log("Small view frames/s", fps.map(x => x.toFixed(1)).join(", "));
if (!drawn || Math.min(...fps) < 30 || Math.max(...answers) > 2000 || Math.max(...stops) > 1000 || stops.includes(null)) process.exitCode = 1;
