// Talks with Sofia as a simulated visitor and checks above all that she never says the same thing again.
// Usage: node scripts/verify-sofia-talk.mjs [part of a name]    (npm run dev or npm run preview must be running on BASE_URL; BROWSER=msedge for Edge)
//
// The visitor's voice is noise, and a stand-in for the browser's speech recognition delivers the words with the timing of the real one:
// first guesses, the final text up to 1.5 s later. The face is left out here (verify-sofia.mjs draws it), so all talks run at the same time.
import { chromium } from "playwright-core";
import { visitor } from "./sofia/visitor.mjs";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:5290/?session=preview";
const only = process.argv[2] ?? "";

const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: ["--autoplay-policy=no-user-gesture-required", "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"] });
let failed = 0;
async function talk(name, run) {
  if (!name.includes(only)) return;
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, permissions: ["microphone"] });
  await ctx.addInitScript(visitor);
  const page = await ctx.newPage(), errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.route(/\/faces\/|\/local-media\/sofia\/.*\.bin/, (r) => r.abort());
  // This suite tests the default, offline guide. verify-sofia-live exercises the optional stream.
  await page.route("**/api/sofia/ask", (r) => r.fulfill({ json: { live: false } }));
  await page.route("**/api/access", (r) => r.fulfill({ json: { required: false, ok: true, video_replies: false } }));
  const v = {
    page,
    wait: (ms) => page.waitForTimeout(ms),
    voice: (on) => page.evaluate((on) => window.voice(on), on),
    words: (text, final = true) => page.evaluate(([t, f]) => window.words(t, f), [text, final]),
    /** Word after word as guesses, then (after `late` ms) the final text. */
    async says(text, { late = 0, final = text } = {}) {
      const w = text.split(" ");
      await v.voice(true);
      for (let i = 1; i <= w.length; i++) {
        await v.words(w.slice(0, i).join(" "), false);
        await v.wait(130);
      }
      await v.voice(false);
      await v.wait(late);
      if (final) await v.words(final);
    },
    state: (s, ms = 15000) => page.waitForFunction((s) => window.sofia?.state === s, s, { timeout: ms, polling: 15 }),
    line: (re, ms = 9000) => page.waitForFunction((re) => new RegExp(re).test(window.sofia?.line ?? ""), re, { timeout: ms, polling: 15 }).then(() => true, () => false),
    said: () => page.evaluate(() => window.said),
    clear: () => page.evaluate(() => (window.said.length = 0)),
  };
  let result;
  try {
    await page.goto(BASE);
    await page.getByRole("button", { name: "Talk to Sofia live" }).first().click();
    await v.state("listening");
    const greeting = (await v.said()).map((x) => x.line);
    await v.wait(300);
    await v.clear();
    result = await run(v, greeting);
  } catch (e) {
    result = [false, String(e).split("\n")[0]];
  }
  if (errors.length) result = [false, errors[0]];
  if (!result[0]) failed++;
  console.log(`${result[0] ? "PASS" : "FAIL"}  ${name}${result[1] ? `  (${result[1]})` : ""}`);
  await ctx.close();
}
const list = (said) => said.map((s) => `${s.line}${s.from > 0.4 ? ` from ${s.from} s` : ""}`).join(", ");
const twice = (said) => said.filter((s, i) => said.findIndex((x) => x.line === s.line) !== i);

