/**
 * Tests "Create your own avatar", the custom module, in the installed Chrome (BROWSER=msedge for Edge).
 *
 *   node scripts/verify-studio.mjs [folder for pictures]      BASE_URL=http://127.0.0.1:4173/ for the preview build
 *
 * Three visitors at the same time: one goes the whole way with the sample photos, one brings own photos, one uses a phone.
 * The sample pictures and sounds are private files (public/local-media/studio/, see README.md). Without them the pages still work, but the checks of sound fail.
 */
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:5173/";
const OUT = process.argv[2];
if (OUT) mkdirSync(OUT, { recursive: true });
let failed = 0;
const check = (name, ok, detail = "") => {
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail === "" ? "" : `  (${detail})`}`);
  if (!ok) failed++;
};

const browser = await chromium.launch({
  channel: process.env.BROWSER ?? "chrome",
  headless: true,
  args: ["--autoplay-policy=user-gesture-required", "--mute-audio"],
});

/** Opens a page and notes every error, every sound and everything that leaves the browser. */
async function visitor(viewport, options = {}) {
  const context = await browser.newContext({ viewport, reducedMotion: "reduce", ...options });
  const page = await context.newPage();
  const seen = { errors: [], sent: [], media: [] };
  page.on("pageerror", (e) => seen.errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && !/\/faces\//.test(m.location().url) && seen.errors.push(m.text())); // her face is left out below
  page.on("request", (r) => {
    if (r.method() !== "GET") seen.sent.push(`${r.method()} ${r.url()}`);
  });
  page.on("response", (r) => r.status() >= 400 && seen.media.push(`${r.status()} ${r.url()}`));
  await page.route("**/*.bin", (r) => r.abort()); // Sofia's face is not part of this test
  await page.addInitScript(() => {
    const play = HTMLMediaElement.prototype.play;
    window.sounds = [];
    HTMLMediaElement.prototype.play = function () {
      window.sounds.push(this);
      return play.call(this);
    };
  });
  page.setDefaultTimeout(7000);
  const sizes = [];
  const shot = async (name) => {
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (wide > 0) sizes.push(`${name}: ${wide} px too wide`);
    if (!OUT) return;
    await page.evaluate(async () => {
      for (const i of document.images) i.loading = "eager";
      await Promise.all([...document.images].map((i) => i.decode().catch(() => undefined)));
    });
    await page.screenshot({ path: `${OUT}/studio_${viewport.width}_${name}.png`, fullPage: true });
  };
  return { page, seen, sizes, shot, press: (name, exact = true) => page.getByRole("button", { name, exact }).first().click(), title: () => page.locator("main h1").first().innerText() };
}
const sounding = (page) => page.evaluate(() => [...new Set(window.sounds)].filter((a) => !a.paused).map((a) => decodeURI(a.src.split("/").pop())));

/** From the home page to a lesson, with the sample photos. */
async function wholeWay() {
  const v = await visitor({ width: 1440, height: 900 }), { page, press, shot, title } = v;
  await page.goto(BASE, { waitUntil: "load" });
  await page.locator("#own-avatar").getByRole("button", { name: "Create your own avatar" }).click();
  check("the home page leads to the module", (await title()) === "Create your own avatar" && page.url().endsWith("#create"), page.url());
  check("every page says that it is a preview", await page.getByText("Nothing is uploaded, trained or charged here.").isVisible());
  await shot("01_start");

  await press("New avatar");
  check("without a photo there is no way on", await page.getByRole("button", { name: "Next: name and voice" }).isDisabled(), await page.locator(".st-foot p").innerText());
  await shot("02_photos_empty");
  await press("Use sample photos");
  check("the dark photo has to be decided first", (await page.getByRole("button", { name: "Next: name and voice" }).isDisabled()) && (await page.getByText("7 of 27 pictures are yours. The module makes the other 20.").isVisible()));
  await shot("03_photos_problem");
  await press("Replace: 45° right");
  check("Replace: 8 of 27, the module makes 19", await page.getByText("8 of 27 pictures are yours. The module makes the other 19.").isVisible());
  await press("Take out: Left side");
  check("a photo can be left out again", await page.getByText("7 of 27 pictures are yours.").isVisible());
  await press("Use sample photos");
  await press("Leave out: 45° right");
  check("Leave out works too, and the way on is free", await page.getByRole("button", { name: "Next: name and voice" }).isEnabled());

  await press("Next: name and voice");
  check("the example is called Eitan", (await page.getByLabel("Name", { exact: true }).inputValue()) === "Eitan");
  check("roles and languages that come later cannot be chosen", (await page.getByRole("radio", { name: /Later/ }).count()) === 4 && (await page.getByRole("radio", { name: "Hebrew Later" }).isDisabled()));
  await press("calm, about 35");
  await shot("04_voice");
  await press("Next: time and cost");
  check("six graphics cards are chosen and recommended", (await page.getByRole("radio", { name: /^6 2 h 50 min ₹2,280 Recommended/ }).isChecked()) && (await page.locator(".st-big").innerText()).includes("₹2,280"));
  await page.getByRole("radio", { name: /^8 / }).check();
  check("another number changes time and cost", /2 h 10 min[\s\S]*₹2,336/.test(await page.locator(".st-big").innerText()));
  await page.getByRole("radio", { name: /^6 / }).check();
  await shot("05_plan");
  await press("Start training");
  const dialog = page.getByRole("dialog");
  check("before the start a dialog repeats time and cost", /2 h 50 min[\s\S]*₹2,280[\s\S]*you pay nothing/.test(await dialog.innerText()));
  check("the safe answer has the focus", (await page.evaluate(() => document.activeElement?.textContent)) === "Not yet");
  if (OUT) await page.screenshot({ path: `${OUT}/studio_1440_06_dialog.png` });
  await page.keyboard.press("Escape");
  check("Esc closes it, and nothing has started", !(await dialog.isVisible()) && (await title()) === "Time and cost");
  await press("Start training");
  await dialog.getByRole("button", { name: "Start training" }).click();

  check("the training opens after 1 h 45 min", (await title()) === "Eitan is being trained" && (await page.locator(".st-percent").innerText()) === "72 %");
  check("the result is not ready yet", await page.getByRole("button", { name: "Check the result" }).isDisabled());
  await shot("07_training");
  await press("Hear the voice “Lively”");
  await page.waitForTimeout(300);
  check("a voice sample plays after a click", (await sounding(page)).join() === "eitan-voice-3.mp3", (await sounding(page)).join());
  await press("Hear the first live version");
  await page.waitForTimeout(300);
  check("only one sound at a time", (await sounding(page)).join() === "eitan-voice-1.mp3", (await sounding(page)).join());
  await page.getByRole("radio", { name: "Lively" }).check();
  await page.getByRole("radio", { name: "After 15 min" }).check();
  check("after 15 minutes: 10 %, no voices to choose yet", (await page.locator(".st-percent").innerText()) === "10 %" && (await page.getByText("The four voices are being made.").isVisible()));
  await shot("08_training_first");
  await press("Stop training");
  check("Stop training asks first", (await dialog.innerText()).includes("₹194"));
  await dialog.getByRole("button", { name: "Go on training" }).click();
  await page.getByRole("radio", { name: "After 2 h 25 min" }).check();
  check("at the end: 100 %, the reserve was not used", (await title()) === "Eitan is trained" && (await page.getByText("The reserve of ₹456 was not used.").isVisible()));
  await press("Check the result");

  check("the check: nothing can be published before every part is looked at", (await title()) === "Check Eitan" && (await page.getByRole("button", { name: "Approve and publish" }).isDisabled()));
  await shot("09_check");
  await press("Play");
  await page.waitForTimeout(500);
  check("the lesson plays", (await sounding(page)).join() === "eitan-1-explains.mp3", (await sounding(page)).join());
  await press("Pause");
  check("Pause", (await sounding(page)).length === 0);
  await press("Play");
  const second = await page.locator(".st-scene img[src*='eitan-2-writes']").waitFor({ timeout: 6000 }).then(() => true, () => false);
  check("a picture stays as long as its sound, then the next one comes", second);
  await press("A student asks");
  check("the second chapter: a student asks", (await page.locator(".st-scene__text").innerText()).includes("What does 3x mean?"));
  await page.locator("summary", { hasText: "12 movements, 80 clips" }).click();
  await page.locator("summary", { hasText: "16 facial expressions" }).click();
  await shot("10_check_lists");
  await press("Everything looks good");
  await page.getByRole("group", { name: "Voice" }).getByRole("radio", { name: "Make again" }).check();
  await press("Make marked parts again");
  check("a marked part is made again, and only this one", (await title()) === "One part is made again" && (await page.locator(".st-steps li").count()) === 1);
  await shot("11_again");
  await press("Check the new version");
  check("it comes back as a new version and has to be looked at again", (await page.getByRole("group", { name: "Voice New version" }).isVisible()) && (await page.getByRole("button", { name: "Approve and publish" }).isDisabled()));
  await page.getByRole("group", { name: "Voice New version" }).getByRole("radio", { name: "Looks good" }).check();
  await press("Approve and publish");
  check("published only after the yes", (await title()) === "Eitan is ready to teach");
  await shot("12_done");

  await press("Use in a lesson");
  await press("Play");
  await press("Next step");
  await page.waitForTimeout(300);
  check("the lesson at the smart board: next step", (await sounding(page)).join() === "eitan-2-writes.mp3" && (await page.getByText("Step 2 of 4").isVisible()));
  await shot("13_lesson");
  await press("Interrupt");
  await page.waitForTimeout(300);
  check("Interrupt: the teacher stops, and the student speaks", (await sounding(page)).join() === "student-question.mp3", (await sounding(page)).join());
  const back = await page.getByText("Step 2 of 4").waitFor({ timeout: 20000 }).then(() => true, () => false);
  check("after the answer the lesson is at the same step again", back);
  await press("End lesson");
  check("the page of the avatar: 27 pictures, its voice", (await title()) === "Eitan" && (await page.locator(".st-gallery li").count()) === 27 && (await page.locator(".st-facts").innerText()).includes("Lively"));
  await shot("14_avatar");
  await press("Rename");
  await dialog.getByLabel("Name").fill("");
  await dialog.getByRole("button", { name: "Save" }).click();
  check("an empty name is not accepted", await dialog.getByText("Please enter a name.").isVisible());
  await dialog.getByLabel("Name").fill("Ari");
  await dialog.getByRole("button", { name: "Save" }).click();
  check("Rename", (await title()) === "Ari");
  await press("Back to my avatars");
  check("the list shows both avatars as ready", (await page.locator(".st-mine .hm-person").allInnerTexts()).map((t) => t.replace(/\s+/g, " ")).join(" | ") === "Ready Noa Teacher Open | Ready Ari Teacher Open", (await page.locator(".st-mine .hm-person").allInnerTexts()).join(" | ").replace(/\s+/g, " "));
  await press("Open: Ari");
  await press("Delete avatar");
  await dialog.getByRole("button", { name: "Delete avatar" }).click();
  check("Delete asks first, then the avatar is gone", (await page.locator(".st-mine .hm-person").count()) === 1);
  await press("Open: Noa");
  await shot("15_noa");
  await press("Use in a lesson");
  await press("Play");
  await page.waitForTimeout(300);
  check("Noa teaches geometry with her own voice", (await sounding(page)).join() === "noa-voice.mp3" && (await page.locator(".st-scene img[src*='noa-geometry']").isVisible()));
  await shot("16_noa_lesson");
  await page.goBack();
  check("the browser's Back button leads one page back, and the sound stops", (await title()) === "Noa" && (await sounding(page)).length === 0);
  await page.goForward();
  check("Forward again", (await title()) === "A lesson with Noa");
  await page.reload({ waitUntil: "load" });
  check("after a reload the first page of the module opens", (await title()) === "Create your own avatar");
  check("wide screen: nothing is wider than the page", v.sizes.length === 0, v.sizes.join(", "));
  check("wide screen: no errors", v.seen.errors.length === 0, v.seen.errors.slice(0, 3).join(" | "));
  check("wide screen: every picture and sound was there", v.seen.media.length === 0, v.seen.media.slice(0, 3).join(" | "));
  check("nothing was sent anywhere", v.seen.sent.length === 0, v.seen.sent.join(", "));
}

/** Own photos: good, small, dark, and no picture at all; and a real person, who has to agree. */
async function ownPhotos() {
  const v = await visitor({ width: 1024, height: 768 }), { page, press, shot, title } = v;
  await page.goto(`${BASE.split("#")[0]}#create`, { waitUntil: "load" });
  check("the address #create opens the module", (await title()) === "Create your own avatar");
  const picture = async (name, size, colour) => ({
    name,
    mimeType: "image/png",
    buffer: Buffer.from(
      await page.evaluate(
        ([s, c]) => {
          const canvas = Object.assign(document.createElement("canvas"), { width: s, height: s });
          const pen = canvas.getContext("2d");
          pen.fillStyle = c;
          pen.fillRect(0, 0, s, s);
          return canvas.toDataURL("image/png").split(",")[1];
        },
        [size, colour],
      ),
      "base64",
    ),
  });
  await press("New avatar");
  await page.getByLabel("A real person").check();
  const files = page.locator(".st-drop input[type=file]");
  await files.setInputFiles([await picture("good.png", 1200, "#b08d78"), await picture("small.png", 400, "#b08d78"), await picture("dark.png", 1200, "#0c0c10"), { name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("hello") }]);
  await page.getByText("Too small: 400 pixels").waitFor();
  check("own photos are checked for size and light", await page.locator(".st-places").getByText("Too dark").isVisible(), (await page.locator(".st-places li p").allInnerTexts()).slice(0, 3).join(" | ").replace(/\n/g, " "));
  check("a file that is no picture is named", await page.getByText("1 file could not be read as a picture.").isVisible());
  await shot("20_own_photos");
  await press("Leave out: 45° left");
  await press("Leave out: 45° right");
  check("a real person: no way on without the signed form", (await page.getByRole("button", { name: "Next: name and voice" }).isDisabled()) && (await page.getByText("Next: add the signed consent form.").isVisible()));
  await page.locator(".st-consent input[type=file]").setInputFiles({ name: "consent-signed.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4") });
  check("with the form the way is free", (await page.getByText("consent-signed.pdf").isVisible()) && (await page.getByRole("button", { name: "Next: name and voice" }).isEnabled()));
  await shot("21_consent");
  await press("Next: name and voice");
  const name = page.getByLabel("Name", { exact: true });
  check("own photos: the name is empty, and no error is shown yet", (await name.inputValue()) === "" && !(await page.getByText("Please enter a name for your avatar.").isVisible()));
  await press("Next: time and cost");
  check("without a name the visitor stays, sees why, and stands in the field", (await page.getByText("Please enter a name for your avatar.").isVisible()) && (await name.evaluate((e) => e === document.activeElement && e.getAttribute("aria-invalid") === "true" && !!e.getAttribute("aria-describedby"))));
  await name.fill("Tamar");
  check("the error goes as soon as the name is there", !(await page.getByText("Please enter a name for your avatar.").isVisible()));
  await page.keyboard.press("Enter");
  check("Enter goes on", (await title()) === "Time and cost");
  await press("Start training");
  await page.getByRole("dialog").getByRole("button", { name: "Start training" }).click();
  check("with own photos the page says that the results are an example", (await title()) === "Tamar is being trained" && (await page.getByText("the results on this page show the example Eitan").isVisible()));
  await shot("22_own_training");
  await press("Stop training");
  await page.getByRole("dialog").getByRole("button", { name: "Stop training" }).click();
  check("Stop training: the draft stays in the list", (await page.locator(".st-mine").innerText()).replace(/\s+/g, " ").includes("Draft Tamar Teacher Go on"));
  await shot("23_draft");
  await page.goBack();
  check("Back does not lead into the stopped training", (await title()) !== "Tamar is being trained", await title());
  check("own photos: no errors, nothing too wide, nothing sent", v.seen.errors.length + v.sizes.length + v.seen.sent.length === 0, [...v.seen.errors, ...v.sizes, ...v.seen.sent].slice(0, 3).join(" | "));
}

