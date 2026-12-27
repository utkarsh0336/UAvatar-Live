/**
 * The private page "His look" (/home/look) in the browser, while `python -m school` runs: with all files, with only a film, without a film (the practice lesson in its place),
 * with a clip that is missing and with nothing at all, in English, Hebrew and Arabic, on a laptop, a large screen and a phone. Then what its buttons do, and the links that lead there.
 * It needs a folder look/ in the data of this service, and puts look.json back as it was. Practice files, drawn: python -m school.modules.home.tests.look_files <folder> <ffmpeg>
 *
 *   node scripts/school/look.mjs [folder for pictures]        SCREEN=phone LANGUAGE=he STATE=all: only these. ONLY=buttons: only what the buttons do
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync, renameSync } from "node:fs";
import { createRequire } from "node:module";
import { createServer } from "node:net";
import { homedir } from "node:os";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const here = dirname(fileURLToPath(import.meta.url)), repo = join(here, "../../..");
const AXE = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");
const fromFile = () => {
  try { return Number(Buffer.from(readFileSync(join(repo, ".module")).filter((b) => b !== 0)).toString("latin1").match(/\d{1,2}/)?.[0] ?? 0); } catch { return 0; }
};
const number = Number(basename(repo).match(/^M(\d\d)/)?.[1] ?? fromFile());
const BASE = process.env.BASE_URL ?? `http://127.0.0.1:${process.env.SCHOOL_PAGE ?? 5300 + number}/school.html`;
const home = process.env.LOCALAPPDATA ? join(process.env.LOCALAPPDATA, "UAvatar-school") : join(homedir(), ".local/share/uavatar-school");
const LOOK = join(process.env.UAVATAR_SCHOOL_DATA ?? join(home, `M${String(number).padStart(2, "0")}`), "look"), FILE = join(LOOK, "look.json");
if (!existsSync(FILE)) throw new Error(`There is no ${FILE}. See the first lines of this script.`);
const [OUT = ""] = process.argv.slice(2);
if (OUT) mkdirSync(OUT, { recursive: true });
const { SCREEN, LANGUAGE, STATE, ONLY } = process.env;
const SCREENS = { computer: { width: 1366, height: 768 }, wide: { width: 1920, height: 1080 }, phone: { width: 390, height: 844 } };

const before = readFileSync(FILE, "utf8"), all = JSON.parse(before.replace(/^\uFEFF/, ""));
const lost = structuredClone(all);
lost.clips[0].old.file = "not-here.mp4";
if (lost.clips[1]) lost.clips[1].new.file = "not-here.mp4";
const STATES = { all, film: { made: all.made, film: all.film }, nofilm: { ...all, film: null }, missing: lost, nothing: null };
/** How many clips look.json names that are not on this PC. A pair without both is left out. */
const missing = (state) => (state?.clips ?? []).map((p) => [p.old, p.new].filter((c) => !c?.file || !existsSync(join(LOOK, c.file))).length).reduce((n, gone) => n + (gone === 1), 0);
const set = (state) => {
  if (!STATES[state]) return existsSync(FILE) && renameSync(FILE, `${FILE}.away`);
  writeFileSync(FILE, JSON.stringify(STATES[state]));
};
const back = () => (writeFileSync(FILE, before), existsSync(`${FILE}.away`) && renameSync(`${FILE}.away`, FILE), writeFileSync(FILE, before));

for (let said = false; ; said = true) { // one browser at a time on this PC, as scripts/verify-school.mjs does
  const door = createServer().unref();
  if (await new Promise((free) => door.once("error", () => free(false)).listen(5299, "127.0.0.1", () => free(true)))) break;
  if (!said) console.log("Another session is looking at its pages. Waiting ...");
  await new Promise((next) => setTimeout(next, 500));
}

let failed = 0, looked = 0;
const wrong = (where, what) => (console.log(`FAIL  ${where}: ${what}`), failed++);
const must = (true_, where, what) => true_ || wrong(where, what);
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: process.env.CI ? ["--no-sandbox"] : [] });

