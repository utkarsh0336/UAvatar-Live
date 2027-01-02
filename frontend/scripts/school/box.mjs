/**
 * What module 9 (offline mode and sync) DOES, tried in the installed Chrome while `python -m school` runs, by cutting the line for real:
 *   1. the browser goes offline (context.setOffline): the sign says Offline, an answer is kept on the device, survives a reload and a closed tab,
 *      and arrives once when the line is back;
 *   2. a slow line (every probe waits 900 ms): the sign says Weak line, and Online again afterwards; the teacher's page names the changes; with three pages of the
 *      teacher open, one real cut is listed once;
 *   3. the browser cannot write (its disk is full): the answer is not lost, and the page says that it would not survive a closed tab;
 *   4. a sending that hangs in one page does not hold up the other page of the same student;
 *   5. a real sign-in with a password, and "Sign out" without a line: the sign-in page at once, in every tab, and the service is told first thing when the line is back;
 *   6. the service itself is stopped by the number of its process: answers are kept; `python -m school` is started again, and they arrive once.
 *
 *   SCHOOL_PYTHON=<python of the school> node scripts/school/box.mjs [folder for pictures] [parts, such as 1,5]
 *
 * Step 6 stops the app that runs (its service, and with it its pages) and starts a new one, which it leaves running; its process number is printed.
 */
import { spawn, execSync } from "node:child_process";
import { mkdirSync, openSync, readFileSync } from "node:fs";
import { createServer } from "node:net";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";
import { goTo, INSIDE, signOut } from "./frame.mjs";

const here = dirname(fileURLToPath(import.meta.url)), repo = join(here, "../../..");
const fromFile = () => { try { return Number(Buffer.from(readFileSync(join(repo, ".module")).filter((b) => b !== 0)).toString("latin1").match(/\d{1,2}/)?.[0] ?? 0); } catch { return 0; } };
const number = Number(basename(repo).match(/^M(\d\d)/)?.[1] ?? fromFile());
const PAGE = Number(process.env.SCHOOL_PAGE ?? 5300 + number), PORT = Number(process.env.SCHOOL_PORT ?? 8900 + number);
const BASE = process.env.BASE_URL ?? `http://127.0.0.1:${PAGE}/school.html`;
const OUT = process.argv[2] ?? "";
if (OUT) mkdirSync(OUT, { recursive: true });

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
const sleep = (ms) => new Promise((later) => setTimeout(later, ms));

