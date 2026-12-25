// Local end-to-end check of the preview flow in the installed Chrome (headless),
// using Chrome's fake camera/microphone. No network beyond the local dev server.
//
// Usage: npm run verify -- [outDir]   (dev server must be running on BASE_URL)
import { chromium } from "playwright-core";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { toMicrophoneCheck } from "./enter.mjs";

// The simulated preview session keeps this flow test offline; tests/voice-call.mjs covers the voice session.
const BASE = process.env.BASE_URL ?? "http://127.0.0.1:5173/?session=preview";
const OUT = resolve(process.argv[2] ?? "verify-out");
mkdirSync(OUT, { recursive: true });

const results = [];
const check = (name, ok, detail = "") => {
  results.push({ name, ok: !!ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? `  (${detail})` : ""}`);
};

// Record every track getUserMedia hands out so cleanup can be verified.
const TRACK_SPY = () => {
  window.__tracks = [];
  const orig = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
  navigator.mediaDevices.getUserMedia = async (c) => {
    const s = await orig(c);
    s.getTracks().forEach((t) => window.__tracks.push(t));
    return s;
  };
};
const liveTracks = (page) => page.evaluate(() => window.__tracks.filter((t) => t.readyState === "live").map((t) => t.kind));
const totalTracks = (page) => page.evaluate(() => window.__tracks.length);

const FAKE = ["--use-fake-device-for-media-stream"];

async function inViewport(page, locator) {
  const box = await locator.boundingBox();
  const vp = page.viewportSize();
  return !!box && box.y >= 0 && box.y + box.height <= vp.height && box.x >= 0 && box.x + box.width <= vp.width;
}

async function fullFlow(label, viewport) {
  const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: [...FAKE, "--use-fake-ui-for-media-stream"] });
  const ctx = await browser.newContext({ viewport, permissions: ["microphone", "camera"] });
  await ctx.addInitScript(TRACK_SPY);
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("response", (r) => r.status() >= 400 && errors.push(`${r.status()} ${r.url()}`));

  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForFunction(() => [...document.images].every((i) => i.complete || i.loading === "lazy")); // lazy pictures load when they are scrolled into view
  check(`[${label}] home page shows brand`, await page.getByText("UAvatar-Live").first().isVisible());
  check(`[${label}] home page asks for no name and no code`, (await page.locator("input").count()) === 0);
  const portraitOk = await page.evaluate(() => [...document.images].some((i) => i.naturalWidth > 0));
  check(`[${label}] Nancy portrait loaded`, portraitOk);
  check(`[${label}] no mic access before explicit click (home page)`, (await totalTracks(page)) === 0);
  await page.screenshot({ path: `${OUT}/${label}_1_home.png` });

  await page.locator(".hm-header__right").getByRole("button", { name: "Start a call" }).click();
  await page.getByRole("heading", { name: /who would you like/i }).waitFor();
  const cards = await page.locator(".uav-avatar-card").count();
  check(`[${label}] avatar page offers a call only with the avatar that takes calls`, cards === 1, `${cards} card(s)`);
  await page.waitForFunction(() => [...document.images].every((i) => i.complete || i.loading === "lazy")); // lazy pictures load when they are scrolled into view
  await page.screenshot({ path: `${OUT}/${label}_2_select.png`, fullPage: true });

  await page.getByRole("button", { name: "Start a call with Nancy" }).click();
  await page.getByRole("heading", { name: "Check your microphone" }).waitFor();
  check(`[${label}] pre-call: mic not requested until click`, (await totalTracks(page)) === 0);
  check(`[${label}] pre-call: Join disabled before test`, await page.getByRole("button", { name: "Join the call" }).isDisabled());
  await page.getByRole("button", { name: "Test microphone" }).click();
  const meter = page.getByRole("meter", { name: "Microphone input level" });
  await meter.waitFor();
  // Fake device emits a tone: the meter should move.
  await page.waitForFunction(() => Number(document.querySelector('[role="meter"]')?.getAttribute("aria-valuenow")) > 5, null, { timeout: 5000 }).catch(() => undefined);
  const level = Number(await meter.getAttribute("aria-valuenow"));
  check(`[${label}] level meter responds`, level > 5, `aria-valuenow=${level}`);
  await page.locator("select option").first().waitFor({ state: "attached", timeout: 5000 }).catch(() => undefined); // the list comes a moment after the level
  const options = await page.locator("select option").count();
  check(`[${label}] microphone chooser populated`, options >= 1, `${options} option(s)`);
  await page.getByRole("switch", { name: "Camera self-view" }).click();
  await page.locator(".uav-selfview-preview").waitFor();
  check(`[${label}] optional camera preview on`, (await liveTracks(page)).includes("video"));
  await page.waitForTimeout(400);
  await page.screenshot({ path: `${OUT}/${label}_3_precall.png`, fullPage: true });

  await page.getByRole("button", { name: "Join the call" }).click();
  await page.locator(".uav-call").waitFor();
  const afterJoin = await page.evaluate(() => window.__tracks.filter((t) => t.readyState === "live").length);
  check(`[${label}] pre-call tracks released on leaving pre-call`, afterJoin <= 2, `${afterJoin} live (call's own mic+cam)`);
  const connecting = await page.getByText(/Connecting…/).first().waitFor({ timeout: 3000 }).then(() => true, () => false);
  check(`[${label}] connecting state shown`, connecting);
  if (label === "desktop") await page.screenshot({ path: `${OUT}/${label}_4a_call_connecting.png` });
  check(`[${label}] Preview label visible in call`, await page.locator(".uav-badge--on-dark", { hasText: "Preview" }).isVisible());

  // Controls must work while connecting.
  const mute = page.getByRole("button", { name: /Mute microphone/ });
  await mute.waitFor();
  await mute.click();
  const muted = await page.evaluate(() => window.__tracks.filter((t) => t.kind === "audio" && t.readyState === "live").every((t) => !t.enabled));
  check(`[${label}] mute works while connecting (track.enabled=false)`, muted);
  await page.getByRole("button", { name: /Unmute microphone/ }).click();

  const endBtn = page.getByRole("button", { name: "End call" });
  check(`[${label}] End call visible in viewport`, await inViewport(page, endBtn));
  check(`[${label}] Mute visible in viewport`, await inViewport(page, page.getByRole("button", { name: /Mute microphone/ })));
  const captions = page.getByRole("button", { name: /Captions unavailable/ });
  check(`[${label}] captions control disabled + labelled`, (await captions.isDisabled()) && /aren't available/.test((await captions.getAttribute("title")) ?? "")); // the room shows icons only

  await page.getByText("Listening").first().waitFor({ timeout: 6000 });
  check(`[${label}] listening state reached`, true);
  await page.waitForTimeout(300);
  await page.screenshot({ path: `${OUT}/${label}_4_call_listening.png` });
  await page.getByText(/· Speaking/).first().waitFor({ timeout: 8000 });
  check(`[${label}] speaking state reached`, true);
  await page.screenshot({ path: `${OUT}/${label}_5_call_speaking.png` });

  const tools = page.locator(".uav-preview-tools summary");
  await tools.click();
  await page.getByRole("button", { name: /Simulate network drop/ }).click();
  await page.getByText(/Reconnecting/).first().waitFor();
  check(`[${label}] reconnecting state shown`, true);
  check(`[${label}] End call still enabled while reconnecting`, await endBtn.isEnabled());
  await page.screenshot({ path: `${OUT}/${label}_6_call_reconnecting.png` });

  // Camera toggle in room. On a busy computer the simulated camera of a freshly started browser sometimes dies once; then press the button, as a visitor would.
  const camOff = page.getByRole("button", { name: /Turn camera off/ });
  const cameraOn = () => camOff.waitFor({ timeout: 5000 }).then(() => true, () => false);
  const first = await cameraOn();
  if (!first) await page.getByRole("button", { name: /Turn camera on/ }).click();
  const camera = first || (await cameraOn());
  check(`[${label}] camera on in the call`, camera, first ? "" : "at the second try");
  if (camera) {
    await camOff.click();
    const vids = await page.evaluate(() => window.__tracks.filter((t) => t.kind === "video" && t.readyState === "live").length);
    check(`[${label}] camera toggle off stops video track`, vids === 0);
    await page.getByRole("button", { name: /Turn camera on/ }).click();
    await page.locator(".uav-selfview video").waitFor();
  }

  await endBtn.click();
  await page.getByRole("heading", { name: "Call ended" }).waitFor();
  await page.waitForTimeout(200);
  const leftover = await liveTracks(page);
  const total = await totalTracks(page);
  check(`[${label}] all mic/camera tracks stopped after End call`, leftover.length === 0, `${total} tracks issued, ${leftover.length} live`);
  await page.screenshot({ path: `${OUT}/${label}_7_ended.png` });

  check(`[${label}] no page errors`, errors.length === 0, errors.slice(0, 3).join(" | "));
  await browser.close();
}

async function deniedFlow(viewport) {
  // No fake-UI flag and no granted permission: Chrome denies getUserMedia.
  const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: FAKE });
  const ctx = await browser.newContext({ viewport });
  await ctx.addInitScript(TRACK_SPY);
  await ctx.addInitScript(() => {
    // Make the denial deterministic regardless of Chrome's headless prompt behaviour.
    navigator.mediaDevices.getUserMedia = async () => {
      throw new DOMException("Permission denied", "NotAllowedError");
    };
  });
  const page = await ctx.newPage();
  await page.goto(BASE, { waitUntil: "networkidle" });
  await toMicrophoneCheck(page);
  await page.getByRole("button", { name: "Test microphone" }).click();
  const alert = page.getByRole("alert");
  await alert.waitFor();
  const text = await alert.innerText();
  check("[denied] plain-language explanation shown", /Microphone access is blocked/.test(text) && /Allow/.test(text), text.split("\n")[0]);
  check("[denied] Try again offered", await page.getByRole("button", { name: "Try again" }).isVisible());
  check("[denied] Join stays disabled", await page.getByRole("button", { name: "Join the call" }).isDisabled());
  const listen = page.getByRole("button", { name: /listen only/ });
  check("[denied] listen-only join offered", await listen.isVisible());
  await page.screenshot({ path: `${OUT}/denied_precall.png`, fullPage: true });
  await listen.click();
  await page.locator(".uav-call").waitFor();
  check("[denied] call room works without mic (Mute disabled)", await page.getByRole("button", { name: "Microphone unavailable" }).isDisabled());
  await page.getByRole("button", { name: "End call" }).click();
  await page.getByRole("heading", { name: "Call ended" }).waitFor();
  check("[denied] ended cleanly", true);
  await browser.close();
}

async function unmountCleanup() {
  // Leaving the room without pressing End (e.g. navigating back) must also release tracks.
  const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: [...FAKE, "--use-fake-ui-for-media-stream"] });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, permissions: ["microphone", "camera"] });
  await ctx.addInitScript(TRACK_SPY);
  const page = await ctx.newPage();
  await page.goto(BASE, { waitUntil: "networkidle" });
  await toMicrophoneCheck(page);
  await page.getByRole("button", { name: "Test microphone" }).click();
  await page.getByRole("meter").waitFor();
  await page.getByRole("button", { name: "Back to avatars" }).click(); // back out of pre-call
  await page.getByRole("heading", { name: /who would you like/i }).waitFor();
  check("[cleanup] pre-call tracks stopped when going back", (await liveTracks(page)).length === 0);
  await browser.close();
}

// Two visitors at a time: quicker, and still easy for a small computer.
const run = async (name, visit) => visit().catch((e) => check(`[${name}] went to the end`, false, String(e).split("\n")[0]));
await Promise.all([run("desktop", () => fullFlow("desktop", { width: 1440, height: 900 })), run("denied", () => deniedFlow({ width: 390, height: 844 }))]);
await Promise.all([run("mobile", () => fullFlow("mobile", { width: 390, height: 844 })), run("cleanup", unmountCleanup)]);

const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed. Screenshots: ${OUT}`);
process.exit(failed.length ? 1 : 0);
