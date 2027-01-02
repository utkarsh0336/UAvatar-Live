// The four languages in the talk window, in Chrome: the choice, the direction of the captions, Hebrew in writing and her voice in Spanish and Hindi. Without the face; the recognition is a stand-in.
// Usage: BASE_URL=... [SHOTS=<folder>] node scripts/verify-sofia-tongues.mjs
import { chromium } from "playwright-core";
import { visitor } from "./sofia/visitor.mjs";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:5290/?session=preview", browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: ["--autoplay-policy=no-user-gesture-required", "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"] });
let failed = 0; const is = (ok, what, more = "") => { if (!ok) failed++; console.log(`${ok ? "PASS" : "FAIL"}  ${what}${ok ? "" : `: ${more}`}`); };
async function open(parts, width = 1280) {
  const ctx = await browser.newContext({ viewport: { width, height: 800 }, permissions: ["microphone"] }); await ctx.addInitScript(visitor); const page = await ctx.newPage(), errors = []; page.on("pageerror", (e) => errors.push(String(e)));
  await page.route(/\/faces\/|\/local-media\/sofia\/.*\.bin/, (r) => r.abort()); await page.route("**/api/sofia/ask", (r) => r.fulfill({ json: { live: false, ...(parts ? { interaction: parts } : {}) } })); await page.route("**/api/access", (r) => r.fulfill({ json: { required: false, ok: true, video_replies: false } }));
  await page.goto(BASE); await page.getByRole("button", { name: "Talk to Sofia live" }).first().click(); await page.waitForFunction(() => window.sofia?.on); await page.waitForTimeout(2500);
  const caption = page.locator(".sofia__caption").first();
  return { page, ctx, errors, caption, says: (t) => page.evaluate((t) => window.words(t, true), t), line: (re) => page.waitForFunction((re) => new RegExp(re).test(window.sofia?.line ?? ""), re, { timeout: 9000, polling: 20 }).then(() => true, () => false), text: (re) => caption.filter({ hasText: re }).waitFor({ timeout: 9000 }).then(() => true, () => false), way: () => caption.evaluate((e) => [getComputedStyle(e).direction, e.lang, e.dataset.written ?? "", e.scrollHeight <= e.clientHeight + 1]) };
}
{
  const t = await open(null); is(!(await t.page.locator(".sofia__tongue").count()), "without the switch there is no choice of a language"); is((await t.caption.getAttribute("dir")) === null, "and the caption is as before"); await t.ctx.close();
}
for (const width of [1280, 390]) {
  const t = await open(["listen", "stop", "pause", "languages", "manner"], width), choice = t.page.locator(".sofia__tongue");
  is(await choice.isVisible(), `${width}: the choice is there`); const box = await choice.boundingBox(); is(box && box.x >= 0 && box.x + box.width <= width && box.height >= 24, `${width}: and can be touched`, JSON.stringify(box));
  await choice.selectOption("he"); is(await t.text("אני עוד לא מדברת עברית בקול"), `${width}: Hebrew: she says that she writes`); await t.says("מה זה UAvatar?"); is(await t.text("מדברים עם אווטארים"), `${width}: Hebrew: the answer stands there`);
  await t.page.waitForTimeout(400); const he = await t.way(); is(he[0] === "rtl" && he[1] === "he" && he[2] === "true", `${width}: Hebrew: from right to left, marked as written`, String(he)); is(he[3], `${width}: Hebrew: all of it can be seen at once`); is(await t.page.evaluate(() => window.sofia.state === "listening"), `${width}: Hebrew: she listens, her mouth is closed`);
  if (process.env.SHOTS) await t.page.screenshot({ path: `${process.env.SHOTS}/he-${width}.png` });
  await t.says("habla en español por favor"); is(await t.line("^es/"), `${width}: Spanish: on a wish in words, in her voice`); is((await choice.inputValue()) === "es", `${width}: the choice follows`); await t.page.waitForTimeout(4000); await t.says("¿cuánto cuesta?"); is(await t.line("^es/price"), `${width}: Spanish: the price`); await t.page.waitForTimeout(1500); const es = await t.way(); is(es[0] === "ltr" && es[1] === "es" && !es[2], `${width}: Spanish: from left to right`, String(es));
  await choice.selectOption("hi"); is(await t.line("^hi/else"), `${width}: Hindi: in her voice`); is(!t.errors.length, `${width}: no error on the page`, t.errors[0]); await t.ctx.close();
}
await browser.close(); console.log(failed ? `${failed} failed` : "all passed"); process.exit(failed ? 1 : 0);
