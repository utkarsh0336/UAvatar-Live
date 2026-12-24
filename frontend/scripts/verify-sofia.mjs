// Checks Sofia, the avatar of the home page, in the installed Chrome (headless) with Chrome's fake microphone.
// Usage: node scripts/verify-sofia.mjs [outDir]    (npm run dev or npm run preview must be running on BASE_URL)
// A computer without a graphics card: SOFTWARE_GL=1 node scripts/verify-sofia.mjs
import { chromium } from "playwright-core";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:5173/?session=preview";
const OUT = resolve(process.argv[2] ?? "verify-out");
mkdirSync(OUT, { recursive: true });
// The microphone of the test is one second of silence (48 kHz, 16 bit, mono), in a loop. Chrome's own fake microphone beeps every 500 ms; with
// echo cancelling a beep lasts about 160 ms (Chrome 158, Windows), so Sofia hears a visitor who never stops talking and keeps stopping for them.
const SILENCE = resolve(OUT, "silence.wav");
const wav = Buffer.alloc(44 + 96000);
wav.write("RIFF", 0);
wav.writeUInt32LE(36 + 96000, 4);
wav.write("WAVEfmt ", 8);
[[16, 16, 4], [1, 20, 2], [1, 22, 2], [48000, 24, 4], [96000, 28, 4], [2, 32, 2], [16, 34, 2]].forEach(([value, at, size]) => wav.writeUIntLE(value, at, size));
wav.write("data", 36);
wav.writeUInt32LE(96000, 40);
writeFileSync(SILENCE, wav);
const GL = process.env.SOFTWARE_GL ? ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] : [];
let failed = 0;
const check = (name, ok, detail = "") => {
  if (!ok) failed++;
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? `  (${detail})` : ""}`);
};
const SPY = () => {
  window.__tracks = [];
  const ask = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
  navigator.mediaDevices.getUserMedia = async (c) => {
    const s = await ask(c);
    s.getTracks().forEach((t) => window.__tracks.push(t));
    return s;
  };
};
const mics = (page) => page.evaluate(() => window.__tracks.filter((t) => t.readyState === "live").length);

async function open(viewport, access) {
  const browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--use-fake-device-for-media-stream", `--use-file-for-fake-audio-capture=${SILENCE}`, "--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required", ...GL] });
  const ctx = await browser.newContext({ viewport, permissions: ["microphone"] });
  await ctx.addInitScript(SPY);
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("response", (r) => r.status() >= 400 && r.url().includes("/assets/") && errors.push(`${r.status()} ${r.url()}`));
  await page.route("**/api/access", (r) => r.fulfill({ json: { required: access === "locked", ok: access !== "locked", video_replies: false } }));
  await page.goto(BASE, { waitUntil: "domcontentloaded" });
  return { browser, page, errors, sofia: page.locator(".sofia"), caption: page.locator(".sofia__caption"), type: async (t) => { await page.getByLabel("Type to Sofia").fill(t); await page.getByLabel("Type to Sofia").press("Enter"); } };
}
const says = (caption, text, timeout = 15000) => caption.filter({ hasText: text }).waitFor({ timeout }).then(() => true, () => false);

{
  const { browser, page, errors, sofia, caption, type } = await open({ width: 1440, height: 900 });
  await page.getByRole("button", { name: "Continue to preview" }).waitFor();
  check("[desktop] Sofia stands in the hero picture frame", await page.locator(".uav-hero-portrait .sofia").isVisible());
  check("[desktop] no microphone before a click", (await page.evaluate(() => window.__tracks.length)) === 0);
  const ready = await page.waitForFunction(() => document.querySelectorAll(".sofia-stage img").length === 0, null, { timeout: 90000 }).then(() => true, () => false);
  check("[desktop] her live face is drawn", ready);
  await page.waitForTimeout(1500);
  await page.screenshot({ path: `${OUT}/sofia_1_home.png` });
  await sofia.getByRole("button", { name: "Talk to Sofia" }).first().click();
  check("[desktop] she greets the visitor", await says(caption, "I'm Sofia"));
  check("[desktop] the microphone is open during the talk", (await mics(page)) > 0);
  await type("What is UAvatar?");
  check("[desktop] a new question interrupts her and is answered", await says(caption, "UAvatar lets you"));
  await page.screenshot({ path: `${OUT}/sofia_2_talk.png` });
  check("[desktop] all controls are inside the picture frame", await page.evaluate(() => { const f = document.querySelector(".sofia").getBoundingClientRect(); return [...document.querySelectorAll(".sofia__bar > *")].every((e) => { const r = e.getBoundingClientRect(); return r.left >= f.left && r.right <= f.right && r.bottom <= f.bottom; }); }));
  await type("open the avatar page");
  check("[desktop] she opens the avatar page", await page.getByRole("heading", { name: /who would you like/i }).waitFor({ timeout: 8000 }).then(() => true, () => false));
  check("[desktop] the talk goes on in the corner", await page.locator(".sofia-dock .sofia").isVisible());
  await says(caption, "Here you can");
  await page.screenshot({ path: `${OUT}/sofia_3_select.png` });
  await type("start a call with Nancy");
  check("[desktop] she opens Nancy's microphone check", await page.getByRole("heading", { name: "Check your microphone" }).waitFor({ timeout: 25000 }).then(() => true, () => false));
  await page.waitForTimeout(400);
  check("[desktop] then she is gone and the microphone is free", (await page.locator(".sofia").count()) === 0 && (await mics(page)) === 0, `live tracks ${await mics(page)}`);
  await page.screenshot({ path: `${OUT}/sofia_4_precall.png` });
  await page.getByRole("button", { name: "Back to avatars" }).click();
  await page.getByRole("button", { name: "Leave preview" }).click();
  check("[desktop] back on the first page her live face is drawn again", await page.waitForFunction(() => document.querySelector(".uav-hero-portrait .sofia") && document.querySelectorAll(".sofia-stage img").length === 0, null, { timeout: 20000 }).then(() => true, () => false));
  check("[desktop] no errors", errors.length === 0, errors.slice(0, 3).join(" | "));
  await browser.close();
}
{
  const { browser, page, sofia, caption, type } = await open({ width: 1280, height: 720 }, "locked");
  await sofia.getByRole("button", { name: "Talk to Sofia" }).first().click();
  await says(caption, "I'm Sofia", 60000);
  await type("open the avatar page");
  check("[access code] she asks for the code and stays on the page", (await says(caption, "access code")) && (await page.getByLabel("Access code").isVisible()));
  await page.getByRole("button", { name: "End the talk with Sofia" }).click();
  check("[access code] End closes the microphone", (await mics(page)) === 0);
  await browser.close();
}
{
  const { browser, page, errors, caption } = await open({ width: 390, height: 844 });
  await page.waitForTimeout(1200);
  await page.screenshot({ path: `${OUT}/sofia_5_phone.png` });
  await page.locator(".sofia__tap").click();
  check("[phone] a tap on the round picture opens the talk at the bottom", await page.locator(".sofia-dock .sofia").isVisible().then(async (v) => v || (await page.locator(".sofia-dock .sofia").waitFor({ timeout: 8000 }).then(() => true, () => false))));
  check("[phone] she greets the visitor", await says(caption, "I'm Sofia", 60000));
  await page.screenshot({ path: `${OUT}/sofia_6_phone_talk.png` });
  check("[phone] the button of the form can be scrolled above her bar", await page.evaluate(() => { scrollTo(0, 1e6); return document.querySelector(".uav-form button[type=submit]").getBoundingClientRect().bottom <= document.querySelector(".sofia-dock").getBoundingClientRect().top; }));
  check("[phone] nothing is wider than the screen", await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.getByRole("button", { name: "End the talk with Sofia" }).click();
  check("[phone] End puts the page back", await page.locator(".sofia-dock .sofia").waitFor({ state: "detached", timeout: 4000 }).then(() => true, () => false));
  check("[phone] no errors", errors.length === 0, errors.slice(0, 3).join(" | "));
  await browser.close();
}
console.log(failed ? `${failed} check(s) failed` : "All checks passed");
process.exit(failed ? 1 : 0);