async function open(screen, language, calm = true) {
  const viewport = SCREENS[screen];
  const context = await browser.newContext({ viewport, reducedMotion: calm ? "reduce" : "no-preference", isMobile: screen === "phone", hasTouch: screen === "phone" });
  await context.addInitScript((l) => localStorage.setItem("uav-school-language", l), language);
  const page = await context.newPage(), seen = [];
  page.on("pageerror", (e) => seen.push(e.message));
  page.on("console", (m) => m.type() === "error" && !/401/.test(m.text()) && seen.push(m.text()));
  await page.goto(BASE);
  const as = async (who, path) => {
    await page.evaluate((n) => sessionStorage.setItem("uav-school-stand-in", n), who);
    await page.goto(`${BASE}#${path}`);
    await page.reload();
    await page.waitForFunction(() => document.querySelector("main") && !document.querySelector(".ks-busy"), null, { timeout: 15000 });
    await page.waitForLoadState("networkidle");
  };
  return { context, page, seen, as, viewport };
}

async function look(page, where, seen, viewport) {
  looked++;
  await page.waitForTimeout(400);
  const found = await page.evaluate((width) => ({
    wide: document.documentElement.scrollWidth - width,
    keys: [...new Set((document.body.innerText.match(/\b[a-z]+(\.[a-z_]+)+\b/g) ?? []).filter((k) => !/\.(example|com|org|html|json)$/.test(k)))],
    holes: document.body.innerText.match(/\{\w+\}/g) ?? [],
    heads: document.querySelectorAll("h1").length,
    ai: !!document.querySelector(".hl-top .hl-ai") && [...document.querySelectorAll(".hl-frame__picture, .hl-side__stage:not(.hl-side__stage--gone)")].every((f) => f.querySelector(".hl-chip")),
    broken: [...document.images].filter((i) => i.complete && !i.naturalWidth).length,
    // words that do not fit into their own button, pill or chip
    cut: [...document.querySelectorAll("button, .ks-pill, .hl-chip, .hl-ai, .uav-btn, .hl-side__which, h1, h2, h3")].filter((e) => e.scrollWidth > e.clientWidth + 1 && e.clientWidth && getComputedStyle(e).display !== "inline" && !e.closest(".ks-hidden") && !e.matches(".ks-hidden")).map((e) => e.className || e.tagName),
  }), viewport.width);
  must(found.wide <= 0, where, `${found.wide} px wider than the screen`);
  must(!found.keys.length, where, `without a text: ${found.keys.join(", ")}`);
  must(!found.holes.length, where, `a text was not filled in: ${found.holes.join(", ")}`);
  must(found.heads === 1, where, `has ${found.heads} h1`);
  must(found.ai, where, '"AI-made" is missing at the top or in a frame');
  must(!found.broken, where, `${found.broken} pictures are broken`);
  must(!found.cut.length, where, `text cut off in ${found.cut.join(" | ")}`);
  await page.evaluate(AXE);
  const { violations } = await page.evaluate(() => window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] }));
  for (const v of violations) wrong(where, `${v.id}: ${v.help} (${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ")})`);
  for (const e of seen.splice(0)) wrong(where, e);
  if (OUT) {
    const file = join(OUT, where.replace(/[^\w]+/g, "_"));
    await page.screenshot({ path: `${file}_first.png` });
    await page.screenshot({ path: `${file}_full.png`, fullPage: true });
  }
}

const times = (page) => page.locator(".hl-pair").first().locator("video").evaluateAll((v) => v.map((x) => ({ at: x.currentTime, plays: !x.paused, ended: x.ended, muted: x.muted })));

