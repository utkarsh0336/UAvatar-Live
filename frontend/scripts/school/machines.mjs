/**
 * What the page "Servers and GPUs" (module 15) DOES, tried in the installed Chrome while `python -m school` runs, as the stand-in of UAvatar's admin:
 * every tab opens; the places for GPUs say "not connected", "connected" or "running"; the money counter of a stand-in is marked as practice;
 * "Check now" looks again; "Look at Modal's lists" gives a stand-in a practice proof without any cloud; an alarm is marked as seen with a note,
 * and the service keeps who did it. "Works" always has the time of its answer; when the database or the service falls silent (here: only for this page), the open page
 * says so within a minute and never goes on with "Works". In English on a laptop, in Hebrew on a large screen and in Arabic on a phone.
 *
 *   node scripts/school/machines.mjs [folder for pictures]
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

// one browser at a time on a PC, as in verify-school.mjs
for (let said = false; ; said = true) {
  const door = createServer().unref();
  if (await new Promise((free) => door.once("error", () => free(false)).listen(5299, "127.0.0.1", () => free(true)))) break;
  if (!said) console.log("Another session is looking at its pages. Waiting ...");
  await new Promise((next) => setTimeout(next, 2000));
}

let failed = 0;
const check = (ok, what) => (console.log(`${ok ? "ok  " : "FAIL"}  ${what}`), ok || failed++);
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: process.env.CI ? ["--no-sandbox"] : [] });
const picture = async (page, name) => OUT && page.screenshot({ path: join(OUT, `${name}.png`), fullPage: true });
const ADMIN = "platform@uavatar";

async function open(language, viewport = { width: 1366, height: 768 }) {
  const context = await browser.newContext({ viewport, reducedMotion: "reduce" });
  await context.addInitScript(([l, n]) => (localStorage.setItem("uav-school-language", l), sessionStorage.setItem("uav-school-stand-in", n)), [language, ADMIN]);
  const page = await context.newPage();
  page.on("pageerror", (e) => check(false, `no mistake in the page: ${e.message}`));
  await page.goto(`${BASE}#/machines`);
  await page.locator(".mc-panel").first().waitFor();
  return { page, context };
}
const ask = (page, path) =>
  page.evaluate(async (path) => (await fetch(`/school-api${path}`, { headers: { "X-Stand-In": sessionStorage.getItem("uav-school-stand-in") } })).json(), path);
const tab = async (page, n) => {
  await page.getByRole("tab").nth(n).click();
  await page.locator("[role=tabpanel]:not([hidden]) .mc-panel").waitFor();
  return page.locator("[role=tabpanel]:not([hidden])");
};
const narrow = (page, width) => page.evaluate((w) => document.documentElement.scrollWidth <= w, width);

// 1. English, laptop: the tabs, "Check now", the practice proof, an alarm read and acknowledged.
{
  const { page, context } = await open("en");
  const state = await ask(page, "/machines/state");
  check(state.looks_only === true && state.stand_in === true, "the service says it only looks, and that this is a stand-in");
  const sum = await page.locator("main .ks-notice b").first().innerText();
  check(/^(Everything works\.|One thing needs a look:|\d+ things need a look:|Nobody has looked)/.test(sum), `one sentence on top says whether all is well: "${sum}"`);
  const before = state.checked_at;
  const [answer] = await Promise.all([page.waitForResponse((r) => r.url().endsWith("/machines/check") && r.request().method() === "POST"), page.getByRole("button", { name: "Check now" }).click()]);
  check(answer.ok(), `"Check now" looks again (${answer.status()})`);
  check((await ask(page, "/machines/state")).checked_at !== before, "the time of the last check is new");

  const gpus = await tab(page, 1);
  const places = await gpus.locator(".mc-places .ks-card, .mc-places > *").count();
  check(places >= 5, `a card for each place for GPUs: Modal, RunPod, AMD, AceCloud, this PC's card (${places})`);
  const said = await gpus.innerText();
  check(/Not connected|Set up, not asked/.test(said) && said.includes("RunPod"), "each place says not connected, set up, connected, running or may still run");
  check(!/\$\s?\d/.test(said), "no dollars on the places");
  await page.getByRole("button", { name: "Look at Modal's lists" }).click();
  await gpus.getByText("Practice: invented, no cloud was asked.").first().waitFor({ timeout: 15000 });
  check(true, "a stand-in gets a practice proof, without any cloud");
  await picture(page, "1-gpus-en");

  const pc = await tab(page, 2);
  check((await pc.locator("[role=progressbar], progress, .ks-progress").count()) >= 3, "memory, processor and disk as bars");
  await picture(page, "1-pc-en");

  const money = await tab(page, 3);
  const counted = await money.innerText();
  check(counted.toLowerCase().includes("practice") && !counted.includes("from its ledger"), "the money of a stand-in is marked as practice numbers, and nothing says it was read from a ledger");
  check(/Storage of the models until now/.test(counted) && /Storage still to come/.test(counted), "the storage stands in the sum by name");
  await picture(page, "1-money-en");

  const alarms = await tab(page, 4);
  check((await alarms.innerText()).includes("An alarm comes when"), "the page says what an alarm is");
  check(page.url().endsWith("tab=alarms"), "the tab stands in the address");
  const item = alarms.locator(".mc-alarm:has(button)").first();
  if (await item.count()) {
    await item.getByRole("button", { name: "Mark as seen" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Note").fill("Practice: seen in the test of the page.");
    const [r] = await Promise.all([page.waitForResponse((x) => /\/machines\/alarms\/[^/]+\/acknowledge$/.test(x.url())), dialog.getByRole("button", { name: "Mark as seen" }).click()]);
    check(r.ok(), "an alarm is marked as seen with a note");
    const id = r.url().split("/").at(-2);
    const kept = (await ask(page, "/machines/alarms?page=1&only_open=false")).alarms.find((a) => a.id === id);
    check(!!kept?.read_by && !!kept?.acknowledged_by && kept?.note.startsWith("Practice:"), `the service keeps who read it and who acknowledged it (${kept?.read_by} / ${kept?.acknowledged_by})`);
    await alarms.getByText("Seen by", { exact: false }).first().waitFor();
    check(true, "the page shows who has seen it");
  } else {
    check(true, "no open alarm on this PC to acknowledge");
  }
  await picture(page, "1-alarms-en");
  await context.close();
}

// 2. The line falls silent while the page is open: first the database, then everything. Only this page is cut off, the service of the others runs on.
{
  const { page, context } = await open("en");
  const first = page.locator(".mc-panel").first(), table = () => first.innerText();
  check(/Works\s+answered/.test(await table()), '"Works" stands with the time of its answer');
  const until = async (say, what) => {
    const began = Date.now();
    await page.getByText(say, { exact: false }).first().waitFor({ timeout: 60000 }).catch(() => {});
    const seconds = Math.round((Date.now() - began) / 1000), seen = await table();
    return { seconds, seen, there: await page.getByText(say, { exact: false }).count(), what };
  };
  await page.route("**/machines/state", (r) => r.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ say: "", do: "", code: "no_database" }) }));
  const gone = await until("The database of the school has not answered since");
  check(gone.there && gone.seconds < 60 && /Database\s+Down/.test(gone.seen) && /School service\s+Works/.test(gone.seen) && /School pages\s+Not checked/.test(gone.seen), `without the database: down, the rest not checked (${gone.seconds} s)`);
  await picture(page, "3-no-database-en");
  await page.unroute("**/machines/state");
  await page.route("**/machines/state", () => {}); // never an answer, as from a computer that is gone
  const silent = await until("The school's service has not answered since");
  check(silent.there && silent.seconds < 60 && !/Works|Slow/.test(silent.seen), `without the service nothing "Works" any more (${silent.seconds} s)`);
  await picture(page, "3-silent-en");
  await page.unroute("**/machines/state");
  const back = Date.now();
  while ((await page.getByText("The school's service has not answered since").count()) && Date.now() - back < 60000) await page.waitForTimeout(500);
  check(Date.now() - back < 40000 && /School service\s+Works/.test(await table()), `the page finds the service again by itself, although one question never got an answer (${Math.round((Date.now() - back) / 1000)} s)`);
  await context.close();
}

// 3. Hebrew on a large screen, Arabic on a phone: the places and the alarms, nothing wider than the screen.
for (const [language, viewport, name] of [["he", { width: 1920, height: 1080 }, "large"], ["ar", { width: 390, height: 844 }, "phone"]]) {
  const { page, context } = await open(language, viewport);
  check((await page.evaluate(() => document.documentElement.dir)) === "rtl", `${language}: from right to left`);
  for (const [n, part] of [[1, "gpus"], [3, "money"], [4, "alarms"]]) {
    await tab(page, n);
    check(await narrow(page, viewport.width), `${language}, ${name}: the ${part} are not wider than the screen`);
    await picture(page, `2-${part}-${language}-${name}`);
  }
  await context.close();
}

await browser.close();
console.log(failed ? `${failed} faults` : "PASS  the page Servers and GPUs does what it says");
process.exit(failed ? 1 : 0);