await Promise.all([
  talk("one question, final text 1.4 s after the guess: one answer", async (v) => {
    await v.says("what is you avatar", { late: 1400, final: "What is UAvatar?" });
    await v.state("listening", 25000);
    const said = await v.said();
    return [said.length > 0 && said.some((s) => /^what_/.test(s.line)) && twice(said).length === 0, list(said)];
  }),
  talk("the final text comes after a short answer has ended: still one answer", async (v) => {
    await v.says("hello", { final: "" });
    await v.line("^hello_");
    await v.state("listening");
    await v.words("Hello.");
    await v.wait(2500);
    const said = await v.said();
    return [said.length === 1, list(said)];
  }),
  talk("a corrected word with another meaning: she answers the corrected question", async (v) => {
    await v.says("what does it cause", { late: 900, final: "what does it cost" });
    const right = await v.line("^price_1", 6000);
    return [right, list(await v.said())];
  }),
  talk("other words with the same meaning in the final text: one answer", async (v) => {
    await v.says("how much does it caught", { late: 900, final: "what does it cost" });
    await v.line("^price_");
    await v.state("listening", 20000);
    const said = await v.said();
    return [said.filter((s) => /^price_/.test(s.line)).length === 1, list(said)];
  }),
  talk("the visitor goes on speaking: one answer to the whole sentence", async (v) => {
    await v.says("what does it cost", { late: 900, final: "" });
    await v.words("what does it cost for a school with twenty teachers", false);
    await v.wait(200);
    const quiet = await v.page.evaluate(() => window.sofia.state !== "speaking");
    await v.words("what does it cost for a school with twenty teachers");
    await v.line("^price_");
    await v.state("listening", 20000);
    const said = await v.said(), lines = [...new Set(said.map((s) => s.line))];
    return [quiet && lines.filter((l) => /^price_/.test(l)).join() === "price_1", list(said)];
  }),
  talk("two sentences without a pause: she takes both together", async (v) => {
    await v.words("I have a question");
    await v.wait(420);
    await v.words("who is Nancy");
    await v.line("^nancy_");
    await v.state("listening", 20000);
    const said = await v.said();
    return [said.filter((s) => /^nancy_/.test(s.line)).length === 1 && twice(said).length === 0, list(said)];
  }),
  talk("three noises without words: no word is said twice", async (v) => {
    await v.words("how does your face work");
    await v.line("^face$");
    for (let i = 0; i < 3; i++) {
      await v.wait(700);
      await v.voice(true);
      await v.wait(1300);
      await v.voice(false);
      await v.wait(900);
    }
    await v.state("listening", 20000);
    const parts = (await v.said()).filter((s) => s.line === "face"), back = parts.slice(1).map((p, i) => parts[i].to - p.from);
    return [parts.length > 0 && parts.length < 3 && back.every((b) => b < 0.6), parts.map((p) => `${p.from}-${p.to} s`).join(", ")];
  }),
  talk("her own words come back from the loudspeaker 2.5 s later: she does not answer them", async (v) => {
    await v.words("who is Nancy");
    await v.line("^nancy_");
    await v.state("listening", 20000);
    const n = (await v.said()).length, end = await v.page.evaluate(() => document.querySelector(".sofia__caption").textContent.split(" ").slice(-5).join(" "));
    await v.wait(2500);
    await v.words(end, false);
    await v.words(end);
    await v.wait(1800);
    const said = await v.said();
    return [said.length === n, `heard "${end}", then ${list(said.slice(n)) || "silence"}`];
  }),
  talk("six questions she cannot answer: six different replies", async (v) => {
    const said = [];
    for (const q of ["what is the capital of france", "how tall is mount everest", "who won the cricket match", "can you recommend a movie", "what should i cook tonight", "tell me about black holes"]) {
      await v.clear();
      await v.words(q);
      await v.line("^u_");
      said.push(await v.page.evaluate(() => window.sofia.line));
      await v.wait(150);
    }
    return [new Set(said).size === 6, said.join(", ")];
  }),
  talk("the same question three times: three different answers", async (v) => {
    const said = [];
    for (let i = 0; i < 3; i++) {
      await v.clear();
      await v.words("what is uavatar");
      await v.line("^what_");
      said.push(await v.page.evaluate(() => window.sofia.line));
      await v.wait(400);
    }
    return [new Set(said).size === 3, said.join(", ")];
  }),
  talk("her own question: a quick yes is the answer to it", async (v) => {
    await v.words("who is Nancy");
    const asked = await v.line("^q_call", 15000);
    await v.wait(250);
    await v.says("yes");
    return [asked && (await v.line("^call$")) && (await v.page.getByRole("heading", { name: "Check your microphone" }).waitFor({ timeout: 12000 }).then(() => true, () => false)), "Nancy's microphone check opens"];
  }),
  talk("a word stops her at once, 'mm hmm' does not, 'go on' continues", async (v) => {
    await v.words("how does your face work");
    await v.line("^face$");
    await v.wait(900);
    await v.words("mm hmm");
    await v.wait(300);
    const goes = await v.page.evaluate(() => window.sofia.state === "speaking");
    await v.wait(1500);
    const ms = await v.page.evaluate(async () => {
      const t = performance.now();
      window.voice(true);
      window.words("wait", false);
      while (window.sofia.state === "speaking" && performance.now() - t < 3000) await new Promise((r) => setTimeout(r, 5));
      return Math.round(performance.now() - t);
    });
    await v.voice(false);
    await v.words("wait");
    const waits = await v.line("^wait_");
    await v.state("listening");
    await v.clear();
    await v.says("go on");
    const on = (await v.line("^goon_")) && (await v.line("^face$"));
    await v.state("listening", 20000);
    return [goes && ms < 200 && waits && on, `stopped after ${ms} ms, then ${list(await v.said())}`];
  }),
  talk("a phone that sends growing final texts: one answer", async (v) => {
    for (const t of ["what", "what does", "what does it", "what does it cost"]) {
      await v.words(t);
      await v.wait(120);
    }
    await v.line("^price_");
    await v.state("listening", 20000);
    const said = await v.said();
    return [said.filter((s) => /^price_/.test(s.line)).length === 1 && twice(said).length === 0, list(said)];
  }),
  talk("a visitor who says nothing gets one hint, not more", async (v, greeting) => {
    await v.wait(30000);
    const said = await v.said();
    return [list(said) === "nudge" && /^hi_/.test(greeting[0]), `${greeting[0]}, then ${list(said)}`];
  }),
]);
await browser.close();
console.log(failed ? `${failed} check(s) failed` : "All checks passed");
process.exit(failed ? 1 : 0);
