/**
 * What the pages of module 16 DO, tried in the installed Chrome while `python -m school` runs. One walk, at most eight minutes:
 * "What is done": the numbers of the service, a tile shows only its lines, the search finds the words that stand in the table, a search without a hit
 * leads back, the ring of the keyboard stands on every tile (pressed or not), letters twice as large, all lines on paper; nobody of a school sees it.
 * The guides: the own one first, a tab and the language change it, every page it names opens for the person of the guide, and every word in quotes is
 * looked for on the page that its step names. Then the lesson of the teacher's guide: prepare, start, join, ask, and the answer waits for a yes.
 *
 *   node scripts/school/acceptance.mjs [folder for pictures and papers]        another app: BASE_URL=http://127.0.0.1:5380/school.html
 */
import { mkdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { createServer } from "node:net";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";
import { MENU } from "./frame.mjs";
import { fits } from "../../src/school/modules/acceptance/find.ts";

const here = dirname(fileURLToPath(import.meta.url)), repo = join(here, "../../..");
const AXE = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");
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
  await new Promise((next) => setTimeout(next, 900));
}

let failed = 0;
const began = Date.now();
const check = (ok, what) => (console.log(`${ok ? "ok  " : "FAIL"}  ${what}`), ok || failed++);
// never a real microphone or camera: the devices of this browser are stand-ins
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--mute-audio", ...(process.env.CI ? ["--no-sandbox"] : [])] });
const end = setTimeout(async () => (console.log("STOP: eight minutes are over"), await browser.close().catch(() => 0), process.exit(2)), 8 * 60000);
const picture = async (page, name) => OUT && page.screenshot({ path: join(OUT, `${name}.png`), fullPage: true });
const PHONE = { width: 390, height: 844 };

async function open(who, language, path, viewport = { width: 1366, height: 768 }) {
  const context = await browser.newContext({ viewport, reducedMotion: "reduce" });
  await context.addInitScript(([l, n]) => (localStorage.setItem("uav-school-language", l), sessionStorage.setItem("uav-school-stand-in", n), delete window.SpeechRecognition, delete window.webkitSpeechRecognition), [language, who]);
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  page.on("pageerror", (e) => check(false, `no mistake in the page ${path}: ${e.message}`));
  await page.goto(`${BASE}#${path}`);
  await page.waitForSelector("h1");
  return { page, context };
}
const ask = (page, path) => page.evaluate(async (path) => (await fetch(`/school-api${path}`, { headers: { "X-Stand-In": sessionStorage.getItem("uav-school-stand-in") } })).json(), path);
const rows = (page) => page.locator(".ks-table tbody tr").count();
const shown = async (page) => Number((await page.locator(".acc-find [role=status]").innerText()).replace(/\D/g, ""));
/** No side scroll, nothing without a text, nothing that WCAG 2.2 AA forbids and a program can see. */
async function good(page, what) {
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  await page.evaluate(AXE);
  const { violations } = await page.evaluate(() => window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] }));
  const keys = await page.evaluate(() => document.querySelector("main").innerText.match(/\bacceptance\.[a-z_.]+/g) ?? []);
  check(wide <= 1 && !violations.length && !keys.length, `${what}: fits (${wide}), WCAG ${violations.map((v) => `${v.id} ${v.nodes[0].target}`).join(", ") || "clean"}, ${keys.join(" ") || "every text there"}`);
}
const paper = (page, name) => OUT && page.pdf({ path: join(OUT, `${name}.pdf`), format: "A4", printBackground: true });
const large = (page) => page.evaluate(() => { document.documentElement.dataset.textSize = "2"; document.documentElement.style.fontSize = "200%"; });
const cut = (page) => page.evaluate(() => [...document.querySelectorAll(".acc-fact, .acc-fact *")].filter((e) => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== "inline").map((e) => e.textContent));

