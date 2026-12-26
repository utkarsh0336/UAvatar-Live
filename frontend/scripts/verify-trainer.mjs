/**
 * Tests "Create your own avatar" with the service of trainer/ in practice mode, in the installed Chrome (BROWSER=msedge for Edge).
 *
 *   node scripts/verify-trainer.mjs [folder for pictures]        ONLY=way,phone runs only some of the visitors
 *
 * It starts `python -m trainer try`: a service and a website of its own, on other ports, with a copy of the sample files. My avatars are not touched.
 * Six visitors at the same time: one goes the whole way, one uses only the keyboard, one brings photos of a real person and has two windows open, one looks at every
 * picture in large, one uses a phone, and one loses the connection to the service. Without the sample files of the kit (Documents/UAvatar-private/avatar-trainer) this test cannot run.
 */
import { spawn } from "node:child_process";
import { mkdirSync } from "node:fs";
import net from "node:net";
import { chromium } from "playwright-core";

const { TRAINER_PORT = "8798", TRAINER_PAGE = "5183" } = process.env; // other numbers: two of these tests at the same time
const BASE = `http://127.0.0.1:${TRAINER_PAGE}/`;
const OUT = process.argv[2];
/** A wait, not a measure: since prompt 5 the clips of practice mode get their real checks, and a training of several visitors at once takes minutes on a laptop. */
const TRAINED = 240000;
if (OUT) mkdirSync(OUT, { recursive: true });
let failed = 0;
const began = Date.now(), seconds = () => ((Date.now() - began) / 1000).toFixed(0).padStart(3);
const check = (name, ok, detail = "") => {
  console.log(`${ok ? "PASS" : "FAIL"}  ${seconds()} s  ${name}${detail === "" ? "" : `  (${detail})`}`);
  if (!ok) failed++;
};
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
/** One visitor after the other for these steps. Since prompt 5 a window takes again only an empty draft that it made itself, so this is a guard against slow photo checks, no longer a must. */
let line = Promise.resolve();
const alone = (act) => (line = line.then(act, act));

const quick = { TRAINER_PRACTICE_PACE: "0.1", ...process.env };
const site = spawn("python", ["-m", "trainer", "try"], { cwd: new URL("../..", import.meta.url), stdio: ["pipe", "ignore", "inherit"], env: { ...quick, TRAINER_PORT, TRAINER_PAGE, TRAINER_UNTIL_CLOSED: "1" } });
const ended = new Promise((done) => site.on("exit", done));
const api = async (path) => (await fetch(`${BASE}trainer${path}`)).json();
for (let i = 0; ; i++) {
  const list = await api("/avatars").catch(() => null);
  if (Array.isArray(list)) {
    if (!list.some((a) => a.example)) throw new Error("The sample files of the kit are missing.");
    break;
  }
  if (i > 120 || site.exitCode !== null) throw new Error("The try-out did not start. Try it by hand: python -m trainer try");
  await wait(250);
}
const samples = Object.fromEntries((await api("/avatars/eitan")).pictures.map((p) => [p.id, p.file]));
const photo = async (id, name = id) => ({ name: `${name}.png`, mimeType: "image/png", buffer: Buffer.from(await (await fetch(`${BASE}trainer/avatars/eitan/files/${samples[id]}`)).arrayBuffer()) });

const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: ["--autoplay-policy=user-gesture-required", "--mute-audio"] });