async function context(who, language = "en") {
  const made = await browser.newContext({ viewport: { width: 1366, height: 768 }, reducedMotion: "reduce" });
  // the error page of the browser (a reload without line) has no storage: nothing to set there
  await made.addInitScript(([l, n]) => { try { localStorage.setItem("uav-school-language", l); if (n) sessionStorage.setItem("uav-school-stand-in", n); } catch { /* not our page */ } }, [language, who]);
  return made;
}
async function open(made, path) {
  const page = await made.newPage();
  page.setDefaultNavigationTimeout(120000); // the first opening after a change, on a full PC
  page.on("pageerror", (e) => check(false, `no mistake in the page: ${e.message}`));
  await page.goto(`${BASE}#${path}`);
  const once = page.getByRole("button", { name: "Answer the questions again" }); // tried in an earlier walk
  if (path === "/box/answers" && (await once.waitFor({ timeout: 6000 }).then(() => true, () => false))) await once.click();
  return page;
}
/** The words of the sign in the header, as soon as they are these: the mode changes only when it has held for some seconds. */
/** What a tab still remembers of the person who is or was signed in. */
const his = (tab) => tab.evaluate(() => Object.keys(sessionStorage).filter((k) => k.startsWith("uav-mine-") && k !== "uav-mine-out"));
const sign = (page, words, seconds = 20) => page.locator(".box-sign").filter({ hasText: words }).first().waitFor({ timeout: seconds * 1000 }).then(() => true, () => false);
/** The line is there again: Online, or Weak line when this PC itself is so busy that a probe takes long. */
const signBack = async (page, seconds = 60) => {
  const there = await page.locator(".box-sign--online, .box-sign--weak").first().waitFor({ timeout: seconds * 1000 }).then(() => true, () => false);
  if (there && await page.locator(".box-sign--weak").count()) console.log("      (this PC is busy: the sign says Weak line)");
  return there;
};
/** A page may reload by itself when the pages come back (Vite does so): ask again then. */
const again = async (ask) => { for (let i = 0; ; i++) { try { return await ask(); } catch (e) { if (i > 5) throw e; await sleep(1500); } } };
/** What the service has of this student, asked by a page that has a line. */
const arrived = (page) => again(() => page.evaluate(async () => (await (await fetch("/school-api/box/questions", { headers: { "X-Stand-In": sessionStorage.getItem("uav-school-stand-in") } })).json()).mine));
const keptHere = (page) => again(() => page.evaluate(() => new Promise((done) => {
  const asked = indexedDB.open("uav-school-box", 1);
  asked.onupgradeneeded = () => asked.result.createObjectStore("kept", { keyPath: "id" });
  asked.onsuccess = () => { const all = asked.result.transaction("kept").objectStore("kept").getAll(); all.onsuccess = () => done(all.result); };
})));
/** The text comes within so many seconds. */
const seen = (where, seconds = 20) => where.first().waitFor({ timeout: seconds * 1000 }).then(() => true, () => false);
const question = (page, n) => page.locator(".box-question").nth(n);
const wanted = (name) => !process.argv[3] || process.argv[3].split(",").includes(name);
/** One part of the walk; when it breaks, the next one is walked all the same. */
async function part(name, walk) {
  if (!wanted(name)) return;
  try {
    await walk();
  } catch (e) {
    check(false, `part ${name}: ${e.message.split("\n")[0]}`);
  }
}
/** The browser has kept the program of the pages (public/school-sw.js): nothing more was added for two seconds. */
async function pagesKept(page) {
  const count = () => again(() => page.evaluate(async () => (await (await caches.open("uav-school-pages-1")).keys()).length));
  let n = await count();
  for (let same = 0, i = 0; i < 90 && same < 2; i++) {
    await sleep(1000);
    const now = await count();
    same = now === n && now > 0 ? same + 1 : 0;
    n = now;
  }
  return n;
}
const answer = async (page, n, choice) => page.locator(".box-question").nth(n).locator(".box-choice").nth(choice).click();

// A lesson that an earlier walk left running would lock the questions that were answered in it.
{
  const made = await context("teacher@haifa"), page = await open(made, "/");
  await again(() => page.evaluate(async () => {
    const as = { "X-Stand-In": "teacher@haifa", "Content-Type": "application/json" };
    for (const l of (await (await fetch("/school-api/box/overview", { headers: as })).json()).lessons.filter((l) => !l.ended_at))
      await fetch(`/school-api/classroom/sessions/${l.id}/do`, { method: "POST", headers: as, body: JSON.stringify({ what: "end" }) });
  }));
  await made.close();
}

// 1. The browser goes offline.
await part("1", async () => {
  const made = await context("student6@haifa");
  let page = await open(made, "/box/answers");
  await page.locator(".box-question").first().waitFor();
  check(await signBack(page), "the sign says that there is a line");
  const before = (await arrived(page)).length;
  console.log(`      the browser keeps ${await pagesKept(page)} files of the pages for a reload without a line`);
  await made.setOffline(true);
  const began = Date.now();
  check(await sign(page, "Offline"), `the line is cut: the sign says Offline after ${((Date.now() - began) / 1000).toFixed(1)} s`);
  await answer(page, 0, 0);
  await answer(page, 1, 0);
  await page.locator(".box-question").nth(1).getByText("Kept on this device").waitFor();
  const kept = await keptHere(page);
  check(kept.length === 2 && kept.every((k) => k.by && k.id), `two answers are kept on the device at once (${kept.length})`);
  check(kept.every((k) => k.sealed?.data && !/choice|box-\d/.test(JSON.stringify(k))), "and nobody can read them there: they are sealed");
  check(await page.getByText("2 answers wait here to be sent.").isVisible(), "the page says that two wait here");
  await picture(page, "1-offline-kept");
  await page.reload().catch(() => undefined);
  check(await seen(question(page, 1).getByText("Kept on this device")) && await sign(page, "Offline"), "a reload without a line: the page is there again, Offline, with the answers that wait");
  await answer(page, 2, 0);
  check(await seen(question(page, 2).getByText("Kept on this device")) && (await keptHere(page)).length === 3, "and the student can go on answering");
  await picture(page, "1-reload-offline");
  await page.close(); // the tab is closed while the line is still gone
  await made.setOffline(false);
  page = await open(made, "/box/answers");
  await page.locator(".box-question").first().waitFor();
  await page.locator(".box-question").nth(1).getByText("Saved in the school").waitFor({ timeout: 15000 }).catch(() => undefined);
  const now = await arrived(page);
  check(now.length === before + 3, `after a reload and a closed tab all three answers arrived, once each (${now.length - before} new)`);
  check((await keptHere(page)).length === 0, "and only then they were deleted on the device");
  await picture(page, "1-back-saved");
  await made.close();
});

