/**
 * Step 9 of the show, walked with the mouse as a person would, while `python -m school` runs: the line is cut in the lesson, answers stay and arrive once.
 *   teacher@haifa: Classroom -> Prepare the lesson -> Start the lesson.
 *   student1@haifa: Practice answers (the lesson of 8A is named) -> Cut the line -> two answers ("Kept on this device") -> Normal line ("Saved in the school").
 *   teacher@haifa, during the cut: Connection and answers -> "Not known yet", the device of the student is named, and the word "Practice"; nothing says "All saved".
 *   teacher@haifa, afterwards: the lesson of 8A, two answers, both came later.
 * In English, Hebrew and Arabic, on 1366x768, 1920x1080 and a phone of 390x844. Every word that is clicked is read from the texts of the pages.
 *
 * And in the wrong order, in each language on a laptop and on a phone: the student's page is open before the lesson; the lesson ends during the cut; an answer after the
 * end; the cut begins before the lesson; three pages of the teacher; a reload during the cut; signing out while answers wait, and another person on the same PC.
 *
 * "Cut the line" is the practice of the page: in the show every page talks to the same laptop, so pulling the cable cuts nothing (box.mjs cuts it for real).
 *
 *   node scripts/school/box-show.mjs [folder for pictures] [right|wrong|both] [en,he,ar]
 *   SCHOOL_OF=cedar: with the people of the school that the show has
 */
import { mkdirSync, readFileSync } from "node:fs";
import { createServer } from "node:net";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";
import { goTo, signOut } from "./frame.mjs";

const here = dirname(fileURLToPath(import.meta.url)), repo = join(here, "../../..");
const fromFile = () => { try { return Number(Buffer.from(readFileSync(join(repo, ".module")).filter((b) => b !== 0)).toString("latin1").match(/\d{1,2}/)?.[0] ?? 0); } catch { return 0; } };
const number = Number(basename(repo).match(/^M(\d\d)/)?.[1] ?? fromFile());
const PAGE = Number(process.env.SCHOOL_PAGE ?? 5300 + number);
const BASE = process.env.BASE_URL ?? `http://127.0.0.1:${PAGE}/school.html`;
const OUT = process.argv[2] ?? "", ONLY = process.argv[3] ?? "", SPEAK = (process.argv[4] ?? "en,he,ar").split(","), AT = process.env.SCHOOL_OF ?? "haifa";
if (OUT) mkdirSync(OUT, { recursive: true });
const SIZES = { laptop: { width: 1366, height: 768 }, wide: { width: 1920, height: 1080 }, phone: { width: 390, height: 844 } };
const words = (language) => Object.assign({}, ...["../kit", "box", "classroom"].map((m) => JSON.parse(readFileSync(join(repo, `frontend/src/school/modules/${m}/texts/${language}.json`), "utf8"))));

for (let said = false; ; said = true) { // one browser at a time on a PC, as in verify-school.mjs
  const door = createServer().unref();
  if (await new Promise((free) => door.once("error", () => free(false)).listen(5299, "127.0.0.1", () => free(true)))) break;
  if (!said) console.log("Another session is looking at its pages. Waiting ...");
  await new Promise((next) => setTimeout(next, 300));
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
  // once for each tab: a sign-out has to last
  await made.addInitScript(([l, n]) => { try { localStorage.setItem("uav-school-language", l); if (!sessionStorage.getItem("walk")) { sessionStorage.setItem("walk", "1"); sessionStorage.setItem("uav-school-stand-in", n); } } catch { /* not our page */ } }, [language, who]);
  const page = await made.newPage();
  page.setDefaultNavigationTimeout(120000); // the first opening after a change, on a full PC
  page.on("pageerror", (e) => check(false, `${who}: no mistake in the page: ${e.message}`));
  await page.goto(BASE);
  return { made, page };
}
/** A click in the menu, as on the screen: on a phone the menu is a strip that scrolls sideways. */
// On a phone the sign is seen only while something is wrong with the line; "online" stands on the page, unseen.
const sign = (page, mode, seconds = 20) => page.locator(`.box-sign--${mode}`).first().waitFor({ timeout: seconds * 1000, state: mode === "online" && page.viewportSize().width < 700 ? "attached" : "visible" }).then(() => true, () => false);
/** How much wider than the screen: a phone that is too narrow for the page zooms out, so its window grows with it; the screen does not. */
const wide = (page) => page.evaluate(() => document.documentElement.scrollWidth - screen.width);

