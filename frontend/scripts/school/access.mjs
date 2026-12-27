/**
 * What the one button of accessibility (module 8) DOES, tried in the installed Chrome while `python -m school` runs:
 * a student opens it on a class page, chooses 200 % text, high contrast, double time and simple mode: the page changes at once and the service keeps it;
 * on a second device it is there by itself; with it every main page still passes axe and nothing is wider than the screen; signing out wipes it;
 * the teacher sees it on "Help in my classes"; in a running class the captions come as the student set them, and the big screen has the button in a corner.
 *
 *   node scripts/school/access.mjs [folder for pictures]
 */
import { mkdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { createServer } from "node:net";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const here = dirname(fileURLToPath(import.meta.url)), repo = join(here, "../../..");
const AXE = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");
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
const check = (ok, what) => (console.log(`${ok ? "ok  " : "FAIL"}  ${what}`), ok || failed++);
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: process.env.CI ? ["--no-sandbox"] : [] });
const picture = async (page, name) => OUT && page.screenshot({ path: join(OUT, `${name}.png`), fullPage: true });
const COMPUTER = { width: 1366, height: 768 }, PHONE = { width: 390, height: 844 };

async function open(who, path, { language = "en", viewport = COMPUTER, fresh = true } = {}) {
  const context = await browser.newContext({ viewport, reducedMotion: "reduce", isMobile: viewport === PHONE, hasTouch: viewport === PHONE });
  await context.addInitScript(([l, n, f]) => {
    if (sessionStorage.getItem("uav-test-begun")) return; // only the first time: a reload keeps what the page did
    sessionStorage.setItem("uav-test-begun", "1");
    localStorage.setItem("uav-school-language", l);
    if (f) localStorage.removeItem("uav-school-access"); // a new device
    sessionStorage.setItem("uav-school-stand-in", n);
  }, [language, who, fresh]);
  const page = await context.newPage();
  page.on("pageerror", (e) => check(false, `no mistake in the page: ${e.message}`));
  await page.goto(`${BASE}#${path}`);
  await page.waitForSelector(".ks-header, main");
  return { page, context };
}
const ask = (page, path, method = "GET", body, who) =>
  page.evaluate(async ([path, method, body, who]) => {
    const r = await fetch(`/school-api${path}`, { method, headers: { "X-Stand-In": who || sessionStorage.getItem("uav-school-stand-in"), ...(body && { "Content-Type": "application/json" }) }, body: body && JSON.stringify(body) });
    return r.status === 204 ? null : r.json();
  }, [path, method, body, who]);
const html = (page) => page.evaluate(() => ({ ...document.documentElement.dataset }));
async function axe(page, where) {
  await page.evaluate(AXE);
  const { violations } = await page.evaluate(() => window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] }));
  check(!violations.length, `${where}: no fault of WCAG 2.2 AA that axe finds${violations.length ? `: ${violations.map((v) => `${v.id} (${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(" | ")})`).join("; ")}` : ""}`);
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  check(wide <= 0, `${where}: nothing wider than the screen (${wide} px)`);
  const over = await page.evaluate(() => [...document.querySelectorAll(".ks-menu a")].filter((a) => a.scrollWidth > a.clientWidth + 1).map((a) => a.textContent.trim()));
  check(!over.length, `${where}: every entry of the menu fits its place${over.length ? `: ${over.join(", ")}` : ""}`);
}

const STUDENT = "student7@haifa"; // he has no practice help, so the test begins plain

