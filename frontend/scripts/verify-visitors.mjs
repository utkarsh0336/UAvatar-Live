// The public 2-minute calls in a real browser against the real server; ear, voice, language model and face are stand-ins (backend/tests/visitors_server.py).
// Short calls of 30 s: the goodbye comes after 10 s. No network, no GPU.     npm run build; node scripts/verify-visitors.mjs [outDir] [folder of pictures]
import { spawn } from "node:child_process";
import { mkdirSync, readdirSync } from "node:fs";
import { resolve } from "node:path";
import { chromium } from "playwright-core";

const OUT = resolve(process.argv[2] ?? "verify-out/visitors");
const MEDIA = process.argv[3] ?? "-";
const PORT = Number(process.env.PORT ?? 8931);
mkdirSync(OUT, { recursive: true });
const voiceFile = readdirSync("public/assets/sofia/v3", { recursive: true }).map((f) => String(f).replaceAll("\\", "/")).find((f) => /\.(mp3|m4a|ogg|opus|wav)$/.test(f));
let passed = 0;
const failures = [];
const check = (what, ok, extra = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${what}${extra ? `: ${extra}` : ""}`);
  ok ? passed++ : failures.push(what);
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(f, what, ms = 15000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const v = await f().catch(() => null);
    if (v) return v;
    await sleep(100);
  }
  throw new Error(`waited in vain: ${what}`);
}
async function server(port, kind, gap) {
  const p = spawn("python", ["-m", "tests.visitors_server", String(port), resolve(process.env.DIST ?? "dist"), "30", kind, MEDIA], { cwd: resolve("../backend"), env: { ...process.env, TEST_GAP_S: String(gap) }, stdio: ["pipe", "pipe", "inherit"] });
  await new Promise((r, no) => {
    p.stdout.on("data", (d) => String(d).includes("ready") && r());
    p.on("exit", () => no(new Error("the server did not start")));
  });
  return p;
}
const MIC = () => {
  let ctx, out;
  navigator.mediaDevices.getUserMedia = async () => {
    if (!ctx) {
      ctx = new AudioContext();
      out = ctx.createMediaStreamDestination();
    }
    await ctx.resume();
    return new MediaStream(out.stream.getAudioTracks().map((t) => t.clone()));
  };
  window.__speak = async (url) => {
    const s = ctx.createBufferSource();
    s.buffer = await ctx.decodeAudioData(await (await fetch(url)).arrayBuffer());
    s.connect(out);
    s.start(0, 0, 2.5);
  };
};
const browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required"] });
const errors = [];
async function visitor(port, n, size = { width: 1280, height: 800 }) {
  const ctx = await browser.newContext({ viewport: size });
  await ctx.addInitScript(MIC);
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.goto(`http://127.0.0.1:${port + n}/`);
  return page;
}
const button = (page, name) => page.getByRole("button", { name, exact: true });
const card = (page, name) => page.locator("#modules .hm-module").getByRole("button", { name: `Talk to ${name}` });
async function join(page) {
  await page.locator(".uav-dialog").getByRole("button", { name: "Start the call" }).click();
  await until(() => button(page, "Join the call").isEnabled(), "the microphone");
  await button(page, "Join the call").click();
}
const left = async (page) => {
  const [m, s] = (await page.locator(".vs-clock").innerText({ timeout: 1000 })).split(":").map(Number);
  return m * 60 + s;
};
const wide = (page) => page.evaluate(() => document.documentElement.scrollWidth - innerWidth);