async function buttons() {
  const where = "buttons";
  set("all");
  const { context, page, seen, as } = await open("computer", "en", false);
  await as("platform@uavatar", "/home/look");
  must(!(await page.locator("video, audio").evaluateAll((v) => v.some((x) => !x.paused))), where, "something plays by itself");
  // a pair: one button, both from the same moment, again and again
  const pair = page.locator(".hl-pair").first(), both = pair.locator("header button");
  must((await pair.locator("button").count()) === 1, where, "a pair has more than one button");
  await both.focus();
  await page.keyboard.press("Enter");
  await page.waitForFunction(() => [...document.querySelectorAll(".hl-pair")][0].querySelectorAll("video").length === 2 && [...[...document.querySelectorAll(".hl-pair")][0].querySelectorAll("video")].every((v) => v.currentTime > 0.3), null, { timeout: 15000 }).catch(() => wrong(where, "the pair does not play"));
  const [a, b] = await times(page);
  console.log(`note  a pair after its button: old at ${a.at.toFixed(3)} s, new at ${b.at.toFixed(3)} s`);
  must(Math.abs(a.at - b.at) < 0.08, where, `old at ${a.at}, new at ${b.at}`);
  must(a.muted && b.muted, where, "a clip has sound");
  must((await both.innerText()) === "Stop both", where, `the button says ${await both.innerText()}`);
  const cut = await pair.locator("canvas").first().evaluate((c) => { const d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data; let clear = 0, solid = 0; for (let i = 3; i < d.length; i += 4) d[i] < 20 ? clear++ : d[i] > 235 && solid++; return { clear: clear / (d.length / 4), solid: solid / (d.length / 4) }; });
  must(cut.clear > 0.1 && cut.solid > 0.1, where, `the clip is not cut out: ${JSON.stringify(cut)}`);
  must(await pair.locator("video").evaluateAll((v) => v.every((x) => getComputedStyle(x).display === "none")), where, "the file itself, with its green and its outline, lies over the clip");
  const picture = () => pair.locator("canvas").evaluateAll((c) => c.map((x) => x.toDataURL().length + x.toDataURL().slice(-4000)));
  const first = await picture();
  await page.waitForTimeout(700);
  const later = await picture();
  must(first.length === 2 && first.every((p, i) => p !== later[i]), where, "the clip plays, but its picture stands still");
  if (OUT) await pair.screenshot({ path: join(OUT, "pair_plays.png") });
  const long = await pair.locator("video").evaluateAll((v) => Math.max(...v.map((x) => x.duration)));
  await page.waitForTimeout(long * 1000 + 400);
  const again = await times(page);
  must(again.some((v) => v.plays) && again.every((v) => v.at < long - 0.05), where, `the pair does not begin again: ${JSON.stringify(again)}`);
  must(Math.abs(again[0].at - again[1].at) < 0.1, where, `the second round is not together: ${JSON.stringify(again)}`);
  // what begins stops the one before
  await page.locator(".hl-frame .hl-bar__play").first().click();
  await page.waitForFunction(() => document.querySelector(".hl-frame video").currentTime > 0.8, null, { timeout: 15000 }).catch(() => wrong(where, "the film does not play"));
  must((await times(page)).every((v) => !v.plays), where, "the pair goes on while the film plays");
  if (all.film.lines) must(await page.locator(".hl-frame__words").count(), where, "the film shows no caption");
  if (OUT) await page.screenshot({ path: join(OUT, "film_plays.png") });
  await page.getByRole("button", { name: "Sound" }).first().click();
  must(await page.locator(".hl-frame video").first().evaluate((v) => v.muted), where, "the sound does not go off");
  await page.getByRole("button", { name: "Full screen" }).first().click();
  await page.waitForTimeout(700);
  must(await page.evaluate(() => document.fullscreenElement?.classList.contains("hl-frame") && !!document.fullscreenElement.querySelector(".hl-chip")), where, 'the full screen does not hold the frame with "AI-made"');
  if (OUT) await page.screenshot({ path: join(OUT, "film_full_screen.png") });
  await page.getByRole("button", { name: "Leave full screen" }).click();
  // the recording: a click on a line jumps there, and the line that sounds is marked
  const lines = page.locator(".hl-said button"), third = all.recording.lines[2].at;
  await lines.nth(2).focus();
  await page.keyboard.press("Enter");
  await page.waitForFunction((at) => document.querySelector(".hl-talk audio, .hl-talk video").currentTime > at + 0.2, third, { timeout: 15000 }).catch(() => wrong(where, "a line does not jump"));
  const at = await page.locator(".hl-talk audio, .hl-talk video").evaluate((v) => v.currentTime);
  must(at >= third && at < third + 1.5, where, `the third line begins at ${third}, it plays at ${at}`);
  must((await lines.nth(2).getAttribute("aria-current")) === "true", where, "the line that sounds is not marked");
  must(await page.locator(".hl-frame video").first().evaluate((v) => v.paused), where, "the film goes on under the recording");
  const fourth = all.recording.lines[3].at;
  await page.waitForFunction(() => document.querySelectorAll(".hl-said button")[3].getAttribute("aria-current") === "true", null, { timeout: (fourth - third + 2) * 1000 }).catch(() => wrong(where, "the mark does not go on with the sound"));
  if (OUT) await page.locator("#hl-talk").screenshot({ path: join(OUT, "talk_plays.png") });
  for (const e of seen.splice(0)) wrong(where, e);
  // the links that lead there, and who does not get in
  await as("principal@cedar", "/home/show?step=6");
  await page.locator(".ho-show-link", { hasText: "His look" }).getByRole("button").click();
  await page.waitForSelector(".hl-hero h1", { timeout: 15000 }).catch(() => wrong(where, "step 6 of the show does not lead there"));
  await page.getByRole("link", { name: "Back to the show" }).click();
  await page.waitForSelector(".ho-stage", { timeout: 15000 }).catch(() => wrong(where, "there is no way back to the show"));
  await as("platform@uavatar", "/home/modules");
  await page.locator('article[aria-labelledby="ho-mod-1"] a', { hasText: "His look" }).click();
  await page.waitForSelector(".hl-hero h1", { timeout: 15000 }).catch(() => wrong(where, "card 1 does not lead there"));
  await as("teacher@cedar", "/home/modules");
  must(await page.locator('article[aria-labelledby="ho-mod-1"] button', { hasText: "His look" }).count(), where, "card 1 has no link for a teacher");
  await as("teacher@cedar", "/home/look");
  must(!(await page.locator(".hl").count()) && /do not have the right/.test(await page.locator("body").innerText()), where, "a teacher is not refused");
  for (const e of seen.splice(0)) wrong(where, e);
  set("nothing");
  for (const [who, path] of [["platform@uavatar", "/home/modules"], ["principal@cedar", "/home/show?step=6"]]) {
    await as(who, path);
    must(!/His look/.test(await page.locator("body").innerText()), where, `${path} promises the page although nothing is there`);
  }
  for (const e of seen.splice(0)) wrong(where, `with nothing there: ${e}`);
  await context.close();
}