/** A text of the pages with its numbers and names filled in, in the right form of the number. */
const say = (t, language, key, values = {}) => {
  const forms = values.n === undefined ? "" : `.${new Intl.PluralRules(language).select(values.n)}`;
  return (t[key + forms] ?? t[key]).replace(/\{(\w+)\}/g, (_, k) => values[k] ?? `{${k}}`);
};
const seen = (where, seconds = 20) => where.first().waitFor({ timeout: seconds * 1000 }).then(() => true, () => false);

for (const language of SPEAK) {
  const t = words(language), says = (key, values) => say(t, language, key, values);
  /** The teacher prepares the lesson of 8A; `start` starts it. */
  const prepare = async (page) => {
    await goTo(page, "/classroom");
    await page.getByRole("button", { name: t["classroom.plan.go"] }).click();
    await page.waitForURL(/#\/classroom\/console\//);
    return page.url().split("/").at(-1);
  };
  const start = async (page) => {
    await page.getByRole("button", { name: t["classroom.do.start"] }).click();
    await page.getByRole("button", { name: t["classroom.do.start"] }).waitFor({ state: "detached" });
  };
  const end = (page, lesson) => ask(page, "POST", `/classroom/sessions/${lesson}/do`, { what: "end" });
  const saved = t["box.sync.all"].split(":")[0], came = (page) => page.locator(".box-held .box-big--good"); // "All saved"; "2 answers have arrived, 19:06"
  const question = (page, n) => page.locator(".box-question").nth(n);
  const answer = (page, n) => question(page, n).locator(".box-choice").first().click();
  /** The practice: the word "Practice" stands in the sign, in short on a phone. */
  const cut = async (page) => {
    await page.getByRole("button", { name: t["box.practice.cut"] }).click();
    return seen(page.locator(".box-sign--practice.box-sign--offline"));
  };
  const back = async (page) => {
    await page.getByRole("button", { name: t["box.practice.normal"] }).click();
    const away = page.locator(".box-sign--practice").first().waitFor({ timeout: 30000, state: "detached" }).then(() => true, () => false);
    return (await away) && (await sign(page, "online", 5) || await sign(page, "weak", 5)); // weak: this PC itself is busy
  };
  /** The row of the newest lesson of 8A on the teacher's page: class, state, line, answers, sent later. */
  const row = (page, answers, late, state) =>
    page.waitForFunction(([title, answers, late, state]) => {
      const card = [...document.querySelectorAll("section.ks-card")].find((s) => s.querySelector("h2")?.textContent === title);
      const cells = [...(card?.querySelector("tbody tr")?.cells ?? [])].map((c) => c.textContent.trim());
      return cells[0] === "8A" && cells[1]?.startsWith(state) && cells[3] === String(answers) && cells[4] === String(late);
    }, [t["box.lessons.title"], answers, late, state], { timeout: 25000 }).then(() => true, () => false);
  const running = t["box.lessons.running"], ended = t["box.lessons.ended"].split("{")[0];

  if (ONLY !== "wrong")
    for (const size of Object.keys(SIZES)) {
      const name = `${language}-${size}`;
      const teacher = await person(`teacher@${AT}`, language, size), student = await person(`student1@${AT}`, language, size);
      let lesson = "";
      try {
        lesson = await prepare(teacher.page);
        await start(teacher.page);
        check(true, `${name}: the teacher prepared and started the lesson of 8A`);

        // the student answers in it, with the line cut
        const s = student.page;
        await goTo(s, "/box/answers");
        check(await seen(s.getByText(says("box.answers.lesson", { name: "8A" }))), `${name}: the student's page names the lesson of 8A`);
        check(await sign(s, "online") || await sign(s, "weak"), `${name}: the sign says ${await s.locator(".box-sign").first().innerText()}`);
        check(await cut(s), `${name}: Cut the line: the sign says ${says("box.practice.as", { mode: t["box.mode.offline"] })}`);
        for (const n of [0, 1]) await answer(s, n);
        await seen(question(s, 1).getByText(t["box.answer.waits"]));
        const kept = await s.locator(".box-question").filter({ hasText: t["box.answer.waits"] }).count();
        check(kept === 2, `${name}: two answers are ${t["box.answer.waits"]} (${kept})`);
        check(await wide(s) <= 0, `${name}: the student's page is not wider than the screen`);
        await picture(s, `${name}-1-student-cut`);

        // the teacher looks while the device is away: nobody says "All saved"
        await goTo(teacher.page, "/box");
        const unknown = teacher.page.locator(".box-big--unknown");
        check(await seen(unknown), `${name}: the teacher reads during the cut: ${await unknown.first().innerText().catch(() => "nothing")}`);
        check(await seen(teacher.page.locator(".box-list__away").filter({ hasText: t["box.sync.away_practice"].split("{who}")[1].split("{time}")[0].trim() })), `${name}: and that the device practises a cut line`);
        check(await teacher.page.getByText(saved).count() === 0, `${name}: nothing says ${saved}`);
        await picture(teacher.page, `${name}-2-teacher-during`);

        check(await back(s), `${name}: Normal line: ${t["box.mode.online"]} again`);
        check(await seen(came(s)) && (await came(s).innerText()).startsWith(says("box.device.arrived", { n: 2 }).split("{time}")[0]), `${name}: and at once, where the button was: ${await came(s).innerText().catch(() => "nothing")}`);
        check(await seen(question(s, 0).getByText(t["box.answer.saved"])) && await seen(question(s, 1).getByText(t["box.answer.saved"])), `${name}: both answers say ${t["box.answer.saved"]}`);
        const mine = (await ask(s, "GET", "/box/questions")).mine.filter((m) => m.session_id === lesson);
        check(mine.length === 2 && new Set(mine.map((m) => m.question)).size === 2, `${name}: in the school: two answers of this lesson, each once (${mine.length})`);
        await picture(s, `${name}-3-student-back`);

        check(await row(teacher.page, 2, 2, running), `${name}: the teacher's page: 8A, ${running}, 2 answers, 2 of them later`);
        check(await seen(teacher.page.locator("p.box-big--good").filter({ hasText: saved }), 30), `${name}: and the teacher's page ends with ${saved}`);
        check(await wide(teacher.page) <= 0, `${name}: the teacher's page is not wider than the screen`);
        await picture(teacher.page, `${name}-4-teacher`);
      } catch (e) {
        check(false, `${name}: ${e.message.split("\n")[0]}`);
      } finally {
        if (lesson) await end(teacher.page, lesson).catch(() => undefined); // the next walk begins without it
        await teacher.made.close();
        await student.made.close();
      }
    }

  if (ONLY !== "right")
    for (const size of ["laptop", "phone"]) {
      const name = `${language}-${size} in the wrong order`, file = `${language}-${size}-x`;
      const teacher = await person(`teacher@${AT}`, language, size), student = await person(`student2@${AT}`, language, size);
      let lesson = "";
      try {
        const s = student.page, lessonLine = s.getByText(says("box.answers.lesson", { name: "8A" }));
        await goTo(s, "/box/answers");
        check(await seen(s.locator(".box-question")) && await lessonLine.count() === 0, `${name}: the student's page is open before the lesson`);
        // a busy PC: the console's second question for the lesson, asked before the start, is answered three seconds late
        let asked = 0;
        const ofLesson = /\/school-api\/classroom\/sessions\/[0-9a-f-]{36}$/;
        await teacher.page.route(ofLesson, async (r) => {
          const slow = ++asked === 2, answer = await r.fetch();
          if (slow) await new Promise((later) => setTimeout(later, 3000));
          await r.fulfill({ response: answer }).catch(() => undefined);
        });
        lesson = await prepare(teacher.page);
        await start(teacher.page);
        const named = await seen(lessonLine, 12);
        await new Promise((later) => setTimeout(later, 3500));
        check(asked >= 2 && await teacher.page.getByRole("button", { name: t["classroom.do.start"] }).count() === 0, `${name}: the teacher's console says that the lesson runs, also when an older answer comes late`);
        await teacher.page.unroute(ofLesson);
        check(named, `${name}: the lesson starts, and the open page names it by itself`);
        await cut(s);
        for (const n of [0, 1]) await answer(s, n);
        await seen(question(s, 1).getByText(t["box.answer.waits"]));

        // a reload during the cut: the practice, the questions and the answers are still there
        await s.reload();
        check(await seen(s.locator(".box-sign--practice.box-sign--offline")) && await seen(question(s, 1).getByText(t["box.answer.waits"])) && await s.locator(".box-question").filter({ hasText: t["box.answer.waits"] }).count() === 2,
          `${name}: after a reload during the cut both answers still wait on the device`);

        // the lesson ends during the cut
        await end(teacher.page, lesson);
        await new Promise((later) => setTimeout(later, 3000)); // an answer in the two seconds after the end still belongs to the lesson
        await answer(s, 2); // the device cannot know yet that the lesson has ended
        await seen(question(s, 2).getByText(t["box.answer.waits"]));
        await back(s);
        check(await seen(question(s, 0).getByText(t["box.answer.saved"])) && await seen(question(s, 1).getByText(t["box.answer.saved"])), `${name}: the lesson ended during the cut: both answers say ${t["box.answer.saved"]}, none is blank`);
        check(await seen(question(s, 2).getByText(t["box.answer.after"])), `${name}: the answer given after the end says ${t["box.answer.after"]}`);
        check(await seen(s.getByText(t["box.answers.over_more"])), `${name}: the page says that the lesson has ended`);
        await picture(s, `${file}-1-ended`);
        await goTo(teacher.page, "/box");
        check(await row(teacher.page, 2, 2, ended), `${name}: the teacher's page: 8A, ${ended}..., 2 answers of the lesson and not the third`);
        await picture(teacher.page, `${file}-2-teacher-ended`);
        await s.getByRole("button", { name: t["box.answers.go_on"] }).click();
        check(await s.getByText(t["box.answers.over_more"]).count() === 0, `${name}: the student goes on practising without the lesson`);

        // the cut begins before the lesson: the page cannot know of it, the service puts the answers into it by their time
        await cut(s);
        lesson = await prepare(teacher.page);
        await start(teacher.page);
        for (const n of [3, 4]) await answer(s, n);
        await seen(question(s, 4).getByText(t["box.answer.waits"]));
        await back(s);
        check(await seen(lessonLine) && await seen(question(s, 3).getByText(t["box.answer.saved"])) && await seen(question(s, 4).getByText(t["box.answer.saved"])), `${name}: cut before the lesson began: the page names the lesson, and both answers are in it`);
        await goTo(teacher.page, "/box");
        check(await row(teacher.page, 2, 2, running), `${name}: the teacher counts them: 2 answers, 2 later`);

        // three pages of the teacher: one cut is one cut
        const others = [await teacher.made.newPage(), await teacher.made.newPage()];
        for (const p of others) await p.goto(`${BASE}#/box`).catch(() => p.goto(`${BASE}#/box`));
        for (const p of [teacher.page, ...others]) await seen(p.locator(".box-sign--online, .box-sign--weak"));
        const count = async () => (await ask(teacher.page, "GET", "/box/overview")).changes.filter((c) => c.practice); // the newest first
        const before = await count();
        await cut(teacher.page);
        check((await Promise.all(others.map((p) => seen(p.locator(".box-sign--practice.box-sign--offline"), 5)))).every(Boolean), `${name}: three pages of the teacher: all three practise the cut`);
        check(await teacher.page.getByText(saved).count() === 0 && await seen(teacher.page.getByText(t["box.sync.offline"])), `${name}: without a line the teacher's own page does not say how it stands`);
        await picture(teacher.page, `${file}-3-teacher-cut`);
        await back(teacher.page);
        await new Promise((later) => setTimeout(later, 3000));
        const more = (await count()).filter((c) => new Date(c.made_at) > new Date(before[0]?.made_at ?? 0)).length;
        check(more === 2, `${name}: the change is listed once there and once back, as practice (${more} new)`);
        for (const p of others) await p.close();
        await end(teacher.page, lesson);

        // signing out while answers wait
        await seen(s.getByText(t["box.answers.over_more"]));
        await s.getByRole("button", { name: t["box.answers.go_on"] }).click();
        await s.evaluate(() => sessionStorage.removeItem("uav-mine-box-questions"));
        const once = s.getByRole("button", { name: t["box.answers.again"] }); // tried in an earlier walk
        if (await seen(once, 6)) await once.click();
        await cut(s);
        await answer(s, 5);
        await seen(question(s, 5).getByText(t["box.answer.waits"]));
        await signOut(s, t["kit.sign_out"]);
        check(await seen(s.getByRole("dialog").getByText(says("box.leave.title", { n: 1 })), 5), `${name}: signing out says first: ${says("box.leave.title", { n: 1 })}`);
        await picture(s, `${file}-4-leave`);
        await s.getByRole("button", { name: t["box.leave.stay"] }).click();
        check(await s.getByRole("dialog").count() === 0 && await question(s, 5).isVisible(), `${name}: Stay signed in: the page is as it was`);
        await signOut(s, t["kit.sign_out"]);
        const device = await s.evaluate(() => localStorage.getItem("uav-school-device"));
        const rounds = async () => (await ask(teacher.page, "GET", "/box/overview")).rounds.filter((r) => r.device === device).length, had = await rounds(); // of this student's browser alone
        await Promise.all([s.waitForEvent("load"), s.getByRole("button", { name: t["box.leave.go"] }).click()]);
        check(await seen(s.getByText(says("box.left", { n: 1 }))), `${name}: the sign-in page says: ${says("box.left", { n: 1 })}`);
        check(await rounds() === had, `${name}: nothing was sent in his name in the moment of signing out`);
        const left = await s.evaluate(() => Object.keys(sessionStorage).filter((k) => (k.startsWith("uav-mine-") && k !== "uav-mine-out") || k.includes("stand-in"))); // "out" is only the mark of the last sign-out (kit/leave.ts)
        check(!left.length, `${name}: nothing of the person stays in the tab ${left}`);
        await picture(s, `${file}-5-left`);
        const as = async (who) => { // another person at the same PC
          await student.made.addInitScript((n) => { try { sessionStorage.setItem("uav-school-stand-in", n); } catch { /* not our page */ } }, who);
          await s.goto(`${BASE}#/box/answers`);
          await s.reload();
          await seen(s.locator(".box-question"));
        };
        await as(`student3@${AT}`);
        check(await seen(s.getByText(says("box.device.others", { n: 1 }))) && await question(s, 5).getByText(t["box.answer.waits"]).count() === 0, `${name}: the next student sees that one answer of somebody else waits, and not which`);
        await as(`student2@${AT}`);
        const came = async () => (await ask(s, "GET", "/box/questions")).mine.find((m) => m.question === "box-6" && Date.now() - new Date(m.came_at) < 60000);
        let there; for (let i = 0; i < 15 && !(there = await came()); i++) await new Promise((later) => setTimeout(later, 1000));
        check(!!there, `${name}: the first student signs in again: the answer is sent as his`);
      } catch (e) {
        check(false, `${name}: ${e.message.split("\n")[0]}`);
        await picture(student.page, `${file}-wrong-student`).catch(() => undefined);
        await picture(teacher.page, `${file}-wrong-teacher`).catch(() => undefined);
      } finally {
        if (lesson) await end(teacher.page, lesson).catch(() => undefined);
        await teacher.made.close();
        await student.made.close();
      }
    }
}
await browser.close();
console.log(failed ? `${failed} FAILED` : "step 9 walked, every check is ok");
process.exit(failed ? 1 : 0);
