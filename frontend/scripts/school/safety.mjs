/**
 * Module 14 in the browser, while `python -m school` runs: what the office of a school and UAvatar's admin DO on /safety, by clicks alone.
 * The office of Bergen: what is unusual, its lines, the search, the file, another number of days, the look, the yes, and the line of it in the log.
 * It really deletes the practice data that is over its time in the database of this session. `python -m school fresh` brings it back.
 *
 *   node scripts/school/safety.mjs                everything
 *   node scripts/school/safety.mjs C:\pictures    the same, with a picture of every step
 *   LOOK_ONLY=1 node scripts/school/safety.mjs    in an app that others use too: it saves no file, changes no number and deletes nothing
 */
import { mkdirSync, readFileSync } from "node:fs";
import { createServer } from "node:net";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const repo = join(dirname(fileURLToPath(import.meta.url)), "../../..");
const fromFile = () => {
  try { return Number(Buffer.from(readFileSync(join(repo, ".module")).filter((b) => b !== 0)).toString("latin1").match(/\d{1,2}/)?.[0] ?? 0); } catch { return 0; }
};
const BASE = process.env.BASE_URL ?? `http://127.0.0.1:${process.env.SCHOOL_PAGE ?? 5300 + Number(basename(repo).match(/^M(\d\d)/)?.[1] ?? fromFile())}/school.html`;
const [OUT = ""] = process.argv.slice(2);
if (OUT) mkdirSync(OUT, { recursive: true });

for (let said = false; ; said = true) { // one browser at a time on this PC, as scripts/verify-school.mjs does
  const door = createServer().unref();
  if (await new Promise((free) => door.once("error", () => free(false)).listen(5299, "127.0.0.1", () => free(true)))) break;
  if (!said) console.log("Another session is looking at its pages. Waiting ...");
  await new Promise((next) => setTimeout(next, 2000));
}

let failed = 0, steps = 0;
const step = async (page, name, work) => {
  steps++;
  try {
    await work();
    console.log(`ok    ${name}`);
  } catch (e) {
    failed++;
    console.log(`FAIL  ${name}: ${String(e.message ?? e).split("\n")[0]}`);
  }
  if (OUT) await page.screenshot({ path: join(OUT, `${String(steps).padStart(2, "0")}_${name.replace(/[^\w]+/g, "_")}.png`), fullPage: true });
};
const LOOK_ONLY = !!process.env.LOOK_ONLY;
const need = (yes, say) => { if (!yes) throw new Error(say); };

const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: process.env.CI ? ["--no-sandbox"] : [] });
const mistakes = [];
async function as(who, screen = { width: 1366, height: 768 }, language = "en") {
  const context = await browser.newContext({ viewport: screen, acceptDownloads: true, reducedMotion: "reduce" });
  await context.addInitScript(([l, w]) => { localStorage.setItem("uav-school-language", l); sessionStorage.setItem("uav-school-stand-in", w); }, [language, who]);
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  page.on("pageerror", (e) => mistakes.push(`${who}: ${e.message}`));
  page.on("console", (m) => m.type() === "error" && mistakes.push(`${who}: ${m.text()}`));
  return page;
}

