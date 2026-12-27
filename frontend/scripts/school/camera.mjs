/**
 * What the classroom camera (module 10) does, tried in the installed Chrome while `python -m school` runs:
 * off for the teacher, the practice pictures, the office switches it on, the teacher counts in a running lesson, everybody sees the sign, and it goes off again.
 * Then every page in three languages, on a computer and on a phone.
 *
 *   node scripts/school/camera.mjs [folder for pictures]
 *   MEASURE=<folder> node scripts/school/camera.mjs      first measures: counts the pictures of scripts/school/camera/room.py and compares with truth.json
 *   PARTS=measure,flow,behind,pages                      only these parts; without it: flow
 *   PAGES=en-computer,he-phone                           part "pages": only these; without it all six
 *
 * It holds the one browser place of the PC, so it ends by itself after 8 minutes and says at which step it stood. "flow" needs about 6 on a full laptop: one part a visit.
 *
 * IT NEVER OPENS A REAL CAMERA. Chrome gets a camera that is a file: the practice pictures of the page, drawn by a computer. Without that file it does not start.
 */
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { basename, dirname, join } from "node:path";
import { createServer } from "node:net";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const here = dirname(fileURLToPath(import.meta.url)), repo = join(here, "../../..");
const fromFile = () => { try { return Number(Buffer.from(readFileSync(join(repo, ".module")).filter((b) => b !== 0)).toString("latin1").match(/\d{1,2}/)?.[0] ?? 0); } catch { return 0; } };
const number = Number(basename(repo).match(/^M(\d\d)/)?.[1] ?? fromFile());
const BASE = process.env.BASE_URL ?? `http://127.0.0.1:${process.env.SCHOOL_PAGE ?? 5300 + number}/school.html`, ORIGIN = new URL(BASE).origin;
const OUT = process.argv[2] ?? "", PARTS = (process.env.PARTS ?? (process.env.MEASURE ? "measure" : "flow")).split(",");
if (OUT) mkdirSync(OUT, { recursive: true });
const WORK = mkdtempSync(join(OUT || tmpdir(), "camera-"));
const AXE = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");
const PRACTICE = join(repo, "frontend/src/school/modules/camera/practice");

const asked = Date.now();
for (let said = false; ; said = true) { // one check at a time on a PC, as verify-school.mjs
  const door = createServer().unref();
  if (await new Promise((free) => door.once("error", () => free(false)).listen(5299, "127.0.0.1", () => free(true)))) break;
  if (!said) console.log("Another session is looking at its pages. Waiting ...");
  if (Date.now() - asked > 3600000) (console.log("FAIL  the place was not free for an hour: nothing was tried"), process.exit(1));
  await new Promise((next) => setTimeout(next, 2000));
}

let failed = 0, step = "the film for the camera";
const wall = Math.min(8, Number(process.env.MINUTES) || 8); // it can be made shorter, never longer
setTimeout(() => {
  console.log(`FAIL  ended by itself after ${wall} minutes; the last step was: ${step}`);
  try { rmSync(WORK, { recursive: true, force: true }); } catch { /* the browser still holds the film */ }
  process.exit(1); // the browser ends with it
}, wall * 60000);
/** Playwright gives a script inside a page no time limit of its own. */
const within = (work, what, ms = 90000) => {
  let clock;
  return Promise.race([work, new Promise((_, no) => (clock = setTimeout(() => no(new Error(`no answer in ${ms / 1000} s: ${what}`)), ms)))]).finally(() => clearTimeout(clock));
};
const check = (ok, what, more = "") => {
  step = `after "${what}"`;
  console.log(`${ok ? "PASS" : "FAIL"}  ${what}${ok || more === "" ? "" : `: ${typeof more === "string" ? more : JSON.stringify(more)}`}`);
  if (!ok) failed++;
};
const plain = ["--no-first-run", ...(process.env.CI ? ["--no-sandbox"] : [])];

