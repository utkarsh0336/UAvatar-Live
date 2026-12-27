/**
 * What the studio DOES, in the installed Chrome, while `python -m school` runs with module 1's service behind it (STUDIO_TRAINER):
 * a teacher makes a practice avatar from pictures, hears it, sees it ready, another person never sees it, and it is deleted with all its files.
 *
 *   node scripts/school/studio.mjs [folder for pictures]
 *
 * TRAINER_URL (for example http://127.0.0.1:8788) lets it ask module 1 itself at the end whether anything of the avatar is left.
 */
import { mkdirSync, readFileSync } from "node:fs";
import { createServer } from "node:net";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const here = dirname(fileURLToPath(import.meta.url)), top = join(here, "../../..");
const fromFile = () => {
  try { return Number(Buffer.from(readFileSync(join(top, ".module")).filter((b) => b !== 0)).toString("latin1").match(/\d{1,2}/)?.[0] ?? 0); } catch { return 0; }
};
const number = Number(basename(top).match(/^M(\d\d)/)?.[1] ?? fromFile());
const BASE = process.env.BASE_URL ?? `http://127.0.0.1:${process.env.SCHOOL_PAGE ?? 5300 + number}/school.html`;
const OUT = process.argv[2] ?? "";
if (OUT) mkdirSync(OUT, { recursive: true });
const NAME = `Ms Noa ${Date.now() % 1000}`;

for (let said = false; ; said = true) { // one browser at a time on this PC, as verify-school.mjs
  const door = createServer().unref();
  if (await new Promise((free) => door.once("error", () => free(false)).listen(5299, "127.0.0.1", () => free(true)))) break;
  if (!said) console.log("Another session is looking at its pages. Waiting ...");
  await new Promise((next) => setTimeout(next, 2000));
}

let failed = 0;
const ok = (what, yes) => (console.log(`${yes ? "ok  " : "FAIL"}  ${what}`), yes || failed++);
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true });
const open = async (who, language = "en", viewport = { width: 1366, height: 768 }) => {
  const context = await browser.newContext({ viewport, reducedMotion: "reduce", isMobile: viewport.width < 500, hasTouch: viewport.width < 500 });
  await context.addInitScript(([w, l]) => (sessionStorage.setItem("uav-school-stand-in", w), localStorage.setItem("uav-school-language", l)), [who, language]);
  const page = await context.newPage();
  page.errors = [];
  page.on("pageerror", (e) => page.errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && !/status of 4\d\d/.test(m.text()) && page.errors.push(m.text()));
  return page;
};
const shot = async (page, name) => OUT && (await page.screenshot({ path: join(OUT, `${name}.png`), fullPage: true }));
const go = async (page, path) => (await page.goto(`${BASE}#${path}`), await page.waitForFunction(() => document.querySelector("main") && !document.querySelector(".ks-busy"), null, { timeout: 15000 }));

