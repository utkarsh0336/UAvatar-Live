/**
 * Tests "Create your own avatar" with the service of trainer/ in practice mode, in the installed Chrome (BROWSER=msedge for Edge).
 *
 *   node scripts/verify-trainer.mjs [folder for pictures]
 *
 * It starts `python -m trainer try`: a service and a website of its own, on other ports, with a copy of the sample files. My avatars are not touched.
 * Three visitors at the same time: one goes the whole way, one brings photos of a real person and stops by hand, one uses a phone.
 * Without the sample files of the kit (Documents/UAvatar-private/avatar-trainer) this test cannot run.
 */
import { spawn } from "node:child_process";
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";

const { TRAINER_PORT = "8798", TRAINER_PAGE = "5183" } = process.env; // other numbers: two of these tests at the same time
const BASE = `http://127.0.0.1:${TRAINER_PAGE}/`;
const OUT = process.argv[2];
if (OUT) mkdirSync(OUT, { recursive: true });
let failed = 0;
const began = Date.now();
const check = (name, ok, detail = "") => {
  console.log(`${ok ? "PASS" : "FAIL"}  ${((Date.now() - began) / 1000).toFixed(0).padStart(3)} s  ${name}${detail === "" ? "" : `  (${detail})`}`);
  if (!ok) failed++;
};

const site = spawn("python", ["-m", "trainer", "try"], { cwd: new URL("../..", import.meta.url), stdio: ["pipe", "ignore", "inherit"], env: { ...process.env, TRAINER_PORT, TRAINER_PAGE, TRAINER_PAUSE: "0.02", TRAINER_UNTIL_CLOSED: "1" } });
const ended = new Promise((done) => site.on("exit", done));
const api = async (path) => (await fetch(`${BASE}trainer${path}`)).json();
for (let i = 0; ; i++) {
  const list = await api("/avatars").catch(() => null);
  if (Array.isArray(list)) {
    if (!list.some((a) => a.id === "eitan")) throw new Error("The sample files of the kit are missing.");
    break;
  }
  if (i > 120 || site.exitCode !== null) throw new Error("The try-out did not start. Try it by hand: python -m trainer try");
  await new Promise((r) => setTimeout(r, 250));
}
const samples = Object.fromEntries((await api("/avatars/eitan")).pictures.map((p) => [p.id, p.file]));
const photo = async (id) => ({ name: `${id}.png`, mimeType: "image/png", buffer: Buffer.from(await (await fetch(`${BASE}trainer/avatars/eitan/files/${samples[id]}`)).arrayBuffer()) });

const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: ["--autoplay-policy=user-gesture-required", "--mute-audio"] });