/** The film for the camera that is a file: 12 seconds with five people, 12 seconds with two. Made in a browser without any camera. */
async function film() {
  const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: [...plain, "--use-fake-device-for-media-stream"] });
  const page = await browser.newPage(), W = 960, H = 540, frames = [];
  for (const name of ["five", "two"]) {
    const yuv = await within(page.evaluate(async ({ data, W, H }) => {
      const bitmap = await createImageBitmap(await (await fetch(data)).blob()), c = new OffscreenCanvas(W, H).getContext("2d");
      c.imageSmoothingQuality = "high";
      c.drawImage(bitmap, 0, 0, W, H);
      const rgb = c.getImageData(0, 0, W, H).data, out = new Uint8Array((W * H * 3) / 2);
      for (let y = 0; y < H; y++)
        for (let x = 0; x < W; x++) {
          const i = 4 * (y * W + x), [r, g, b] = [rgb[i], rgb[i + 1], rgb[i + 2]];
          out[y * W + x] = 16 + (65.7 * r + 129.1 * g + 25.1 * b) / 256;
          if (!(x % 2) && !(y % 2)) {
            const j = (y / 2) * (W / 2) + x / 2;
            out[W * H + j] = 128 + (-37.9 * r - 74.5 * g + 112.4 * b) / 256;
            out[(W * H * 5) / 4 + j] = 128 + (112.4 * r - 94.2 * g - 18.3 * b) / 256;
          }
        }
      let s = "";
      for (let i = 0; i < out.length; i += 30000) s += String.fromCharCode(...out.subarray(i, i + 30000));
      return btoa(s);
    }, { data: `data:image/webp;base64,${readFileSync(join(PRACTICE, `${name}.webp`)).toString("base64")}`, W, H }), "the film for the camera");
    const one = Buffer.concat([Buffer.from("FRAME\n"), Buffer.from(yuv, "base64")]);
    frames.push(...Array(24).fill(one));
  }
  await browser.close();
  const file = join(WORK, "practice.y4m");
  writeFileSync(file, Buffer.concat([Buffer.from(`YUV4MPEG2 W${W} H${H} F2:1 Ip A1:1 C420mpeg2\n`), ...frames]));
  return file;
}