// 1. On a class page a student opens the one button and chooses: the page changes at once, the service keeps it.
{
  const { page, context } = await open(STUDENT, "/classroom/lessons");
  await ask(page, "/access/mine", "DELETE");
  await page.reload();
  const button = page.locator(".ks-header .ac-button");
  await button.waitFor({ timeout: 8000 }).catch(() => undefined);
  check(await button.isVisible(), "the button is in the header of a class page");
  await button.click();
  const dialog = page.getByRole("dialog", { name: "Accessibility" });
  check(await dialog.isVisible(), "it opens a dialog with its name");
  check(await page.evaluate(() => document.activeElement?.closest("dialog") !== null), "the focus is inside the dialog");
  await dialog.getByRole("radio", { name: "200%" }).first().check();
  check((await html(page)).textSize === "2", "200 % text: at once on the page");
  await dialog.getByRole("checkbox", { name: "High contrast" }).check();
  await dialog.getByRole("radio", { name: "Double" }).check();
  await dialog.getByRole("checkbox", { name: /Fewer things/ }).check();
  const now = await html(page);
  check(now.contrast === "" && now.moreTime === "2" && now.simple === "", `contrast, double time and simple mode on <html>: ${JSON.stringify(now)}`);
  check(await dialog.getByRole("checkbox", { name: "Easy words and big buttons" }).isVisible(), "simple mode: the panel speaks in simpler words at once");
  await page.locator(".ks-message").filter({ hasText: "Saved for you." }).waitFor({ timeout: 5000 }).then(() => check(true, "the message after saving"), () => check(false, "the message after saving"));
  await picture(page, "1-dialog-chosen");
  await dialog.getByRole("button", { name: "Done" }).click();
  check(!(await dialog.isVisible()), "Done closes it");
  check(await page.evaluate(() => document.activeElement?.classList.contains("ac-button")), "the focus is back on the button");
  const kept = await ask(page, "/access/mine");
  check(kept.saved && kept.settings.text_size === 2 && kept.settings.contrast && kept.settings.more_time === 2 && kept.settings.simple, "the service keeps it for him");
  await page.keyboard.press("Enter");
  check(await dialog.isVisible(), "the keyboard alone opens it again (Enter on the button)");
  await page.keyboard.press("Escape");
  check(!(await dialog.isVisible()), "Esc closes it");
  await context.close();
}

// 2. Another device: the same help by itself, and every main page still passes axe with it, also on a phone.
{
  const { page, context } = await open(STUDENT, "/");
  await page.waitForFunction(() => document.documentElement.dataset.textSize === "2", null, { timeout: 5000 }).catch(() => undefined);
  const now = await html(page);
  check(now.textSize === "2" && now.contrast === "" && now.simple === "", `a second device gets his help from the service: ${JSON.stringify(now)}`);
  for (const path of ["/", "/access", "/classroom/lessons", "/languages"]) {
    await page.goto(`${BASE}#${path}`);
    await page.waitForFunction(() => !document.querySelector(".ks-busy"), null, { timeout: 8000 }).catch(() => undefined);
    await axe(page, `${path} with 200 % text, contrast and simple mode`);
    await picture(page, `2-large${path.replace(/\W+/g, "-")}`);
  }
  await page.reload();
  check((await html(page)).textSize === "2", "a reload keeps it");
  // signing out: the next person on this computer starts plain
  await page.getByRole("button", { name: /Sign out/ }).click();
  await page.waitForSelector(".ks-app--plain");
  await page.waitForTimeout(300);
  check(!("textSize" in (await html(page))), "signed out: his help is wiped from this computer");
  check(await page.evaluate(() => localStorage.getItem("uav-school-access") === null), "and no copy of it is left in the browser");
  await context.close();
}
{
  const { page, context } = await open(STUDENT, "/access", { viewport: PHONE });
  await page.waitForFunction(() => document.documentElement.dataset.textSize === "2", null, { timeout: 5000 }).catch(() => undefined);
  await page.locator(".ac-stage .ac-caption").waitFor({ timeout: 8000 }).catch(() => undefined); // the preview is the widest part: measure when it is there
  check(await page.evaluate(() => { const stage = document.querySelector(".ac-stage"); return !!stage && stage.getBoundingClientRect().right <= window.innerWidth; }), "/access on a phone: the preview stays inside the screen");
  await axe(page, "/access on a phone with 200 % text");
  await picture(page, "3-phone-large");
  await ask(page, "/access/mine", "DELETE");
  await context.close();
}

