/**
 * Module 17 in the browser, while `python -m school` runs: the start page of each of the seven people of Cedar Hill, all modules, the AI teacher and the show,
 * in English, Hebrew and Arabic, on a laptop (1366), a large screen (1920) and a phone. The show is walked through with "Next", twice on the laptop in English, and one "Open as" is tried.
 * It finds mistakes in the console, texts without a translation, pages wider than the screen, faults of WCAG 2.2 AA (axe), and pictures of the teacher that do not load.
 *
 *   node scripts/school/home.mjs                  everything
 *   node scripts/school/home.mjs C:\pictures      the same, with a picture of every page
 */
import { mkdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { createServer } from "node:net";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const here = dirname(fileURLToPath(import.meta.url)), repo = join(here, "../../..");
const AXE = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");
const fromFile = () => {
  try { return Number(Buffer.from(readFileSync(join(repo, ".module")).filter((b) => b !== 0)).toString("latin1").match(/\d{1,2}/)?.[0] ?? 0); } catch { return 0; }
};
const number = Number(basename(repo).match(/^M(\d\d)/)?.[1] ?? fromFile());
const BASE = process.env.BASE_URL ?? `http://127.0.0.1:${process.env.SCHOOL_PAGE ?? 5300 + number}/school.html`;
const [OUT = ""] = process.argv.slice(2);
if (OUT) mkdirSync(OUT, { recursive: true });
const PEOPLE = ["principal@cedar", "admin@cedar", "teacher@cedar", "student1@cedar", "parent@cedar", "trustee@cedar", "platform@uavatar"];
const SCREENS = { computer: { width: 1366, height: 768 }, wide: { width: 1920, height: 1080 }, phone: { width: 390, height: 844 } };
const ONLY_SCREEN = process.env.SCREEN, ONLY_LANGUAGE = process.env.LANGUAGE;

for (let said = false; ; said = true) { // one browser at a time on this PC, as scripts/verify-school.mjs does
  const door = createServer().unref();
  if (await new Promise((free) => door.once("error", () => free(false)).listen(5299, "127.0.0.1", () => free(true)))) break;
  if (!said) console.log("Another session is looking at its pages. Waiting ...");
  await new Promise((next) => setTimeout(next, 2000));
}

let failed = 0, looked = 0;
const wrong = (where, what) => (console.log(`FAIL  ${where}: ${what}`), failed++);
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: process.env.CI ? ["--no-sandbox"] : [] });

async function look(page, where, seen, width) {
  looked++;
  await page.waitForFunction(() => document.querySelector("main h1") && !document.querySelector(".ks-busy"), null, { timeout: 10000 }).catch(() => wrong(where, "is still loading after 10 seconds"));
  await page.evaluate(async () => { // pictures that wait until they are seen
    for (let y = 0; y < document.body.scrollHeight; y += 500) { scrollTo(0, y); await new Promise((r) => setTimeout(r, 40)); }
    scrollTo(0, 0);
  });
  await page.waitForFunction(() => [...document.images].every((i) => i.complete), null, { timeout: 10000 }).catch(() => wrong(where, "a picture does not load"));
  await page.waitForTimeout(650); // the cards rise into place
  const found = await page.evaluate((width) => ({
    wide: document.documentElement.scrollWidth - width,
    keys: [...new Set((document.body.innerText.match(/\b[a-z]+(\.[a-z_]+)+\b/g) ?? []).filter((k) => !/\.(example|com|org|html|json)$/.test(k)))],
    broken: [...document.images].filter((i) => i.complete && !i.naturalWidth).length,
    h1: document.querySelector("h1")?.innerText ?? "",
  }), width);
  if (found.wide > 0) wrong(where, `${found.wide} px wider than the screen`);
  if (found.keys.length) wrong(where, `without a text: ${found.keys.join(", ")}`);
  if (found.broken) wrong(where, `${found.broken} pictures are broken`);
  if (!found.h1) wrong(where, "has no h1");
  await page.evaluate(AXE);
  const { violations } = await page.evaluate(() => window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] }));
  for (const v of violations) wrong(where, `${v.id}: ${v.help} (${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ")})`);
  for (const e of seen.splice(0)) wrong(where, e);
  if (OUT) await page.screenshot({ path: join(OUT, `${where.replace(/[^\w]+/g, "_")}.png`), fullPage: true });
  return found;
}

