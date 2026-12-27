/**
 * Step 9 of the show, walked with the mouse as a person would, while `python -m school` runs: the line is cut in the lesson, answers stay and arrive once.
 *   teacher@haifa: Classroom -> Prepare the lesson -> Start the lesson.
 *   student1@haifa: Practice answers (the lesson of 8A is named) -> Cut the line -> two answers ("Kept on this device") -> Normal line ("Saved in the school").
 *   teacher@haifa: Connection and sync -> Lessons now: 8A, two answers, each stored once.
 * In English, Hebrew and Arabic, on 1366x768, 1920x1080 and a phone of 390x844. Every word that is clicked is read from the texts of the pages.
 * "Cut the line" is the practice of the page: in the show every page talks to the same laptop, so pulling the cable cuts nothing (box.mjs cuts it for real).
 *
 *   node scripts/school/box-show.mjs [folder for pictures]
 */
import { mkdirSync, readFileSync } from "node:fs";
import { createServer } from "node:net";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const here = dirname(fileURLToPath(import.meta.url)), repo = join(here, "../../..");
const fromFile = () => { try { return Number(Buffer.from(readFileSync(join(repo, ".module")).filter((b) => b !== 0)).toString("latin1").match(/\d{1,2}/)?.[0] ?? 0); } catch { return 0; } };
const number = Number(basename(repo).match(/^M(\d\d)/)?.[1] ?? fromFile());
const PAGE = Number(process.env.SCHOOL_PAGE ?? 5300 + number);
const BASE = process.env.BASE_URL ?? `http://127.0.0.1:${PAGE}/school.html`;
const OUT = process.argv[2] ?? "";
if (OUT) mkdirSync(OUT, { recursive: true });
const SIZES = { laptop: { width: 1366, height: 768 }, wide: { width: 1920, height: 1080 }, phone: { width: 390, height: 844 } };
const words = (language) => Object.assign({}, ...["box", "classroom"].map((m) => JSON.parse(readFileSync(join(repo, `frontend/src/school/modules/${m}/texts/${language}.json`), "utf8"))));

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
const ask = (page, method, path, body) => page.evaluate(async ([method, path, body]) => {
  const said = await fetch(`/school-api${path}`, { method, headers: { "Content-Type": "application/json", "X-Stand-In": sessionStorage.getItem("uav-school-stand-in") }, body: body && JSON.stringify(body) });
  return said.json();
}, [method, path, body]);

async function person(who, language, size) {
  const made = await browser.newContext({ viewport: SIZES[size], reducedMotion: "reduce", isMobile: size === "phone", hasTouch: size === "phone" });
  await made.addInitScript(([l, n]) => { try { localStorage.setItem("uav-school-language", l); sessionStorage.setItem("uav-school-stand-in", n); } catch { /* not our page */ } }, [language, who]);
  const page = await made.newPage();
  page.on("pageerror", (e) => check(false, `${who}: no mistake in the page: ${e.message}`));
  await page.goto(BASE);
  return { made, page };
}
/** A click in the menu, as on the screen: on a phone the menu is a strip that scrolls sideways. */
const menu = (page, name) => page.locator("nav.ks-menu").getByRole("link", { name, exact: true }).click();
const sign = (page, mode, seconds = 20) => page.locator(`.box-sign--${mode}`).first().waitFor({ timeout: seconds * 1000 }).then(() => true, () => false);
/** How much wider than the screen: a phone that is too narrow for the page zooms out, so its window grows with it; the screen does not. */
const wide = (page) => page.evaluate(() => document.documentElement.scrollWidth - screen.width);

for (const language of ["en", "he", "ar"]) {
  const t = words(language);
  for (const size of Object.keys(SIZES)) {
    const name = `${language}-${size}`;
    const teacher = await person("teacher@haifa", language, size), student = await person("student1@haifa", language, size);
    let lesson = "";
    try {
      // the teacher starts the lesson of 8A
      await menu(teacher.page, t["classroom.title"]);
      await teacher.page.getByRole("button", { name: t["classroom.plan.go"] }).click();
      await teacher.page.waitForURL(/#\/classroom\/console\//);
      lesson = teacher.page.url().split("/").at(-1);
      await teacher.page.getByRole("button", { name: t["classroom.do.start"] }).click();
      await teacher.page.getByRole("button", { name: t["classroom.do.start"] }).waitFor({ state: "detached" });
      check(true, `${name}: the teacher prepared and started the lesson of 8A`);

      // the student answers in it, with the line cut
      const s = student.page;
      await menu(s, t["box.answers.title"]);
      const named = t["box.answers.lesson"].replace("{name}", "8A");
      check(await s.getByText(named).waitFor({ timeout: 20000 }).then(() => true, () => false), `${name}: the student's page names the lesson of 8A`);
      check(await sign(s, "online"), `${name}: the sign says ${t["box.mode.online"]}`);
      await s.getByRole("button", { name: t["box.practice.cut"] }).click();
      check(await sign(s, "offline"), `${name}: Cut the line: the sign says ${t["box.mode.offline"]}`);
      for (const n of [0, 1]) await s.locator(".box-question").nth(n).locator(".box-choice").first().click();
      const kept = await s.locator(".box-question").filter({ hasText: t["box.answer.waits"] }).count();
      check(kept === 2, `${name}: two answers are ${t["box.answer.waits"]} (${kept})`);
      check(await wide(s) <= 0, `${name}: the student's page is not wider than the screen`);
      await picture(s, `${name}-1-student-cut`);
      await s.getByRole("button", { name: t["box.practice.normal"] }).click();
      check(await sign(s, "online", 30), `${name}: Normal line: ${t["box.mode.online"]} again`);
      const saved = await s.locator(".box-question").nth(1).getByText(t["box.answer.saved"]).waitFor({ timeout: 20000 }).then(() => true, () => false);
      check(saved, `${name}: both answers say ${t["box.answer.saved"]}`);
      const mine = (await ask(s, "GET", "/box/questions")).mine.filter((m) => m.session_id === lesson);
      check(mine.length === 2 && new Set(mine.map((m) => m.question)).size === 2, `${name}: in the school: two answers of this lesson, each once (${mine.length})`);
      await picture(s, `${name}-2-student-back`);

      // the teacher sees them arrive
      await menu(teacher.page, t["box.title"]);
      const row = teacher.page.locator("tr", { hasText: "8A" }).first();
      const seen = await teacher.page.waitForFunction(() => [...document.querySelectorAll("tr")].some((r) => { const cells = [...r.cells].map((c) => c.textContent.trim()); return cells[0] === "8A" && cells.includes("2"); }), null, { timeout: 25000 }).then(() => true, () => false);
      check(seen && await row.isVisible(), `${name}: the teacher's Connection and sync: Lessons now, 8A, 2 answers`);
      check(await wide(teacher.page) <= 0, `${name}: the teacher's page is not wider than the screen`);
      await picture(teacher.page, `${name}-3-teacher`);
    } catch (e) {
      check(false, `${name}: ${e.message.split("\n")[0]}`);
    } finally {
      if (lesson) await ask(teacher.page, "POST", `/classroom/sessions/${lesson}/do`, { what: "end" }).catch(() => undefined); // the next walk begins without it
      await teacher.made.close();
      await student.made.close();
    }
  }
}
await browser.close();
console.log(failed ? `${failed} FAILED` : "step 9 walked in three languages on three screens");
process.exit(failed ? 1 : 0);