// 2. A slow line, seen by the teacher.
await part("2", async () => {
  const made = await context("teacher@haifa");
  const page = await open(made, "/box");
  await page.locator(".box-now").waitFor();
  check(await sign(page, "Online"), "the teacher's sign says Online");
  // the line itself is slow, not the sending: the page counts from the moment in which its question has left (took() in line.ts)
  const line = await made.newCDPSession(page), slow = (latency) => line.send("Network.emulateNetworkConditions", { offline: false, latency, downloadThroughput: -1, uploadThroughput: -1 });
  await line.send("Network.enable");
  await slow(900);
  check(await sign(page, "Weak line", 30), "every probe takes 900 ms: the sign says Weak line");
  check((await page.locator(".box-now__works").innerText()).includes("Weak line"), "and one sentence says what works now");
  await picture(page, "2-weak");
  await slow(0);
  check(await sign(page, "Online", 90), "the line is good again: Online");
  await page.getByRole("heading", { name: "Changes of the line" }).waitFor();
  const list = page.locator("section.ks-card", { has: page.getByRole("heading", { name: "Changes of the line" }) });
  let changes = ""; // the page asks for its lists again only every few seconds
  for (let i = 0; i < 60 && !(changes.includes("Weak line") && changes.includes("Online")); i++) (await sleep(500), changes = await list.innerText());
  check(changes.includes("Weak line") && changes.includes("Online"), "the teacher's page names the changes of the line");
  await picture(page, "2-teacher-changes");
  await made.close();
});

// 2b. Three pages of one teacher, one cut: one change.
await part("2b", async () => {
  const made = await context("teacher2@haifa");
  const pages = [await open(made, "/box"), await open(made, "/box"), await open(made, "/")];
  for (const page of pages) await sign(page, "Online");
  const changes = () => again(() => pages[0].evaluate(async () => (await (await fetch("/school-api/box/overview", { headers: { "X-Stand-In": sessionStorage.getItem("uav-school-stand-in") } })).json()).changes));
  const began = Date.now(), mine = (all) => all.filter((c) => new Date(c.made_at).getTime() > began - 2000);
  await made.setOffline(true);
  for (const page of pages) check(await sign(page, "Offline"), "a page of the teacher says Offline");
  check(await seen(pages[0].getByText("Without line this cannot be asked now")) , "the teacher's page does not say how it stands while it has no line");
  await picture(pages[0], "2b-teacher-offline");
  await made.setOffline(false);
  for (const page of pages) check(await signBack(page), "and there is a line again");
  await sleep(4000);
  const now = mine(await changes());
  check(now.filter((c) => c.mode === "offline" && !c.practice).length === 1 && now.filter((c) => c.was === "offline" && !c.practice).length === 1, `one cut in three pages is listed once: ${now.map((c) => c.mode).join(", ")}`);
  await made.close();
});

// 3. The browser cannot write.
await part("3", async () => {
  const made = await context("student5@haifa");
  await made.addInitScript(() => { IDBObjectStore.prototype.put = () => { throw new DOMException("full", "QuotaExceededError"); }; });
  const page = await open(made, "/box/answers");
  await question(page, 3).waitFor();
  const before = (await arrived(page)).length;
  await made.setOffline(true);
  await sign(page, "Offline");
  await answer(page, 3, 0);
  check(await seen(question(page, 3).getByText("Kept on this device")), "the browser cannot write: the answer is held all the same");
  check(await seen(page.getByText("This browser keeps nothing when the tab is closed")), "and the page says that a closed tab would lose it");
  await picture(page, "3-cannot-write");
  await made.setOffline(false);
  check(await seen(question(page, 3).getByText("Saved in the school"), 30), "the line is back: it is saved in the school");
  check((await arrived(page)).length === before + 1, "once");
  await made.close();
});