const office = await as("admin@bergen");
await step(office, "office sees what is unusual", async () => {
  await office.goto(`${BASE}#/safety`);
  await office.getByText("7 wrong sign-ins on one day").waitFor();
  await office.getByText(/times a page was opened that is not for this person/).first().waitFor();
  await office.getByText(/Mostly harmless: somebody forgot it. Ask the person./).first().waitFor();
  need(!/GET \//.test(await office.locator("main").innerText()), "the office sees raw addresses");
  await office.getByText(/No line in between is missing or changed, and the newest line is there/).waitFor();
});
await step(office, "office sees the lines of it", async () => {
  await office.locator("li", { hasText: "wrong sign-ins" }).getByRole("button", { name: "Show these lines" }).click();
  await office.getByText("7 lines fit").waitFor();
  need((await office.locator(".sf-lines tbody tr").count()) === 7, "not seven lines");
});
await step(office, "office searches and saves the file", async () => {
  await office.getByRole("button", { name: "Show all" }).click();
  await office.getByLabel("Part of the platform").selectOption("masters");
  await office.getByRole("button", { name: "Search" }).click();
  await office.locator(".sf-lines tbody").getByText("Rights changed").first().waitFor();
  if (LOOK_ONLY) return; // the export itself writes a line into the log
  const [file] = await Promise.all([office.waitForEvent("download"), office.getByRole("button", { name: "Save as a file" }).click()]);
  need(/^audit-log-school-.*\.csv$/.test(file.suggestedFilename()), file.suggestedFilename());
  await office.getByText("The file was saved").waitFor();
});
await office.getByRole("tab", { name: "How long data stays" }).click();
if (!LOOK_ONLY) await step(office, "office changes a number of days", async () => {
  const rule = office.locator(".sf-rule", { hasText: "Who joined a lesson" });
  await rule.getByLabel("Days").fill("400");
  await rule.getByRole("button", { name: "Save" }).click();
  await office.getByText("Saved. Nothing was deleted.").waitFor();
  await rule.getByRole("button", { name: /Back to the proposal: 365 days/ }).click();
  await rule.getByRole("button", { name: /Back to the proposal/ }).waitFor({ state: "detached" });
});
await step(office, "office looks what would go", async () => {
  await office.getByRole("button", { name: "Look what would go" }).click();
  await office.getByText(/entries would go. Nothing is deleted yet/).waitFor();
  await office.locator("td", { hasText: "Lessons held" }).first().waitFor();
  await office.locator(".sf-people", { hasText: "Alon Practice" }).waitFor();
});
await step(office, "office is asked once more", async () => {
  await office.getByRole("button", { name: /Delete these/ }).click();
  await office.getByRole("dialog").getByText("This cannot be undone").waitFor();
  if (LOOK_ONLY) await office.getByRole("dialog").getByRole("button", { name: "Cancel" }).click();
});
if (!LOOK_ONLY) await step(office, "office says yes and it is gone", async () => {
  await office.getByRole("button", { name: "Yes, delete them" }).click();
  await office.getByText("It stands in the audit log.").waitFor();
  await office.getByRole("button", { name: "Look what would go" }).click();
  await office.getByText("Nothing is over its time.").waitFor();
});
if (!LOOK_ONLY) await step(office, "the log says so", async () => {
  await office.getByRole("tab", { name: "What happened" }).click();
  await office.locator(".sf-lines tbody").getByText("Old data deleted").first().waitFor();
});

for (const [language, whole, size] of [["he", "נבדק עכשיו", { width: 1366, height: 768 }], ["ar", "تم الفحص الآن", { width: 390, height: 844 }]]) {
  const page = await as("admin@haifa", size, language);
  await step(page, `the log in words, ${language}`, async () => {
    await page.goto(`${BASE}#/safety`);
    await page.getByText(whole).waitFor();
    await page.locator(".sf-lines tbody tr").first().waitFor();
    const said = await page.locator(".sf-lines tbody").innerText();
    const code = said.match(/\b(people|masters|safety|camera|student|report|session)[._ ][a-z_ ]+|\b(true|false|null)\b/);
    need(!code, `a code of the program: ${code?.[0]}`);
  });
}

const uavatar = await as("platform@uavatar");
await step(uavatar, "UAvatar sees its own log", async () => {
  await uavatar.goto(`${BASE}#/safety`);
  await uavatar.getByText(/wrong tries from one address/).waitFor();
  await uavatar.getByText(/What an avatar knows was changed/).first().waitFor();
  await uavatar.locator(".sf-lines tbody tr").first().waitFor();
  need(!/Ruth Halevi|Tamar|Karim|S-[0-9A-Z]{4}-/.test(await uavatar.locator("main").innerText()), "a person of a school stands in UAvatar's own log"); // licences name the school: they are UAvatar's own work
});
await step(uavatar, "UAvatar looks what would go", async () => {
  await uavatar.getByRole("tab", { name: "How long data stays" }).click();
  await uavatar.getByRole("button", { name: "Look what would go" }).click();
  await uavatar.locator("td", { hasText: "Tries to sign in" }).first().waitFor();
});

const student = await as("student1@haifa", { width: 390, height: 844 });
await step(student, "a student reads what we store", async () => {
  await student.goto(`${BASE}#/safety/map`);
  await student.getByRole("heading", { name: "What we store" }).waitFor();
  await student.getByText(/^Exactly: /).first().click();
  await student.locator(".sf-all[open] table").first().waitFor();
  need(!/core\.person|core\.role/.test(await student.locator("main").innerText()), "a student sees names of tables");
});
await step(student, "a student has no right to the log", async () => {
  await student.goto(`${BASE}#/safety`);
  await student.getByText("You do not have the right for this page.").waitFor();
});

for (const m of mistakes) (failed++, console.log(`FAIL  ${m}`));
await browser.close();
console.log(failed ? `${failed} of ${steps} steps failed` : `PASS  ${steps} steps`);
process.exit(failed ? 1 : 0);
