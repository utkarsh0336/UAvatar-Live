/**
 * What module 9 (offline mode and sync) DOES, tried in the installed Chrome while `python -m school` runs, by cutting the line for real:
 *   1. the browser goes offline (context.setOffline): the sign says Offline, an answer is kept on the device, survives a reload and a closed tab,
 *      and arrives once when the line is back;
 *   2. a slow line (every probe waits 900 ms): the sign says Weak line, and Online again afterwards; the teacher's page names the changes;
 *   3. the service itself is stopped by the number of its process: answers are kept; `python -m school` is started again, and they arrive once.
 *
 *   SCHOOL_PYTHON=<python of the school> node scripts/school/box.mjs [folder for pictures]
 *
 * Step 3 stops the app that runs (its service, and with it its pages) and starts a new one, which it leaves running; its process number is printed.
 */
import { spawn, execSync } from "node:child_process";
import { mkdirSync, openSync, readFileSync } from "node:fs";
import { createServer } from "node:net";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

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
  await new Promise((next) => setTimeout(next, 2000));
}

let failed = 0;
const check = (ok, what) => (console.log(`${ok ? "ok  " : "FAIL"}  ${what}`), ok || failed++);
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: process.env.CI ? ["--no-sandbox"] : [] });
const picture = async (page, name) => OUT && page.screenshot({ path: join(OUT, `${name}.png`), fullPage: true });
const sleep = (ms) => new Promise((later) => setTimeout(later, ms));

async function context(who, language = "en") {
  const made = await browser.newContext({ viewport: { width: 1366, height: 768 }, reducedMotion: "reduce" });
  // the error page of the browser (a reload without line) has no storage: nothing to set there
  await made.addInitScript(([l, n]) => { try { localStorage.setItem("uav-school-language", l); sessionStorage.setItem("uav-school-stand-in", n); } catch { /* not our page */ } }, [language, who]);
  return made;
}
async function open(made, path) {
  const page = await made.newPage();
  page.on("pageerror", (e) => check(false, `no mistake in the page: ${e.message}`));
  await page.goto(`${BASE}#${path}`);
  return page;
}
/** The words of the sign in the header, as soon as they are these: the mode changes only when it has held for some seconds. */
const sign = (page, words, seconds = 20) => page.locator(".box-sign").filter({ hasText: words }).first().waitFor({ timeout: seconds * 1000 }).then(() => true, () => false);
/** A page may reload by itself when the pages come back (Vite does so): ask again then. */
const again = async (ask) => { for (let i = 0; ; i++) { try { return await ask(); } catch (e) { if (i > 5) throw e; await sleep(1500); } } };
/** What the service has of this student, asked by a page that has a line. */
const arrived = (page) => again(() => page.evaluate(async () => (await (await fetch("/school-api/box/questions", { headers: { "X-Stand-In": sessionStorage.getItem("uav-school-stand-in") } })).json()).mine));
const keptHere = (page) => again(() => page.evaluate(() => new Promise((done) => {
  const asked = indexedDB.open("uav-school-box", 1);
  asked.onupgradeneeded = () => asked.result.createObjectStore("kept", { keyPath: "id" });
  asked.onsuccess = () => { const all = asked.result.transaction("kept").objectStore("kept").getAll(); all.onsuccess = () => done(all.result); };
})));
const answer = async (page, n, choice) => page.locator(".box-question").nth(n).locator(".box-choice").nth(choice).click();

// 1. The browser goes offline.
{
  const made = await context("student6@haifa");
  let page = await open(made, "/box/answers");
  await page.locator(".box-question").first().waitFor();
  check(await sign(page, "Online"), "the sign says Online");
  const before = (await arrived(page)).length;
  await made.setOffline(true);
  const began = Date.now();
  check(await sign(page, "Offline"), `the line is cut: the sign says Offline after ${((Date.now() - began) / 1000).toFixed(1)} s`);
  await answer(page, 0, 0);
  await answer(page, 1, 0);
  await page.locator(".box-question").nth(1).getByText("Kept on this device").waitFor();
  const kept = await keptHere(page);
  check(kept.length === 2 && kept.every((k) => k.by && k.id), `two answers are kept on the device at once (${kept.length})`);
  check(await page.getByText("2 answers wait here to be sent.").isVisible(), "the page says that two wait here");
  await picture(page, "1-offline-kept");
  await page.reload().catch(() => undefined); // without line the page itself cannot load
  await page.close(); // the tab is closed while the line is still gone
  await made.setOffline(false);
  page = await open(made, "/box/answers");
  await page.locator(".box-question").first().waitFor();
  await page.locator(".box-question").nth(1).getByText("Saved in the school").waitFor({ timeout: 15000 }).catch(() => undefined);
  const now = await arrived(page);
  check(now.length === before + 2, `after a reload and a closed tab both answers arrived, once each (${now.length - before} new)`);
  check((await keptHere(page)).length === 0, "and only then they were deleted on the device");
  await picture(page, "1-back-saved");
  await made.close();
}

// 2. A slow line, seen by the teacher.
{
  const made = await context("teacher@haifa");
  const page = await open(made, "/box");
  await page.locator(".box-now").waitFor();
  check(await sign(page, "Online"), "the teacher's sign says Online");
  await made.route("**/school-api/box/ping**", async (route) => (await sleep(900), route.continue()));
  check(await sign(page, "Weak line", 30), "every probe takes 900 ms: the sign says Weak line");
  check((await page.locator(".box-now__works").innerText()).includes("The line is weak"), "and one sentence says what works now");
  await picture(page, "2-weak");
  await made.unroute("**/school-api/box/ping**");
  check(await sign(page, "Online", 30), "the line is good again: Online");
  await page.getByRole("heading", { name: "Changes of the line" }).waitFor();
  await page.waitForFunction(() => document.body.innerText.includes("Weak line") && document.querySelectorAll(".box-now ~ * table").length > 0, null, { timeout: 15000 }).catch(() => undefined);
  const changes = await page.locator("section.ks-card", { has: page.getByRole("heading", { name: "Changes of the line" }) }).innerText();
  check(changes.includes("Weak line") && changes.includes("Online"), "the teacher's page names the changes of the line");
  await picture(page, "2-teacher-changes");
  await made.close();
}

// 3. The service is stopped by the number of its process, and started again.
if (process.env.SCHOOL_PYTHON) {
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
  await picture(page, "3-service-stopped");
  const log = openSync(join(process.env.LOCALAPPDATA ?? ".", "UAvatar-school", `M${String(number).padStart(2, "0")}`, "app-again.log"), "a");
  const restarted = spawn(process.env.SCHOOL_PYTHON, ["-m", "school"], { cwd: repo, detached: true, stdio: ["ignore", log, log], windowsHide: true });
  restarted.unref();
  console.log(`      python -m school started again, process ${restarted.pid}: stop it by this number when you are done`);
  for (let i = 0; i < 90 && !listening(); i++) await sleep(1000);
  check(await sign(page, "Online", 60), "the service is back: Online");
  await page.locator(".box-question").nth(2).getByText("Saved in the school").waitFor({ timeout: 20000 }).catch(() => undefined);
  check((await arrived(page)).length === before + 1, "the kept answer arrived once");
  check((await keptHere(page)).length === 0, "and is gone from the device");
  await picture(page, "3-service-back");
  await made.close();
} else console.log("skip  3. stopping the service: SCHOOL_PYTHON is not set");

await browser.close();
console.log(failed ? `${failed} FAILED` : "all ok");
process.exit(failed ? 1 : 0);
