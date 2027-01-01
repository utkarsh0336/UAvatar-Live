/**
 * Opens every page of every module in the installed Chrome (BROWSER=msedge for Edge) while `python -m school` runs, and finds by itself:
 * mistakes in the console, texts without a translation, pages wider than the screen, and what breaks WCAG 2.2 AA (axe).
 *
 *   node scripts/verify-school.mjs                       all pages: each role that may see it, English, Hebrew and Arabic, a computer and a phone
 *   node scripts/verify-school.mjs learning C:\pictures  only the pages of the module `learning`, with a picture of each
 *
 * A page with a part like :id needs an example: EXAMPLES='{"/learning/quiz/:id": "/learning/quiz/42"}'.
 * What a page DOES is tested by the module itself, in scripts/school/<module>.mjs.
 */
import { mkdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { createServer } from "node:net";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const here = dirname(fileURLToPath(import.meta.url));
const AXE = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");
const fromFile = (folder) => { // the copy of an agent has a name of its own: the number stands in .module, perhaps in UTF-16 (PowerShell)
  try { return Number(Buffer.from(readFileSync(join(folder, ".module")).filter((b) => b !== 0)).toString("latin1").match(/\d{1,2}/)?.[0] ?? 0); } catch { return 0; }
};
const number = Number(basename(join(here, "../..")).match(/^M(\d\d)/)?.[1] ?? fromFile(join(here, "../.."))); // the folder of the session: M05-quizzes
const BASE = process.env.BASE_URL ?? `http://127.0.0.1:${process.env.SCHOOL_PAGE ?? 5300 + number}/school.html`;
const [only = "", OUT = ""] = process.argv.slice(2);
const EXAMPLES = JSON.parse(process.env.EXAMPLES ?? "{}");
if (OUT) mkdirSync(OUT, { recursive: true });
const STAND_INS = { student: "student1@haifa", teacher: "teacher@haifa", school_admin: "admin@haifa", guardian: "parent@haifa", platform_admin: "platform@uavatar" };
const SCREENS = { computer: { width: 1366, height: 768 }, phone: { width: 390, height: 844 } };

// One check at a time on a PC, whichever session asks: a browser needs a lot of memory. The door closes by itself when this program ends, also when it is killed.
for (let said = false; ; said = true) {
  const door = createServer().unref();
  if (await new Promise((free) => door.once("error", () => free(false)).listen(5299, "127.0.0.1", () => free(true)))) break;
  if (!said) console.log("Another session is looking at its pages. Waiting ...");
  await new Promise((next) => setTimeout(next, 2000));
}

let failed = 0, looked = 0;
const wrong = (where, what) => {
  console.log(`FAIL  ${where}: ${what}`);
  failed++;
};
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, executablePath: process.env.CHROME || undefined, args: process.env.CI || process.getuid?.() === 0 ? ["--no-sandbox"] : [] });

async function look(page, where, seen, width) {
  looked++;
  await page.waitForFunction(() => document.querySelector("main") && !document.querySelector(".ks-busy"), null, { timeout: 8000 }).catch(() => wrong(where, "is still loading after 8 seconds"));
  await page.waitForTimeout(120);
  const found = await page.evaluate((width) => ({
    wide: document.documentElement.scrollWidth - width, // not window.innerWidth: a phone zooms out until a page that is too wide fits
    keys: [...new Set((document.body.innerText.match(/\b[a-z]+(\.[a-z_]+)+\b/g) ?? []).filter((k) => !/\.(example|com|org|html|json)$|^[a-z]+\.(docx|pptx|xlsx|pdf|txt|png|jpg)$|^school\.modules\.|^(base|small|medium)\.en$/.test(k)))], // python -m school.modules.people in a guide is a command
    heads: document.querySelectorAll("h1").length,
    // a text whose {word} was not filled in: in what is seen, and in the names that a screen reader says
    holes: [...new Set([document.body.innerText, ...[...document.querySelectorAll("[aria-label], [title], [placeholder], [alt]")].flatMap((e) => ["aria-label", "title", "placeholder", "alt"].map((a) => e.getAttribute(a) ?? ""))].join("\n").match(/\{\w+\}/g) ?? [])],
  }), width);
  if (found.wide > 0) wrong(where, `${found.wide} px wider than the screen`);
  if (found.keys.length) wrong(where, `without a text: ${found.keys.join(", ")}`);
  if (!found.heads) wrong(where, "has no h1");
  if (found.holes.length) wrong(where, `a text was not filled in: ${found.holes.join(", ")}`);
  await page.evaluate(AXE);
  const { violations } = await page.evaluate(() => window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] }));
  for (const v of violations) wrong(where, `${v.id}: ${v.help} (${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ")})`);
  for (const e of seen.splice(0)) wrong(where, e);
  if (OUT) await page.screenshot({ path: join(OUT, `${where.replace(/[^\w]+/g, "_")}.png`), fullPage: true });
}

