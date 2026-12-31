/**
 * What the lists of a school (module 18) DO, tried in Chrome while `python -m school` runs in this folder:
 * the office adds a class with a class teacher and three students, assigns a teacher, puts a lesson into the week,
 * brings an invented school of 20 classes from Excel with its preview, and a teacher finds no list.
 *
 *   node scripts/school/masters.mjs [folder for pictures]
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
const context = await browser.newContext({ viewport: { width: 1366, height: 768 } });
const page = await context.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
const as = async (who, language = "en") => {
  await page.goto(BASE);
  await page.evaluate(([w, l]) => (sessionStorage.setItem("uav-school-stand-in", w), localStorage.setItem("uav-school-language", l)), [who, language]);
};
const open = async (path) => (await page.goto(`${BASE}#${path}`), await page.reload(), await page.waitForSelector("main :is(h1, .ks-notice)"));
const picture = async (name, full = true) => OUT && page.screenshot({ path: join(OUT, `${name}.png`), fullPage: full });
const dialog = () => page.locator("dialog[open]");
const run = Date.now().toString(36).slice(-4).toUpperCase();
const AT = "13:05"; // an hour at which Karim Mansour teaches nowhere in the practice data

// 1. A class with a class teacher
await as("admin@haifa");
await open("/masters/classes");
await page.getByRole("button", { name: "New", exact: true }).click();
await dialog().getByLabel("Name").fill(`9${run}`.slice(0, 6));
await dialog().getByLabel("Grade").fill("9");
await dialog().getByLabel("Class teacher").selectOption({ label: "Dana Levi" });
await picture("1-new-class", false);
await dialog().getByRole("button", { name: "Save" }).click();
await page.waitForURL(/#\/masters\/classes\/[0-9a-f-]{36}$/);
await page.waitForSelector("main h1:has-text('Class 9')");
check(await page.getByText("Class teacher: Dana Levi").isVisible(), "a new class opens with its class teacher");

// 2. Three students in it
for (const [given, family] of [["Shaked", "Ofek"], ["Rawan", "Nasrallah"], ["Itamar", "Golani"]]) {
  await page.getByRole("button", { name: "New student in this class" }).click();
  await dialog().getByLabel("Given name").fill(given);
  await dialog().getByLabel("Family name").fill(`${family}-${run}`);
  await dialog().getByRole("button", { name: "Save" }).click();
  await page.waitForSelector(`main td:has-text("${given} ${family}-${run}")`);
}
check((await page.locator("main section").first().locator("tbody tr").count()) === 3, "three students stand in the class");

// 3. A teacher for a subject, and a lesson in the week
await page.getByRole("button", { name: "Assign a teacher" }).click();
await dialog().getByLabel("Subject").selectOption({ label: "Mathematics" });
await dialog().getByLabel("Teacher").selectOption({ label: "Karim Mansour" });
await dialog().getByRole("button", { name: "Save" }).click();
await page.waitForSelector("main td:has-text('Karim Mansour')");
check(true, "a teacher is assigned to the class");
await page.getByRole("button", { name: "New lesson in the week" }).click();
await dialog().getByLabel("Subject").selectOption({ label: "Mathematics" });
await dialog().getByLabel("Teacher").selectOption({ label: "Karim Mansour" });
await dialog().getByLabel("Begins at").fill(AT);
await dialog().getByRole("button", { name: "Save" }).click();
await page.waitForSelector(`.ms-lesson:has-text('${AT}')`);
check(true, "the lesson stands in the week of the class");
await picture("2-class-with-three-students");
// It goes again, so that Karim Mansour is free at that hour the next time this runs (a second lesson of his at the same hour is refused).
await page.locator(".ms-lesson", { hasText: AT }).click();
await dialog().getByRole("button", { name: "Delete" }).click();
await page.locator("dialog[open]").last().getByRole("button", { name: "Delete" }).click();
await page.waitForSelector(`.ms-lesson:has-text('${AT}')`, { state: "detached" });
check(true, "the lesson can be deleted again");

// 4. A whole school from Excel, with its preview
await open("/masters/excel");
const file = await page.evaluate(async () => {
  const answer = await fetch("/school-api/masters/excel/practice?language=he", { headers: { "X-Stand-In": sessionStorage.getItem("uav-school-stand-in") } });
  return [...new Uint8Array(await answer.arrayBuffer())];
});
const there = await page.evaluate(async () => (await (await fetch("/school-api/masters/years", { headers: { "X-Stand-In": "admin@haifa" } })).json()).some((y) => y.name === "2027-2028"));
await page.locator("input[type=file]").setInputFiles({ name: "practice-school.xlsx", mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", buffer: Buffer.from(file) });
await page.waitForSelector("text=Preview of practice-school.xlsx", { timeout: 120000 });
await picture("3-excel-preview");
check(await page.getByText("Every row can be saved.").isVisible(), "the preview of the invented school has no fault");
if (!there) {
  await page.getByRole("button", { name: "Save everything" }).click();
  await page.waitForSelector("text=/Saved: \\d+ new/", { timeout: 180000 });
  check(await page.getByText(/Saved: \d+ new/).isVisible(), "the whole school was saved in one go");
  await picture("4-excel-saved", false);
  await open("/masters/classes");
  await page.waitForSelector("main tbody tr");
  check((await page.locator("main tbody tr").filter({ hasText: "2027-2028" }).count()) === 20, "20 classes of 2027-2028 stand in the list");
} else check(!(await page.getByRole("heading", { name: "Please look: perhaps the same person twice" }).count()), "a second time, the same file makes nobody twice");

// 5. A teacher sees no list
await as("teacher@haifa");
await open("/masters");
check(await page.getByText("You do not have the right for this page.").isVisible(), "a teacher who opens the lists of the school is told that he has no right");
check(!(await page.locator('nav a[href="#/masters"]').count()), "a teacher has no way to them in the menu");

// 6. Hebrew on a phone
await as("admin@haifa", "he");
await page.setViewportSize({ width: 390, height: 844 });
await open("/masters");
await picture("5-umaster-hebrew-phone");
check((await page.evaluate(() => document.documentElement.scrollWidth)) <= 390, "the lists fit a phone in Hebrew");

// 7. An empty form marks every missing field in Hebrew, and a wrong e-mail is said in words (not the bubble of the browser, not a pattern)
const words = (part) => JSON.parse(readFileSync(join(repo, `frontend/src/school/${part}/texts/he.json`), "utf8"));
const he = { ...words("kit"), ...words("modules/masters") };
await open("/masters/years");
await page.getByRole("button", { name: he["masters.new"], exact: true }).click();
await dialog().getByRole("button", { name: he["kit.save"] }).click();
await page.waitForSelector("dialog[open] .uav-field__error");
check((await dialog().locator(".uav-field__error", { hasText: he["masters.missing"] }).count()) >= 3, "an empty form marks every missing field in Hebrew");
await picture("6-empty-form-hebrew-phone", false);
await dialog().getByRole("button", { name: he["kit.cancel"] }).click();
await open("/masters/students");
await page.getByRole("button", { name: he["masters.new"], exact: true }).click();
await dialog().getByLabel(he["masters.field.given_name"]).fill("Dana");
await dialog().getByLabel(he["masters.field.family_name"]).fill(`Mail-${run}`);
await dialog().getByLabel(he["masters.field.email"]).fill("dana@school");
await dialog().getByRole("button", { name: he["kit.save"] }).click();
await page.waitForSelector("dialog[open] .uav-field__error");
check(await dialog().getByText(he["masters.wrong.email"]).isVisible(), "a wrong e-mail is said in Hebrew words");
await picture("7-wrong-email-hebrew-phone", false);
await dialog().getByRole("button", { name: he["kit.cancel"] }).click();

check(!errors.length, `no mistake in the page${errors.length ? `: ${errors.join(" | ")}` : ""}`);
await browser.close();
console.log(failed ? `${failed} checks failed` : "PASS  the lists of the school do what they say");
process.exit(failed ? 1 : 0);