try {
  if (ONLY !== "buttons")
    for (const screen of Object.keys(SCREENS).filter((s) => !SCREEN || s === SCREEN))
      for (const language of ["en", "he", "ar"].filter((l) => !LANGUAGE || l === LANGUAGE)) {
        const { context, page, seen, as, viewport } = await open(screen, language);
        for (const state of Object.keys(STATES).filter((s) => !STATE || s === STATE)) {
          set(state);
          await as("platform@uavatar", "/home/look");
          const where = `look ${state}, ${language}, ${screen}`;
          must((await page.locator(".hl-frame--lesson").count()) === (state === "nofilm" || state === "nothing" ? 1 : 0), where, "the practice lesson stands only in the place of a film that is missing");
          must((await page.locator(".hl-side__stage--gone").count()) === missing(STATES[state]), where, "a clip that is missing is not said, or one that is there is");
          await look(page, where, seen, viewport);
        }
        await context.close();
      }
  if (!ONLY || ONLY === "buttons") await buttons();
} finally {
  back();
  await browser.close();
}
console.log(failed ? `${failed} faults on ${looked} pages` : `PASS  "His look":${looked ? ` ${looked} pages, nothing cut off, nothing too wide, no mistake in the console, no fault of WCAG 2.2 AA that a program can find.` : ""}${ONLY && ONLY !== "buttons" ? "" : " Its buttons and the links there do what they say."}`);
process.exit(failed ? 1 : 0);