// 4. One page hangs while it sends.
await part("4", async () => {
  const made = await context("student5@haifa");
  const stuck = await open(made, "/box/answers");
  await question(stuck, 4).waitFor();
  await sign(stuck, "Online");
  await stuck.route("**/school-api/box/answers", () => undefined); // never an answer
  await answer(stuck, 4, 0);
  const other = await open(made, "/box/answers");
  await question(other, 4).waitFor();
  const began = Date.now();
  check(await seen(question(other, 4).getByText("Saved in the school"), 60), `the sending of one page hangs: the other page has it in the school after ${((Date.now() - began) / 1000).toFixed(0)} s`);
  await made.close();
});

// 5. A real sign-in, and signing out without a line.
await part("5", async () => {
  const office = await context("principal@haifa"), desk = await open(office, "/");
  const card = await again(() => desk.evaluate(async () => {
    const as = { "X-Stand-In": "principal@haifa" };
    const row = (await (await fetch("/school-api/people/accounts", { headers: as })).json()).filter((r) => r.kind === "student").at(-1);
    return (await fetch(`/school-api/people/accounts/${row.id}/start`, { method: "POST", headers: as })).json();
  }));
  await office.close();
  const made = await context(""), page = await open(made, "/");
  const word = `walk-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`; // for this run only, never printed
  const next = await page.evaluate(async ([login, code, password]) => (await fetch("/school-api/people/start", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ login, code, password }) })).json(), [card.login, card.code, word]);
  check(next.next === "done", `a student signs in with a card and a password of his own (${next.next ?? next.code})`);
  await page.goto(`${BASE}#/box/answers`);
  await page.reload();
  const once = page.getByRole("button", { name: "Answer the questions again" }); // the same student was here in an earlier walk
  if (await once.waitFor({ timeout: 6000 }).then(() => true, () => false)) await once.click();
  const second = await open(made, "/");
  check(await seen(question(page, 0)) && await signBack(second), "two tabs of the student are open");
  await pagesKept(page);
  await made.setOffline(true);
  await sign(page, "Offline");
  await answer(page, 0, 0);
  await seen(question(page, 0).getByText("Kept on this device"));
  const calls = [];
  made.on("request", (r) => r.url().includes("/school-api/") && !r.url().includes("/box/ping") && calls.push(`${r.method()} ${new URL(r.url()).pathname}`));
  await signOut(page);
  await page.getByRole("button", { name: "Sign out all the same" }).click();
  check(await seen(page.getByText("You are signed out on this device."), 8), "Sign out without a line: the sign-in page is shown");
  check(await seen(page.getByText("There is no line now"), 10) && await seen(page.getByText("1 answer waits on this device.")), "it says that the school hears of it later, and that one answer waits here");
  check(await page.locator(INSIDE).count() === 0, "nobody can go on as this student");
  check(await seen(second.getByText("You are signed out on this device."), 8), "the other tab too");
  await picture(page, "5-signed-out-offline");
  await page.reload().catch(() => undefined);
  check(await seen(page.getByText("You are signed out on this device."), 10), "and after a reload without a line still");
  const third = await made.newPage();
  await third.goto(`${BASE}#/box/answers`).catch(() => undefined);
  await sleep(500);
  check(await third.locator(INSIDE).count() === 0, "a new tab does not open his pages either");
  await second.reload().catch(() => undefined);
  check(await seen(second.getByText("You are signed out on this device."), 10) && !(await his(second)).length, "nor the second tab after a reload, and it has forgotten him");
  await third.close();
  calls.length = 0;
  await made.setOffline(false);
  check(await seen(page.getByRole("tab").or(page.locator("form")), 20), "the line is back: the sign-in for the next person");
  check(calls[0] === "POST /school-api/people/sign-out", `and the first call of all was the sign-out (${calls[0]})`);
  const me = await page.evaluate(async () => (await fetch("/school-api/me", { credentials: "same-origin" })).status);
  check(me === 401, `the session has ended at the service (${me})`);
  check((await keptHere(page)).length === 1, "his answer still waits on the device, unsent");
  await picture(page, "5-back");
  const again2 = await page.evaluate(async ([login, password]) => (await fetch("/school-api/people/sign-in", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ login, password }) })).json(), [card.login, word]);
  check(again2.next === "done", "he signs in again");
  await page.goto(`${BASE}#/box/answers`);
  await page.reload();
  check(await seen(question(page, 0).getByText("Saved in the school"), 20), "and his answer is sent");

  // the other order: the line comes back for a moment, the service hears of the sign-out, and the line goes again
  await second.goto(`${BASE}#/box/answers`);
  await second.reload();
  check(await seen(question(second, 0)) && (await his(second)).length > 0, "both tabs are his again");
  await made.setOffline(true);
  await sign(page, "Offline");
  await signOut(page);
  check(await seen(page.getByText("You are signed out on this device."), 8) && await seen(second.getByText("You are signed out on this device."), 8), "Sign out without a line in the first tab: both say so");
  const heard = made.waitForEvent("response", { predicate: (r) => r.url().endsWith("/people/sign-out"), timeout: 20000 });
  await made.setOffline(false);
  const ended = (await heard).status();
  await made.setOffline(true);
  await sleep(4000);
  const nobody = async (tab) => (await tab.locator(`${INSIDE}, .box-question`).count()) === 0 && !(await his(tab)).length;
  check(await nobody(page) && await nobody(second), `the line was back for a moment (sign-out ${ended}) and is gone again: neither tab shows him`);
  await second.goto(`${BASE}#/box/answers`).catch(() => undefined);
  await second.reload().catch(() => undefined);
  await sleep(4000);
  check(await nobody(second), "nor after a reload of the second tab without a line, on the address of his answers");
  await picture(second, "5-second-tab-no-line");
  await made.setOffline(false);
  check(await seen(second.getByRole("tab").or(second.locator("form")), 30), "the line is back: the second tab asks who signs in");

  // and with a line
  await page.evaluate(async ([login, password]) => (await fetch("/school-api/people/sign-in", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ login, password }) })).json(), [card.login, word]);
  for (const tab of [page, second]) await tab.goto(`${BASE}#/box/answers`), await tab.reload(), await seen(question(tab, 0));
  await signOut(page);
  check(await seen(second.getByRole("tab").or(second.locator("form")), 20) && !(await his(second)).length && !(await his(page)).length, "a sign-out with a line: the second tab keeps nothing of him");
  await made.close();
});

