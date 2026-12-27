/**
 * What the pages of module 13 DO (task 13.6), tried in Chrome while `python -m school` runs in this folder:
 * a visitor who is not signed in opens Education, Sales and Professional, goes into the demo class, starts the lesson,
 * sees the board grow, interrupts the AI teacher with a question and gets his answer, in English, Hebrew and Arabic, on a computer and a phone.
 * A signed-in teacher finds the pages in the menu, and the sign-in page leads a visitor to them.
 *
 *   node scripts/school/professions.mjs [folder for pictures]
 */
import { mkdirSync, readFileSync } from "node:fs";
import { createServer } from "node:net";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const here = dirname(fileURLToPath(import.meta.url)), repo = join(here, "../../..");
const fromFile = () => { try { return Number(Buffer.from(readFileSync(join(repo, ".module")).filter((b) => b !== 0)).toString("latin1").match(/\d{1,2}/)?.[0] ?? 0); } catch { return 0; } };
const number = Number(basename(repo).match(/^M(\d\d)/)?.[1] ?? fromFile());
const BASE = process.env.BASE_URL ?? `http://127.0.0.1:${process.env.SCHOOL_PAGE ?? 5300 + number}/school.html`;
const OUT = process.argv[2] ?? "";
if (OUT) mkdirSync(OUT, { recursive: true });

for (let said = false; ; said = true) { // one browser at a time on a PC, as in verify-school.mjs
  const door = createServer().unref();
  if (await new Promise((free) => door.once("error", () => free(false)).listen(5299, "127.0.0.1", () => free(true)))) break;
  if (!said) console.log("Another session is looking at its pages. Waiting ...");
  await new Promise((next) => setTimeout(next, 2000));
}

let failed = 0;
const check = (ok, what) => (console.log(`${ok ? "PASS" : "FAIL"}  ${what}`), ok || failed++);
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true });
const SCREENS = { computer: { width: 1366, height: 768 }, wide: { width: 1920, height: 1080 }, phone: { width: 390, height: 844 } };

for (const [screen, viewport] of Object.entries(SCREENS))
  for (const language of screen === "wide" ? ["en"] : ["en", "he", "ar"]) {
    const context = await browser.newContext({ viewport, isMobile: screen === "phone" });
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => m.type() === "error" && !m.text().includes("status of 401") && errors.push(m.text())); // 401: the app asks who it is, and a visitor is nobody
    const picture = (name) => OUT && page.screenshot({ path: join(OUT, `visitor_${name}_${language}_${screen}.png`), fullPage: true });
    const wide = () => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
    await page.goto(BASE);
    await page.evaluate((l) => (sessionStorage.clear(), localStorage.setItem("uav-school-language", l)), language);
    const what = `${language}, ${screen}`;

    // The sign-in page leads a visitor to the open pages.
    await page.goto(`${BASE}#/`);
    await page.reload();
    await page.waitForSelector(".ks-visit a");
    await page.click(".ks-visit a");
    await page.waitForSelector(".pr-hero h1");
    check(await page.locator(".pr-facts dd").count() === 4, `the overview without sign-in, with its numbers (${what})`);
    check(await wide(), `nothing wider than the screen on the overview (${what})`);
    await page.waitForTimeout(700);
    await picture("overview");

    for (const area of ["education", "sales", "professional"]) {
      await page.goto(`${BASE}#/professions/${area}`);
      await page.waitForSelector(".pr-feature");
      check((await page.locator(".pr-feature").count()) >= 4 && (await wide()), `${area}: its features, nothing too wide (${what})`);
      if (area === "sales") await (await page.waitForTimeout(700), picture(area));
    }

    // The demo class: start, the board grows, a question stops him, he answers from the lesson and goes on.
    await page.goto(`${BASE}#/professions/demo`);
    await page.waitForSelector(".pr-board__start button");
    await picture("demo-ready");
    await page.click(".pr-board__start button");
    await page.waitForFunction(() => document.querySelector(".pr-teacher figcaption span")?.textContent && document.querySelectorAll(".pr-stroke").length > 0, null, { timeout: 30000 });
    check(true, `the lesson runs and writes on the board (${what})`);
    await page.waitForTimeout(2500);
    await picture("demo-writing");
    await page.fill(".pr-ask__form input", "What does 3x mean?");
    await page.click(".pr-ask__form button[type=submit]");
    await page.waitForSelector(".pr-said--teacher", { timeout: 15000 });
    const answer = await page.locator(".pr-said--teacher span").first().textContent();
    check(answer?.includes("Three x means three times x."), `he answers from the lesson: "${answer}" (${what})`);
    check(await page.locator(".pr-side").isVisible(), `the side note is on the board (${what})`);
    await picture("demo-answer");
    await page.click(".pr-try >> nth=2"); // Solve 2x + 3 = 11
    await page.waitForFunction(() => document.querySelectorAll(".pr-said--teacher").length >= 2, null, { timeout: 15000 });
    check((await page.locator(".pr-side").textContent())?.includes("x = 4"), `a sum, step by step (${what})`);
    check(await wide(), `nothing wider than the screen in the demo class (${what})`);
    check(!errors.length, `no error in the console (${what})${errors.length ? ": " + errors.join(" | ") : ""}`);
    await context.close();
  }

// A signed-in teacher finds them in the menu.
const context = await browser.newContext({ viewport: SCREENS.computer });
const page = await context.newPage();
await page.goto(BASE);
await page.evaluate(() => (sessionStorage.setItem("uav-school-stand-in", "teacher@haifa"), localStorage.setItem("uav-school-language", "en")));
await page.goto(`${BASE}#/professions`);
await page.reload();
await page.waitForSelector(".pr-hero h1");
check(await page.locator('.ks-menu a[href="#/professions"]').count() === 1 && await page.locator('.ks-menu a[href="#/professions/demo"]').count() === 1, "a signed-in teacher finds the pages in the menu");
await browser.close();
console.log(failed ? `${failed} faults` : "All passed.");
process.exit(failed ? 1 : 0);