try {
  const page = await open("teacher@haifa");
  await go(page, "/studio");
  await shot(page, "1-list-empty-en");
  await page.getByRole("link", { name: "New avatar" }).first().click();
  await page.locator("main").getByLabel("Name").fill(NAME);
  await page.locator("main").getByLabel("Language", { exact: true }).selectOption("he");
  await shot(page, "2-new-en");
  await page.getByRole("button", { name: "Create the avatar" }).click();
  ok("without the yes for an adult nothing is made", await page.locator("main").getByLabel("Name").isVisible());
  await page.getByText("The person in the pictures is an adult.").click();
  await page.getByRole("button", { name: "Create the avatar" }).click();
  await page.waitForURL(/#\/studio\/avatar\//, { timeout: 15000 });
  const id = page.url().split("/").pop();
  ok("a draft with its own page", await page.getByRole("heading", { name: NAME }).waitFor({ timeout: 15000 }).then(() => true, () => false));
  await page.getByRole("button", { name: "Use practice pictures" }).click();
  await page.waitForFunction(() => document.querySelectorAll(".sd-photos li").length >= 8, null, { timeout: 60000 });
  await page.waitForTimeout(800);
  ok("eight pictures, each checked", (await page.locator(".sd-photos li[data-state=good]").count()) === 8);
  await shot(page, "3-pictures-en");
  await page.getByRole("button", { name: "Check and make four voices" }).click();
  await page.getByRole("heading", { name: "Choose the voice" }).waitFor({ timeout: 180000 });
  ok("four voices to choose from", (await page.locator(".sd-voices .sd-choice").count()) === 4);
  ok("the voices say that they are English for now", await page.getByText("The voices speak English for now").isVisible());
  await page.waitForFunction(() => [...document.querySelectorAll(".sd-voices audio")].every((a) => a.src.startsWith("blob:")), null, { timeout: 20000 });
  const speedSet = await page.evaluate(async () => {
    const range = document.querySelector("#sd-speed");
    const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
    set.call(range, "0.8");
    range.dispatchEvent(new Event("input", { bubbles: true }));
    await new Promise((r) => setTimeout(r, 200));
    const audio = document.querySelector(".sd-voices audio");
    await new Promise((r) => (audio.readyState >= 1 ? r() : audio.addEventListener("loadedmetadata", r, { once: true })));
    return { rate: audio.playbackRate, seconds: audio.duration };
  });
  ok(`a voice can be heard (${speedSet.seconds.toFixed(1)} s), at the speed chosen (${speedSet.rate})`, speedSet.seconds > 0.2 && Math.abs(speedSet.rate - 0.8) < 0.01);
  await shot(page, "4-voice-en");
  await page.locator(".sd-voices .sd-choice").nth(1).click();
  await page.getByRole("button", { name: "This is the voice" }).click();
  await page.getByRole("button", { name: "Start the practice training" }).waitFor({ timeout: 20000 });
  await shot(page, "5-training-choice-en");
  await page.getByRole("button", { name: "Ask for a real training" }).click();
  await page.getByText("Waiting for UAvatar's yes").first().waitFor({ timeout: 15000 });
  const owner = await open("platform@uavatar");
  await go(owner, "/studio/queue");
  const asked = owner.locator(".ks-card, section", { hasText: NAME }).first();
  await owner.waitForFunction(() => [...document.querySelectorAll(".sd-gallery img")].length >= 8, null, { timeout: 30000 }).catch(() => undefined);
  ok("UAvatar's admin sees every picture of the request", (await asked.locator(".sd-gallery img").count()) === 8);
  const yes = asked.getByRole("button", { name: "Yes", exact: true });
  ok("no yes before the admin looked", await yes.isDisabled());
  await shot(owner, "5a-queue-en");
  await asked.getByText("I looked at every picture.").click();
  await yes.click();
  await owner.waitForFunction((n) => !document.body.innerText.includes(n) || document.querySelectorAll(".sd-gallery").length === 0, NAME, { timeout: 15000 }).catch(() => undefined);
  await owner.context().close();
  await page.reload();
  await page.getByText("UAvatar said yes after looking at the pictures.").waitFor({ timeout: 15000 }).then(() => ok("the maker reads what the yes really means", true), () => ok("the maker reads what the yes really means", false));
  await page.getByRole("button", { name: "Start the practice training" }).click();
  await page.getByText("The avatar is being trained").waitFor({ timeout: 20000 });
  await shot(page, "6-training-en");
  await page.getByRole("heading", { name: "Look and listen", exact: true }).waitFor({ timeout: 240000 });
  await page.waitForTimeout(1500);
  await shot(page, "7-look-en");
  await page.getByRole("button", { name: "It is good: approve" }).click();
  await page.getByRole("heading", { name: "Your avatar is ready" }).waitFor({ timeout: 30000 });
  await page.waitForFunction(() => document.querySelectorAll(".sd-clip video").length > 0 && [...document.querySelectorAll(".sd-clip video")].every((v) => v.readyState >= 2), null, { timeout: 30000 }).catch(() => undefined);
  ok("ready: its movements play", await page.evaluate(() => [...document.querySelectorAll(".sd-clip video")].filter((v) => v.readyState >= 2).length >= 4));
  ok("ready: it can be heard", await page.evaluate(() => document.querySelector(".sd-hear audio")?.src.startsWith("blob:")));
  ok("no lessons until the knowledge admin attaches some", await page.getByText("No lessons yet").isVisible());
  await shot(page, "8-ready-en");
  await go(page, "/studio");
  ok("in the list, ready", await page.locator(".sd-card", { hasText: NAME }).getByText("Ready").isVisible());
  await shot(page, "9-list-en");

  for (const who of ["teacher2@haifa", "admin@haifa", "teacher@bergen"]) {
    const other = await open(who);
    await go(other, "/studio");
    ok(`${who} does not see it in the list`, !(await other.getByText(NAME).count()));
    await go(other, `/studio/avatar/${id}`);
    ok(`${who} cannot open it`, await other.getByText("This avatar does not exist.").isVisible());
    if (who === "teacher2@haifa") await shot(other, "10-another-teacher-en");
    await other.context().close();
  }
  const student = await open("student1@haifa");
  await go(student, `/studio`);
  ok("a student has no studio", await student.getByText("You do not have the right for this page.").isVisible());
  await student.context().close();

  for (const language of ["he", "ar"]) {
    for (const [screen, viewport] of [["computer", { width: 1366, height: 768 }], ["phone", { width: 390, height: 844 }]]) {
      const there = await open("teacher@haifa", language, viewport);
      await go(there, `/studio/avatar/${id}`);
      await there.waitForTimeout(1200);
      ok(`${language} ${screen}: from right to left, nothing wider than the screen`, await there.evaluate((w) => document.documentElement.dir === "rtl" && document.documentElement.scrollWidth <= w, viewport.width));
      await shot(there, `11-ready-${language}-${screen}`);
      await go(there, "/studio");
      await shot(there, `12-list-${language}-${screen}`);
      await go(there, "/studio/new");
      await shot(there, `13-new-${language}-${screen}`);
      ok(`${language} ${screen}: no mistake in the console`, !there.errors.length || console.log(there.errors));
      await there.context().close();
    }
  }
  const phone = await open("teacher@haifa", "en", { width: 390, height: 844 });
  await go(phone, `/studio/avatar/${id}`);
  await phone.waitForTimeout(1200);
  ok("en phone: nothing wider than the screen", await phone.evaluate(() => document.documentElement.scrollWidth <= 390));
  await shot(phone, "14-ready-en-phone");
  await phone.context().close();

  await go(page, `/studio/avatar/${id}`);
  await page.getByRole("button", { name: "Delete with all files" }).click();
  await page.getByLabel(`Type the name: ${NAME}`).fill("Someone else");
  await page.getByRole("button", { name: "Delete everything" }).click();
  ok("a wrong name deletes nothing", await page.getByText("This is not the name of the avatar").waitFor({ timeout: 10000 }).then(() => true, () => false));
  await page.getByLabel(`Type the name: ${NAME}`).fill(NAME);
  await shot(page, "15-delete-en");
  await page.getByRole("button", { name: "Delete everything" }).click();
  await page.waitForURL(/#\/studio$/, { timeout: 20000 });
  await page.waitForTimeout(800);
  ok("deleted: gone from the list", !(await page.getByText(NAME).count()));
  if (process.env.TRAINER_URL) {
    const left = (await (await fetch(`${process.env.TRAINER_URL}/avatars`)).json()).filter((a) => a.name === NAME);
    ok("deleted: module 1 has nothing of it any more", left.length === 0);
  }
  if (process.env.TRAINER_DATA) { // every file of module 1, also its index, while the service still runs
    const { readdirSync, statSync } = await import("node:fs");
    const files = (readdirSync(process.env.TRAINER_DATA, { recursive: true }) ?? []).map((f) => join(process.env.TRAINER_DATA, String(f))).filter((f) => statSync(f, { throwIfNoEntry: false })?.isFile());
    const found = files.filter((f) => readFileSync(f).toString("latin1").toLowerCase().includes(NAME.toLowerCase()));
    ok(`deleted: the name is in no file of module 1 (${files.length} files)`, !found.length || console.log(found));
  }
  ok("en: no mistake in the console", !page.errors.length || console.log(page.errors));
} catch (e) {
  ok(`it went on to the end (${e.message.split("\n")[0]})`, false);
} finally {
  await browser.close();
}
console.log(failed ? `${failed} checks failed` : "All checks passed");
process.exit(failed ? 1 : 0);