try {
  // ---- "What is done", as UAvatar's admin
  {
    const { page, context } = await open("platform@uavatar", "en", "/acceptance");
    const data = await ask(page, "/acceptance/lines");
    if (!data.there) {
      await page.waitForSelector(".ks-notice");
      check(await page.locator(".ks-table").count() === 0, `without the private table the page says so (${data.fault}) and shows no line`);
    } else {
      await page.waitForSelector(".acc-fact");
      const tiles = await page.locator(".acc-fact b").allInnerTexts();
      check(Number(tiles[0].replace(/\D/g, "")) === data.total, `the first tile shows all ${data.total} lines of the service`);
      check(await rows(page) === Math.min(10, data.total) && await shown(page) === data.total, "ten lines on a page, and the count says all");
      await good(page, "What is done, English, computer");
      await picture(page, "done_en");
      const tile = page.locator(".acc-fact", { hasText: "Open" }), count = data.counts.open;
      const ring = () => page.evaluate(() => { const s = getComputedStyle(document.activeElement); return `${document.activeElement.className} ${s.outlineStyle} ${s.outlineWidth} ${s.outlineOffset}`; });
      await page.locator(".ks-head__do a, .ks-head__do button").last().focus();
      for (let i = 0; i < tiles.length; i++) {
        await page.keyboard.press("Tab");
        check(/^acc-fact solid 3px -6px$/.test(await ring()), `the keyboard's ring stands inside tile ${i + 1} (${await ring()})`);
      }
      await tile.focus();
      await page.keyboard.press("Enter");
      check(await shown(page) === count && await tile.getAttribute("aria-pressed") === "true", `the tile "Open" shows its ${count} lines and stays pressed`);
      check(/solid 3px/.test(await ring()), "the pressed tile has the ring too");
      OUT && await page.locator(".acc-facts").screenshot({ path: join(OUT, "tile_pressed_with_ring.png") });
      await page.keyboard.press("Enter");
      check(await shown(page) === data.total, "pressed again: all lines again");
      if (data.total > 10) {
        await page.locator(".ks-pager__step").last().click();
        check(await page.locator(".ks-table tbody tr td").first().innerText() === "11", "the next page begins with line 11");
      }
      const search = page.getByLabel("Search", { exact: true });
      check(await search.getAttribute("required") === null, "the search is no field that has to be filled in");
      for (const w of ["4.2", "A1", "A7", "M05", "M12", "M20", "99.5", "first"]) {
        await search.fill(w);
        const want = data.lines.filter((l) => fits(l, w)).length;
        check(await shown(page) === want && want > 0, `the search for ${w} finds ${want} lines`);
      }
      await search.fill("no such word");
      check((await page.locator(".acc .ks-notice").last().innerText()).includes("No line fits"), "a search without a hit says so");
      await page.getByRole("button", { name: "Show all lines" }).click();
      check(await shown(page) === data.total && await search.inputValue() === "", "and leads back to all lines");
      await page.evaluate(() => window.dispatchEvent(new Event("beforeprint")));
      check(await rows(page) === data.total && await page.locator(".ks-pager").count() === 0, `on paper stand all ${data.total} lines, without the pager`);
      await page.evaluate(() => window.dispatchEvent(new Event("afterprint")));
      check(await rows(page) === 10, "after printing ten lines again");
      await paper(page, "done_en");
      await large(page);
      check((await cut(page)).length === 0, `letters twice as large: no word of a tile is cut (${await cut(page)})`);
      await picture(page, "done_en_200");
    }
    await context.close();
  }
  for (const language of ["he", "ar"]) {
    const { page, context } = await open("platform@uavatar", language, "/acceptance", PHONE);
    if ((await ask(page, "/acceptance/lines")).there) {
      await page.waitForSelector(".acc-fact");
      check(await page.evaluate(() => document.documentElement.dir) === "rtl", `"What is done" in ${language} runs from right to left`);
      const before = (await page.locator(".acc-state .acc-small").allInnerTexts()).join(" ");
      check(before && !/[A-Za-z]{3}/.test(before), `${language}: the word after the date is in the language of the page`);
      check(!/\bmain\b/.test(await page.locator(".acc-means").innerText()), `${language}: no word of a programmer in the list of words`);
      await good(page, `What is done, ${language}, phone`);
      await picture(page, `done_${language}_phone`);
      await large(page);
      check((await cut(page)).length === 0, `${language}, letters twice as large on a phone: no word of a tile is cut (${await cut(page)})`);
      await picture(page, `done_${language}_phone_200`);
    }
    await context.close();
  }
  // nobody of a school sees the table: the service refuses, and the menu has no entry
  for (const who of ["teacher@haifa", "admin@haifa", "student1@haifa", "parent@haifa"]) {
    const { page, context } = await open(who, "en", "/home/start");
    check((await page.evaluate(async (who) => (await fetch("/school-api/acceptance/lines", { headers: { "X-Stand-In": who } })).status, who)) === 403, `${who} is refused by the service`);
    check(await page.locator(`${MENU}[href="#/acceptance"]`).count() === 0, `${who} has no entry "What is done" in the menu`);
    await context.close();
  }

  // ---- the guides
  const GUIDE = { teacher: "teacher@haifa", office: "admin@haifa", admin: "platform@uavatar", student: "student1@haifa", parents: "parent@haifa" };
  const HEAD = { en: { teacher: "teachers", office: "school office", admin: "UAvatar", student: "students", parents: "parents" }, he: { teacher: "למורים", office: "למזכירות", admin: "UAvatar", student: "לתלמידים", parents: "להורים" }, ar: { teacher: "المعلّمين", office: "سكرتارية", admin: "UAvatar", student: "الطلاب", parents: "أولياء الأمور" } };
  const texts = {};
  for (const [who, person] of Object.entries(GUIDE)) {
    for (const language of ["en", "he", "ar"]) {
      const { page, context } = await open(person, language, "/acceptance/guides", language === "en" ? undefined : PHONE);
      await page.waitForSelector(".acc-guide h2");
      check((await page.locator(".acc-guide h2").innerText()).includes(HEAD[language][who]), `${person} sees the own guide first (${language})`);
      check(await page.locator(".acc-guide").getAttribute("dir") === (language === "en" ? "ltr" : "rtl"), `${who} ${language}: the right direction`);
      const said = await page.locator(".acc-guide").innerText();
      check(!/<!--|-->|\]\(#|`|\[\[/.test(said), `${who} ${language}: no mark of the file on the page`);
      check(await page.locator(".acc-guide b").count() === 0, `${who} ${language}: every page it names opens for this person (${await page.locator(".acc-guide b").allInnerTexts()})`);
      if (language === "en") {
        texts[who] = (await ask(page, `/acceptance/guides/${who}?language=en`)).text;
        const menu = await page.locator(MENU).evaluateAll((all) => all.map((a) => [a.getAttribute("href"), a.innerText.replace(/\s+\d+$/, "").trim()])); // without the number of what waits there
        const links = await page.locator(".acc-guide a").evaluateAll((all) => all.map((a) => [a.getAttribute("href"), a.innerText.trim()]));
        for (const [href, name] of links) for (const [h, n] of menu) if (h === href) check(n === name, `${who}: "${name}" is the name in the menu`);
        const forgotten = menu.filter(([h]) => !["#/home/start", "#/home/modules", "#/home/show", "#/pattern", "#/acceptance/guides", "#/languages", "#/professions", "#/professions/demo", "#/people/mine", "#/safety/map", "#/access"].includes(h) && !links.some(([l]) => l === h));
        console.log(`look ${who}: in the menu but not in this guide: ${forgotten.map(([, n]) => n).join(", ") || "nothing"}`);
      }
      await good(page, `guide ${who}, ${language}`);
      await picture(page, `guide_${who}_${language}`);
      if (language !== "ar" || who === "teacher") await paper(page, `guide_${who}_${language}`);
      await context.close();
    }
  }
  {
    const { page, context } = await open("admin@haifa", "en", "/acceptance/guides");
    await page.getByRole("tab", { name: "Teachers" }).click();
    await page.waitForSelector(".acc-guide h2:has-text('teachers')");
    check(true, "the tab Teachers shows the guide for teachers");
    await context.close();
  }

  // ---- the steps of the guides: every word in quotes on a page that its step, or the step before it, names, as the person of the guide
  const later = [], seen = new Map();
  const look = async (person, path) => {
    const { page, context } = await open(person, "en", path);
    await page.waitForFunction(() => !document.querySelector(".ks-busy"), null, { timeout: 12000 }).catch(() => 0);
    await page.waitForTimeout(500);
    const text = await page.evaluate(() => document.body.innerText);
    check(!/This page does not exist|You do not have the right/.test(text), `${person} opens ${path}`);
    await context.close();
    return text;
  };
  const tried = (person, path) => seen.get(`${person} ${path}`);
  const wanted = Object.entries(GUIDE).flatMap(([who, person]) => [...new Set([...texts[who].matchAll(/\]\(#(\/[^)]+)\)/g)].map((m) => m[1]))].map((path) => [person, path]));
  while (wanted.length) await Promise.all(wanted.splice(0, 3).map(async ([person, path]) => seen.set(`${person} ${path}`, await look(person, path)))); // three at a time: more needs too much memory
  for (const [who, person] of Object.entries(GUIDE)) {
    let named = [], part = "";
    for (const step of texts[who].split("\n")) {
      if (step.startsWith("#")) (named = []), (part = step);
      const own = [...step.matchAll(/\]\(#(\/[^)]+)\)/g)].map((m) => m[1]);
      if (own.length) named = own;
      const words = [...step.matchAll(/"([^"]+)"/g)].map((m) => m[1]);
      const all = (own.length ? own : named).map((p) => tried(person, p)).join("\n");
      if (named.length) for (const w of words) if (!all.includes(w)) later.push(`${who}, ${part.replace(/^#+ /, "")}: "${w}" is not on the first view of ${named.join(" and ")}`);
    }
  }
  console.log(`${seen.size} pages of the guides opened`);
  for (const l of later) console.log(`look ${l}`);

  // ---- the lesson of the teacher's guide, played through
  {
    const { page, context } = await open("teacher@haifa", "en", "/classroom");
    const call = (who, path, method = "GET", body) => page.evaluate(async ([who, path, method, body]) => {
      const r = await fetch(`/school-api${path}`, { method, headers: { "X-Stand-In": who, ...(body && { "Content-Type": "application/json" }) }, body: body && JSON.stringify(body) });
      return { status: r.status, body: await r.json().catch(() => null) };
    }, [who, path, method, body]);
    const today = (await call("teacher@haifa", "/classroom/today")).body;
    const made = await call("teacher@haifa", "/classroom/sessions", "POST", { class_id: today.classes[0].id, lesson_id: today.lessons[0].id });
    check(made.status === 201 && made.body.approval === true, `"Prepare the lesson": a lesson is prepared and its answers wait for the teacher (${made.status})`);
    const id = made.body.id;
    try {
      check((await call("teacher@haifa", `/classroom/sessions/${id}/do`, "POST", { what: "start" })).status === 200, `"Start the lesson" starts it`);
      check((await call("student1@haifa", "/classroom/join", "POST", { code: made.body.code })).status < 300, "a student joins with the code");
      const student = await open("student1@haifa", "en", `/classroom/class/${id}`);
      const send = student.page.locator(".cl-ask button[type=submit]");
      await send.waitFor();
      check(await send.innerText() === "Ask" && await send.isDisabled(), `on the student's own page "Ask" waits until something is typed`);
      await student.page.locator(".cl-ask input").first().fill("What is a fraction?");
      await send.click();
      await student.page.waitForTimeout(800);
      check((await call("student1@haifa", `/classroom/sessions/${id}/my-questions`)).body.some((q) => q.state === "waiting"), "then the question is on its way and waits");
      await student.context.close();
      await page.goto(`${BASE}#/classroom/console/${id}`);
      await page.waitForTimeout(2500);
      const console_ = await page.evaluate(() => document.body.innerText);
      check(/Yes, \S+ answers/.test(console_) && console_.includes("No, I answer"), `the console shows "Yes, … answers" and "No, I answer"`);
      check(["Big screen", "Stop", "Mute", "Take over"].every((w) => console_.includes(w)), `the console has "Big screen", "Stop", "Mute" and "Take over"`);
      await picture(page, "console_en");
      await page.goto(`${BASE}#/classroom/screen/${id}`);
      await page.waitForTimeout(1500);
      check(await page.getByRole("button", { name: "Ask", exact: true }).count() === 1, `the big screen has "Ask" first`);
    } finally {
      await call("teacher@haifa", `/classroom/sessions/${id}/do`, "POST", { what: "end" });
    }
    await context.close();
  }
} catch (e) {
  check(false, `the walk itself: ${String(e?.stack ?? e).split("\n").slice(0, 4).join(" | ")}`);
} finally {
  clearTimeout(end);
  await browser.close();
}
console.log(`${failed ? `${failed} faults` : "all right"}, ${((Date.now() - began) / 60000).toFixed(1)} minutes`);
process.exit(failed ? 1 : 0);
