/**
 * What the one button of accessibility (module 8) DOES, tried in the installed Chrome while `python -m school` runs:
 * a student opens it on a class page, chooses 200 % text, high contrast, double time and simple mode: the page changes at once and the service keeps it;
 * on a second device it is there by itself; with it every main page still passes axe and nothing is wider than the screen; signing out wipes it;
 * the teacher sees it on "Help in my classes"; in a running class the captions come as the student set them, and the big screen has the button in a corner;
 * a slow, a broken and a missing answer of the service lose nothing and promise nothing; what one person chose never reaches the next one;
 * simple mode shows fewer things and simpler words on the start page, in the class and in a quiz; a quiz that runs gets the time chosen a moment ago.
 *
 *   node scripts/school/access.mjs [folder for pictures] [parts, for example 7,8]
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

const PARTS = (process.argv[3] ?? "").split(",").filter(Boolean).map(Number); // all of them without a choice
const part = (n) => !PARTS.length || PARTS.includes(n);
let failed = 0;
const check = (ok, what) => (console.log(`${ok ? "ok  " : "FAIL"}  ${what}`), ok || failed++);
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", ...(process.env.CI ? ["--no-sandbox"] : [])] });
const picture = async (page, name) => OUT && page.screenshot({ path: join(OUT, `${name}.png`), fullPage: true });
const LONG = 25_000; // a full PC is slow: that alone is no fault
const COMPUTER = { width: 1366, height: 768 }, PHONE = { width: 390, height: 844 };

async function open(who, path, { language = "en", viewport = COMPUTER, before } = {}) { // each context is a new device
  const context = await browser.newContext({ viewport, reducedMotion: "reduce", isMobile: viewport === PHONE, hasTouch: viewport === PHONE });
  await context.addInitScript(([l, n]) => {
    if (sessionStorage.getItem("uav-test-begun")) return; // only the first time: a reload keeps what the page did
    sessionStorage.setItem("uav-test-begun", "1");
    localStorage.setItem("uav-school-language", l);
    if (n) sessionStorage.setItem("uav-school-stand-in", n);
  }, [language, who]);
  context.setDefaultTimeout(90_000);
  const page = await context.newPage();
  await before?.(page);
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
/** Straight to the service, as if from another device. */
const other = (page, who, method, body) => ask(page, "/access/mine", method, body, who);
const until = (page, what, arg) => page.waitForFunction(what, arg, { timeout: LONG }).then(() => true, () => false);
const status = (page) => page.locator(".ac-kept").innerText();
/** He says a sentence until the student's page shows it: on a full PC the page may still be connecting when he says it the first time. What the caption is then. */
async function spoken(teacher, who, session, page) {
  const caption = page.locator(".cl-caption .ac-caption");
  for (let i = 0; i < 5; i++) {
    await ask(teacher, `/classroom/sessions/${session.id}/say`, "POST", { text: "Let us solve 2x + 3 = 11 together." }, who);
    if (await caption.waitFor({ timeout: 6000 }).then(() => true, () => false)) break;
  }
  return page.evaluate(() => {
    const c = document.querySelector(".cl-caption .ac-caption");
    return c && { look: c.className, hidden: c.getAttribute("aria-hidden"), sign: !!c.querySelector(".ac-caption__sign")?.getBoundingClientRect().width };
  });
}
const html = (page) => page.evaluate(() => ({ ...document.documentElement.dataset }));
async function axe(page, where) {
  await page.evaluate(AXE);
  const { violations } = await page.evaluate(() => window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] }));
  check(!violations.length, `${where}: no fault of WCAG 2.2 AA that axe finds${violations.length ? `: ${violations.map((v) => `${v.id} (${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(" | ")})`).join("; ")}` : ""}`);
  const wide = await page.evaluate((w) => document.documentElement.scrollWidth - w, page.viewportSize().width); // not innerWidth: a phone zooms out until a page that is too wide fits
  check(wide <= 0, `${where}: nothing wider than the screen (${wide} px)`);
  const over = await page.evaluate(() => [...document.querySelectorAll(".ks-menu a")].filter((a) => a.scrollWidth > a.clientWidth + 1).map((a) => a.textContent.trim()));
  check(!over.length, `${where}: every entry of the menu fits its place${over.length ? `: ${over.join(", ")}` : ""}`);
}