// 5b. A quiz at home (module 5) goes through the same box.
await part("5b", async () => {
  const made = await context("student6@haifa"), page = await open(made, "/learning/mine");
  const of = (path) => again(() => page.evaluate(async (path) => (await fetch(`/school-api${path}`, { headers: { "X-Stand-In": "student6@haifa" } })).json(), path));
  await page.evaluate(() => fetch("/school-api/access/mine", { method: "DELETE", headers: { "X-Stand-In": "student6@haifa" } })); // in simple mode the dots of the questions are folded away
  await page.reload();
  const quiz = (await of("/learning/quizzes")).find((q) => q.place === "home" && q.state === "open" && !q.sent && !q.minutes);
  if (!quiz) console.log("skip  5b. a quiz at home: none is open for student6@haifa");
  else {
    await page.goto(`${BASE}#/learning/play/${quiz.id}`);
    if (!quiz.started) await page.getByRole("button", { name: "Start" }).click();
    await page.locator(".ln-dot").first().waitFor();
    const before = Object.keys((await of(`/learning/quizzes/${quiz.id}/play`)).answers).length;
    await pagesKept(page);
    await made.setOffline(true);
    await sign(page, "Offline");
    let given = 0;
    for (let i = 0; i < quiz.questions && given < 2; i++) {
      const dot = page.locator(".ln-dot").nth(i);
      if (await dot.evaluate((d) => d.classList.contains("ln-dot--done"))) continue;
      await dot.click();
      const field = page.locator(".ln-number"), one = page.locator(".ln-options input:not([disabled])");
      if (await field.count()) await field.fill("4");
      else if (await one.count()) await one.first().check();
      else continue;
      await page.getByRole("button", { name: "Save answer" }).click();
      given++;
      await sleep(400);
    }
    check(given === 2 && await seen(page.getByText("2 answers are kept on this device")), `a quiz at home without a line: ${given} answers are kept on this device`);
    await page.reload().catch(() => undefined);
    check(await seen(page.locator(".ln-dot")) && await seen(page.getByText("2 answers are kept on this device")), "after a reload without a line the quiz is there, and both answers still wait");
    await picture(page, "5b-quiz-offline");
    const other = await made.newPage(); // the next student at the same PC opens the same quiz
    await other.addInitScript(() => { try { sessionStorage.setItem("uav-school-stand-in", "student5@haifa"); } catch { /* not our page */ } });
    await made.setOffline(false);
    await other.goto(`${BASE}#/learning/play/${quiz.id}`);
    await sleep(3000);
    check(await other.getByText("kept on this device").count() === 0, "another student at the same PC neither sees nor sends them");
    await other.close();
    let there = 0;
    for (let i = 0; i < 20 && there !== before + 2; i++) (await sleep(1000), there = Object.keys((await of(`/learning/quizzes/${quiz.id}/play`)).answers).length);
    check(there === before + 2, `the line is back: both answers are in the quiz, once (${there - before} new)`);
    check(await seen(page.getByRole("button", { name: "Hand in" })) && await page.getByText("kept on this device").count() === 0, "and nothing waits on the device");
    await picture(page, "5b-quiz-back");
  }
  await made.close();
});

