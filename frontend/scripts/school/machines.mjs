/**
 * What the page "Servers and GPUs" (module 15) DOES, tried in the installed Chrome while `python -m school` runs, as the stand-in of UAvatar's admin:
 * every tab opens; the places for GPUs say "not connected", "connected" or "running"; the money counter of a stand-in is marked as practice;
 * "Check now" looks again; "Look at Modal's lists" gives a stand-in a practice proof without any cloud; an alarm is read and acknowledged with a note,
 * and the service keeps who did it. In English on a laptop, in Hebrew on a large screen and in Arabic on a phone.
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
  const before = state.checked_at;
  const [answer] = await Promise.all([page.waitForResponse((r) => r.url().endsWith("/machines/check") && r.request().method() === "POST"), page.getByRole("button", { name: "Check now" }).click()]);
  check(answer.ok(), `"Check now" looks again (${answer.status()})`);
  check((await ask(page, "/machines/state")).checked_at !== before, "the time of the last check is new");

  const gpus = await tab(page, 1);
  const places = await gpus.locator(".mc-places .ks-card, .mc-places > *").count();
  check(places >= 5, `a card for each place for GPUs: Modal, RunPod, AMD, AceCloud, this PC's card (${places})`);
  const said = await gpus.innerText();
  check(/Not connected|Connected|Running/.test(said) && said.includes("RunPod"), "each place says not connected, connected or running");
  check(!/\$\s?\d/.test(said), "no dollars on the places");
  await page.getByRole("button", { name: "Look at Modal's lists" }).click();
  await gpus.getByText("practice", { exact: false }).first().waitFor({ timeout: 15000 });
  check(true, "a stand-in gets a practice proof, without any cloud");
  await picture(page, "1-gpus-en");

  const pc = await tab(page, 2);
  check((await pc.locator("[role=progressbar], progress, .ks-progress").count()) >= 3, "memory, processor and disk as bars");
  await picture(page, "1-pc-en");

  const money = await tab(page, 3);
  check((await money.innerText()).toLowerCase().includes("practice"), "the money of a stand-in is marked as practice numbers");
  await picture(page, "1-money-en");

  const alarms = await tab(page, 4);
  check((await alarms.innerText()).includes("An alarm comes when"), "the page says what an alarm is");
  const item = alarms.locator(".mc-alarm:not(.mc-alarm--done)").first();
  if (await item.count()) {
    const reading = item.getByRole("button", { name: "Mark as read" });
    if (await reading.count()) {
      const [r] = await Promise.all([page.waitForResponse((x) => /\/machines\/alarms\/[^/]+\/read$/.test(x.url())), reading.click()]);
      check(r.ok(), "an alarm is marked as read");
    }
    await item.getByRole("button", { name: "Acknowledge" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Note").fill("Practice: seen in the test of the page.");
    const [r] = await Promise.all([page.waitForResponse((x) => /\/machines\/alarms\/[^/]+\/acknowledge$/.test(x.url())), dialog.getByRole("button", { name: "Acknowledge" }).click()]);
    check(r.ok(), "an alarm is acknowledged with a note");
    const id = r.url().split("/").at(-2);
    const kept = (await ask(page, "/machines/alarms?page=1&only_open=false")).alarms.find((a) => a.id === id);
    check(!!kept?.read_by && !!kept?.acknowledged_by && kept?.note.startsWith("Practice:"), `the service keeps who read it and who acknowledged it (${kept?.read_by} / ${kept?.acknowledged_by})`);
    await alarms.getByText("Read by", { exact: false }).first().waitFor();
    check(true, "the page shows who has seen it");
  } else {
    check(true, "no open alarm on this PC to acknowledge");
  }
  await picture(page, "1-alarms-en");
  await context.close();
}

// 2. Hebrew on a large screen, Arabic on a phone: the places and the alarms, nothing wider than the screen.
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
