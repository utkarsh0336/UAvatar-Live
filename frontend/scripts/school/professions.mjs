/**
 * What the pages of module 13 DO (task 13.6), tried in Chrome while `python -m school` runs in this folder:
 * a visitor who is not signed in opens Education, Sales and Professional, goes into the demo class, starts the lesson,
 * sees the board grow, interrupts the AI teacher with a question and gets his answer, in English, Hebrew and Arabic, on a laptop, a big screen and a phone.
 * He never confirms a wrong answer, says that he is an AI, and "Start again" is a new demo class. No page uses a microphone.
 * A signed-in teacher finds the pages in the menu, and the sign-in page leads a visitor to them.
 *
 *   node scripts/school/professions.mjs [folder for pictures]      (21 demo classes; one address may begin 40 in an hour: restart the app before a third run)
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
  for (const language of ["en", "he", "ar"]) {
    const context = await browser.newContext({ viewport, isMobile: screen === "phone" });
    await context.addInitScript(() => { // a page that wants to listen is caught here, and no real microphone is ever asked for
      window.heard = [];
      for (const ear of ["SpeechRecognition", "webkitSpeechRecognition"]) Object.defineProperty(window, ear, { get: () => (window.heard.push(ear), undefined) });
      if (navigator.mediaDevices) navigator.mediaDevices.getUserMedia = () => (window.heard.push("getUserMedia"), Promise.reject(new Error("no")));
    });
    const page = await context.newPage();
    const errors = [], visits = [];
    page.on("response", async (r) => r.request().method() === "POST" && r.url().endsWith("/demo/visits") && r.ok() && visits.push((await r.json()).id));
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
    await page.waitForSelector(".pr-portrait img");
    const week = await page.evaluate(async () => (await (await fetch("/school-api/professions/numbers")).json()).week);
    check(await page.locator(".pr-facts dd").count() === (week ? 4 : 0), `the overview without sign-in, with its numbers if there are any (${what}, ${week} in the week)`);
    check(await wide(), `nothing wider than the screen on the overview (${what})`);
    await page.waitForTimeout(700);
    await picture("overview");

    for (const area of ["education", "sales", "professional"]) {
      await page.goto(`${BASE}#/professions/${area}`);
      await page.waitForSelector(".pr-feature");
      check((await page.locator(".pr-feature").count()) >= 4 && (await wide()), `${area}: its features, nothing too wide (${what})`);
      check(await page.locator(".pr .ks-notice").count() >= 1, `${area}: says what works today (${what})`);
      await page.waitForTimeout(500);
      await picture(area);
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
    let asked = 0;
    const plain = (text) => (text ?? "").replace(/[\u2066-\u2069\u200e\u200f]/g, "");
    const ask = async (question) => { // a text is typed, a number is one of the examples
      if (typeof question === "number") await page.click(`.pr-try >> nth=${question}`);
      else await (await page.fill(".pr-ask__form input", question), page.click(".pr-ask__form button[type=submit]"));
      asked++;
      await page.waitForFunction((n) => document.querySelectorAll(".pr-said--teacher").length >= n, asked, { timeout: 15000 });
      return plain(await page.locator(".pr-said--teacher span").last().textContent());
    };
    const THREE = { en: "Three x means three times x.", he: "3", ar: "3" }[language], AI = { en: "I am an AI teacher, not a person.", he: "אני מורה של בינה מלאכותית, לא אדם.", ar: "أنا معلّم بالذكاء الاصطناعي ولست إنسانًا." }[language];
    const three = await ask(0);
    check(three.includes(THREE), `he answers from the lesson: "${three}" (${what})`);
    check(await page.locator(".pr-side").isVisible(), `the side note is on the board (${what})`);
    await picture("demo-answer");
    await ask(2); // solve 2x + 3 = 11, while he is still answering
    check(plain(await page.locator(".pr-side").textContent()).includes("x = 4"), `a sum, step by step, in the middle of the answer before (${what})`);
    const wrong = await ask(3), right = await ask("\u0662x + \u0663 = \u0661\u0661, x = \u0664"); // 2x + 3 = 11, x = 4 in Arabic digits
    const [NO, YES] = { en: ["No, ", "Yes, "], he: ["לא, ", "כן, "], ar: ["لا، ", "نعم، "] }[language];
    check(wrong.startsWith(NO) && right.startsWith(YES), `x = 5 is wrong, x = 4 is right: "${wrong}" / "${right}" (${what})`);
    const ai = await ask(4);
    check(ai.includes(AI), `are you a real person: "${ai}" (${what})`);
    check(await page.evaluate(() => { const l = document.querySelector(".pr-talk ol"); return l.scrollHeight > l.clientHeight && l.scrollTop + l.clientHeight >= l.scrollHeight - 2; }), `the talk shows the newest answer (${what})`);
    await picture("demo-talk");
    await page.waitForSelector(".pr-dot--playing", { timeout: 20000 });
    check(true, `after the answers the lesson goes on (${what})`);
    await page.locator(".pr-controls button").first().click(); // pause
    const left = await page.locator(".pr-ask__form .pr-quiet").textContent();
    await page.locator(".pr-controls button").nth(1).click(); // start again
    await page.waitForFunction((l) => !document.querySelector(".pr-said") && document.querySelector(".pr-ask__form .pr-quiet")?.textContent !== l, left, { timeout: 15000 });
    await page.waitForTimeout(600);
    check(visits.length === 2 && visits[0] !== visits[1], `start again is a new demo class with all its questions (${what})`);
    check(!(await page.evaluate(() => window.heard)).length, `no page asks for a microphone (${what})`);
    check(await wide(), `nothing wider than the screen in the demo class (${what})`);
    check(!errors.length, `no error in the console (${what})${errors.length ? ": " + errors.join(" | ") : ""}`);
    await context.close();
  }

// What a visitor reads at the limits. The service's own answers are tried in school/modules/professions/tests; here they are given to the page, so that this run uses up nothing.
for (const [language, wait, last] of [["en", "Try again in 25 minutes.", "Start a new demo class"], ["he", "נסו שוב בעוד 25 דקות.", "התחלת שיעור הדגמה חדש"], ["ar", "حاول مرة أخرى بعد 25 دقيقة.", "بدء درس تجريبي جديد"]]) {
  const context = await browser.newContext({ viewport: SCREENS.computer });
  const page = await context.newPage();
  const refuse = (glob, code, more = {}) => page.route(glob, (r) => r.fulfill({ status: 429, contentType: "application/json", body: JSON.stringify({ code, detail: "", ...more }) }));
  await page.goto(BASE);
  await page.evaluate((l) => localStorage.setItem("uav-school-language", l), language);
  await page.goto(`${BASE}#/professions/demo`);
  await page.reload();
  await page.waitForSelector(".pr-board__start button");
  await refuse("**/professions/demo/visits", "too_many_from_you", { wait: 1451 });
  await page.click(".pr-board__start button");
  await page.waitForSelector(".pr-demo .ks-notice[role=alert], .pr-demo [role=alert]");
  const text = await page.locator(".pr-demo").textContent();
  check(text.replace(/[\u2066-\u2069]/g, "").includes(wait), `too many demo classes: "${wait}" (${language})`);
  if (OUT) await page.screenshot({ path: join(OUT, `visitor_limit-hour_${language}_computer.png`), fullPage: true });
  await page.unroute("**/professions/demo/visits");
  await refuse("**/professions/demo/visits/*/ask", "too_many_questions");
  await page.fill(".pr-ask__form input", "3x = 9");
  await page.click(".pr-ask__form button[type=submit]");
  await page.getByRole("button", { name: last }).waitFor();
  check((await page.inputValue(".pr-ask__form input")) === "3x = 9", `after the last question: the question is still there, and "${last}" (${language})`);
  if (OUT) await page.screenshot({ path: join(OUT, `visitor_limit-questions_${language}_computer.png`), fullPage: true });
  await page.unroute("**/professions/demo/visits/*/ask");
  await page.getByRole("button", { name: last }).click();
  await page.waitForSelector(".pr-dot--playing", { timeout: 15000 });
  check(true, `the new demo class begins (${language})`);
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