// 3. The teacher sees the help of his class; the office does not.
{
  const { page, context } = await open("teacher@haifa", "/access/students");
  await page.locator(".ks-table").waitFor();
  const text = await page.locator(".ks-table").innerText();
  check(text.includes("Yusuf") && text.includes("Ariel") && text.includes("Maya"), "the practice students of 8A are there");
  check(text.includes("20 minutes instead of 10 minutes") && text.includes("150%"), "in words: double time, 150 % captions");
  await page.getByLabel("Class").selectOption({ label: "8B · 4 students" });
  await page.locator(".ks-table").filter({ hasText: "Shira" }).waitFor();
  check(/Shira\s+200%[^\n]*read aloud\s+150%\s+On\s+No time limit/.test(await page.locator(".ks-table").innerText()), "8B: Shira, in her own row: 200 % captions read aloud, 150 % text, contrast, no time limit");
  await picture(page, "4-teacher");
  await context.close();
}
{
  const { page, context } = await open("admin@haifa", "/access/students");
  check(await page.getByText("You do not have the right for this page.").waitFor({ timeout: 8000 }).then(() => true, () => false), "the office gets no right for the page");
  check(!(await page.locator(".ks-menu").innerText()).includes("Help in my classes"), "and no entry in the menu");
  await context.close();
}

// 4. A running class: the captions come as the student set them, the big screen has the button in a corner.
{
  const { page: teacher, context: t } = await open("teacher@haifa", "/classroom");
  const today = await ask(teacher, "/classroom/today");
  const group = today.classes.find((k) => k.name === "8A");
  const session = await ask(teacher, "/classroom/sessions", "POST", { class_id: group.id, lesson_id: today.lessons[0].id, avatar_id: today.avatars[0]?.id });
  await ask(teacher, `/classroom/sessions/${session.id}/do`, "POST", { what: "start" });
  await teacher.goto(`${BASE}#/classroom/screen/${session.id}`);
  await teacher.locator(".cl-stage canvas").waitFor();
  check(await teacher.locator(".ac-button--floating").isVisible(), "the big screen has the button in a corner");
  await picture(teacher, "5-big-screen");
  const { page, context } = await open("student3@haifa", `/classroom/class/${session.id}`); // practice: yellow captions, 150 %
  await ask(page, `/classroom/sessions/${session.id}/enter`, "POST");
  await page.reload();
  await page.locator(".cl-stage").waitFor();
  await ask(teacher, `/classroom/sessions/${session.id}/say`, "POST", { text: "Let us solve 2x + 3 = 11 together." }, "teacher@haifa");
  const caption = page.locator(".cl-caption .ac-caption");
  await caption.waitFor({ timeout: 8000 }).then(() => undefined, () => undefined);
  check(await caption.isVisible(), "the student's page shows the caption through access.Captions");
  check((await caption.getAttribute("class"))?.includes("ac-caption--yellow"), "in the colours he chose: yellow on black");
  check((await caption.getAttribute("aria-hidden")) === "true", "a screen reader does not read it over the teacher, as he chose");
  check(await caption.locator(".ac-caption__sign").isVisible(), "with the sign that he speaks");
  await picture(page, "6-student-caption");
  await ask(teacher, `/classroom/sessions/${session.id}/do`, "POST", { what: "end" }, "teacher@haifa");
  await context.close();
  await t.close();
}

// 5. Hebrew and Arabic: the dialog from right to left.
for (const language of ["he", "ar"]) {
  const { page, context } = await open("student1@haifa", "/classroom/lessons", { language, viewport: language === "ar" ? PHONE : COMPUTER });
  await page.locator(".ks-header .ac-button").click();
  const dialog = page.getByRole("dialog");
  check(await dialog.isVisible(), `${language}: the dialog opens`);
  await axe(page, `${language}: the dialog`);
  await picture(page, `7-dialog-${language}`);
  await context.close();
}