for (const [screen, viewport] of Object.entries(SCREENS)) {
  if (ONLY_SCREEN && ONLY_SCREEN !== screen) continue;
  for (const language of ["en", "he", "ar"]) {
    if (ONLY_LANGUAGE && ONLY_LANGUAGE !== language) continue;
    const context = await browser.newContext({ viewport, reducedMotion: "reduce", isMobile: screen === "phone", hasTouch: screen === "phone" });
    await context.addInitScript((l) => localStorage.getItem("uav-school-language") || localStorage.setItem("uav-school-language", l), language);
    const page = await context.newPage(), seen = [];
    page.on("pageerror", (e) => seen.push(e.message));
    page.on("console", (m) => m.type() === "error" && !/401/.test(m.text()) && seen.push(m.text()));
    await page.goto(BASE);
    const as = async (who, path) => {
      await page.evaluate((n) => sessionStorage.setItem("uav-school-stand-in", n), who);
      await page.goto(`${BASE}#${path}`);
      await page.reload();
    };
    for (const who of PEOPLE) {
      await as(who, "/");
      const { h1 } = await look(page, `start, ${who}, ${language}, ${screen}`, seen, viewport.width);
      if (!(await page.locator(".ho-facts dd").count())) wrong(`start, ${who}`, "shows no numbers");
      if (who === "trustee@cedar" && /Ziv|Michal|8A/.test(await page.locator("main").innerText())) wrong(`start, ${who}`, "shows a name although the trustee sees totals only");
      if (language === "en" && screen === "computer") console.log(`look  ${who}: ${h1}`);
    }
    await as("principal@cedar", "/home/modules");
    await look(page, `modules, ${language}, ${screen}`, seen, viewport.width);
    if ((await page.locator(".ho-mod").count()) !== 16) wrong(`modules, ${language}`, "does not show 16 cards");
    await as("teacher@cedar", "/home/teacher");
    await look(page, `teacher, ${language}, ${screen}`, seen, viewport.width);
    if (!(await page.locator(".ho-board img").count())) wrong(`teacher, ${language}`, "shows no picture of the teacher");

    // The show, twice in a row with "Next", and one "Open as".
    await as("principal@cedar", "/home/show?step=1");
    for (const round of screen === "computer" && language === "en" ? [1, 2] : [1]) {
      for (let n = 1; n <= 10; n++) {
        await look(page, `show ${n}, round ${round}, ${language}, ${screen}`, seen, viewport.width);
        const current = await page.locator(".ho-stepper [aria-current]").innerText();
        if (current.trim().split(/\s/)[0] !== String(n)) wrong(`show ${n}, round ${round}`, `the stepper says ${current}`);
        await page.locator(".ho-show-do .uav-btn--primary").click();
      }
    }
    await as("principal@cedar", "/home/show?step=1");
    await page.locator(".ho-show-link button").nth(1).click(); // the start page of a teacher
    await page.waitForLoadState("load");
    const after = await look(page, `show, opened as a teacher, ${language}, ${screen}`, seen, viewport.width);
    if (!/Michal Avrahami/.test(after.h1)) wrong(`show, open as a teacher, ${language}`, `the page says "${after.h1}"`);
    if (screen === "computer" && language === "en") {
      // Review round 1: every "Open as" leads to a page that person may see, and no step promises a page that is not there.
      await as("principal@cedar", "/home/show?step=7");
      await page.locator(".ho-show-link button").first().click();
      await page.waitForLoadState("load");
      await look(page, `show 7, opened as a student, ${language}, ${screen}`, seen, viewport.width);
      if (!(await page.evaluate(() => location.hash)).startsWith("#/classroom/lessons")) wrong("show 7", `opens ${await page.evaluate(() => location.hash)}`);
      if (/do not have the right/.test(await page.locator("body").innerText())) wrong("show 7", "says: you do not have the right for this page");
      await as("platform@uavatar", "/home/modules");
      await page.locator('article[aria-labelledby="ho-mod-2"] button').click();
      await page.waitForLoadState("load");
      await look(page, `card 2, opened by UAvatar's admin as a teacher, ${language}, ${screen}`, seen, viewport.width);
      if ((await page.evaluate(() => sessionStorage.getItem("uav-school-stand-in"))) !== "teacher@cedar") wrong("card 2", "is not opened as teacher@cedar");
      if (/do not have the right/.test(await page.locator("body").innerText())) wrong("card 2", "says: you do not have the right for this page");
      await as("parent@cedar", "/");
      await look(page, `start, parent@cedar again, ${language}, ${screen}`, seen, viewport.width);
      const promised = await page.locator(".ho a[href*=\"/people/\"]").count();
      if (promised) wrong("start, parent@cedar", "a step opens a page of module 3 that is not for agreements");
    }
    await context.close();
  }
}
await browser.close();
console.log(failed ? `${failed} faults on ${looked} pages` : `PASS  ${looked} pages of module 17: no mistake in the console, every text is there, nothing too wide, no fault of WCAG 2.2 AA that a program can find, the show twice through`);
process.exit(failed ? 1 : 0);
