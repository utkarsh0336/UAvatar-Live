// The GPU starts by itself with a video call and ends with it: a real browser, the real server, and a stand-in for Modal (backend/tests/auto_gpu_server.py). No GPU, no network.
//     npm run build; node scripts/verify-auto-gpu.mjs [outDir]
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, rmSync } from "node:fs";
import { resolve } from "node:path";
import { chromium } from "playwright-core";

const OUT = resolve(process.argv[2] ?? "verify-out/auto-gpu"), PORT = Number(process.env.PORT ?? 8951), BOOT = 4, CALL = 14;
mkdirSync(OUT, { recursive: true });
let passed = 0;
const failures = [], errors = [];
let folder = "";
const check = (what, ok, extra = "") => (console.log(`${ok ? "ok  " : "FAIL"} ${what}${extra ? `: ${extra}` : ""}`), ok ? passed++ : failures.push(what));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(f, what, ms = 15000) {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(50)) {
    const v = await f().catch(() => null);
    if (v) return v;
  }
  throw new Error(`waited in vain: ${what}`);
}
const server = spawn("python", ["-m", "tests.auto_gpu_server", String(PORT), resolve("dist"), String(CALL), String(BOOT)], { cwd: resolve("../backend"), stdio: ["pipe", "pipe", "inherit"] });
const waiting = [];
let text = "";
server.stdout.on("data", (d) => {
  text += d;
  for (let i; (i = text.indexOf("\n")) >= 0; text = text.slice(i + 1)) if (/^(ready|book )/.test(text.slice(0, i))) waiting.shift()?.(text.slice(0, i).trim());
});
const said = () => new Promise((r) => waiting.push(r));
const book = async () => {
  const answer = said();
  server.stdin.write("!book\n");
  const b = JSON.parse((await answer).slice(5));
  return { ...b, on: b.lines.filter((l) => l.startsWith("on")).length, off: b.lines.filter((l) => l.startsWith("off")).map((l) => Number(l.slice(4)) * 1000) };
};
const browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required", "--mute-audio"] });
async function visitor(n) {
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 800 } })).newPage();
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.goto(`http://127.0.0.1:${PORT + n}/`);
  return page;
}
const button = (page, name) => page.getByRole("button", { name, exact: true });
async function call(page, name) {
  await page.locator("#modules .hm-module, .vs-card").getByRole("button", { name: `Talk to ${name}` }).click();
  await page.locator(".uav-dialog").getByRole("button", { name: "Start the call" }).click();
  await until(() => button(page, "Join the call").isEnabled(), "the microphone");
  const before = (await book()).on;
  await button(page, "Join the call").click();
  return before;
}
const live = (page) => until(async () => (await page.locator(".vs-call").getAttribute("data-picture")) === "live", "the live picture");
/** The GPU is off so many seconds after `from`, and the ledger is settled. */
async function off(from, n, what) {
  const b = await until(async () => { const now = await book(); return now.off.length === n && !now.up && now.ledger.at(-1)[1] && now; }, `the end: ${what}`);
  const s = (b.off.at(-1) - from) / 1000;
  check(`${what}: the GPU is off`, s < 2.5, `after ${s.toFixed(1)} s, settled after ${((b.ledger.at(-1)[1] * 1000 - from) / 1000).toFixed(1)} s, reason "${b.ledger.at(-1)[0]}"`);
}
try {
  await Promise.race([said(), new Promise((_, no) => server.on("exit", () => no(new Error("the server did not start"))))]);
  const a = await visitor(1);
  const lines = await until(async () => { const l = await a.locator("#modules .hm-module__line, .vs-card p").allInnerTexts(); return l.length === 2 && l; }, "the cards");
  folder = (await book()).folder;
  check("the cards say video for Jarvis and voice for Nancy", lines.some((l) => l.startsWith("Live video")) && lines.some((l) => l.startsWith("Live voice")), lines.join(" | "));
  check("looking at the page starts nothing", (await book()).on === 0);

  check("the microphone check starts nothing", (await call(a, "Jarvis")) === 0);
  const asked = Date.now();
  await until(async () => (await book()).on === 1, "the start");
  check("the call starts the GPU by itself", true, `${((Date.now() - asked) / 1000).toFixed(1)} s after "Join the call"`);
  await a.screenshot({ path: `${OUT}/waiting.png` });
  let joins = false;
  const look = until(async () => (joins ||= /is joining now/.test(await a.locator(".vs-call__wait").innerText())), "the word that he joins").catch(() => false);
  await live(a);
  await look;
  check("when the GPU is ready the page says that he joins now", joins);
  await sleep(1500);
  check("it stays on during the call", (await book()).up);
  await a.screenshot({ path: `${OUT}/live.png` });
  let t = Date.now();
  await button(a, "End").click();
  await off(t, 1, "the caller ends the call");

  const b = await visitor(2);
  await call(b, "Jarvis");
  await until(async () => (await book()).on === 2, "the second start");
  const says = await until(async () => /about \d+ (second|minute)/.exec(await b.locator(".vs-call").innerText())?.[0], "the waiting time");
  check("while it starts the page says how long it takes", true, says);
  t = Date.now();
  await b.close();
  await off(t, 2, "the tab is closed while the GPU still starts");

  const c = await visitor(3);
  await call(c, "Jarvis");
  await live(c);
  t = Date.now();
  await c.close();
  await off(t, 3, "the tab is closed in the call");

  const d = await visitor(4);
  await call(d, "Jarvis");
  await live(d);
  const began = Date.now();
  await until(async () => (await d.locator(".vs-call").count()) === 0, "the end of the time", (CALL + 6) * 1000);
  t = Date.now();
  await off(t, 4, `the time of the call is over (${((t - began) / 1000).toFixed(0)} s)`);

  const e = await visitor(5);
  const before = await call(e, "Nancy");
  await until(async () => /speaking|listening/.test((await e.locator(".vs-call").getAttribute("data-state")) ?? ""), "Nancy's voice");
  await sleep(1500);
  check("Nancy has no live face here: she answers by voice and nothing starts", (await book()).on === before);
  await button(e, "End").click();
  const last = await book();
  check("every start has its end", last.on === 4 && last.off.length === 4 && !last.up);

  await a.goto(`http://127.0.0.1:${PORT + 1}/`);
  await call(a, "Jarvis");
  await live(a);
  check("the GPU runs before the server dies", existsSync(`${folder}/up`));
  t = Date.now();
  server.kill("SIGKILL"); // no goodbye and no reaper any more: only the closed input of its program
  await until(async () => !existsSync(`${folder}/up`), "the end without a server");
  check("the server dies in a call: the GPU is off", true, `after ${((Date.now() - t) / 1000).toFixed(1)} s`);
  check("no error on any page", !errors.length, errors.join(" | ").slice(0, 300));
} catch (err) {
  check(String(err.message).slice(0, 300), false);
} finally {
  await browser.close();
  const gone = server.exitCode !== null || server.signalCode ? 0 : new Promise((r) => server.on("exit", r));
  server.stdin.end();
  await Promise.race([gone, sleep(4000)]);
  server.kill();
  await sleep(500);
  if (folder) rmSync(folder, { recursive: true, force: true, maxRetries: 5 });
}
console.log(`\n${passed} passed, ${failures.length} failed`);
process.exit(failures.length ? 1 : 0);