const STUDENT = "student7@haifa"; // he has no practice help, so the test begins plain

// 1. On a class page a student opens the one button and chooses: the page changes at once, the service keeps it.
if (part(1)) {
  const { page, context } = await open(STUDENT, "/classroom/lessons");
  await ask(page, "/access/mine", "DELETE");
  await page.reload();
  const button = page.locator(".ks-header .ac-button");
  await button.waitFor({ timeout: LONG }).catch(() => undefined);
  check(await button.isVisible(), "the button is in the header of a class page");
  await button.click();
  const dialog = page.getByRole("dialog", { name: "Accessibility" });
  check(await dialog.isVisible(), "it opens a dialog with its name");
  check(await page.evaluate(() => document.activeElement?.closest("dialog") !== null), "the focus is inside the dialog");
  await dialog.getByRole("radio", { name: "200%" }).first().check();
  check((await html(page)).textSize === "2", "200 % text: at once on the page");
  await dialog.getByRole("checkbox", { name: "High contrast" }).check();
  await dialog.getByRole("radio", { name: "20 minutes instead of 10" }).check();
  await dialog.getByRole("checkbox", { name: /Fewer things/ }).check();
  const now = await html(page);
  check(now.contrast === "" && now.moreTime === "2" && now.simple === "", `contrast, double time and simple mode on <html>: ${JSON.stringify(now)}`);
  check(await dialog.getByRole("checkbox", { name: "Easy words and big buttons" }).isVisible(), "simple mode: the panel speaks in simpler words at once");
  await page.locator(".ks-message").filter({ hasText: "Saved for you." }).waitFor({ timeout: LONG }).then(() => check(true, "the message after saving"), () => check(false, "the message after saving"));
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
if (part(2)) {
  const { page, context } = await open(STUDENT, "/");
  await page.waitForFunction(() => document.documentElement.dataset.textSize === "2", null, { timeout: LONG }).catch(() => undefined);
  const now = await html(page);
  check(now.textSize === "2" && now.contrast === "" && now.simple === "", `a second device gets his help from the service: ${JSON.stringify(now)}`);
  for (const path of ["/", "/access", "/classroom/lessons", "/languages"]) {
    await page.goto(`${BASE}#${path}`);
    await page.waitForFunction(() => !document.querySelector(".ks-busy"), null, { timeout: LONG }).catch(() => undefined);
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
  check(await page.evaluate(() => ![...Object.entries(localStorage), ...Object.entries(sessionStorage)].some(([k]) => k.startsWith("uav-school-access"))), "and no copy of it is left in the browser");
  await context.close();
}
if (part(2)) {
  const { page, context } = await open(STUDENT, "/access", { viewport: PHONE });
  await page.waitForFunction(() => document.documentElement.dataset.textSize === "2", null, { timeout: LONG }).catch(() => undefined);
  await page.locator(".ac-stage .ac-caption").waitFor({ timeout: LONG }).catch(() => undefined); // the preview is the widest part: measure when it is there
  check(await page.evaluate((w) => { const stage = document.querySelector(".ac-stage"); return !!stage && stage.getBoundingClientRect().right <= w; }, PHONE.width), "/access on a phone: the preview stays inside the screen");
  await axe(page, "/access on a phone with 200 % text");
  await picture(page, "3-phone-large");
  await page.locator(".ks-header .ac-button").click();
  const box = await page.locator("dialog[open]").boundingBox();
  check(box && box.x >= 0 && box.x + box.width <= PHONE.width, `the dialog on a phone with 200 % text stays inside the screen (${Math.round(box?.x)} to ${Math.round(box?.x + box?.width)} of ${PHONE.width})`);
  check(await page.locator("dialog[open] .ac-kept").isVisible() && await page.locator("dialog[open]").getByRole("button", { name: "Done" }).isVisible(), "whether it is kept, and Done, stand in sight without scrolling");
  await page.keyboard.press("Escape");
  await ask(page, "/access/mine", "DELETE");
  await context.close();
}

// 3. The teacher sees the help of his class; the office does not.
if (part(3)) {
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
if (part(3)) {
  const { page, context } = await open("admin@haifa", "/access/students");
  check(await page.getByText("You do not have the right for this page.").waitFor({ timeout: LONG }).then(() => true, () => false), "the office gets no right for the page");
  check(!(await page.locator(".ks-menu").innerText()).includes("Help in my classes"), "and no entry in the menu");
  await context.close();
}

// 4. A running class: the captions come as the student set them, the big screen has the button in a corner.
if (part(4)) {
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
  const caption = await spoken(teacher, "teacher@haifa", session, page);
  await picture(page, "6-student-caption");
  check(!!caption, "the student's page shows the caption through access.Captions");
  check(caption?.look.includes("ac-caption--yellow"), "in the colours he chose: yellow on black");
  check(caption?.hidden === "true", "a screen reader does not read it over the teacher, as he chose");
  check(caption?.sign, "with the sign that he speaks");
  for (const viewport of [COMPUTER, PHONE]) { // large words cover neither "AI teacher" nor the board
    const { page: big, context: c } = await open("student7@haifa", `/classroom/class/${session.id}`, { viewport });
    await other(big, "student7@haifa", "PATCH", { text_size: 2, captions: { size: 2 } });
    await ask(big, `/classroom/sessions/${session.id}/enter`, "POST");
    await big.reload();
    await big.locator(".cl-chip").nth(1).waitFor({ timeout: LONG });
    await until(big, () => document.documentElement.dataset.textSize === "2");
    const [ai, now, stage, words] = await Promise.all([big.locator(".cl-chip").nth(0).boundingBox(), big.locator(".cl-chip").nth(1).boundingBox(), big.locator(".cl-stage canvas").boundingBox(), big.locator(".cl-caption").boundingBox()]);
    const apart = (a, b) => a.x + a.width <= b.x + 1 || b.x + b.width <= a.x + 1 || a.y + a.height <= b.y + 1 || b.y + b.height <= a.y + 1;
    const where = `the class with 200 % text and captions, ${viewport.width} px`;
    check(apart(ai, now), `${where}: "AI teacher" is not covered by what he does`);
    check(apart(stage, words), `${where}: the caption stands under his picture, not on it`);
    await axe(big, where);
    await picture(big, `6-class-large-${viewport.width}`);
    await other(big, "student7@haifa", "DELETE");
    await c.close();
  }
  await ask(teacher, `/classroom/sessions/${session.id}/do`, "POST", { what: "end" }, "teacher@haifa");
  await context.close();
  await t.close();
}

// 5. Hebrew and Arabic: the dialog from right to left.
for (const language of part(5) ? ["he", "ar"] : []) {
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
if (part(6)) {
  const BIG = { width: 1920, height: 1080 };
  const { page, context } = await open("student1@cedar", "/", { viewport: BIG });
  await ask(page, "/access/mine", "DELETE");
  await page.reload();
  await page.locator(".ks-menu a", { hasText: "Accessibility" }).first().click();
  const panel = page.locator(".ac-panel");
  await panel.waitFor({ timeout: LONG });
  await panel.getByRole("radio", { name: "200%" }).first().check();
  await panel.getByRole("checkbox", { name: "High contrast" }).check();
  await page.locator(".ks-message").filter({ hasText: "Saved for you." }).waitFor({ timeout: LONG }).then(() => check(true, "show: saved for student1@cedar"), () => check(false, "show: saved for student1@cedar"));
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
  const caption = await spoken(teacher, "teacher@cedar", session, page);
  const now = await html(page);
  check(now.textSize === "2" && now.contrast === "", "show: the class of module 2 is at 200 % and in contrast for him");
  check(!!caption, "show: his class page has the captions");
  await axe(page, "show, 1920x1080: the class of module 2 with 200 % text and contrast");
  await picture(page, "8-show-class");
  await ask(teacher, `/classroom/sessions/${session.id}/do`, "POST", { what: "end" }, "teacher@cedar");
  await t.close();
  await context.close();

  for (const language of ["he", "ar"]) {
    const { page, context } = await open("student1@cedar", "/access", { language, viewport: BIG });
    await page.locator(".ac-stage .ac-caption").waitFor({ timeout: LONG }).catch(() => undefined);
    await axe(page, `show, 1920x1080, ${language}: /access`);
    await picture(page, `8-show-access-${language}`);
    await context.close();
  }
  {
    const { page, context } = await open("teacher@cedar", "/access/students", { viewport: BIG });
    await page.locator(".ks-table").waitFor({ timeout: LONG }).catch(() => undefined);
    const text = await page.locator(".ks-table").innerText().catch(() => "");
    check(text.includes("200%") && text.includes("On"), "show: teacher@cedar sees in 8A the help that student1 chose a minute ago");
    await axe(page, "show, 1920x1080: Help in my classes");
    await picture(page, "9-show-teacher");
    await ask(page, "/access/mine", "DELETE", undefined, "student1@cedar"); // the show begins plain again
    await context.close();
  }
}

// 7. The service is slow, gone, or has something new: nothing is lost, and "kept" is said only when it is true.
const MINE = "**/school-api/access/mine*";
if (part(7)) {
  const sent = [];
  const { page, context } = await open("student8@haifa", "/access", {
    before: async (page) => {
      page.on("request", (r) => r.url().includes("/access/mine") && r.method() === "PATCH" && sent.push(r.postDataJSON()));
      await page.route(MINE, async (route) => (route.request().method() === "GET" && (await new Promise((next) => setTimeout(next, 3000))), route.continue().catch(() => undefined)));
    },
  });
  await other(page, "student8@haifa", "DELETE");
  await other(page, "student8@haifa", "PATCH", { contrast: true }); // chosen on another device before
  await page.locator(".ac-panel").getByRole("radio", { name: "150%" }).first().check();
  check((await html(page)).textSize === "1.5", "a choice before the first answer of the service: on the page at once");
  check(!(await status(page)).includes("Kept"), `and it does not say that it is kept: "${await status(page)}"`);
  check(await until(page, () => document.querySelector(".ac-kept")?.textContent.includes("Kept with you")), "then the service has it, and only then the page says so");
  const now = await other(page, "student8@haifa", "GET");
  check(now.settings.text_size === 1.5 && now.settings.contrast, "the choice is kept, and the older one of the other device too");
  check(sent.length === 1 && JSON.stringify(sent[0]) === '{"text_size":1.5}', `only the change was sent: ${JSON.stringify(sent)}`);
  check((await html(page)).contrast === "", "the older choice reaches this page as well");

  await page.unroute(MINE);
  await page.route(MINE, (route) => route.abort());
  await page.locator(".ac-panel").getByRole("radio", { name: "20 minutes instead of 10" }).check();
  check(await until(page, () => document.querySelector(".ac-kept--waits")?.textContent.includes("Not saved yet")), "no line: it says that it is not saved yet");
  check((await html(page)).moreTime === "2", "and it works on the page all the same");
  await picture(page, "10-not-saved");
  await page.unroute(MINE);
  check(await until(page, () => document.querySelector(".ac-kept")?.textContent.includes("Kept with you")), "the line is back: it is saved by itself");
  check((await other(page, "student8@haifa", "GET")).settings.more_time === 2, "and the service has it");
  await context.close();
}
if (part(7)) {
  let tries = 0;
  const { page, context } = await open("student8@haifa", "/access", { before: (page) => page.route(MINE, (route) => (++tries <= 2 ? route.abort() : route.continue())) });
  check(await until(page, () => document.documentElement.dataset.textSize === "1.5"), `the first call failed: asked again by itself (${tries} tries), and his help is there`);
  // an older device changes one thing: what a newer one chose stays
  await other(page, "student8@haifa", "PATCH", { captions: { colour: "yellow" }, simple: true });
  await page.locator(".ac-panel").getByRole("checkbox", { name: "High contrast" }).uncheck();
  await until(page, () => document.querySelector(".ac-kept")?.textContent.includes("Kept"));
  const now = await other(page, "student8@haifa", "GET");
  check(now.settings.captions.colour === "yellow" && now.settings.simple && !now.settings.contrast, "an older page changes one thing: the newer choices of another device stay");
  for (const broken of ["{broken", '"x"', '{"of":"x","kept":{"text_size":"huge","captions":7},"change":[1],"used":"soon"}', "null"]) {
    await page.evaluate((b) => sessionStorage.setItem("uav-school-access", b), broken);
    await page.reload();
    check(await until(page, () => document.documentElement.dataset.textSize === "1.5" && document.querySelector(".ac-panel")), `a broken copy in the browser (${broken.slice(0, 12)}) harms nothing`);
  }
  await other(page, "student8@haifa", "DELETE");
  await context.close();
}

// 8. One computer, two people: chosen on the sign-in page it belongs to who signs in, and the next one starts plain.
if (part(8)) {
  const { page, context } = await open("", "/");
  await other(page, "student1@bergen", "DELETE");
  await other(page, "student2@bergen", "DELETE");
  await page.locator(".ks-header .ac-button").click();
  const dialog = page.locator("dialog[open]");
  await dialog.getByRole("radio", { name: "150%" }).first().check();
  check((await status(page)).includes("Sign in to keep it"), `the sign-in page says what happens with it: "${await status(page)}"`);
  await axe(page, "the sign-in page with the dialog");
  await dialog.getByRole("button", { name: "Done" }).click();
  const signIn = async (who) => {
    await page.evaluate((n) => sessionStorage.setItem("uav-school-stand-in", n), who);
    await page.goto(`${BASE}#/access`);
    await page.reload();
    await page.locator(".ks-menu").waitFor({ timeout: LONG });
  };
  await signIn("student1@bergen");
  check(await until(page, () => document.querySelector(".ac-kept")?.textContent.includes("Kept")), "he signs in: what he chose on the sign-in page is kept with him");
  check((await other(page, "student1@bergen", "GET")).settings.text_size === 1.5, "the service has it");
  await page.getByRole("button", { name: /Sign out/ }).click();
  await page.waitForSelector(".ks-app--plain");
  check(await until(page, () => !("textSize" in document.documentElement.dataset)), "he signs out: the sign-in page is plain");
  await signIn("student2@bergen");
  await page.waitForTimeout(700);
  check(!("textSize" in (await html(page))) && !(await other(page, "student2@bergen", "GET")).saved, "the next person starts plain, and nothing is written for her");
  // without signing out: the tab goes from one person to the other
  await other(page, "student2@bergen", "PATCH", { contrast: true });
  await signIn("student1@bergen");
  await until(page, () => document.documentElement.dataset.textSize === "1.5");
  const now = await html(page);
  check(now.textSize === "1.5" && !("contrast" in now), "from one person to the other in the same tab: each has only his own");
  await other(page, "student1@bergen", "DELETE");
  await other(page, "student2@bergen", "DELETE");
  await context.close();
}

// 9. Simple mode where a student is every day: fewer things and simpler words on the start page, in the class and in a quiz, in three languages.
if (part(9)) {
  const T = "teacher@haifa", S = "student8@haifa";
  const { page: teacher, context: t } = await open(T, "/classroom");
  const today = await ask(teacher, "/classroom/today"), group = today.classes.find((k) => k.name === "8A");
  const session = await ask(teacher, "/classroom/sessions", "POST", { class_id: group.id, lesson_id: today.lessons[0].id, avatar_id: today.avatars[0]?.id });
  await ask(teacher, `/classroom/sessions/${session.id}/do`, "POST", { what: "start" });
  const choices = await ask(teacher, "/learning/choices"), bank = await ask(teacher, "/learning/questions?language=en&state=approved");
  const quiz = await ask(teacher, "/learning/quizzes", "POST", { class_id: choices.classes.find((k) => k.id === group.id).id, title: "Simple mode, tried", place: "home", minutes: 10, question_ids: bank.slice(0, 3).map((q) => q.id) });
  await ask(teacher, `/learning/quizzes/${quiz.id}/do`, "POST", { what: "open" });
  const words = { en: ["Here is your day.", "Write your question", "I am done"], he: ["זה היום שלכם.", "כותבים שאלה", "סיימתי"], ar: ["هذا يومك.", "اكتب سؤالك", "انتهيت"] };
  const seen = (page) => page.evaluate(() => ({ words: document.querySelector("#content").innerText.split(/\s+/).length, menu: document.querySelectorAll(".ks-menu a").length }));
  for (const language of ["en", "he", "ar"]) {
    const { page, context } = await open(S, "/", { language });
    await ask(page, `/classroom/sessions/${session.id}/enter`, "POST");
    await ask(page, `/learning/quizzes/${quiz.id}/start`, "POST");
    for (const [i, path] of ["/", `/classroom/class/${session.id}`, `/learning/play/${quiz.id}`].entries()) {
      const count = [];
      for (const simple of [false, true]) {
        await other(page, S, "PATCH", { simple });
        await page.goto(`${BASE}#${path}`);
        await page.reload();
        await page.locator("main h1").waitFor({ timeout: LONG });
        await until(page, (on) => !document.querySelector(".ks-busy") && "simple" in document.documentElement.dataset === on, simple);
        await page.waitForTimeout(500);
        count.push(await seen(page));
        if (simple) {
          const text = await page.locator("#content").innerText();
          check(text.includes(words[language][i]), `${language} ${["start page", "class", "quiz"][i]}: simpler words ("${words[language][i]}")`);
          await axe(page, `${language} ${["start page", "class", "quiz"][i]} in simple mode`);
          await picture(page, `11-simple-${["start", "class", "quiz"][i]}-${language}`);
        }
      }
      check(count[1].menu < count[0].menu && count[1].words < count[0].words, `${language} ${["start page", "class", "quiz"][i]}: fewer things: ${count[0].menu} entries and ${count[0].words} words become ${count[1].menu} and ${count[1].words}`);
    }
    if (language === "en") {
      const more = page.locator(".ks-menu__more");
      await more.focus();
      await page.keyboard.press("Enter");
      check((await more.getAttribute("aria-expanded")) === "true" && (await page.locator(".ks-menu a", { hasText: "Languages" }).isVisible()), "the rest of the menu is one click away, also with the keyboard");
    }
    await other(page, S, "DELETE");
    await context.close();
  }

  // 10. More time in a quiz that runs already: chosen with the one button, the clock follows at once.
  const { page, context } = await open(S, `/learning/play/${quiz.id}`, {
    before: (page) => page.addInitScript(() => { // a voice of this device that makes no sound: only the speed it is asked for counts
      const voice = { localService: true, lang: "en-US", name: "test" };
      window.said = [];
      window.SpeechSynthesisUtterance = class { constructor(text) { Object.assign(this, { text, rate: 1 }); } };
      Object.defineProperty(window, "speechSynthesis", { value: { getVoices: () => [voice], addEventListener() {}, removeEventListener() {}, cancel() {}, speak: (u) => window.said.push(u.rate) } });
    }),
  });
  const clock = page.locator(".ln-time");
  await clock.waitFor({ timeout: LONG });
  check(/^(9|10) minutes left/.test(await clock.innerText()), `a quiz of 10 minutes: "${await clock.innerText()}"`);
  await page.locator(".ks-header .ac-button").click();
  const dialog = page.locator("dialog[open]");
  await dialog.getByRole("radio", { name: "20 minutes instead of 10" }).check();
  check(await until(page, () => /^(19|20) minutes left/.test(document.querySelector(".ln-time")?.innerText ?? "")), `double time while it runs: "${await clock.innerText()}"`);
  await dialog.getByRole("radio", { name: "No time limit" }).check();
  check(await until(page, () => /no time limit/.test(document.querySelector(".ln-time")?.innerText ?? "")), `no limit while it runs: "${await clock.innerText()}"`);
  await dialog.getByRole("radio", { name: "Much slower" }).check();
  await picture(page, "12-quiz-no-limit");
  await dialog.getByRole("button", { name: "Done" }).click();
  await page.getByRole("button", { name: "Read aloud" }).click();
  check((await page.evaluate(() => window.said.join())) === "0.7", "slow reading aloud: the question is read at 0.7 of the speed");
  await page.goto(`${BASE}#/learning/mine`);
  check(await page.locator(".ln-quiz", { hasText: "Simple mode, tried" }).getByText("no time limit for you").waitFor({ timeout: LONG }).then(() => true, () => false), "the list of his quizzes says it too");
  await other(page, S, "DELETE");
  await context.close();
  await ask(teacher, `/learning/quizzes/${quiz.id}/do`, "POST", { what: "close" });
  await ask(teacher, `/classroom/sessions/${session.id}/do`, "POST", { what: "end" });
  await t.close();
}

await browser.close();
console.log(failed ? `${failed} faults` : PARTS.length ? `no fault in the parts ${PARTS}` : "PASS  the one button works on every kind of page, and its help stays with the person");
process.exit(failed ? 1 : 0);