// 6. The show, in Cedar Hill on a large screen: student1@cedar opens Accessibility in the menu, takes 200 % and high contrast,
//    and the class of module 2 has it at once: large, in contrast, with his captions. Then /access in Hebrew and Arabic, and what teacher@cedar sees.
{
  const BIG = { width: 1920, height: 1080 };
  const { page, context } = await open("student1@cedar", "/", { viewport: BIG });
  await ask(page, "/access/mine", "DELETE");
  await page.reload();
  await page.locator(".ks-menu a", { hasText: "Accessibility" }).first().click();
  const panel = page.locator(".ac-panel");
  await panel.waitFor({ timeout: 8000 });
  await panel.getByRole("radio", { name: "200%" }).first().check();
  await panel.getByRole("checkbox", { name: "High contrast" }).check();
  await page.locator(".ks-message").filter({ hasText: "Saved for you." }).waitFor({ timeout: 5000 }).then(() => check(true, "show: saved for student1@cedar"), () => check(false, "show: saved for student1@cedar"));
  await axe(page, "show, 1920x1080: /access with 200 % text and contrast");
  await picture(page, "8-show-access-en");

  const { page: teacher, context: t } = await open("teacher@cedar", "/classroom", { viewport: BIG });
  const today = await ask(teacher, "/classroom/today");
  const group = today.classes.find((k) => k.name === "8A");
  const session = await ask(teacher, "/classroom/sessions", "POST", { class_id: group.id, lesson_id: today.lessons[0].id, avatar_id: today.avatars[0]?.id });
  await ask(teacher, `/classroom/sessions/${session.id}/do`, "POST", { what: "start" });
  await page.goto(`${BASE}#/classroom/class/${session.id}`);
  await ask(page, `/classroom/sessions/${session.id}/enter`, "POST");
  await page.reload();
  await page.locator(".cl-stage").waitFor();
  await ask(teacher, `/classroom/sessions/${session.id}/say`, "POST", { text: "Let us solve 2x + 3 = 11 together." }, "teacher@cedar");
  const caption = page.locator(".cl-caption .ac-caption");
  await caption.waitFor({ timeout: 8000 }).then(() => undefined, () => undefined);
  const now = await html(page);
  check(now.textSize === "2" && now.contrast === "", "show: the class of module 2 is at 200 % and in contrast for him");
  check(await caption.isVisible(), "show: his class page has the captions");
  await axe(page, "show, 1920x1080: the class of module 2 with 200 % text and contrast");
  await picture(page, "8-show-class");
  await ask(teacher, `/classroom/sessions/${session.id}/do`, "POST", { what: "end" }, "teacher@cedar");
  await t.close();
  await context.close();

  for (const language of ["he", "ar"]) {
    const { page, context } = await open("student1@cedar", "/access", { language, viewport: BIG });
    await page.locator(".ac-stage .ac-caption").waitFor({ timeout: 8000 }).catch(() => undefined);
    await axe(page, `show, 1920x1080, ${language}: /access`);
    await picture(page, `8-show-access-${language}`);
    await context.close();
  }
  {
    const { page, context } = await open("teacher@cedar", "/access/students", { viewport: BIG });
    await page.locator(".ks-table").waitFor({ timeout: 8000 }).catch(() => undefined);
    const text = await page.locator(".ks-table").innerText().catch(() => "");
    check(text.includes("200%") && text.includes("On"), "show: teacher@cedar sees in 8A the help that student1 chose a minute ago");
    await axe(page, "show, 1920x1080: Help in my classes");
    await picture(page, "9-show-teacher");
    await ask(page, "/access/mine", "DELETE", undefined, "student1@cedar"); // the show begins plain again
    await context.close();
  }
}

await browser.close();
console.log(failed ? `${failed} faults` : "PASS  the one button works on every kind of page, and its help stays with the person");
process.exit(failed ? 1 : 0);