async function walk(screen, viewport, language) {
  const context = await browser.newContext({ viewport, reducedMotion: "reduce", isMobile: screen === "phone", hasTouch: screen === "phone" });
  await context.addInitScript((l) => localStorage.setItem("uav-school-language", l), language);
  const page = await context.newPage(), seen = [];
  await page.route("**/nobody", (r) => r.fulfill({ contentType: "text/html", body: '<title>nobody</title><link rel="icon" href="data:,">' })); // an empty page of the same address
  page.on("pageerror", (e) => seen.push(e.message));
  page.on("console", (m) => m.type() === "error" && !/401/.test(m.text()) && seen.push([m.text(), m.location()?.url].filter(Boolean).join("  "))); // with the address: which call was refused
  await page.goto(BASE);
  if (!only) await look(page, `sign in, ${language}, ${screen}`, seen, viewport.width);
  seen.length = 0;
  const pages = await page.evaluate(() => window.schoolPages);
  for (const [role, name] of Object.entries(STAND_INS)) {
    const own = pages.filter((p) => p.roles.includes(role) && (!only || p.path.startsWith(`/${only}`)));
    if (only && !own.length) continue;
    await page.goto(new URL("/nobody", BASE).href); // away from the page of the person before: else it asks once more, with the name of the next one
    await page.evaluate((n) => sessionStorage.setItem("uav-school-stand-in", n), name);
    for (const path of [...(only ? [] : ["/"]), ...own.map((p) => EXAMPLES[p.path] ?? p.path)]) {
      if (path.includes("/:")) {
        if (screen === "computer" && language === "en") console.log(`note  ${path} was not opened: it needs an example`);
        continue;
      }
      await page.goto(`${BASE}#${path}`);
      await page.reload();
      await look(page, `${path}, ${role}, ${language}, ${screen}`, seen, viewport.width);
    }
  }
  await context.close();
}
// Six walks: a computer and a phone, in three languages. At GitHub two side by side, on a PC one after the other because of the memory (SIDE=2 for two there).
// SCREEN=computer or SCREEN=phone: only the walks of this one, for two machines at the same time.
if (process.env.SCREEN && !SCREENS[process.env.SCREEN]) throw new Error(`SCREEN is ${Object.keys(SCREENS).join(" or ")}, not ${process.env.SCREEN}`);
const walks = Object.entries(SCREENS).filter(([screen]) => !process.env.SCREEN || screen === process.env.SCREEN).flatMap(([screen, viewport]) => ["en", "he", "ar"].map((language) => () => walk(screen, viewport, language)));
await Promise.all(Array.from({ length: Number(process.env.SIDE ?? (process.env.CI ? 2 : 1)) }, async () => {
  for (let next = walks.shift(); next; next = walks.shift()) await next();
}));
await browser.close();
console.log(failed ? `${failed} faults on ${looked} pages` : `PASS  ${looked} pages: no mistake in the console, every text is there, nothing too wide, no fault of WCAG 2.2 AA that a program can find`);
process.exit(failed ? 1 : 0);
