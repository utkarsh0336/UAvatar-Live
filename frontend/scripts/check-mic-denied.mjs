// Point 19 fallback check: what the app shows when the microphone is unavailable (permission denied).
// No call is started. node scripts/check-mic-denied.mjs <baseUrl> <outDir>
import { chromium } from "playwright-core";
import { resolve, join } from "node:path";
const BASE = process.argv[2], OUT = resolve(process.argv[3]);
const b = await chromium.launch({ channel: "chrome", headless: true });
const ctx = await b.newContext({ viewport: { width: 1280, height: 900 } });
await ctx.addInitScript(() => { navigator.mediaDevices.getUserMedia = async () => { throw new DOMException("Permission denied", "NotAllowedError"); }; });
const p = await ctx.newPage();
await p.goto(BASE, { waitUntil: "networkidle" });
await p.getByLabel(/first name/i).fill("Alex");
await p.getByRole("button", { name: "Continue to preview" }).click();
await p.getByRole("button", { name: "Start a call with Nancy" }).click();
await p.getByRole("button", { name: "Test microphone" }).click();
await p.waitForTimeout(1500);
await p.screenshot({ path: join(OUT, "mic_denied_precall.png"), fullPage: true });
const txt = await p.locator("body").innerText();
const live = p.getByRole("radio", { name: /Live video call/ });
const out = { blockedMsg: /Microphone access is blocked|microphone/i.test(txt), listenOnly: /without a microphone|listen only/i.test(txt),
  liveRadioDisabled: (await live.count()) ? await live.isDisabled() : null, text: txt.slice(0, 1500) };
console.log(JSON.stringify(out, null, 1));
await b.close();
