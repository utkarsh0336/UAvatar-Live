// Walks through every page, tab and dialog of the panels: errors, sideways scrolling, accessibility, and the whole release way.
//   node panels/scripts/check.mjs            (from frontend/, needs the build in panels/dist and Chrome)
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { chromium } from "playwright-core";
const here = dirname(fileURLToPath(import.meta.url)), axe = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");
const url = process.env.URL ?? pathToFileURL(resolve(here, "../dist/index.html")).href, only = process.argv[2];
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", args: ["--disable-gpu"] }); // the GPU may be busy with a render
const bad = new Map(), say = (what, where) => bad.set(what, [...(bad.get(what) ?? []), where]);
const look0 = process.env.LOOK ?? "light"; // LOOK=dark: the dark look
const [slice, slices] = (process.env.SLICE ?? "0/1").split("/").map(Number); // SLICE=0/4 to 3/4: the dialogs in four runs beside each other
const part = process.argv[3]; // one panel only
const ME = { admin: "mira", dev: "tomas", quality: "leila", live: "amara" }, KEY = "uav-panels-1", PANELS = Object.keys(ME).filter((p) => !part || p === part);
async function open(width, height, me = ME) {
  const ctx = await browser.newContext({ viewport: { width, height }, reducedMotion: "reduce", hasTouch: width < 600 }), page = await ctx.newPage();
  page.setDefaultTimeout(8000); page.where = "start"; page.on("pageerror", (e) => say(`error: ${e.message.slice(0, 160)}`, page.where)); page.on("console", (m) => m.type() === "error" && say(`console: ${m.text().slice(0, 160)}`, page.where));
  page.on("request", (r) => { if (!/^(file|data|blob):/.test(r.url()) && !r.url().startsWith("http://127.0.0.1")) say(`asks the network: ${r.url().slice(0, 80)}`, page.where); });
  await page.addInitScript(axe); await page.addInitScript((v) => { try { localStorage.setItem("uav-panels-look", v); } catch { /* an empty page */ } }, look0); await page.goto(url);
  page.fresh = async () => { await page.evaluate(([k, me]) => { const s = JSON.parse(sessionStorage.getItem(k)); s.me = me; sessionStorage.setItem(k, JSON.stringify(s)); }, [KEY, me]); await page.reload(); };
  await page.fresh(); page.first = await page.evaluate((k) => sessionStorage.getItem(k), KEY); return page;
}
const to = async (page, hash) => { page.where = hash; await page.evaluate((h) => { location.hash = h; }, hash); await page.waitForTimeout(40); };
async function look(page, label, full = true) {
  const r = await page.evaluate(() => {
    const d = document.scrollingElement, out = [], W = innerWidth;
    if (d.scrollWidth > W + 1) { const e = [...document.querySelectorAll("main *")].find((x) => { const b = x.getBoundingClientRect(); return b.width && b.right > W + 1 && !x.closest(".tw, .tabs, .chart"); }); out.push(`page scrolls sideways (${e ? e.tagName + "." + e.className : "?"})`); }
    for (const e of document.querySelectorAll("button, .btn, h1, h2, .st, .tag")) if (e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).overflow !== "visible" && !e.closest("svg")) out.push(`text is cut: ${e.textContent.slice(0, 40)}`);
    if (!document.querySelector("h1")) out.push("no heading");
    if (/undefined|NaN|\[object/.test(document.body.innerText)) out.push(`broken text: ${document.body.innerText.match(/.{0,24}(undefined|NaN|\[object).{0,12}/)?.[0]}`);
    return out;
  });
  r.forEach((x) => say(x, label));
  if (full) for (const v of await page.evaluate(async () => (await axe.run(document, { resultTypes: ["violations"], rules: { "color-contrast": { enabled: true } } })).violations.map((v) => `axe ${v.id}: ${v.nodes[0].html.slice(0, 110)}`))) say(v, label);
}
const found = new Set(), tabs = new Map(); let looks = 0, again = 0;
async function crawl(page, panel, full) {
  const todo = [`${panel}-dashboard`, `${panel}-account`], seen = new Set();
  while (todo.length) {
    const h = todo.shift(); if (seen.has(h)) continue; seen.add(h); found.add(h); await to(page, h);
    await look(page, `${h} @${page.viewportSize().width}`, full); looks++;
    for (const l of await page.$$eval('a[href^="#"]', (x) => x.map((a) => a.getAttribute("href").slice(1)))) if (l.startsWith(`${panel}-`) && !seen.has(l)) { const kind = l.split("--")[0], n = [...seen, ...todo].filter((x) => x.split("--")[0] === kind).length; if (n < 9) todo.push(l); }
    const n = await page.locator('main [role="tab"]').count(); tabs.set(h, n);
    for (let i = 1; i < n; i++) { await page.locator('main [role="tab"]').nth(i).click(); await page.waitForTimeout(30); page.where = `${h} tab ${i + 1}`; await look(page, `${page.where} @${page.viewportSize().width}`, full); looks++; }
  }
}
/** Every button of one view. Chrome itself sometimes dies in this long run (never at the same place): then the view is done once more, and only a second failure counts. */
async function dialogs(w, high, panel) {
  const per = {}; // two of a kind are enough: every organization has the same buttons
  for (const h of [...found].filter((x) => x.startsWith(`${panel}-`) && !x.endsWith("--new") && (!x.includes("--") || (per[x.split("--")[0]] = (per[x.split("--")[0]] ?? 0) + 1) < 3)).filter((_, i) => i % slices === slice)) for (let t = 0; t < Math.max(1, tabs.get(h) ?? 1); t++) for (let go = 1; go < 3; go++) {
    const page = await open(w, high); page.on("crash", () => {}); let dead; const gone = new Promise((_, no) => page.on("crash", () => no(new Error("the browser page died"))));
    try { await Promise.race([buttons(page, h, t, w < 600), gone]); dead = false; } catch (e) { dead = true; again++; if (go === 2) say(`fails twice: ${e.message.split("\n")[0]}`, page.where); }
    await Promise.race([page.context().close().catch(() => {}), new Promise((ok) => setTimeout(ok, 1500))]); if (!dead) break;
  }
}
async function buttons(page, h, t, phone) {
  {
    const back = async () => { await page.evaluate(([k, v]) => sessionStorage.setItem(k, v), [KEY, page.first]); await page.reload(); await to(page, h); await page.waitForTimeout(40); if (t) await page.locator('main [role="tab"]').nth(t).click(); };
    await back(); const n = await page.locator("main button:not(.guide button):visible").count(), done = new Set();
    for (let i = 0; i < n; i++) {
      const b = page.locator("main button:not(.guide button):visible").nth(i); if (!(await b.count())) break;
      const name = ((await b.innerText().catch(() => "")) || (await b.getAttribute("aria-label")) || "").trim(); if (!name || done.has(name) || (await b.getAttribute("aria-disabled")) === "true" || (await b.isDisabled()) || (await b.getAttribute("role")) === "tab" || (phone && (await b.evaluate((x) => !!x.closest("thead"))))) continue; done.add(name);
      page.where = `${h} tab ${t + 1} “${name}”`; await b.click({ timeout: 1500 }).catch(() => say("cannot be clicked", page.where)); await page.waitForTimeout(25);
      if (await page.locator("dialog[open]").count()) { await look(page, page.where); looks++; await page.keyboard.press("Escape"); await page.waitForTimeout(25); if (await page.locator("dialog[open]").count()) { say("Escape does not close the dialog", page.where); await back(); } else if (!(await page.evaluate(() => document.activeElement && document.activeElement !== document.body))) say("focus is lost after the dialog", page.where); }
      else { await look(page, page.where, false); if (!(await page.evaluate((h) => location.hash.slice(1).startsWith(h), h))) await back(); }
    }
  }
}
/** Nancy's new voice from Dev to Live and back, only with what is on the screen. */
async function walk() {
  const page = await open(1366, 768, {}), strip = page.locator(".guide"), press = async (name, scope = page) => { const b = scope.getByRole("button", { name, exact: typeof name === "string" }).first(); await b.click({ timeout: 4000 }); await page.waitForTimeout(60); }, yes = (name) => press(name, page.locator("dialog[open]")), status = async (want) => { const got = await page.evaluate((k) => JSON.parse(sessionStorage.getItem(k)).releases.find((r) => r.demo && r.id === "nancy-voice-2-4-0")?.status, KEY); if (got !== want) throw new Error(`expected ${want}, is ${got}`); way.push(want); }, way = [];
  const next = async () => { const b = strip.getByRole("button", { name: /^Open/ }); if (await b.count()) await b.click(); await page.waitForTimeout(80); };
  page.where = "walk"; await press(/Start the walkthrough/); await yes(/^Create/); await status("In Development");
  await next(); await press("Freeze and submit"); await yes("Freeze and submit"); await status("Submitted");
  await next(); await press("Start review"); await status("Under Review");
  await next().catch(() => {}); await press("Run automated tests");
  for (const g of await page.locator(".cells button").all()) { await g.click(); for (;;) { const p = page.locator('main button[aria-label^="Pass "]:not([aria-pressed="true"])').first(); if (!(await p.count())) break; await p.click(); await page.waitForTimeout(30); } }
  await next(); await press("Certify this version"); await yes("Certify"); await status("Approved");
  await next(); await press("Approve release"); await status("Ready for Release");
  await next(); await press("Put on staging"); await press("Publish to 10 %"); await press("Publish to 50 %"); await press("Publish to 100 %"); await yes("Publish to all"); await status("Live");
  await next(); await page.getByLabel(/Reason/).fill("Callers say that she speaks too slowly."); await press(/^Roll back to 2\.3\.1/); await page.locator("dialog[open] input").fill("roll back"); await yes("Roll back now"); await status("Rolled Back");
  const old = await page.evaluate((k) => JSON.parse(sessionStorage.getItem(k)).releases.find((r) => r.id === "nancy-voice-2-3-1").status, KEY); if (old !== "Live") throw new Error("2.3.1 is not live again"); console.log(`walk: ${way.join(" > ")}, 2.3.1 is live again`); await page.context().close();
}
if (!only || only === "walk") await walk().catch((e) => say(`the walk stops: ${e.message.split("\n").slice(0, 4).join(" ")}`, "walk"));
if (!only || only === "pages") await Promise.all([[1440, 900], [1366, 768], [390, 844]].flatMap(([w, h]) => PANELS.map(async (p) => { const page = await open(w, h); await crawl(page, p, w !== 1366); await page.context().close(); })));
if (!only || only === "dialogs") { if (!found.size) await Promise.all(PANELS.map(async (p) => { const page = await open(1440, 900); await crawl(page, p, false); await page.context().close(); })); await Promise.all(PANELS.flatMap((p) => [[1366, 768], [390, 844]].filter(([w]) => !process.argv[4] || +process.argv[4] === w).map(([w, h]) => dialogs(w, h, p)))); }
if (!only || only === "states") { const page = await open(1366, 768); for (const v of ["loading", "empty", "error", "denied"]) { await to(page, "admin-organizations"); await page.locator(".demo").click(); await page.locator(".pop select").selectOption(v); await page.waitForTimeout(80); await look(page, `state ${v}`); looks++; } await page.context().close(); }
await browser.close();
console.log(`${found.size} pages, ${looks} views looked at, ${bad.size} findings${again ? `, ${again} views done twice` : ""}`);
for (const [what, where] of [...bad].sort((a, b) => b[1].length - a[1].length).slice(0, 40)) console.log(`- ${what}  [${where.length}x, ${where.slice(0, 2).join(" | ")}]`);
process.exitCode = bad.size ? 1 : 0;
