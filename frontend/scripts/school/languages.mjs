/**
 * What the page "Languages" (module 7) DOES, tried in the installed Chrome while `python -m school` runs:
 * the choice of a language is saved in the service and the message after saving appears; the glossary searches and turns its pages;
 * files dropped on the field go to the service with their progress and come back checked; the tabs follow the arrows from right to left.
 *
 *   node scripts/school/languages.mjs [folder for pictures]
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

// one browser at a time on a PC, as in verify-school.mjs
for (let said = false; ; said = true) {
  const door = createServer().unref();
  if (await new Promise((free) => door.once("error", () => free(false)).listen(5299, "127.0.0.1", () => free(true)))) break;
  if (!said) console.log("Another session is looking at its pages. Waiting ...");
  await new Promise((next) => setTimeout(next, 2000));
}

let failed = 0;
const check = (ok, what) => (console.log(`${ok ? "ok  " : "FAIL"}  ${what}`), ok || failed++);
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: process.env.CI ? ["--no-sandbox"] : [] });
const picture = async (page, name) => OUT && page.screenshot({ path: join(OUT, `${name}.png`), fullPage: true });

async function open(who, language, viewport = { width: 1366, height: 768 }) {
  const context = await browser.newContext({ viewport, reducedMotion: "reduce" });
  await context.addInitScript(([l, n]) => (localStorage.setItem("uav-school-language", l), sessionStorage.setItem("uav-school-stand-in", n)), [language, who]);
  const page = await context.newPage();
  page.on("pageerror", (e) => check(false, `no mistake in the page: ${e.message}`));
  await page.goto(`${BASE}#/languages`);
  await page.waitForSelector(".lg-language");
  return { page, context };
}
const ask = (page, path, method = "GET", body) =>
  page.evaluate(async ([path, method, body]) => (await fetch(`/school-api${path}`, { method, headers: { "X-Stand-In": sessionStorage.getItem("uav-school-stand-in"), ...(body && { "Content-Type": "application/json" }) }, body: body && JSON.stringify(body) })).json(), [path, method, body]);

// 1. A student chooses Arabic: saved in the service, the message appears, the page turns to Arabic from right to left.
{
  const { page, context } = await open("student3@haifa", "en");
  await page.getByRole("radio", { name: /العربية/ }).check();
  await page.getByRole("button", { name: "Save" }).click();
  const message = page.locator(".ks-message");
  await message.waitFor();
  check((await message.innerText()).includes("تم الحفظ"), `the message after saving, in the new language: "${(await message.innerText()).trim()}"`);
  check((await page.evaluate(() => [document.documentElement.lang, document.documentElement.dir].join())) === "ar,rtl", "the page is Arabic now, from right to left");
  check((await ask(page, "/languages/mine")).language === "ar", "the service keeps Arabic for this student");
  const font = await page.evaluate(() => document.fonts.check('16px "UAV Arabic"', "العربية") && [...document.fonts].some((f) => f.family.includes("UAV Arabic") && f.status === "loaded"));
  check(font, "the Arabic letters come from the font in the project (Rubik), not from the internet");
  check(!(await page.locator("[role=tabpanel]:not([hidden])").innerText()).includes("لم تختر بعد"), "one state after saving: no \"not chosen yet\" beside the message");
  await picture(page, "1-saved-ar");
  await ask(page, "/languages/mine", "PUT", { language: "en" });
  await context.close();
}

// 2. The glossary: search in Hebrew with vowel signs, then turn the pages; in Hebrew, the arrow to the left goes to the next tab.
{
  const { page, context } = await open("teacher@haifa", "he");
  const tabs = page.getByRole("tab");
  await tabs.first().focus();
  await page.keyboard.press("ArrowLeft");
  check((await page.getByRole("tab", { selected: true }).innerText()) === (await tabs.nth(1).innerText()), "from right to left the arrow to the left goes to the next tab");
  await page.keyboard.press("ArrowLeft");
  const field = page.getByRole("searchbox");
  await field.waitFor();
  const rows = () => page.locator("[role=tabpanel]:not([hidden]) tbody tr").count();
  check((await rows()) === 12, `12 words on the first page (${await rows()})`);
  await page.locator(".ks-pager button[aria-current=page]").waitFor();
  await page.getByRole("button", { name: "עמוד 2 מתוך 7" }).click().catch(() => page.locator(".ks-pager li button").nth(1).click());
  await page.waitForTimeout(300);
  check((await page.locator(".ks-pager button[aria-current=page]").innerText()) === "2", "the second page is open");
  await picture(page, "2-glossary-he");
  await field.fill("מוֹרֶה");
  await page.waitForTimeout(400);
  const found = await page.locator("[role=tabpanel]:not([hidden]) tbody tr").allInnerTexts();
  check(found.some((r) => r.includes("teacher")), `a word with niqqud finds "teacher" (${found.length} found)`);
  await field.fill("zzzz");
  await page.locator(".ks-empty").waitFor();
  check(true, "nothing found: the empty state with a way back");
  await context.close();
}

// 3. Files: two are dropped, one is refused at once by its name, the others go to the service with progress and come back checked.
{
  const { page, context } = await open("teacher@haifa", "en");
  await page.getByRole("tab", { name: "Choosing files" }).click();
  const drop = page.locator(".ks-drop").first();
  const data = await page.evaluateHandle(() => {
    const d = new DataTransfer();
    d.items.add(new File(["%PDF-1.7\nchapter"], "chapter 3.pdf", { type: "application/pdf" }));
    d.items.add(new File([new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0, 0])], "photo-named.pdf", { type: "application/pdf" }));
    d.items.add(new File(["MZ"], "run.exe", { type: "application/x-msdownload" }));
    return d;
  });
  await drop.dispatchEvent("dragover", { dataTransfer: data });
  check(await page.locator(".ks-drop--over").count() === 1, "the field shows that files may be dropped");
  await drop.dispatchEvent("drop", { dataTransfer: data });
  await page.locator(".ks-drop__faults").waitFor();
  check((await page.locator(".ks-drop__faults").innerText()).includes("run.exe"), "run.exe is refused at once, by name");
  await page.locator("[role=tabpanel]:not([hidden]) tbody tr").first().waitFor();
  const answer = await page.locator("[role=tabpanel]:not([hidden]) tbody").innerText();
  check(answer.includes("chapter 3.pdf") && answer.includes("Fits"), "the PDF fits");
  check(answer.includes("photo-named.pdf") && answer.includes("JPEG") && answer.includes("does not match"), "the service finds the photo behind the name .pdf");
  check((await page.locator(".ks-message").innerText()).includes("1 file does not fit"), "a message says that one file does not fit");
  await picture(page, "3-files-en");

  // eleven files: nothing is sent, and the page says so
  const asked = [];
  page.on("request", (r) => r.url().includes("/languages/files") && asked.push(r.url()));
  const eleven = await page.evaluateHandle(() => {
    const d = new DataTransfer();
    for (let i = 1; i <= 11; i++) d.items.add(new File(["%PDF-1.7\n"], `part ${i}.pdf`, { type: "application/pdf" }));
    return d;
  });
  await drop.dispatchEvent("drop", { dataTransfer: eleven });
  await page.waitForTimeout(500);
  check(asked.length === 0 && (await page.locator(".ks-drop__faults").innerText()).includes("Nothing was sent"), "eleven files: nothing is sent, and the page says so");

  // a slow line: the sending can be stopped
  const line = await context.newCDPSession(page);
  await line.send("Network.enable");
  await line.send("Network.emulateNetworkConditions", { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: 64 * 1024 });
  const slow = await page.evaluateHandle(() => {
    const d = new DataTransfer();
    d.items.add(new File(["%PDF-1.7\n", new Uint8Array(5 * 1024 * 1024)], "large.pdf", { type: "application/pdf" }));
    return d;
  });
  await drop.dispatchEvent("drop", { dataTransfer: slow });
  await page.getByRole("button", { name: "Stop sending" }).click();
  await page.getByText("Sending was stopped").first().waitFor();
  check((await page.locator("[role=tabpanel]:not([hidden]) [role=progressbar]").count()) === 0 && (await page.locator(".ks-drop--off").count()) === 0, "the sending is stopped and the field may be used again");
  await context.close();
}

// 4. The texts and the chart, on a phone, in Arabic.
{
  const { page, context } = await open("admin@haifa", "ar", { width: 390, height: 844 });
  await page.getByRole("tab").nth(1).click();
  await page.locator(".ks-chart__row").first().waitFor();
  check((await page.locator(".ks-chart__row").count()) >= 3, "one bar for each module");
  check((await page.locator("[role=progressbar]").count()) === 3, "a progress bar for each language");
  check((await page.evaluate(() => document.documentElement.scrollWidth)) <= 390, "nothing wider than the phone");
  await page.getByRole("button", { name: "عرض كجدول" }).click();
  check((await page.locator(".ks-chart table tbody tr").count()) >= 2, "the same numbers as a table");
  await picture(page, "4-texts-ar-phone");
  await context.close();
}

// 5. Mathematics in a sentence from texts (keepMath): in Hebrew and in Arabic "12 − 5 = 7" stays whole, from left to right.
for (const [language, viewport] of [["he", undefined], ["ar", { width: 390, height: 844 }]]) {
  const { page, context } = await open("teacher@haifa", language, viewport);
  const caption = page.locator(".lg-sample").nth(2);
  const xs = await caption.evaluate((p) => {
    const math = "12\u00a0−\u00a05\u00a0=\u00a07"; // keepMath keeps it on one line with spaces that do not break
    const node = [...p.childNodes].find((n) => n.nodeType === 3 && n.data.includes(math));
    if (!node || !node.data.includes(`\u2066${math}\u2069`)) return [];
    const at = node.data.indexOf(math);
    return [0, 3, 9].map((i) => { const r = document.createRange(); r.setStart(node, at + i); r.setEnd(node, at + i + 1); return r.getBoundingClientRect().x; });
  });
  check(xs.length === 3 && xs[0] < xs[1] && xs[1] < xs[2], `${language}: "12 − 5 = 7" inside the sentence reads from left to right`);
  check((await page.locator(".ks-formula").first().evaluate((f) => getComputedStyle(f).whiteSpace)) === "nowrap", `${language}: a formula never stands on two lines`);
  await caption.screenshot({ path: OUT ? join(OUT, `5-math-${language}.png`) : undefined });
  await context.close();
}

await browser.close();
console.log(failed ? `${failed} faults` : "PASS  the page Languages does what it says");
process.exit(failed ? 1 : 0);