/** Opens the module and notes every error and everything that is missing. */
async function visitor(viewport, options = {}) {
  const context = await browser.newContext({ viewport, reducedMotion: "reduce", ...options });
  const page = await context.newPage();
  const seen = { errors: [], missing: [] };
  const others = /\/avatars\/avatar-\w+\/files\/photos\//; // in the list: another visitor replaces the photos of a new avatar just now
  page.on("pageerror", (e) => seen.errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && !/\/faces\/|status of (40[09]|422|501)|\/api\//.test(m.text() + m.location().url) && !others.test(m.location().url) && seen.errors.push(`${m.text()} ${m.location().url}`));
  page.on("response", (r) => r.status() === 404 && !/\/(faces|api)\//.test(r.url()) && !others.test(r.url()) && seen.missing.push(r.url()));
  await page.route("**/*.bin", (r) => r.abort()); // Sofia's face is not part of this test
  await page.addInitScript(() => {
    const play = HTMLMediaElement.prototype.play;
    window.sounds = [];
    HTMLMediaElement.prototype.play = function () {
      window.sounds.push(this);
      return play.call(this);
    };
  });
  page.setDefaultTimeout(20000);
  const wide = [];
  const shot = async (name) => {
    const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (over > 0) wide.push(`${name}: ${over} px too wide`);
    if (!OUT) return;
    await page.evaluate(async () => {
      for (const i of document.images) i.loading = "eager";
      await Promise.all([...document.images].map((i) => i.decode().catch(() => undefined)));
    });
    await page.screenshot({ path: `${OUT}/trainer_${viewport.width}_${name}.png`, fullPage: true });
  };
  await page.goto(`${BASE}#create`, { waitUntil: "load" });
  const button = (name, exact = true) => page.getByRole("button", { name, exact }).first();
  const title = () => page.locator("main h1").first().innerText();
  return {
    page, seen, wide, shot, button, title,
    press: (name, exact) => button(name, exact).click(),
    /** Waits until the page has this title. */
    until: (text, timeout = 60000) => page.locator("main h1", { hasText: text }).first().waitFor({ timeout }).then(() => true, async () => (console.log(`      waited for “${text}”, the page says “${await title()}”: ${await page.locator("main .hm-lead").first().innerText()}`), false)),
    says: (text) => page.getByText(text).first().waitFor().then(() => true, () => false),
    percent: async () => parseInt(await page.locator("#progress-title").innerText()),
    /** The files behind the button "Choose photos", or the place of one photo. */
    choose: async (press, files) => {
      const [chooser] = await Promise.all([page.waitForEvent("filechooser"), press()]);
      await chooser.setFiles(files);
    },
    state: async (name) => {
      const short = (await api("/avatars")).find((a) => a.name === name);
      return short && api(`/avatars/${short.id}`);
    },
  };
}
const sounding = (page) => page.evaluate(() => [...new Set(window.sounds)].filter((a) => !a.paused).map((a) => decodeURI(a.src)));
const clean = (who, v) => {
  check(`${who}: no errors and nothing missing`, !v.seen.errors.length && !v.seen.missing.length, [...v.seen.errors, ...v.seen.missing].slice(0, 3).join(" | "));
  check(`${who}: no page is wider than the screen`, !v.wide.length, v.wide.join(", "));
};

/** From the upload to the lesson, with both approvals, a stop at the limit, a reload in the middle and a clip that is made again. */
async function wholeWay() {
  const v = await visitor({ width: 1440, height: 900 }), { page, press, button, shot, title, until, says } = v;
  await until("Create your own avatar");
  check("the pages say what is real: photos stay on this PC", await says("Your photos stay on this PC."));
  check("the avatars of this PC are in the list", await button("Go on: Eitan").waitFor().then(() => true, () => false));
  await shot("01_start");
  await press("New avatar");
  await until("Photos of your teacher");
  check("without a photo there is no way on", await button("Next: name and voice").isDisabled());
  const small = await page.evaluate(() => {
    const c = Object.assign(document.createElement("canvas"), { width: 900, height: 900 });
    c.getContext("2d").fillStyle = "#998877";
    c.getContext("2d").fillRect(0, 0, 900, 900);
    return c.toDataURL("image/png").split(",")[1];
  });
  await v.choose(() => press("Add a photo: Front"), { name: "small.png", mimeType: "image/png", buffer: Buffer.from(small, "base64") });
  check("a photo that is too small is found by the service", (await says("Too small: 900 pixels")) && (await button("Next: name and voice").isDisabled()));
  await shot("02_photos_problem");
  await v.choose(() => press("Add a photo: 45° left"), { name: "letter.png", mimeType: "image/png", buffer: Buffer.from("this is no picture") });
  check("a file that is no picture is refused in words", await says("This cannot be read as a picture"));
  await press("Use sample photos");
  check("eight sample photos are really uploaded and checked", await says("8 of 27 pictures are yours. The module makes the other 19."));
  await shot("03_photos");
  await press("Next: name and voice");
  await press("Next: pictures and voices");
  check("a name is needed", await says("Please enter a name for your avatar."));
  await page.getByLabel("Name", { exact: true }).fill("Adam");
  await press("calm, about 35");
  await shot("04_voice");
  await press("Next: pictures and voices");

  await until("Pictures and voices");
  check("a place that is not ready says why", (await page.getByRole("radio", { name: /RunPod/ }).isDisabled()) && (await says("Comes with prompt 13")));
  await says("19 pictures, 4 voices");
  await shot("05_plan_pictures");
  await press("Make them now");
  await page.getByRole("dialog").getByRole("button", { name: "Start now" }).click();
  check("step 2 runs", await until("The pictures and voices of Adam are being made"));
  await until("The pictures and voices are ready");
  await shot("06_pictures_ready");
  await press("Look at them");

  await until("Your first yes");
  check("the first yes needs a voice", await button("Yes, this is right").isDisabled());
  check("27 pictures and 4 voices are there", (await page.locator(".st-gallery img").count()) === 27 && (await page.getByRole("radio").count()) === 4);
  check("stand-ins of practice mode are labelled", (await page.locator(".st-gallery .st-tag", { hasText: "Stand-in" }).count()) === 19 && (await page.locator(".st-gallery .st-tag", { hasText: "Yours" }).count()) === 8);
  await press("Hear the voice “British”");
  check("a voice of the service plays", (await sounding(page)).some((s) => s.includes("/trainer/avatars/")), (await sounding(page)).join());
  await press("Stop the voice “British”");
  await shot("07_first_yes");
  await page.getByRole("checkbox", { name: "Make again: Looking up" }).check();
  await page.getByLabel("What is wrong?").fill("The ear looks strange");
  await press("Make 1 marked again");
  await until("Pictures and voices");
  await press("Make them now");
  await page.getByRole("dialog").getByRole("button", { name: "Start now" }).click();
  await until("The pictures and voices are ready");
  await press("Look at them");
  check("a picture is made again, with my reason", await says("Made again: The ear looks strange"));
  await page.getByRole("radio", { name: "Calm" }).check();
  await press("Yes, this is right");

  await until("Time and cost");
  const cost = () => page.locator(".st-big", { hasText: "₹" }).innerText();
  const six = await cost();
  await page.getByRole("radio", { name: /^1 / }).check();
  check("time and cost follow the number of graphics cards", (await cost()) !== six, `${six.replace(/\s+/g, " ")} / ${(await cost()).replace(/\s+/g, " ")}`);
  await page.getByRole("radio", { name: /^6 / }).check();
  const limit = page.getByLabel("My limit in rupees");
  await limit.fill("900.50");
  await press("Start training");
  check("a limit that could be misread is refused", await says("Please enter whole rupees"));
  await limit.fill("1,000");
  await shot("08_plan_training");
  await press("Start training");
  check("the question before the start names the limit", (await page.getByRole("dialog").innerText()).includes("₹1,000"));
  if (OUT) await page.screenshot({ path: `${OUT}/trainer_1440_09_question.png` });
  await page.getByRole("dialog").getByRole("button", { name: "Start now" }).click();
  await until("Adam is being trained");
  await page.waitForFunction(() => parseInt(document.querySelector("#progress-title")?.textContent ?? "0") >= 12);
  await shot("10_training");
  const before = await v.percent();
  await page.reload({ waitUntil: "load" });
  check("after a reload the same page is there", await until("Adam is being trained"));
  check("the training went on", (await v.percent()) >= before, `${before} %, then ${await v.percent()} %`);
  check("the limit stops the run", (await until("The training is stopped")) && (await says("The limit of ₹1,000 is reached.")));
  const stopped = await v.state("Adam");
  check("the cost stays under the limit, and what is finished is kept", stopped.run.inr < 1000 && stopped.percent > 20, `₹${Math.round(stopped.run.inr)}, ${stopped.percent} %`);
  await shot("11_stopped");
  await press("Go on with a new limit");
  await until("Go on with the training");
  await limit.fill("5000");
  await press("Go on");
  await page.getByRole("dialog").getByRole("button", { name: "Start now" }).click();
  check("the training goes to its end", await until("Adam is trained"));
  check("a GPU that dropped out is told", (await v.state("Adam")).notes.some((n) => n.kind === "lost"));
  await shot("12_trained");
  await press("Check the result");

  await until("Check Adam");
  check("the second yes needs all six parts", await button("Approve and publish").isDisabled());
  await press("Look at all 80");
  const board = page.locator("li", { hasText: "Turning to the board and back 1" });
  check("a clip that failed its check was made again", (await board.innerText()).includes("Made again: the background was not clean"));
  await shot("13_check");
  await page.getByRole("checkbox", { name: "Make again: Pointing, underlining, circling 2" }).check();
  await press("Make 1 marked again");
  await until("Make the marked parts again");
  await says("1 part");
  await shot("14_again");
  await press("Make them again");
  await page.getByRole("dialog").getByRole("button", { name: "Start now" }).click();
  await until("Adam is trained");
  const redone = (await v.state("Adam")).movements.find((m) => m.id === "point_2");
  check("one marked clip is made again, and only this one", redone.tries === 2 && redone.state === "done", `${redone.tries} tries`);
  await press("Check the result");
  await press("Everything looks good");
  await press("Approve and publish");
  check("published after my second yes", (await until("Adam is ready to teach")) && (await v.state("Adam")).state === "ready");
  await shot("15_published");
  await press("Use in a lesson");
  await until("A lesson with Adam");
  await press("Play");
  check("the sample lesson plays", (await sounding(page)).length === 1);
  await shot("16_lesson");
  await press("End lesson");
  await until("Adam");
  await shot("17_avatar");
  check("nothing was charged", await says("₹0, practice only"));
  await press("Rename");
  await page.getByRole("dialog").getByLabel("Name").fill("Adam B");
  await page.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  check("a new name", await until("Adam B"));
  await press("Delete avatar");
  await page.getByRole("dialog").getByRole("button", { name: "Delete avatar" }).click();
  await until("Create your own avatar");
  check("deleted, also in the service", !(await v.state("Adam B")));
  clean("the whole way", v);
}

/** Photos of a real person need a signed form. Then a stop by hand, and Back in the browser. */
async function realPerson() {
  const v = await visitor({ width: 1100, height: 800 }), { page, press, button, until, says } = v;
  await until("Create your own avatar");
  await new Promise((r) => setTimeout(r, 1500)); // the first visitor takes the empty draft
  await press("New avatar");
  await until("Photos of your teacher");
  await page.getByRole("radio", { name: "A real person" }).check();
  check("real person: no photo before the signed form", (await says("First add the signed form of this person.")) && (await button("Choose photos").isDisabled()));
  await v.shot("20_real_person");
  await page.getByLabel("Add the signed form").setInputFiles({ name: "form.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4 a signed form") });
  check("real person: the form is stored", await says("The signed form is stored on this PC."));
  await page.getByRole("radio", { name: /The woman writes/ }).check();
  await v.choose(() => press("Choose photos"), [await photo("head_front"), await photo("head_45_left")]);
  check("real person: then the photos are checked", await says("2 of 27 pictures are yours."));
  await press("Next: name and voice");
  await page.getByLabel("Name", { exact: true }).fill("Dana");
  await page.keyboard.press("Enter");
  await until("Pictures and voices");
  await press("Make them now");
  await page.getByRole("dialog").getByRole("button", { name: "Start now" }).click();
  await until("The pictures and voices of Dana are being made");
  await page.waitForFunction(() => parseInt(document.querySelector("#progress-title")?.textContent ?? "0") >= 20);
  await press("Stop");
  await page.getByRole("dialog").getByRole("button", { name: "Stop now" }).click();
  check("my stop stops it", (await until("The pictures and voices are stopped")) && (await says("You stopped the check.")));
  const kept = (await v.state("Dana")).percent;
  await press("Go on");
  await until("Pictures and voices");
  await press("Make them now");
  await page.getByRole("dialog").getByRole("button", { name: "Start now" }).click();
  check("and it goes on from there", kept >= 20 && (await until("The pictures and voices are ready")) && (await v.state("Dana")).pictures.every((p) => p.tries === 1), `from ${kept} %, nothing was made twice`);
  await press("Back to my avatars");
  await until("Create your own avatar");
  check("the list shows the state", await button("Look at it: Dana").waitFor().then(() => true, () => false));
  await page.goBack();
  check("Back in the browser leads to the avatar again", await until("The pictures and voices are ready"));
  const dana = await v.state("Dana");
  await press("Look at them");
  await until("Your first yes");
  const focus = () => page.evaluate(() => (({ activeElement: e }) => (e.getAttribute("aria-label") || e.closest("label")?.innerText || e.innerText || e.labels?.[0]?.innerText || "").trim())(document));
  const tabTo = async (name) => {
    const passed = new Set();
    for (let i = 0; i < 90; i++) {
      await page.keyboard.press("Tab");
      const at = await focus();
      if (at.startsWith(name)) return page.evaluate(() => [document.activeElement, document.activeElement.closest("label")].some((e) => e && (getComputedStyle(e).outlineStyle !== "none" || getComputedStyle(e).boxShadow !== "none")));
      passed.add(at.split("\n")[0]);
    }
    console.log(`      the Tab key did not lead to "${name}", only to: ${[...passed].join(", ")}`);
    return false;
  };
  const keys = [await tabTo("Calm")];
  await page.keyboard.press("ArrowDown");
  keys.push(await page.getByRole("radio", { name: "British" }).isChecked(), await tabTo("Yes, this is right"));
  await page.keyboard.press("Enter");
  keys.push(await until("Time and cost"));
  await page.getByRole("radio", { name: /^Practice mode/ }).waitFor(); // the places come with a call of their own, a moment after the title
  keys.push(await tabTo("Practice mode"), await tabTo("6"));
  await page.keyboard.press("ArrowRight");
  keys.push(await page.getByRole("radio", { name: /^7 / }).isChecked(), await tabTo("My limit in rupees"));
  await page.keyboard.type("1500");
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog");
  await dialog.waitFor();
  keys.push(await page.evaluate(() => !!document.activeElement.closest("dialog, [role=dialog]")));
  await page.keyboard.press("Escape");
  await dialog.waitFor({ state: "hidden" });
  keys.push((await focus()).startsWith("My limit in rupees"));
  check("only with the keyboard: voice, cards, limit, the question and back, always with a visible focus", keys.every(Boolean), keys.join(" "));
  check("real person: the form is not handed out", (await fetch(`${BASE}trainer/avatars/${dana.id}/files/consent/form.pdf`)).status === 404 && dana.look === "woman");
  clean("real person", v);
}

/** The same pages on a phone: nothing too wide, every button large enough to tap. */
async function phone() {
  const v = await visitor({ width: 390, height: 844 }, { hasTouch: true, isMobile: true, deviceScaleFactor: 2 }), { page, press, until, shot } = v;
  const small = new Set();
  const look = async (name) => {
    await shot(name);
    const list = await page.evaluate(() =>
      [...document.querySelectorAll("main button, main a, main summary, main label:has(input[type=radio], input[type=checkbox], input[type=file])")]
        .filter((e) => e.checkVisibility() && !e.closest(".hm-carousel"))
        .map((e) => ({ r: e.getBoundingClientRect(), t: (e.getAttribute("aria-label") || e.textContent || "").trim().slice(0, 30) }))
        .filter(({ r }) => r.height < 24 || r.width < 24 || r.right > window.innerWidth + 0.5 || r.left < -0.5)
        .map(({ r, t }) => `${t} ${Math.round(r.width)}x${Math.round(r.height)}`),
    );
    list.forEach((x) => small.add(`${name}: ${x}`));
  };
  const start = async (name) => {
    await press(name);
    await page.getByRole("dialog").getByRole("button", { name: "Start now" }).click();
  };
  await new Promise((r) => setTimeout(r, 3000));
  await until("Create your own avatar");
  await look("01_start");
  await press("Go on: Eitan");
  await until("Photos of your teacher");
  await look("02_photos");
  await press("Next: name and voice");
  await look("03_voice");
  await press("Next: pictures and voices");
  await until("Pictures and voices");
  await look("04_plan_pictures");
  await start("Make them now");
  await until("The pictures and voices are ready");
  await look("05_ready");
  await press("Look at them");
  await until("Your first yes");
  await look("06_first_yes");
  await page.getByRole("radio", { name: "Lively" }).check();
  await press("Yes, this is right");
  await until("Time and cost");
  await look("07_plan_training");
  await start("Start training");
  await until("Eitan is being trained");
  await look("08_training");
  await until("Eitan is trained", 90000);
  await press("Check the result");
  await until("Check Eitan");
  await press("Look at all 16");
  await look("09_check");
  await press("Everything looks good");
  await press("Approve and publish");
  await until("Eitan is ready to teach");
  await press("Open avatar");
  await look("10_avatar");
  await press("Use in a lesson");
  await look("11_lesson");
  check("phone: every button is inside the screen and large enough to tap", small.size === 0, [...small].slice(0, 6).join(" | "));
  clean("phone", v);
}

const parts = { way: wholeWay, real: realPerson, phone };
await Promise.all(
  Object.entries(parts)
    .filter(([name]) => !process.env.ONLY || process.env.ONLY.split(",").includes(name))
    .map(([name, run]) => run().catch((e) => check(`${name}: the test itself went to the end`, false, e.message.split("\n").slice(0, 4).join(" ")))),
);
await browser.close();
site.stdin.end();
await ended;
console.log(failed ? `${failed} check(s) failed` : "All checks passed");
process.exit(failed ? 1 : 0);