/** Opens the module and notes every error and everything that is missing. */
async function visitor(viewport, options = {}, base = BASE) {
  const context = await browser.newContext({ viewport, reducedMotion: "reduce", ...options });
  const page = await context.newPage();
  const seen = { errors: [], missing: [] };
  const others = /\/avatars\/[\w-]+(\/files\/photos\/.*)?$/; // in the list: another visitor replaces the photos of an avatar just now. And so a page finds out that its avatar was deleted
  page.on("pageerror", (e) => seen.errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && !/\/faces\/|status of (40[09]|422)|\/api\//.test(m.text() + m.location().url) && !others.test(m.location().url) && seen.errors.push(`${m.text()} ${m.location().url}`));
  page.on("response", (r) => r.status() === 404 && !/\/(faces|api)\//.test(r.url()) && !others.test(r.url()) && seen.missing.push(r.url()));
  await context.route("**/*.bin", (r) => r.abort()); // Sofia's face is not part of this test
  await context.addInitScript(() => {
    const play = HTMLMediaElement.prototype.play;
    window.sounds = [];
    HTMLMediaElement.prototype.play = function () {
      window.sounds.push(this);
      return play.call(this);
    };
  });
  context.setDefaultTimeout(20000);
  const wide = [];
  /** Every picture of the page is there. */
  const loaded = () =>
    page.evaluate(async () => {
      for (const i of document.images) if (i.checkVisibility()) i.loading = "eager";
      await Promise.all([...document.images].filter((i) => i.checkVisibility()).map((i) => i.decode().catch(() => undefined)));
    });
  const shot = async (name, whole = true) => {
    const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (over > 0) wide.push(`${name}: ${over} px too wide`);
    if (!OUT) return;
    if (whole) await page.evaluate(() => scrollTo(0, 0)); // otherwise the header stands in the middle of the picture
    await loaded();
    await page.screenshot({ path: `${OUT}/trainer_${viewport.width}_${name}.png`, fullPage: whole });
  };
  await page.goto(`${base}#create`, { waitUntil: "load" });
  const at = (page) => {
    const button = (name, exact = true) => page.getByRole("button", { name, exact }).first();
    const press = (name, exact) => button(name, exact).click();
    return {
      page, button, press,
      /** Waits until the page has this title. */
      until: (text, timeout = 45000) =>
        page.locator("main h1", { hasText: text }).first().waitFor({ timeout }).then(() => true, async () => (console.log(`      waited for “${text}”, the page says “${(await page.locator("main").innerText()).replace(/\s+/g, " ")}”`), false)),
      says: (text, timeout = 20000) => page.getByText(text).first().waitFor({ timeout }).then(() => true, () => false),
      percent: async () => parseInt(await page.locator("#progress-title").innerText()),
      beyond: (percent) => page.waitForFunction((p) => parseInt(document.querySelector("#progress-title")?.textContent ?? "0") >= p, percent, { timeout: 45000 }), // a wait, not a measure: the clips get their real checks since prompt 5
      /** Presses a button, and says yes to the question. */
      start: async (name) => {
        await press(name);
        await page.getByRole("dialog").getByRole("button", { name: "Start now" }).click();
      },
      /** The files behind the button "Choose photos", or the place of one photo. */
      choose: async (act, files) => {
        const [chooser] = await Promise.all([page.waitForEvent("filechooser"), act()]);
        await chooser.setFiles(files);
      },
    };
  };
  return {
    ...at(page), context, seen, wide, shot, loaded,
    window: async () => {
      const more = await context.newPage();
      await more.goto(`${base}#create`, { waitUntil: "load" });
      return at(more);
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
const noPicture = { name: "letter.png", mimeType: "image/png", buffer: Buffer.from("this is no picture") };

/** From the upload to the lesson, with both approvals, a stop at the limit, a reload in the middle and clips that are made again. */
async function wholeWay() {
  const v = await visitor({ width: 1440, height: 900 }), { page, press, button, shot, until, says, start } = v;
  await until("Create your own avatar");
  check("the pages say what is real: photos stay on this PC", await says("Your photos stay on this PC."));
  check("the avatars of this PC are in the list", await button("Go on: Eitan").waitFor().then(() => true, () => false));
  await shot("01_start");
  const small = await page.evaluate(() => {
    const c = Object.assign(document.createElement("canvas"), { width: 900, height: 900 });
    c.getContext("2d").fillStyle = "#998877";
    c.getContext("2d").fillRect(0, 0, 900, 900);
    return c.toDataURL("image/png").split(",")[1];
  });
  await alone(async () => {
    await press("New avatar");
    await until("Photos of your teacher");
    check("without a photo there is no way on", await button("Next: name and voice").isDisabled());
    await v.choose(() => press("Add a photo: Front, smiling"), { name: "small.png", mimeType: "image/png", buffer: Buffer.from(small, "base64") });
    check("a photo that is too small is refused by the service", (await says("small.png: Too small: 900 pixels. The longer side needs 1,024 at least.")) && (await button("Next: name and voice").isDisabled()));
  });
  await v.choose(() => press("Choose photos"), noPicture);
  check("a wrong file is refused in words", await says("letter.png: This is not a picture that can be read."));
  await shot("02_photos_problem");
  const dark = await page.evaluate(() => {
    const c = Object.assign(document.createElement("canvas"), { width: 1100, height: 1100 });
    c.getContext("2d").fillStyle = "#181818";
    c.getContext("2d").fillRect(0, 0, 1100, 1100);
    return c.toDataURL("image/png").split(",")[1];
  });
  await v.choose(() => press("Add a photo: Front, smiling"), { name: "dark.png", mimeType: "image/png", buffer: Buffer.from(dark, "base64") });
  check("a photo that is too dark is kept with its problem", await says("Too dark"));
  await v.choose(() => press("Replace: Front, smiling"), await photo("head_front", "me"));
  check("Replace: the new photo takes the place of the old one", (await says("1 of 27 pictures are yours.")) && (await page.locator(".st-more").count()) === 0);
  await v.choose(() => press("Choose photos"), [await photo("head_90_left", "IMG_6"), await photo("board_explaining", "IMG_7")]);  // the program sees the side of the head, not the place at the board
  check("a photo whose place the program cannot tell asks for it", await says("1 photo without a place: which side is it?"));
  await page.getByLabel("Place of Photo").selectOption("At the board, explaining");
  await shot("03_photos_place");
  await press("Put it there");
  check("and it gets the place that I choose", await says("3 of 27 pictures are yours."));
  await press("Use sample photos");
  check("the sample photos are really uploaded and checked, those that are there already are refused", (await says("9 of 27 pictures are yours. The module makes the other 18.")) && (await says("head_90_left.png: This photo is there already: “Left side”.")));
  await shot("04_photos");
  await press("Next: name and voice");
  await press("Next: pictures and voices");
  check("a name is needed", await says("Please enter a name for your avatar."));
  await page.getByLabel("Name", { exact: true }).fill("Adam");
  await press("calm, about 35");
  await shot("05_voice");
  await press("Next: pictures and voices");

  await until("Pictures and voices");
  check("a place that is not ready says why", (await says("Comes with prompt 13")) && (await page.getByRole("radio", { name: /RunPod/ }).isDisabled()));
  check("what is still to make", await says("18 pictures, 4 voices"));
  await shot("06_plan_pictures");
  await start("Make them now");
  check("step 2 runs", await until("The pictures and voices of Adam are being made"));
  await v.beyond(20);
  await shot("07_pictures_run");
  await until("The pictures and voices are ready");
  await press("Look at them");

  await until("Your first yes");
  check("the first yes needs a voice", await button("Yes, go on to the training").isDisabled());
  check("27 pictures and 4 voices are there", (await page.locator(".st-gallery img").count()) === 27 && (await page.getByRole("radio").count()) === 4);
  check("stand-ins of practice mode are labelled", (await page.locator(".st-gallery .st-tag", { hasText: "Stand-in" }).count()) === 18 && (await page.locator(".st-gallery .st-tag", { hasText: "Yours" }).count()) === 9);
  await press("Hear the voice “British”");
  check("a voice of the service plays", (await sounding(page)).some((s) => s.includes("/trainer/avatars/")), (await sounding(page)).join());
  await press("Stop the voice “British”");
  await shot("08_first_yes");
  await page.getByRole("checkbox", { name: "Make again: Looking up" }).check();
  await page.getByLabel("What is wrong?").fill("The ear looks strange");
  await press("Make 1 marked again");
  await until("Make it again");
  check("only the marked picture is made again", await says(/^1 picture$/));
  await start("Make it again");
  await until("The pictures and voices are ready");
  await press("Look at them");
  check("a picture is made again, with my reason", await says("Made again: The ear looks strange"));
  await page.getByRole("radio", { name: "Calm" }).check();
  await press("Yes, go on to the training");

  await until("Time and cost");
  const cost = async () => (await page.locator(".st-big", { hasText: "₹" }).innerText()).replace(/\s+/g, " ");
  const six = await cost();
  await page.getByRole("radio", { name: /^1 / }).check();
  check("time and cost follow the number of graphics cards", (await cost()) !== six, `${six} / ${await cost()}`);
  await page.getByRole("radio", { name: /^6 / }).check();
  const limit = page.getByLabel("My limit in rupees");
  await limit.fill("900.50");
  await press("Start training");
  check("a limit that could be misread is refused", await says("Please enter whole rupees"));
  await limit.fill("1,000");
  await shot("09_plan_training");
  await press("Start training");
  check("the question before the start names the limit", (await page.getByRole("dialog").innerText()).includes("₹1,000"));
  await shot("10_question", false);
  await page.getByRole("dialog").getByRole("button", { name: "Start now" }).click();
  await until("Adam is being trained");
  await v.beyond(12);
  await shot("11_training");
  const before = await v.percent();
  await page.reload({ waitUntil: "load" });
  check("after a reload the same page is there, with what happened", (await until("Adam is being trained")) && (await says("Your first yes is there. The training can begin.")));
  check("the training went on", (await v.percent()) >= before, `${before} %, then ${await v.percent()} %`);
  check("the limit stops the run", (await until("The training is stopped")) && (await says("The limit of ₹1,000 is reached.")));
  const stopped = await v.state("Adam"), run = stopped.costs.at(-1);
  check("the cost stays under the limit, and what is finished is kept", run.end === "limit" && run.inr <= 1000 && stopped.percent > 20, `₹${Math.round(run.inr)}, ${stopped.percent} %`);
  await shot("12_stopped");
  await press("Go on with a new limit");
  await until("Go on");
  await press("Go on");
  check("the old limit is used up", await says("Your last limit is used up. Please enter a new one."));
  await limit.fill("5000");
  await shot("13_go_on");
  await start("Go on");
  check("the training goes to its end", await until("Adam is trained", TRAINED));
  check("a GPU that dropped out is told", await page.locator('.st-notes [data-kind="lost"]').count().then((n) => n > 0));
  await shot("14_trained");
  await press("Check the result");

  await until("Check Adam");
  check("the second yes needs all six parts", await button("Approve and publish").isDisabled());
  await shot("15_check");
  await press("Look at all 80");
  const board = page.locator("#movements li", { hasText: "Turning to the board and back 1" });
  check("a clip that failed its check was made again", (await board.innerText()).includes("Made again: the background was not clean"));
  await press("Play: Pointing, underlining, circling 2");
  await page.waitForFunction(() => document.querySelector(".st-clip canvas")?.getContext("2d").getImageData(240, 300, 1, 1).data[3] > 250);
  check("a clip plays, cut out of its background", await page.evaluate(() => document.querySelector(".st-clip canvas").getContext("2d").getImageData(470, 10, 1, 1).data[3] < 5));
  await page.getByRole("checkbox", { name: "Make again: Pointing, underlining, circling 2" }).check();
  await shot("16_clips");
  await press("Make 1 marked again");
  await until("Make it again");
  check("only the marked clip is made again", await says("1 of 110 parts"));
  await shot("17_again");
  await start("Make it again");
  await until("Adam is trained", TRAINED);
  const redone = (await v.state("Adam")).movements.filter((m) => m.tries > 1).map((m) => m.id);
  check("the others stay as they are", redone.sort().join() === "point_2,to_board_1", redone.join());
  await press("Check the result");
  check("the new version waits for my word", (await says("New version")) && (await says("Made again 1 of 3 times")));
  await press("Everything looks good");
  await press("Approve and publish");
  check("published after my second yes", (await until("Adam is ready to teach")) && (await v.state("Adam")).state === "ready");
  await shot("18_published");
  await press("Use in a lesson");
  await until("A lesson with Adam");
  await press("Play");
  check("the sample lesson plays its sounds from the service", (await sounding(page)).some((s) => s.includes("/lesson-audio/s01.mp3")), (await sounding(page)).join());
  for (let i = 0; i < 3; i++) await press("Next step");
  check("and he writes on the board", (await page.locator(".st-stage16 text").allTextContents()).join() === "3x + 5 = 20" && (await says("Three x plus five equals twenty.")));
  await shot("19_lesson");
  await press("A student asks");
  check("a student asks", await says("What does 3x mean?"));
  for (let i = 0; i < 2; i++) await press("Next step");
  await shot("20_question");
  await press("End lesson");
  await until("Adam");
  await shot("21_avatar");
  check("nothing was charged, and every run is listed", (await says("₹0, practice only")) && (await page.locator(".st-runs li").count()) === 5);
  await press("Rename");
  await page.getByRole("dialog").getByLabel("Name").fill("Adam B");
  await page.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  check("a new name", await until("Adam B"));
  await press("Delete avatar");
  const dialog = page.getByRole("dialog"), sure = dialog.getByRole("button", { name: "Delete avatar" });
  check("deleting needs the typed name", await sure.isDisabled());
  await shot("22_delete", false);
  await v.loaded(); // a picture that is on its way when its avatar goes breaks off, and the browser calls that an error
  await dialog.getByRole("textbox").fill("Adam B");
  await sure.click();
  await until("Create your own avatar");
  check("deleted, also in the service", !(await v.state("Adam B")));
  clean("the whole way", v);
}

/** The same way without a mouse: the Tab key, Enter, Space and the arrows are enough, and the focus can always be seen. */
async function keyboard() {
  const v = await visitor({ width: 1200, height: 900 }), { page, until, says } = v, { keyboard } = page;
  const hidden = [];
  const focus = () =>
    page.evaluate(() => {
      const e = document.activeElement, seen = [e, e.closest("label")].some((x) => x && (getComputedStyle(x).outlineStyle !== "none" || getComputedStyle(x).boxShadow !== "none"));
      return { name: (e.getAttribute("aria-label") || e.closest("label")?.innerText || e.labels?.[0]?.innerText || e.innerText || "").trim(), seen };
    });
  const tabTo = async (name) => {
    const passed = new Set();
    for (let i = 0; i < 220; i++) {
      await keyboard.press("Tab");
      const at = await focus();
      if (at.name.startsWith(name)) return at.seen || hidden.push(name);
      passed.add(at.name.split("\n")[0]);
    }
    throw new Error(`the Tab key did not lead to “${name}”, only to: ${[...passed].join(", ")}`);
  };
  const use = async (name, key = "Enter") => (await tabTo(name), await keyboard.press(key));
  const start = async (name) => {
    await use(name);
    await page.getByRole("dialog").waitFor();
    await use("Start now");
  };
  await until("Create your own avatar");
  const front = await photo("head_front");
  await alone(async () => {
    await use("New avatar");
    await until("Photos of your teacher");
    await v.choose(() => use("Choose photos"), [front]);
    await says("1 of 27 pictures are yours.");
  });
  await use("Next: name and voice");
  await until("Name and voice");
  await tabTo("Name");
  await keyboard.type("Kim");
  await use("lively and young", "Space");
  await use("Next: pictures and voices");
  await until("Pictures and voices");
  await start("Make them now");
  await until("The pictures and voices are ready");
  await use("Look at them");
  await until("Your first yes");
  await tabTo("Calm");
  await keyboard.press("ArrowDown");
  check("only the keyboard: a voice", await page.getByRole("radio", { name: "British" }).isChecked());
  await use("Hear the voice “British”", "Space");
  await use("Make again: Speaking", "Space");
  await tabTo("What is wrong?");
  await keyboard.type("Eyes closed");
  await use("Make 1 marked again");
  await until("Make it again");
  await start("Make it again");
  await until("The pictures and voices are ready");
  await use("Look at them");
  await until("Your first yes");
  await tabTo("Calm");
  await keyboard.press("Space");
  await use("Yes, go on to the training");
  await until("Time and cost");
  await page.getByRole("radio", { name: /^Practice/ }).waitFor(); // the places come with a call of their own, a moment after the title
  // Esc and at once the next keys, as fast as they come: the question opens again
  const quick = await page.evaluate(async () => {
    const button = [...document.querySelectorAll(".st-foot button")].find((b) => b.innerText.includes("Start training"));
    const page = async () => { for (let i = 0; i < 9; i++) await null; }; // the page gets its turn, but no new picture comes in between
    button.click();
    await page();
    const box = button.form.querySelector("dialog"), was = box.open;
    box.requestClose();
    await page();
    button.click();
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(r, 50))));
    return was && box.open;
  });
  check("a question that is closed and asked for again at once is there", quick);
  await keyboard.press("Escape");
  await page.getByRole("dialog").waitFor({ state: "hidden" });
  await tabTo("Practice");
  await tabTo("6");
  await keyboard.press("ArrowRight");
  check("only the keyboard: the number of graphics cards", await page.getByRole("radio", { name: /^7 / }).isChecked());
  await tabTo("My limit in rupees");
  await keyboard.type("9000");
  await keyboard.press("Enter");
  await page.getByRole("dialog").waitFor();
  check("only the keyboard: the question has the focus, on the safe answer", (await focus()).name === "Not yet");
  await keyboard.press("Escape");
  await page.getByRole("dialog").waitFor({ state: "hidden" });
  check("only the keyboard: and gives it back", (await focus()).name.startsWith("My limit in rupees"));
  await start("Start training");
  await until("Kim is being trained");
  await v.beyond(5);
  await use("Stop training");
  await page.getByRole("dialog").waitFor();
  await use("Stop training");
  check("only the keyboard: stop", await until("The training is stopped"));
  await use("Go on");
  await until("Go on");
  check("the page says what is left of my limit", await says("Without a new limit it stops when the rest of the last one is used up"));
  await start("Go on");
  check("only the keyboard: go on", await until("Kim is trained", TRAINED));
  await use("Check the result");
  await until("Check Kim");
  await use("Play");
  check("only the keyboard: the sample lesson", (await sounding(page)).length === 1);
  await use("Pause");
  // The service takes its time: the Tab key goes on all the same, and nothing of what I decide is lost
  const late = (r) => wait(1500).then(() => r.continue()).catch(() => undefined);
  await page.route("**/verdict", late);
  await use("Looks good", "Space");
  const began = Date.now();
  await use("Look at all 16");
  check("only the keyboard: it goes on while the service still answers", Date.now() - began < 1400, `${Date.now() - began} ms`);
  await page.waitForFunction(() => document.activeElement.tagName === "SUMMARY");
  await use("Play: Smile");
  check("only the keyboard: a clip", await page.locator(".st-clip canvas").first().waitFor().then(() => true, () => false));
  await use("Everything looks good");
  await page.waitForFunction(() => [...document.querySelectorAll(".st-foot button")].some((b) => b.innerText.includes("Approve") && !b.disabled && b.ariaDisabled !== "true"));
  await page.unroute("**/verdict", late);
  await use("Approve and publish");
  check("only the keyboard: published", await until("Kim is ready to teach"));
  await use("Use in a lesson");
  await until("A lesson with Kim");
  await use("End lesson");
  await until("Kim");
  await use("Rename");
  await page.getByRole("dialog").waitFor();
  await keyboard.press("Control+A");
  await keyboard.type("Kim B");
  await keyboard.press("Enter");
  await until("Kim B");
  await use("Delete avatar");
  await page.getByRole("dialog").waitFor();
  await keyboard.type("Kim B");
  await keyboard.press("Enter");
  check("only the keyboard: the whole way to the end", (await until("Create your own avatar")) && !(await v.state("Kim B")));
  check("only the keyboard: the focus can always be seen", !hidden.length, hidden.join(", "));
  clean("only the keyboard", v);
}

/** Photos of a real person need a signed form. Two windows with the same avatar show the same. */
async function realPerson() {
  const v = await visitor({ width: 1100, height: 800 }), { page, press, button, until, says } = v;
  await until("Create your own avatar");
  await alone(async () => {
    await press("New avatar");
    await until("Photos of your teacher");
    await page.getByRole("radio", { name: "A real person" }).check();
    check("real person: no photo before the signed form", (await says("First add the signed form of this person.")) && (await button("Choose photos").isDisabled()));
    await page.getByLabel("Add the signed form").setInputFiles({ name: "form.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4 a signed form") });
    check("real person: the form is stored", await says("The signed form is stored on this PC."));
  });
  await page.getByRole("checkbox", { name: /rented computers/ }).check();
  await page.getByRole("radio", { name: /The woman writes/ }).check();
  await v.choose(() => press("Choose photos"), [await photo("head_front"), await photo("head_45_left")]);
  check("real person: then the photos are checked", await says("2 of 27 pictures are yours."));
  await v.shot("30_real_person");
  await press("Next: name and voice");
  await page.getByLabel("Name", { exact: true }).fill("Dana");
  await page.keyboard.press("Enter");
  await until("Pictures and voices");
  const dana = await v.state("Dana");
  check("real person: the form is not handed out, and what it allows is noted", (await fetch(`${BASE}trainer/avatars/${dana.id}/files/${dana.consent.file}`)).status === 404 && dana.consent.rented && dana.look === "woman");

  const second = await v.window();
  await second.press("Go on: Dana");
  await second.until("Photos of your teacher");
  await v.start("Make them now");
  check("two windows: a run that begins in one shows in the other", await second.until("The pictures and voices of Dana are being made"));
  await second.beyond(20);
  await second.press("Stop");
  await second.page.getByRole("dialog").getByRole("button", { name: "Stop now" }).click();
  check("two windows: a stop in one shows in the other", (await until("The pictures and voices are stopped")) && (await says("You stopped it.")));
  const kept = (await v.state("Dana")).percent;
  await press("Go on");
  await until("Go on");
  await v.start("Go on");
  const both = (await until("The pictures and voices are ready")) && (await second.until("The pictures and voices are ready"));
  check("and it goes on from there", kept >= 20 && both && (await v.state("Dana")).pictures.every((p) => p.tries <= 1), `from ${kept} %, nothing was made twice`);
  await press("Back to my avatars");
  await until("Create your own avatar");
  check("the list shows the state", await button("Look at it: Dana").waitFor().then(() => true, () => false));
  await page.goBack();
  check("Back in the browser leads to the avatar again", await until("The pictures and voices are ready"));
  await press("Look at them");
  await until("Your first yes");
  await press("Change my photos");
  await until("Photos of your teacher");
  await press("Delete avatar");
  await page.getByRole("dialog").getByRole("textbox").fill("Dana");
  await page.getByRole("dialog").getByRole("button", { name: "Delete avatar" }).click();
  check("two windows: a deleted avatar is gone in the other one too, in words", (await until("Create your own avatar")) && (await second.until("Create your own avatar")) && (await second.says("The avatar was deleted.")));
  clean("real person", v);
}

/** Every picture in large, one after the other: good, or again with a reason. */
async function review() {
  const v = await visitor({ width: 1440, height: 900 }), { page, press, button, until, says, shot } = v;
  await until("Create your own avatar");
  const front = await photo("head_front");
  await alone(async () => {
    await press("New avatar");
    await until("Photos of your teacher");
    await v.choose(() => press("Choose photos"), [front]);
    await says("1 of 27 pictures are yours.");
  });
  await press("Next: name and voice");
  await page.getByLabel("Name", { exact: true }).fill("Mia");
  await press("Next: pictures and voices");
  await until("Pictures and voices");
  await v.start("Make them now");
  await until("The pictures and voices are ready");
  await press("Look at them");
  await until("Your first yes");
  await press("Look at every picture in large");
  check("look: a page shows one picture after the other in large", (await until("Look at every picture")) && (await says(/^1 of 26$/)));
  const name = () => page.locator(".st-look__big figcaption b").innerText(), first = await name();
  check("look: my front photo stands beside it", await page.getByAltText("The front photo, to compare").isVisible());
  check("look: the eyes are enlarged, sharp enough for every lash", await page.locator('.st-zoom[data-wide] img').first().evaluate((i) => i.getBoundingClientRect().width > 1.5 * i.closest(".st-zoom").getBoundingClientRect().width));
  check("look: it is said that these are stand-ins", await page.locator(".st-look__big .st-tag", { hasText: "Stand-in" }).isVisible());
  await shot("50_look");
  await press("Good");
  check("look: good leads to the next one", (await says(/^2 of 26$/)) && (await says(`“${first}” is good. 2 of 26`)) && (await says("1 of 26 look good to you so far.")));
  const second = await name();
  await press("The eyes look strange");
  check("look: so does a reason", await says(/^3 of 26$/));
  await page.keyboard.press("ArrowLeft");
  check("look: the arrow keys turn the pages, and the mark is there", (await says(/^2 of 26$/)) && (await says("Will be made again: The eyes look strange.")) && (await button("Make 1 marked again").isVisible()));
  await shot("51_look_marked");
  await button("Previous").focus();
  await page.keyboard.press("Enter");
  check("look: at the first one the focus goes on to the button that still works", (await says(/^1 of 26$/)) && (await button("Previous").isDisabled()) && (await page.evaluate(() => document.activeElement.textContent.trim())) === "Next");
  await page.keyboard.press("ArrowRight");
  await says(/^2 of 26$/);
  await press("Take it back");
  check("look: a mark can be taken back", await button("Take it back").waitFor({ state: "detached" }).then(() => true, () => false));
  await page.getByLabel("Something else is wrong").fill("The ear is too large.");
  await page.keyboard.press("Enter");
  await says(/^3 of 26$/);
  const marked = (await v.state("Mia")).pictures.filter((p) => p.word);
  check("look: a reason of my own arrives in the service", marked.map((p) => `${p.name}: ${p.word} ${p.wrong}`).join() === `${first}: good ,${second}: again The ear is too large`, marked.map((p) => `${p.name}: ${p.word} ${p.wrong}`).join());
  await page.setViewportSize({ width: 390, height: 844 });
  await shot("52_look_phone");
  await page.setViewportSize({ width: 1440, height: 900 });
  await press("Make 1 marked again");
  await until("Make it again");
  check("look: only the marked one is made again", await says(/^1 picture$/));
  await v.start("Make it again");
  await until("The pictures and voices are ready");
  await press("Look at them");
  await press("Look at every picture in large");
  check("look: the page goes on where I have not said a word yet", (await until("Look at every picture")) && (await name()) === second && (await says("Made again: The ear is too large")));
  const again = (await v.state("Mia")).pictures.filter((p) => p.tries > 1);
  check("look: the others stay as they are", again.map((p) => p.name).join() === second, again.map((p) => p.name).join());
  clean("look", v);
}

/** The same pages on a phone: nothing too wide, every button large enough to tap. */
async function phone() {
  const v = await visitor({ width: 390, height: 844 }, { hasTouch: true, isMobile: true, deviceScaleFactor: 2 }), { page, press, button, until, says, shot, start } = v;
  const small = new Set();
  const look = async (name) => {
    await shot(name);
    const list = await page.evaluate(() =>
      [...document.querySelectorAll("main button, main a, main summary, main select, main label:has(input[type=radio], input[type=checkbox], input[type=file])")]
        .filter((e) => e.checkVisibility() && !e.closest(".hm-carousel, .st-look__all ol"))
        .map((e) => ({ r: e.getBoundingClientRect(), t: (e.getAttribute("aria-label") || e.textContent || "").trim().slice(0, 30) }))
        .filter(({ r }) => r.height < 24 || r.width < 24 || r.right > window.innerWidth + 0.5 || r.left < -0.5)
        .map(({ r, t }) => `${t} ${Math.round(r.width)}x${Math.round(r.height)}`),
    );
    list.forEach((x) => small.add(`${name}: ${x}`));
  };
  await button("Go on: Eitan").waitFor();
  await look("01_start");
  await press("Go on: Eitan");
  await until("Photos of your teacher");
  await v.choose(() => press("Choose photos"), [await photo("head_front", "IMG_7")]);
  check("phone: no more than 27 photos", await says("IMG_7.png: An avatar has 27 photos at most. Delete one first."));
  await page.getByText("19 more photos").click();
  const pointing = await photo("board_pointing", "IMG_7"); // fetched before it is taken out
  await press("Take out this photo: Pointing at the board");
  await says("26 of 27 pictures are yours.");
  await v.choose(() => press("Choose photos"), [pointing, noPicture]); // the one just taken out: no double, and at the board the program asks me
  await says("1 photo without a place: which side is it?");
  await look("02_photos");
  await press("Take out this photo: Photo", false);
  await says("26 of 27 pictures are yours.");
  await press("Next: name and voice");
  await until("Name and voice");
  await look("03_voice");
  await press("Next: pictures and voices");
  await until("Pictures and voices");
  await says("Comes with prompt 13");
  await look("04_plan_pictures");
  await start("Make them now");
  await until("The pictures and voices are ready");
  await look("05_ready");
  await press("Look at them");
  await until("Your first yes");
  await page.getByRole("radio", { name: "Lively" }).check();
  await look("06_first_yes");
  await press("Yes, go on to the training");
  await until("Time and cost");
  await page.getByLabel("My limit in rupees").fill("1200");
  await look("07_plan_training");
  await start("Start training");
  await until("Eitan is being trained");
  await v.beyond(15);
  await look("08_training");
  await until("The training is stopped");
  await look("09_stopped");
  await press("Go on with a new limit");
  await page.getByLabel("My limit in rupees").fill("9000");
  await look("10_go_on");
  await press("Go on");
  await shot("11_question", false);
  await page.getByRole("dialog").getByRole("button", { name: "Start now" }).click();
  await until("Eitan is trained", TRAINED);
  await press("Check the result");
  await until("Check Eitan");
  await press("Look at all 8");
  check("phone: the poses in large", await until("Look at every pose"));
  await press("Good");
  await says(/^2 of 8$/);
  check("phone: after my word the next pose stands on the screen", await page.locator(".st-look__big img").evaluate((i) => i.getBoundingClientRect().top >= 0 && i.getBoundingClientRect().top < 200));
  await look("11_poses");
  for (let i = 0; i < 6; i++) await press("Next");
  const strip = () => page.locator(".st-look__all [aria-current]").evaluate((b) => b.getBoundingClientRect().left >= 0 && b.getBoundingClientRect().right <= window.innerWidth);
  check("phone: the small picture of the open pose stays in sight", (await says(/^8 of 8$/)) && (await strip()));
  await page.goBack();
  await until("Check Eitan");
  await press("Look at all 16");
  await page.getByRole("checkbox", { name: "Make again: Surprise" }).check();
  await look("12_check");
  await page.getByRole("checkbox", { name: "Make again: Surprise" }).uncheck();
  await press("Everything looks good");
  await press("Approve and publish");
  await until("Eitan is ready to teach");
  await look("13_published");
  await press("Open avatar");
  await until("Eitan");
  await look("14_avatar");
  await press("Use in a lesson");
  await until("A lesson with Eitan");
  for (let i = 0; i < 3; i++) await press("Next step");
  await look("15_lesson");
  check("phone: every button is inside the screen and large enough to tap", small.size === 0, [...small].slice(0, 6).join(" | "));
  clean("phone", v);
}

/** The service is not started, goes away in the middle and comes back, and an upload breaks off. A tunnel between a website of its own and the service can be cut. */
async function noService() {
  const [port, own] = [Number(TRAINER_PORT) + 1, Number(TRAINER_PAGE) + 1];
  const open = new Set();
  let cutUpload = false;
  const tunnel = net.createServer((near) => {
    const far = net.connect(Number(TRAINER_PORT), "127.0.0.1");
    const end = () => [near, far].forEach((s) => (open.delete(s), s.destroy()));
    [near, far].forEach((s) => (open.add(s), s.on("error", end).on("close", end)));
    // The service answers only its own website: the tunnel gives this one the same address (as long as the other one, so the lengths stay right).
    const same = (d) => Buffer.from(d.toString("latin1").replaceAll(`127.0.0.1:${own}`, `127.0.0.1:${TRAINER_PAGE}`), "latin1");
    near.on("data", (d) => (cutUpload && /^POST \S+\/photos /.test(d.toString("latin1", 0, 200)) ? end() : far.write(same(d))));
    far.pipe(near);
  });
  const up = () => new Promise((r) => tunnel.listen(port, "127.0.0.1", r));
  const down = () => new Promise((r) => (tunnel.close(r), open.forEach((s) => s.destroy())));
  const listens = ["--import", "data:text/javascript,process.stdin.resume()"]; // Vite ends with its input, but only if somebody reads it
  const vite = spawn(process.execPath, [...listens, "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", String(own), "--strictPort", "--logLevel", "silent"], {
    cwd: new URL("..", import.meta.url), stdio: ["pipe", "ignore", "inherit"], env: { ...process.env, VITE_TRAINER: "1", TRAINER_PORT: String(port), TRAINER_PAGE: String(own) },
  });
  try {
    const base = `http://127.0.0.1:${own}/`;
    for (let i = 0; !(await fetch(base).catch(() => null)) && i < 80; i++) await wait(250);
    const v = await visitor({ width: 1280, height: 800 }, {}, base), { page, press, button, until, says } = v;
    const silent = "The service on this PC does not answer. Start it";
    check("service not started: the page says what to do", (await until("Create your own avatar")) && (await says(silent)));
    await press("New avatar");
    check("service not started: the button says so too", await page.locator(".st-mine", { hasText: "The service on this PC does not answer." }).waitFor().then(() => true, () => false));
    await v.shot("40_no_service");
    await up();
    check("the service is started: the page finds it by itself", await button("Go on: Eitan").waitFor().then(() => true, () => false));
    const gone = () => page.getByText(silent).waitFor({ state: "detached" }).then(() => true, () => false);
    check("and the advice goes away", await gone());
    const front = await photo("head_front");
    await alone(async () => {
      await press("New avatar");
      await until("Photos of your teacher");
      cutUpload = true;
      await v.choose(() => press("Choose photos"), [front]);
      check("an upload that breaks off: one sentence says what to do", await says("The connection broke off during the upload."));
      await v.shot("41_upload_broken_off");
      cutUpload = false;
      await v.choose(() => press("Choose photos"), [front]);
      check("the same photo again: now it is there", await says("1 of 27 pictures are yours.", 60000), await page.locator("main").innerText());
    });
    await press("Next: name and voice");
    await page.getByLabel("Name", { exact: true }).fill("Uri");
    await press("Next: pictures and voices");
    await until("Pictures and voices");
    await v.start("Make them now");
    await until("The pictures and voices of Uri are being made");
    await down();
    check("the service goes away in the middle: the page says so and keeps what it shows", (await says(silent)) && (await until("The pictures and voices of Uri are being made")));
    await wait(3000); // the work goes on without the page
    await up();
    check("it comes back: the page shows how things stand now", (await until("The pictures and voices are ready")) && (await gone()));
    check("no error of the page itself", !v.seen.errors.some((e) => !/Failed to load resource|ERR_/.test(e)), v.seen.errors.filter((e) => !/Failed to load resource|ERR_/.test(e)).join(" | "));
  } finally {
    vite.stdin.end();
    await down().catch(() => undefined);
  }
}

const parts = { way: wholeWay, keys: keyboard, real: realPerson, look: review, phone, service: noService };
await Promise.all(
  Object.entries(parts)
    .filter(([name]) => !process.env.ONLY || process.env.ONLY.split(",").includes(name))
    .map(([name, run]) => run().then(() => console.log(`      ${seconds()} s  “${name}” is through`), (e) => check(`${name}: the test itself went to the end`, false, e.message.split("\n").slice(0, 4).join(" ")))),
);
await browser.close();
site.stdin.end();
await ended;
console.log(failed ? `${failed} check(s) failed` : "All checks passed");
process.exit(failed ? 1 : 0);