let srv, video;
const leases = async () => {
  const said = new Promise((r) => video.stdout.on("data", function on(d) {
    const m = /leases (\d+)/.exec(String(d));
    if (m) {
      video.stdout.off("data", on);
      r(Number(m[1]));
    }
  }));
  video.stdin.write("!leases\n");
  return said;
};
try {
  srv = await server(PORT, "voice", 3);
  const a = await visitor(PORT, 1);
  await card(a, "Jarvis").waitFor();
  check("cards for Jarvis and Nancy", (await card(a, "Nancy").count()) === 1);
  // What stands beside the middle card is what comes there with one step: the row is drawn before the server says who can be called.
  const row = () => a.evaluate(() => { const t = document.querySelector(".hm-carousel__track"), r = t.getBoundingClientRect(), at = (e) => { const x = e.getBoundingClientRect(); return Math.round(x.left + x.width / 2 - r.left - r.width / 2); };
    return [...t.children].filter((e) => getComputedStyle(e).opacity > 0.3).map((e) => [e.querySelector("h2").textContent, at(e)]).sort((x, y) => x[1] - y[1]); });
  const beside = (await row()).filter((x) => x[1] < -20).at(-1)[0];
  await button(a, "Previous avatar").click();
  await a.waitForTimeout(700);
  const inMiddle = (await row()).find((x) => Math.abs(x[1]) < 5)?.[0];
  check("the card on the left of the first one is Jarvis, and one step to the left shows him", beside === "Jarvis" && inMiddle === "Jarvis", `${beside}, then ${inMiddle}`);
  await button(a, "Next avatar").click();
  const says = await a.evaluate(() => [...document.querySelectorAll("#calls, .hm-ways, #faq, .hm-foot, .hm-last, #avatars")].map((e) => e.textContent).join(" "));
  check("the first page names both, the kind and the length of the call, and no code", /Choose Jarvis or Nancy/.test(says) && says.includes("live voice call of 30 seconds") && !/access code|Eitan/.test(says));
  await a.locator("#modules").scrollIntoViewIfNeeded();
  await sleep(500);
  await a.screenshot({ path: `${OUT}/1-cards.png` });
  await card(a, "Jarvis").click();
  await a.locator(".uav-dialog p").first().waitFor();
  const sheet = (await a.locator(".uav-dialog p").allInnerTexts()).join(" ").trim();
  check("the sheet has exactly its text", sheet === "This is an AI avatar. Your voice is used to answer you and is not kept. Your words are sent as text to a language service. A cookie and a scrambled form of your address count your calls for one day.");
  await a.screenshot({ path: `${OUT}/2-sheet.png` });
  await join(a);
  await until(async () => (await a.locator(".vs-call").innerText()).includes("I am Jarvis"), "the welcome");
  const t = await left(a);
  check("the clock counts down from the length of the call", t <= 30 && t >= 27, String(t));
  check("the label is there", await a.getByText("AI avatar", { exact: true }).isVisible());

  const b = await visitor(PORT, 2), c = await visitor(PORT, 3, { width: 390, height: 844 }), d = await visitor(PORT, 4);
  for (const p of [b, c, d]) {
    await card(p, "Nancy").click();
    await join(p);
    await p.getByText(/You are number/).waitFor();
  }
  check("three wait, each with its number", (await Promise.all([b, c, d].map((p) => p.locator("h1").innerText()))).every((x, i) => new RegExp(`^You are number ${i + 1}, about \\d minutes?$`).test(x)), await d.locator("h1").innerText());
  await c.screenshot({ path: `${OUT}/3-queue-390.png` });
  await d.close();

  srv.stdin.write("What are the codes of the Brisk Flow?\n");
  await a.evaluate((u) => window.__speak(u), `/assets/sofia/v3/${voiceFile}`);
  await a.locator('[data-testid="answer-table"]').waitFor({ timeout: 9000 }).catch(() => undefined);
  check("a question about the codes: the table is on the page", (await a.locator('[data-testid="answer-table"]').innerText().catch(() => "")).includes("BF-0310"));
  await a.screenshot({ path: `${OUT}/4-call.png` });
  await a.getByText("Jarvis · Goodbye").waitFor({ timeout: 25000 });
  const at = await left(a);
  check("the goodbye comes before the end", at > 0 && at <= 20, `${at} s left`);
  check("he says the goodbye of his profile", await until(async () => (await a.locator(".vs-call__words").innerText()).includes("Thank you for calling. Goodbye."), "the goodbye", 5000));
  const saidAt = Date.now();
  let last = at;
  while (!(await a.getByRole("heading", { name: "Thank you for the call" }).isVisible())) {
    if (Date.now() - saidAt > 25000) throw new Error("the call did not end");
    last = await left(a).catch(() => last);
    await sleep(100);
  }
  check("a second after his goodbye the call ends, long before the clock", last >= 8 && Date.now() - saidAt < 8000, `${last} s were left`);
  check("the call ends by itself and says why", await a.getByText("The time is over.").isVisible());
  check("the contact from the card is there, as a link", (await a.locator(".vs-contact a").first().getAttribute("href"))?.startsWith("tel:"));
  check("the other avatar is offered", (await button(a, "Talk to Nancy").count()) === 1);
  await sleep(900);
  await a.screenshot({ path: `${OUT}/5-after.png` });

  await b.getByRole("heading", { name: "It is your turn" }).waitFor();
  await b.screenshot({ path: `${OUT}/6-turn.png` });
  await button(b, "Start the call").click();
  await until(async () => (await b.locator(".vs-call").innerText()).includes("I'm Nancy"), "Nancy's welcome");
  check("the second gets her call", true);
  check("the third moves up", (await c.locator("h1").innerText()).startsWith("You are number 1"));
  await button(b, "End").click();
  await button(c, "Start the call").click();
  await until(async () => (await c.locator(".vs-call").innerText()).includes("I'm Nancy"), "Nancy on the phone");
  await c.screenshot({ path: `${OUT}/7-call-390.png` });
  const boxes = await c.evaluate(() => [".vs-call__picture", ".vs-call__words", ".vs-call__buttons"].map((s) => document.querySelector(s).getBoundingClientRect()).map((r) => [r.top, r.bottom]));
  check("390 px: picture above, words below, then the buttons", boxes[0][1] <= boxes[1][0] + 1 && boxes[1][1] <= boxes[2][0] + 1 && boxes[2][1] <= 845 && (await wide(c)) <= 0, JSON.stringify(boxes));
  await button(c, "End").click();

  for (const n of [2, 3]) {
    await until(() => button(a, "Call again").isEnabled(), "the minute between two calls", 8000);
    await button(a, "Call again").click();
    await join(a);
    await until(async () => (await a.locator(".vs-call").innerText()).includes("I am Jarvis"), `call ${n}`);
    await button(a, "End").click();
    await a.getByRole("heading", { name: "Thank you for the call" }).waitFor();
  }
  await a.goto(`http://127.0.0.1:${PORT + 1}/`);
  await card(a, "Jarvis").click();
  await a.getByRole("heading", { name: "That was all for today" }).waitFor();
  check("the fourth call of the day: a friendly page, before the microphone is asked for", await a.getByText("Please come back tomorrow").isVisible());
  await a.setViewportSize({ width: 390, height: 844 });
  await a.screenshot({ path: `${OUT}/8-limit-390.png` });
  await a.goto(`http://127.0.0.1:${PORT + 1}/`);
  await card(a, "Jarvis").scrollIntoViewIfNeeded();
  check("390 px: the first page is not wider than the phone", (await wide(a)) <= 0);
  await a.screenshot({ path: `${OUT}/9-cards-390.png` });

  video = await server(PORT + 10, "video", 3);
  const v = await visitor(PORT + 10, 1);
  await card(v, "Jarvis").waitFor();
  check("with video the line of the card is the agreed one", (await v.locator("#modules .hm-module").first().innerText()).includes("Live video call with an AI avatar"));
  await card(v, "Jarvis").click();
  await join(v);
  await v.getByText(/Jarvis is getting ready/).waitFor();
  check("while the face starts: the text, the voice button, and the clock stands", (await button(v, "Talk by voice now").isVisible()) && (await left(v)) === 30, await v.locator(".vs-call__wait p").innerText());
  await v.screenshot({ path: `${OUT}/10-ready.png` });
  await v.locator('.vs-call[data-picture="live"]').waitFor({ timeout: 20000 });
  await until(async () => (await left(v)) < 30, "the clock after the first picture");
  check("the clock starts with the first picture", (await left(v)) >= 26);
  await sleep(1500);
  await v.screenshot({ path: `${OUT}/11-video.png` });
  await button(v, "End").click();
  const w = await visitor(PORT + 10, 2);
  await card(w, "Nancy").click();
  await join(w);
  await w.getByText(/Nancy is getting ready, about \d+ seconds?/).waitFor();
  check("the next visitor hears the measured seconds", true, await w.locator(".vs-call__wait p").innerText());
  await button(w, "Talk by voice now").click();
  await until(async () => (await w.locator(".vs-call").innerText()).includes("I'm Nancy"), "Nancy by voice");
  check("Talk by voice now: the call goes on by voice", (await w.locator(".vs-call").getAttribute("data-picture")) === "still");
  await button(w, "End").click();

  // The face dies in the middle of a call.
  const x = await visitor(PORT + 10, 3);
  await card(x, "Nancy").click();
  await join(x);
  await x.locator('.vs-call[data-picture="live"]').waitFor({ timeout: 20000 });
  await until(async () => (await x.locator(".vs-call").innerText()).includes("I'm Nancy"), "Nancy's welcome with the face");
  check("while the face is there, one GPU lease", (await leases()) === 1);
  const before = await left(x);
  video.stdin.write("!die\n");
  await x.getByText("The video stopped. We go on by voice.").waitFor({ timeout: 4000 });
  check("the face dies in the call: the page says so and shows the still picture", (await x.locator(".vs-call").getAttribute("data-picture")) === "still" && (await button(x, "Talk by voice now").count()) === 0);
  await x.screenshot({ path: `${OUT}/12-video-stopped.png` });
  check("the lease is given back", (await leases()) === 0);
  await x.locator('.vs-call[data-state="listening"]').waitFor({ timeout: 9000 });
  video.stdin.write("What sizes does the Brisk Flow come in?\n");
  await x.evaluate((u) => window.__speak(u), `/assets/sofia/v3/${voiceFile}`);
  check("he answers the next question by voice", await until(async () => (await x.locator(".vs-call__words").innerText()).includes("3 ml, 5 ml"), "the answer by voice", 9000));
  check("the clock went on", (await left(x)) < before, `${before} s, then ${await left(x)} s`);
  await button(x, "End").click();

  // A cap is reached: one page still shows the card with video, the others are told.
  const y = await visitor(PORT + 10, 4);
  await card(y, "Nancy").click();
  await y.locator(".uav-dialog").getByRole("button", { name: "Start the call" }).waitFor();
  video.stdin.write("!full\n");
  await sleep(300);
  await join(y);
  await y.getByText("Video calls are full for today", { exact: true }).waitFor({ timeout: 9000 });
  check("a cap refuses the video: the visitor reads it and gets the voice", await button(y, "Talk by voice now").isVisible());
  await y.screenshot({ path: `${OUT}/13-full.png` });
  await button(y, "Talk by voice now").click();
  await until(async () => (await y.locator(".vs-call").innerText()).includes("I'm Nancy"), "Nancy by voice after the cap");
  check("and the call begins by voice", true);
  await button(y, "End").click();
  await button(y, "Back to the first page").click();
  await until(async () => (await y.locator("#modules .hm-module").first().innerText()).includes("Live voice call with an AI avatar"), "the card with the voice call");
  check("then the card offers the voice call", true);
  await card(y, "Nancy").scrollIntoViewIfNeeded();
  await y.screenshot({ path: `${OUT}/14-card-voice.png` });
  check("no error on any page", errors.length === 0, errors.join(" | "));
} catch (e) {
  failures.push(String(e));
  console.log("FAIL", e);
  for (const [i, p] of browser.contexts().flatMap((c) => c.pages()).entries()) await p.screenshot({ path: `${OUT}/fail-${i}.png` }).catch(() => undefined);
} finally {
  await browser.close();
  srv?.kill();
  video?.kill();
}
console.log(`\n${passed} passed, ${failures.length} failed`);
process.exit(failures.length ? 1 : 0);