const file = await film();
if (statSync(file).size < 1e6) throw new Error("There is no film for the camera: nothing is opened.");
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: [...plain, "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-video-capture=${file}`] });

const sent = [], away = [], mistakes = [];
async function person(name, { language = "en", viewport = { width: 1366, height: 768 } } = {}) {
  const context = await browser.newContext({ viewport, reducedMotion: "reduce" });
  context.setDefaultTimeout(60000); // a PC on which others work too
  context.setDefaultNavigationTimeout(180000);
  context.on("request", (r) => {
    const url = new URL(r.url());
    if (!["blob:", "data:"].includes(url.protocol) && url.origin !== ORIGIN && url.origin !== ORIGIN.replace("http", "ws")) away.push(r.url());
    if (r.method() !== "GET") sent.push({ to: url.pathname, method: r.method(), body: r.postData() ?? "" });
  });
  await context.addInitScript(({ name, language }) => {
    sessionStorage.setItem("uav-school-stand-in", name);
    localStorage.setItem("uav-school-language", language);
    const open = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
    window.opened = [];
    navigator.mediaDevices.getUserMedia = async (what) => {
      const stream = await open(what);
      window.opened.push({ asked: JSON.stringify(what), tracks: stream.getTracks() });
      return stream;
    };
  }, { name, language });
  const page = await context.newPage();
  page.on("pageerror", (e) => mistakes.push(`${name}: ${e.message}`));
  page.on("console", (m) => m.type() === "error" && !/40[139]|422/.test(m.text()) && mistakes.push(`${name}: ${m.text()}`));
  const api = (method, path, body) => within(page.evaluate(async ([method, path, body]) => {
    const r = await fetch(`/school-api${path}`, { method, headers: { "Content-Type": "application/json", "X-Stand-In": sessionStorage.getItem("uav-school-stand-in") }, body: body && JSON.stringify(body) });
    return { status: r.status, data: await r.json().catch(() => null) };
  }, [method, path, body]), `${method} ${path}`);
  const go = async (path) => (await page.goto(`${BASE}#${path}`), await page.reload(), await page.waitForSelector("h1", { state: "attached" }));
  const see = (text, timeout = 30000) => page.getByText(text, { exact: false }).first().waitFor({ timeout }).then(() => true, () => false);
  const gone = (text, timeout = 30000) => page.getByText(text, { exact: false }).first().waitFor({ state: "hidden", timeout }).then(() => true, () => false);
  const picture = (n) => OUT && page.screenshot({ path: join(OUT, `${n}.png`), fullPage: true });
  await page.goto(BASE);
  return { page, context, api, go, see, gone, picture };
}
/** One part after the other; a part that breaks off is a fault, and the next one goes on. */
const part = async (name, work) => {
  if (!PARTS.includes(name)) return;
  console.log(`--- ${name}`);
  step = `the beginning of "${name}"`;
  await work().catch((e) => check(false, `${name} broke off`, String(e.stack ?? e).slice(0, 600)));
};

await part("measure", async () => {
  if (!process.env.MEASURE) return;
  const folder = process.env.MEASURE, truth = JSON.parse(readFileSync(join(folder, "truth.json"), "utf8")), teacher = await person("teacher@haifa");
  const rows = [];
  for (const name of readdirSync(folder).filter((f) => f in truth)) {
    const seen = await within(teacher.page.evaluate(async (data) => {
      const { Counter } = await import("/src/school/modules/camera/counter.ts");
      const counter = (window.counter ??= new Counter());
      await counter.opened();
      const picture = await createImageBitmap(await (await fetch(data)).blob()), begun = performance.now(), c = await counter.count(picture);
      return { people: c.people, hands: c.hands, ms: Math.round(performance.now() - begun) };
    }, `data:image/png;base64,${readFileSync(join(folder, name)).toString("base64")}`), name);
    rows.push({ name, ...truth[name], seen });
    const wrong = seen.people !== truth[name].people || seen.hands !== truth[name].hands;
    console.log(`${wrong ? "WRONG" : "right"}  ${name}: ${truth[name].people} people, ${truth[name].hands} hands; counted ${seen.people} and ${seen.hands}; ${seen.ms} ms`);
  }
  const share = (list, ok) => `${list.filter(ok).length} of ${list.length}`, one = (r, k) => r.seen[k] === r[k];
  for (const n of [...new Set(rows.map((r) => r.people))].sort()) {
    const list = rows.filter((r) => r.people === n);
    console.log(`${n} people: number of people right in ${share(list, (r) => one(r, "people"))} pictures, hands right in ${share(list, (r) => one(r, "hands"))}`);
  }
  for (const n of [...new Set(rows.map((r) => r.hands))].sort()) console.log(`${n} hands: right in ${share(rows.filter((r) => r.hands === n), (r) => one(r, "hands"))} pictures`);
  const sum = (f) => rows.reduce((a, r) => a + f(r), 0);
  console.log(`all: both numbers right in ${share(rows, (r) => one(r, "people") && one(r, "hands"))} pictures; people ${sum((r) => r.people)}, counted ${sum((r) => r.seen.people)}; hands ${sum((r) => r.hands)}, counted ${sum((r) => r.seen.hands)}; median ${rows.map((r) => r.seen.ms).sort((a, b) => a - b)[rows.length >> 1]} ms a picture`);
  await teacher.context.close();
});

const teacher = await person("teacher@haifa"), office = await person("admin@haifa"), student = await person("student1@haifa");
const eightA = (await teacher.api("GET", "/camera/state")).data.classes.find((g) => g.name === "8A").id;
const newLesson = async () => {
  const today = (await teacher.api("GET", "/classroom/today")).data;
  const lesson = (await teacher.api("POST", "/classroom/sessions", { class_id: eightA, lesson_id: today.lessons[0].id })).data;
  await teacher.api("POST", `/classroom/sessions/${lesson.id}/do`, { what: "start" });
  await student.api("POST", "/classroom/join", { code: lesson.code, way: "code" });
  return lesson;
};

await part("flow", async () => {
// 1. Off: the teacher sees it, and who can switch it on
await office.api("PUT", `/camera/classes/${eightA}`, { on: false, why: "" });
sent.length = 0;
await teacher.go("/camera");
check(await teacher.see("The camera is off") && await teacher.see("Ruth Halevi"), "off: the teacher sees it, and who can switch it on");
check((await teacher.page.getByRole("button", { name: "Start the camera" }).count()) === 0, "off: there is nothing to start");
await teacher.picture("1-teacher-off");

// 2. The practice pictures: no camera, nothing sent
await teacher.page.getByRole("button", { name: "Try it with a practice picture" }).click();
check(await teacher.see("Counted right.", 60000) && await teacher.see("5 people") && await teacher.see("3 hands up"), "practice: five people, three hands up");
await teacher.picture("2-practice");
for (const [button, people, hands] of [["Five people, no hand up", "5 people", "0 hands up"], ["Two people", "2 people", "1 hand up"], ["One person", "1 person", "1 hand up"], ["Empty room", "0 people", "0 hands up"]]) {
  await teacher.page.getByRole("button", { name: button }).click();
  const numbers = teacher.page.locator(".cam-numbers");
  await teacher.page.waitForFunction((b) => document.querySelector(".cam-numbers") && !document.querySelector(".ks-busy") && document.querySelector("[aria-pressed=true]")?.textContent === b, button, { timeout: 30000 }).catch(() => {});
  const said = await numbers.innerText().catch(() => "nothing");
  check(said.includes(people) && said.includes(hands), `practice: ${button.toLowerCase()}`, said);
}
check((await teacher.page.evaluate(() => window.opened.length)) === 0 && sent.length === 0, "practice: no camera was opened, nothing was sent", sent);

// 3. The office switches it on for the class, with a reason
await office.go("/camera");
const row = () => office.page.getByRole("row").filter({ hasText: "8A" }).first();
await row().getByRole("button").click();
await office.picture("3-office-dialog");
await office.page.getByRole("dialog").getByRole("button", { name: "Switch on" }).click();
check((await office.page.getByRole("dialog").count()) === 1 && (await office.api("GET", "/camera/state")).data.classes.find((g) => g.id === eightA).on === false, "the office: without a reason it stays off");
await office.page.getByRole("dialog").getByRole("textbox").fill("Large class, hands are easy to miss");
await office.page.getByRole("dialog").getByRole("button", { name: "Switch on" }).click();
check(await office.see("The camera is now allowed for 8A.") && await office.see("Large class, hands are easy to miss"), "the office: on, with the reason");
const log = (await office.api("GET", "/camera/log")).data[0];
check(log.what === "on" && log.who === "Ruth Halevi" && log.why === "Large class, hands are easy to miss" && !!log.at, "the log: who, when and why", log);
await office.picture("4-office-on");

// 4. A lesson runs, the teacher starts the camera with a click
const lesson = await newLesson();
await student.go(`/classroom/class/${lesson.id}`);
const bigScreen = await teacher.context.newPage(), consolePage = await teacher.context.newPage();
for (const [p, path] of [[bigScreen, "screen"], [consolePage, "console"]]) await p.goto(`${BASE}#/classroom/${path}/${lesson.id}`);
check((await student.page.getByText("A camera counts").count()) === 0, "before the start no screen shows the sign");
await teacher.page.bringToFront();
await teacher.go("/camera");
await teacher.see("Start the camera");
await teacher.picture("5-teacher-ready");
sent.length = 0;
await teacher.page.getByRole("button", { name: "Start the camera" }).click();
check(await teacher.see("The camera is counting now", 120000), "the teacher: a click starts it, and a clear sign stands there");
const numbers = (people, hands, page = teacher.page, where = ".cam-numbers") => page.waitForFunction(([w, p, h]) => { const e = document.querySelector(w)?.innerText ?? ""; return e.includes(p) && e.includes(h); }, [where, people, hands], { timeout: 45000 }).then(() => true, () => false);
check(await numbers("5 people", "3 hands up"), "it counts five people and three hands");
check((await teacher.page.locator(".cam-picture").first().isVisible()) === false, "its picture is not shown until the teacher wants it");
await teacher.page.getByLabel("Show on this screen what the camera sees").check();
await teacher.page.waitForTimeout(2500);
await teacher.picture("6-teacher-counting");
await consolePage.bringToFront();
check(await numbers("5 people", "3 hands up", consolePage, ".cam-console"), "the console of the lesson shows 3 hands up");
if (OUT) await consolePage.screenshot({ path: join(OUT, "7-console.png"), fullPage: true });
check(await numbers("2 people", "1 hand up", consolePage, ".cam-console"), "the console follows: two people, one hand");
check(await student.see("A camera counts people and raised hands here"), "the student sees the sign");
check((await student.api("GET", `/camera/sessions/${lesson.id}`)).data.people === null, "the student gets no number");
await student.picture("8-student");
await bigScreen.bringToFront();
check(await bigScreen.getByText("A camera counts").waitFor({ timeout: 25000 }).then(() => true, () => false), "the big screen shows the sign");
if (OUT) await bigScreen.screenshot({ path: join(OUT, "9-screen.png") });

// 5. What went out while it counted: two numbers
const counts = sent.filter((s) => s.to.endsWith("/count")).map((s) => JSON.parse(s.body));
const withNumbers = counts.filter((c) => "people" in c); // the others only say "I am still here"
check(withNumbers.length > 3 && counts.every((c) => Object.keys(c).every((k) => ["run", "people", "hands"].includes(k))) && withNumbers.every((c) => Number.isInteger(c.people) && Number.isInteger(c.hands)), `${counts.length} signs of life went out while it counted, ${withNumbers.length} with the two numbers, and nothing else in them`, counts.slice(0, 3));
const others = sent.filter((s) => s.to.includes("/camera/") && !s.to.endsWith("/count")).map((s) => s.to.split("/").pop());
check(others.join() === "start", "and nothing else of the camera", others);
check(Math.max(...sent.map((s) => s.body.length)) < 400, "no call is large enough for a picture", Math.max(...sent.map((s) => s.body.length)));
const opened = await teacher.page.evaluate(() => window.opened.map((o) => ({ asked: o.asked, tracks: o.tracks.map((t) => `${t.kind} ${t.readyState} ${t.label}`) })));
check(opened.length === 1 && opened[0].tracks.length === 1 && opened[0].tracks[0].startsWith("video live") && opened[0].tracks[0].includes("practice.y4m"), "one picture without sound, and the camera was the file of this test", opened);

// 6. Off with a click
await teacher.page.bringToFront();
await teacher.page.getByRole("button", { name: "Stop the camera" }).click();
check(await teacher.see("The camera is off."), "a click stops it");
check((await teacher.page.evaluate(() => window.opened.every((o) => o.tracks.every((t) => t.readyState === "ended")))), "and the camera is closed");
check(await student.gone("A camera counts") && await consolePage.locator(".cam-console").waitFor({ state: "hidden", timeout: 10000 }).then(() => true, () => false), "the signs go too");

// 7. The office switches it off while it counts
await teacher.page.getByRole("button", { name: "Start the camera" }).click();
await numbers("5 people", "3 hands up");
await office.go("/camera");
await row().getByRole("button").click();
await office.page.getByRole("dialog").getByRole("button", { name: "Switch off" }).click();
check(await teacher.see("Your school has not switched the camera on for this class, so it is off.", 20000), "the office switches it off: the page says why");
check((await teacher.page.evaluate(() => window.opened.every((o) => o.tracks.every((t) => t.readyState === "ended")))), "and the camera is closed at once");
await teacher.picture("10-teacher-switched-off");
await office.page.waitForTimeout(500);
await office.go("/camera");
await office.see("Switched off by the school");
await office.picture("11-office-log");

// 8. Leaving the page closes the camera; so does the end of the lesson
await office.api("PUT", `/camera/classes/${eightA}`, { on: true, why: "Large class, hands are easy to miss" });
await teacher.go("/camera");
await teacher.page.getByRole("button", { name: "Start the camera" }).click();
await teacher.see("The camera is counting now", 120000);
await teacher.page.evaluate(() => (location.hash = "#/camera/sheet"));
await teacher.see("Eight questions about the picture");
check(await teacher.page.evaluate(() => window.opened.every((o) => o.tracks.every((t) => t.readyState === "ended"))), "another page: the camera is closed");
let knows = false;
for (let i = 0; i < 16 && !knows; i++) (knows = (await teacher.api("GET", `/camera/sessions/${lesson.id}`)).data.on === false) || (await teacher.page.waitForTimeout(500));
const last = (await office.api("GET", "/camera/log")).data[0];
check(knows && last.what === "stopped" && last.why === "teacher", "and the service knows it from the page, not only when its patience ends", last);
await teacher.go("/camera");
await teacher.page.getByRole("button", { name: "Start the camera" }).click();
await teacher.see("The camera is counting now", 120000);
await teacher.api("POST", `/classroom/sessions/${lesson.id}/do`, { what: "end" });
check(await teacher.see("The lesson is over, so the camera is off.", 20000), "the end of the lesson switches it off");
await bigScreen.close();
await consolePage.close();
});

// 9. The teacher has the console in front and the page of the camera behind it: it must go on counting new pictures there.
// Playwright tells each of its tabs that it is in front, so these two tabs are opened past it.
await part("behind", async () => {
  await office.api("PUT", `/camera/classes/${eightA}`, { on: true, why: "Large class" });
  const lesson = await newLesson(); // without a lesson there is no camera
  const cdp = await browser.newBrowserCDPSession(), waiting = new Map();
  let last = 0;
  cdp.on("Target.receivedMessageFromTarget", ({ message }) => { const m = JSON.parse(message); waiting.get(m.id)?.(m.result); });
  const { browserContextId } = await cdp.send("Target.createBrowserContext");
  const tab = async (url) => {
    const { targetId } = await cdp.send("Target.createTarget", { url, browserContextId }), { sessionId } = await cdp.send("Target.attachToTarget", { targetId, flatten: false });
    return (expression) => new Promise((done) => {
      waiting.set(++last, (r) => done(r?.result?.value));
      setTimeout(done, 5000); // a page that goes to another address never answers
      void cdp.send("Target.sendMessageToTarget", { sessionId, message: JSON.stringify({ id: last, method: "Runtime.evaluate", params: { expression, awaitPromise: true, returnByValue: true, userGesture: true } }) });
    });
  };
  const until = async (run, expression, seconds) => { for (let i = 0; i < seconds * 2; i++) { if (await run(expression)) return true; await new Promise((next) => setTimeout(next, 500)); } return false; };
  const camera = await tab(BASE);
  await until(camera, `document.readyState === "complete"`, 60);
  await camera(`sessionStorage.setItem("uav-school-stand-in", "teacher@haifa"); localStorage.setItem("uav-school-language", "en"); location.hash = "#/camera"; setTimeout(() => location.reload(), 100)`);
  await new Promise((next) => setTimeout(next, 1500));
  const button = `[...document.querySelectorAll("button")].find((b) => b.innerText.includes("Start the camera"))`;
  check(await until(camera, `!!${button}`, 60), "the page is there, with its button", await camera(`document.body.innerText.slice(0, 500)`));
  await camera(`${button}.click()`);
  const says = (people) => `!!document.querySelector(".cam-numbers")?.innerText.includes("${people} people")`;
  if (!(await until(camera, says(5), 120))) return check(false, "in front: it counts", await camera(`document.querySelector("main")?.innerText.slice(0, 500) ?? location.href`)); // then the rest says nothing
  await tab("about:blank");
  check(await until(camera, `document.visibilityState === "hidden"`, 10), "now another tab stands in front of it");
  check(await until(camera, says(2), 60) && await until(camera, says(5), 60) && await until(camera, says(2), 60), "behind the other tab it goes on with new pictures");
  check((await camera(`document.visibilityState`)) === "hidden", "and it was behind all the time");
  await cdp.send("Target.disposeBrowserContext", { browserContextId });
  await teacher.api("POST", `/classroom/sessions/${lesson.id}/do`, { what: "end" });
});

// 10. Every page in three languages, on a computer and on a phone, off and while it counts
await part("pages", async () => {
  const lesson = await newLesson(), text = Object.fromEntries(["en", "he", "ar"].map((l) => [l, JSON.parse(readFileSync(join(PRACTICE, `../texts/${l}.json`), "utf8"))]));
  const look = async (page, where, width) => {
    await page.waitForTimeout(300);
    const found = await page.evaluate((width) => ({ wide: document.documentElement.scrollWidth - width, keys: [...new Set(document.body.innerText.match(/\b(camera|problem)(\.[a-z_]+)+\b/g) ?? [])], holes: [...new Set(document.body.innerText.match(/\{\w+\}/g) ?? [])] }), width);
    await page.evaluate(AXE);
    const { violations } = await within(page.evaluate(() => window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] })), `axe, ${where}`);
    const wrong = [found.wide > 0 && `${found.wide} px too wide`, ...found.keys, ...found.holes, ...violations.map((v) => `${v.id} (${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(" | ")})`)].filter(Boolean);
    check(!wrong.length, where, wrong);
    if (OUT) await page.screenshot({ path: join(OUT, `${where.replace(/[^\w]+/g, "_")}.png`), fullPage: true });
  };
  for (const language of ["en", "he", "ar"])
    for (const [screen, viewport] of Object.entries({ computer: { width: 1366, height: 768 }, phone: { width: 390, height: 844 } })) {
      if (process.env.PAGES && !process.env.PAGES.split(",").includes(`${language}-${screen}`)) continue;
      const t = text[language], here = `${language}, ${screen}`, w = viewport.width;
      const [a, b, c] = [await person("teacher@haifa", { language, viewport }), await person("admin@haifa", { language, viewport }), await person("student1@haifa", { language, viewport })];
      await office.api("PUT", `/camera/classes/${eightA}`, { on: false, why: "" });
      await a.go("/camera");
      await a.see(t["camera.off"]);
      await a.page.getByRole("button", { name: t["camera.try.go"] }).click();
      check(await a.see(t["camera.try.right"], 60000), `the practice picture, ${here}`);
      await look(a.page, `teacher off, ${here}`, w);
      await b.go("/camera");
      await b.see(t["camera.log.title"]);
      await b.page.getByRole("button", { name: `${t["camera.switch.on"]}: 8A` }).click();
      if (screen === "phone") await look(b.page, `office dialog, ${here}`, w);
      await b.page.getByRole("dialog").getByRole("textbox").fill("Large class");
      await b.page.getByRole("dialog").getByRole("button", { name: t["camera.switch.on"], exact: true }).click();
      await b.see("Large class");
      await look(b.page, `office, ${here}`, w);
      await a.go("/camera");
      await a.page.getByRole("button", { name: t["camera.start"] }).click();
      check(await a.see(t["camera.sign.now"], 120000), `the camera counts, ${here}`);
      await a.page.getByLabel(t["camera.show"]).check();
      await a.page.waitForTimeout(3500);
      await look(a.page, `teacher counting, ${here}`, w);
      if ((screen === "phone") === (language === "he")) { // the lesson: English and Arabic on the computer, Hebrew on the phone
      await c.go(`/classroom/class/${lesson.id}`);
      check(await c.see(t["camera.sign.class"]), `the sign for the student, ${here}`);
      await look(c.page, `student, ${here}`, w);
      const console_ = await a.context.newPage();
      await console_.setViewportSize(viewport);
      await console_.goto(`${BASE}#/classroom/console/${lesson.id}`);
      check(await console_.locator(".cam-console b").waitFor({ timeout: 40000 }).then(() => true, () => false), `the hands in the console, ${here}`);
      await look(console_, `console, ${here}`, w);
      await console_.goto(`${BASE}#/classroom/screen/${lesson.id}`);
      await console_.reload();
      check(await console_.getByText(t["camera.sign.class"]).waitFor({ timeout: 40000 }).then(() => true, () => false), `the sign on the big screen, ${here}`);
      if (OUT) await console_.screenshot({ path: join(OUT, `screen_${language}_${screen}.png`) });
      await console_.close();
      }
      await a.page.getByRole("button", { name: t["camera.stop"] }).click();
      check(await a.see(t["camera.stopped"]), `stopped, ${here}`);
      await c.go("/camera/sheet");
      await c.see("Apache-2.0");
      await look(c.page, `sheet, ${here}`, w);
      for (const p of [a, b, c]) await p.context.close();
    }
  await office.api("PUT", `/camera/classes/${eightA}`, { on: false, why: "" });
  await teacher.api("POST", `/classroom/sessions/${lesson.id}/do`, { what: "end" });
});

step = "closing the browser";
check(away.length === 0, "nothing went to another address, from no page and no worker", [...new Set(away)].slice(0, 5));
check(mistakes.length === 0, "no mistake in the console", mistakes.slice(0, 5));
await within(browser.close(), "closing the browser", 20000).catch(() => {});
rmSync(WORK, { recursive: true, force: true });
console.log(failed ? `${failed} faults` : "PASS  all");
process.exit(failed ? 1 : 0);