// 6. The service is stopped by the number of its process, and started again.
if (process.env.SCHOOL_PYTHON && wanted("6")) await part("6", async () => {
  const listening = () => {
    const line = execSync("netstat -ano -p tcp", { encoding: "utf8" }).split("\n").find((l) => l.includes(`127.0.0.1:${PORT} `) && l.includes("LISTENING"));
    return line ? Number(line.trim().split(/\s+/).at(-1)) : 0;
  };
  const made = await context("student7@haifa");
  const page = await open(made, "/box/answers");
  await page.locator(".box-question").first().waitFor();
  const before = (await arrived(page)).length;
  const service = listening();
  check(service > 0, `the service listens on ${PORT}, process ${service}`);
  process.kill(service);
  check(await sign(page, "Offline"), "the service is stopped: the sign says Offline");
  await answer(page, 2, 0);
  await page.locator(".box-question").nth(2).getByText("Kept on this device").waitFor();
  check((await keptHere(page)).length === 1, "the answer is kept on the device");
  await picture(page, "6-service-stopped");
  await goTo(page, "/people/mine"); // another page, and back: nothing is lost and nothing hangs
  await page.goto(`${BASE}#/box/answers`);
  check(await seen(page.locator(".box-question").nth(2).getByText("Kept on this device")), "another page and back: the answer still waits");
  const log = openSync(join(process.env.LOCALAPPDATA ?? ".", "UAvatar-school", `M${String(number).padStart(2, "0")}`, "app-again.log"), "a");
  const restarted = spawn(process.env.SCHOOL_PYTHON, ["-m", "school"], { cwd: repo, detached: true, stdio: ["ignore", log, log], windowsHide: true });
  restarted.unref();
  console.log(`      python -m school started again, process ${restarted.pid}: stop it by this number when you are done`);
  for (let i = 0; i < 90 && !listening(); i++) await sleep(1000);
  check(await signBack(page), "the service is back, and the sign says so");
  await page.locator(".box-question").nth(2).getByText("Saved in the school").waitFor({ timeout: 20000 }).catch(() => undefined);
  check((await arrived(page)).length === before + 1, "the kept answer arrived once");
  check((await keptHere(page)).length === 0, "and is gone from the device");
  await picture(page, "6-service-back");
  await made.close();
});
else console.log("skip  6. stopping the service: SCHOOL_PYTHON is not set, or the part is not asked for");

await browser.close();
console.log(failed ? `${failed} FAILED` : "all ok");
process.exit(failed ? 1 : 0);