/** The whole way on a phone, with a look at the size of every page and every button. */
async function phone() {
  const v = await visitor({ width: 390, height: 844 }, { isMobile: true, hasTouch: true }), { page, press, shot, title } = v;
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
  await page.goto(BASE, { waitUntil: "load" });
  await press("Menu");
  await page.locator(".hm-mobile summary", { hasText: "Avatars" }).click();
  await page.locator(".hm-mobile").getByText("Create your own avatar").click();
  check("phone: the menu leads to the module", (await title()) === "Create your own avatar");
  await look("01_start");
  await press("New avatar");
  await press("Use sample photos");
  await press("Replace: 45° right");
  await look("02_photos");
  await press("Next: name and voice");
  await look("03_voice");
  await press("Next: time and cost");
  await look("04_plan");
  await press("Start training");
  if (OUT) await page.screenshot({ path: `${OUT}/studio_390_05_dialog.png` });
  await page.getByRole("dialog").getByRole("button", { name: "Start training" }).click();
  await look("06_training");
  await page.getByRole("radio", { name: "After 2 h 25 min" }).check();
  await press("Check the result");
  await look("07_check");
  await press("Everything looks good");
  await press("Approve and publish");
  await look("08_done");
  await press("Open avatar");
  await look("09_avatar");
  await press("Use in a lesson");
  await look("10_lesson");
  check("phone: no page is wider than the screen", v.sizes.length === 0, v.sizes.join(", "));
  check("phone: every button is inside the screen and large enough to tap", small.size === 0, [...small].slice(0, 6).join(" | "));
  check("phone: no errors", v.seen.errors.length === 0, v.seen.errors.slice(0, 3).join(" | "));
}

const parts = { way: wholeWay, own: ownPhotos, phone };
await Promise.all(
  Object.entries(parts)
    .filter(([name]) => !process.env.ONLY || process.env.ONLY.split(",").includes(name))
    .map(([name, run]) => run().catch((e) => check(`${name}: the test itself went to the end`, false, e.message.split("\n").slice(0, 4).join(" ")))),
);
await browser.close();
console.log(failed ? `${failed} check(s) failed` : "All checks passed");
process.exit(failed ? 1 : 0);
