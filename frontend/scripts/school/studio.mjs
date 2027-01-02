/**
 * What the studio DOES, in the installed Chrome, while `python -m school` runs with module 1's service behind it (STUDIO_TRAINER):
 * a teacher makes a practice avatar from pictures, hears it, sees it ready, another person never sees it, and it is deleted with all its files.
 *
 *   node scripts/school/studio.mjs [folder for pictures]
 *
 * TRAINER_URL (for example http://127.0.0.1:8788) lets it ask module 1 itself at the end whether anything of the avatar is left.
 * SERVICE (for example http://127.0.0.1:8966) asks another service than the one behind the pages, such as one started with STUDIO_TRAINER=stand-in.
 * CHROME_ARGS: more words for Chrome, such as "--use-angle=swiftshader --enable-unsafe-swiftshader" where the graphics card has to stay free.
 * PICS: a folder with blurred.jpg, no_face.jpg, two_faces.jpg, small.jpg and not_a_picture.jpg: the walk sends them first, and none of them may be "good".
 */
import { existsSync, mkdirSync, readFileSync } from "node:fs";
import { createServer } from "node:net";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const here = dirname(fileURLToPath(import.meta.url)), top = join(here, "../../..");
const fromFile = () => {
  try { return Number(Buffer.from(readFileSync(join(top, ".module")).filter((b) => b !== 0)).toString("latin1").match(/\d{1,2}/)?.[0] ?? 0); } catch { return 0; }
};
const number = Number(basename(top).match(/^M(\d\d)/)?.[1] ?? fromFile());
const BASE = process.env.BASE_URL ?? `http://127.0.0.1:${process.env.SCHOOL_PAGE ?? 5300 + number}/school.html`;
const OUT = process.argv[2] ?? "";
if (OUT) mkdirSync(OUT, { recursive: true });
const NAME = `Ms Noa ${Date.now() % 1000}`;

for (let said = false; ; said = true) { // one browser at a time on this PC, as verify-school.mjs
  const door = createServer().unref();
  if (await new Promise((free) => door.once("error", () => free(false)).listen(5299, "127.0.0.1", () => free(true)))) break;
  if (!said) console.log("Another session is looking at its pages. Waiting ...");
  await new Promise((next) => setTimeout(next, 2000));
}

let failed = 0;
const ok = (what, yes) => (console.log(`${yes ? "ok  " : "FAIL"}  ${what}`), yes || failed++);
let small = false; // the small stand-in of module 1 (STUDIO_TRAINER=stand-in) has no checks of pictures, no long sound and no film: what needs those is named, not counted
const real = (what, yes) => (small ? console.log(`--    only with module 1 itself: ${what}`) : ok(what, yes));
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: (process.env.CHROME_ARGS ?? "").split(" ").filter(Boolean) });
const open = async (who, language = "en", viewport = { width: 1366, height: 768 }) => {
  const context = await browser.newContext({ viewport, reducedMotion: "reduce", isMobile: viewport.width < 500, hasTouch: viewport.width < 500 });
  await context.addInitScript(([w, l]) => (sessionStorage.setItem("uav-school-stand-in", w), localStorage.setItem("uav-school-language", l)), [who, language]);
  if (process.env.SERVICE) await context.route(/\/school-api\//, (r) => r.continue({ url: r.request().url().replace(/^.*?\/school-api/, process.env.SERVICE) }));
  const page = await context.newPage();
  page.errors = [];
  page.on("pageerror", (e) => page.errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && !/status of 4\d\d/.test(m.text()) && page.errors.push(m.text()));
  return page;
};
const shot = async (page, name) => OUT && (await page.screenshot({ path: join(OUT, `${name}.png`), fullPage: true }));
const go = async (page, path) => (await page.goto(`${BASE}#${path}`), await page.waitForFunction(() => document.querySelector("main") && !document.querySelector(".ks-busy"), null, { timeout: 15000 }));

try {
  const page = await open("teacher@haifa");
  page.on("response", async (r) => r.url().endsWith("/studio/avatars") && r.ok() && (small ||= (await r.json().catch(() => ({}))).practice === true));
  await go(page, "/studio");
  await shot(page, "1-list-empty-en");
  await page.getByRole("link", { name: "New avatar" }).first().click();
  await page.locator("main").getByLabel("Name").fill(NAME);
  await page.locator("main").getByLabel("Language", { exact: true }).selectOption("he");
  await shot(page, "2-new-en");
  await page.getByRole("button", { name: "Create the avatar" }).click();
  ok("without the yes for an adult nothing is made", await page.locator("main").getByLabel("Name").isVisible());
  await page.getByText("The person in the pictures is an adult.").click();
  await page.getByRole("button", { name: "Create the avatar" }).click();
  await page.waitForURL(/#\/studio\/avatar\//, { timeout: 15000 });
  const id = page.url().split("/").pop();
  ok("a draft with its own page", await page.getByRole("heading", { name: NAME }).waitFor({ timeout: 15000 }).then(() => true, () => false));
  const PICS = process.env.PICS ?? "";
  const bad = ["blurred.jpg", "no_face.jpg", "two_faces.jpg", "small.jpg", "not_a_picture.jpg"].map((f) => join(PICS, f)).filter((f) => PICS && existsSync(f));
  if (bad.length === 5) {
    await page.locator(".ks-drop input[type=file]").setInputFiles(bad);
    await page.waitForFunction(() => document.querySelectorAll(".sd-photos li").length >= 3, null, { timeout: 60000 });
    await page.waitForTimeout(500);
    ok("bad pictures: three stored (blurred, nobody, two people), every one red, none good", (await page.locator(".sd-photos li[data-state=bad]").count()) === 3 && !(await page.locator(".sd-photos li[data-state=good]").count()));
    ok("bad pictures: only what was not stored is 'not taken' (too small, not a picture)", await page.getByText("2 pictures were not taken").isVisible() && (await page.locator(".ks-notice .sd-list li").count()) === 2);
    ok("bad pictures: blurred and without a person say so", await page.getByText("Too blurred").first().isVisible() && await page.getByText("No person can be seen").first().isVisible());
    ok("bad pictures: nobody is asked what such a picture shows", (await page.locator(".sd-photos select").count()) === 0 && !(await page.getByText("Which side?").count()));
    ok("bad pictures: a blurred front picture never opens the check", await page.getByRole("button", { name: "Check and make four voices" }).isDisabled());
    await shot(page, "3a-bad-pictures-en");
    for (const language of ["he", "ar"]) {
      const there = await open("teacher@haifa", language);
      await go(there, `/studio/avatar/${page.url().split("/").pop()}`);
      await there.waitForTimeout(800);
      const latin = await there.evaluate(() => [...document.querySelectorAll(".sd-photos .ks-pill")].map((p) => p.textContent).filter((t) => /[A-Za-z]{3}/.test(t)));
      ok(`${language}: what is wrong with a picture is said in ${language}, never in module 1's English`, !latin.length || console.log(latin));
      await shot(there, `3b-bad-pictures-${language}`);
      await there.context().close();
    }
    while (await page.locator(".sd-photos li").count()) {
      const n = await page.locator(".sd-photos li").count();
      await page.locator(".sd-photos li button").first().click();
      await page.waitForFunction((was) => document.querySelectorAll(".sd-photos li").length < was, n, { timeout: 15000 });
    }
  }
  await page.getByRole("button", { name: "Use practice pictures" }).click();
  await page.waitForFunction(() => document.querySelectorAll(".sd-photos li").length >= 8, null, { timeout: 60000 });
  await page.waitForTimeout(800);
  ok("eight pictures, none of them bad", (await page.locator(".sd-photos li").count()) === 8 && !(await page.locator(".sd-photos li[data-state=bad]").count()));
  real("eight pictures, each checked", (await page.locator(".sd-photos li[data-state=good]").count()) === 8);
  await shot(page, "3-pictures-en");
  await page.getByRole("button", { name: "Check and make four voices" }).click();
  await page.getByRole("heading", { name: "Choose the voice" }).waitFor({ timeout: 180000 });
  ok("four voices to choose from", (await page.locator(".sd-voices .sd-choice").count()) === 4);
  ok("the voices say that they are English for now", await page.getByText("The voices speak English for now").isVisible());
  await page.waitForFunction(() => [...document.querySelectorAll(".sd-voices audio")].every((a) => a.src.startsWith("blob:")), null, { timeout: 20000 });
  await page.waitForFunction(() => document.querySelectorAll(".sd-voices .sd-play button").length === 4, null, { timeout: 20000 }).catch(() => undefined);
  const players = await page.evaluate(() => [...document.querySelectorAll(".sd-voices .sd-choice")].map((c) => c.querySelector(".sd-play button")?.getBoundingClientRect().width ?? 0));
  ok(`every voice has its own play button (${players.map(Math.round).join(", ")} px)`, players.length === 4 && players.every((w) => w >= 40));
  const speedSet = await page.evaluate(async () => {
    const range = document.querySelector(".sd-speed input[type=range]");
    const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
    set.call(range, "0.8");
    range.dispatchEvent(new Event("input", { bubbles: true }));
    range.dispatchEvent(new KeyboardEvent("keyup", { bubbles: true, key: "ArrowLeft" }));
    await new Promise((r) => setTimeout(r, 1500));
    const audio = document.querySelector(".sd-voices audio");
    await new Promise((r) => (audio.readyState >= 1 ? r() : audio.addEventListener("loadedmetadata", r, { once: true })));
    const ids = [...document.querySelectorAll(".sd-speed input[type=range]")].map((r) => r.id);
    return { rate: audio.playbackRate, seconds: audio.duration, shown: [...document.querySelectorAll(".sd-speed output")].map((o) => o.textContent), ids };
  });
  ok(`one slider for the speed on the page (${speedSet.shown.join(" / ")})`, speedSet.shown.length === 1 && speedSet.shown[0] === "80%" && speedSet.ids.length === 1);
  ok(`the speed chosen counts for the voice (${speedSet.rate})`, Math.abs(speedSet.rate - 0.8) < 0.01);
  real(`a voice can be heard (${speedSet.seconds.toFixed(1)} s), at the speed chosen (${speedSet.rate})`, speedSet.seconds > 0.2 && Math.abs(speedSet.rate - 0.8) < 0.01);
  await shot(page, "4-voice-en");
  await page.locator(".sd-voices .sd-choice").nth(1).click();
  await page.getByRole("button", { name: "This is the voice" }).click();
  await page.getByRole("button", { name: "Start the practice training" }).waitFor({ timeout: 20000 });
  await shot(page, "5-training-choice-en");
  await page.getByRole("button", { name: "Ask for a real training" }).click();
  await page.getByText("Waiting for UAvatar's yes").first().waitFor({ timeout: 15000 });
  const owner = await open("platform@uavatar");
  await go(owner, "/um/avatar");
  ok("UAvatar's admin reads on the page of the avatars that somebody waits", await owner.getByText(/waits? for your yes/).first().waitFor({ timeout: 15000 }).then(() => true, () => false));
  await owner.locator("a[href$='#/um/avatar/asked']").first().click();
  await owner.getByRole("button", { name: `Look at the pictures: ${NAME}` }).click();
  const asked = owner.locator("dialog[open]");
  await asked.locator(".av-seen img").nth(7).waitFor({ timeout: 30000 }).catch(() => undefined);
  ok("UAvatar's admin sees every picture of the request", (await asked.locator(".av-seen img").count()) === 8);
  await asked.getByText("Practice, free", { exact: true }).click(); // never a rented computer from this walk
  const yes = asked.getByRole("button", { name: "Yes, try it for free" }), limit = asked.getByLabel("At most, in rupees");
  await limit.fill("100");
  ok("no yes before the admin looked", await yes.isDisabled());
  await asked.getByText("I looked at every picture.").click();
  await limit.fill("");
  ok("no yes without a limit", await yes.isDisabled());
  await limit.fill("100");
  await shot(owner, "5a-asked-en");
  await yes.click();
  await asked.waitFor({ state: "hidden", timeout: 15000 });
  ok("the allowed training stands under \"Allowed, not finished yet\"", await owner.locator(".av-run", { hasText: NAME }).waitFor({ timeout: 15000 }).then(() => true, () => false));
  await go(owner, "/studio/queue");
  ok("every avatar of the studio has a row there, with a button to delete it", await owner.getByRole("button", { name: `Delete ${NAME}` }).waitFor({ timeout: 15000 }).then(() => true, () => false));
  await shot(owner, "5b-every-avatar-en");
  await owner.context().close();
  await page.reload();
  ok("the maker reads that UAvatar said yes", await page.getByText("UAvatar said yes to your last request.").waitFor({ timeout: 15000 }).then(() => true, () => false));
  await page.getByRole("button", { name: "Start the practice training" }).click();
  if (!small) await page.getByText("Practice training: the stand-ins are being made").waitFor({ timeout: 20000 }); // the small stand-in is ready at once
  await shot(page, "6-training-en");
  await page.getByRole("heading", { name: "Look and listen", exact: true }).waitFor({ timeout: 240000 });
  await page.waitForTimeout(1500);
  await shot(page, "7-look-en");
  await page.getByRole("button", { name: "It is good: approve" }).click();
  await page.getByRole("heading", { name: "Your avatar is ready" }).waitFor({ timeout: 30000 });
  await page.waitForFunction(() => document.querySelectorAll(".sd-clip video").length > 0 && [...document.querySelectorAll(".sd-clip video")].every((v) => v.readyState >= 2), null, { timeout: 30000 }).catch(() => undefined);
  real("ready: its movements play", await page.evaluate(() => [...document.querySelectorAll(".sd-clip video")].filter((v) => v.readyState >= 2).length >= 4));
  // cut out: the corner of a movement is empty, he himself is not, and nowhere is the bright green of module 1's film
  const cut = await page.evaluate(() => [...document.querySelectorAll(".sd-clip canvas")].map((c) => {
    const { data, width, height } = c.getContext("2d").getImageData(0, 0, c.width, c.height);
    let full = 0, green = 0;
    for (let i = 0; i < data.length; i += 4) if (data[i + 3] > 200) (full++, data[i + 1] > 150 && data[i] < 90 && data[i + 2] < 90 && green++);
    return { corner: data[3], full: full / (width * height), green: green / Math.max(1, full) };
  }));
  real(`ready: the movements stand cut out before the classroom (${cut.slice(0, 3).map((c) => `${Math.round(c.full * 100)} % him, ${(c.green * 100).toFixed(1)} % green`).join("; ")})`, cut.length > 0 && cut.every((c) => c.full > 0.05 && c.green < 0.005) && cut[0].corner < 20);
  const moving = page.locator(".sd-clip").first();
  if (!small) await moving.getByRole("button").click();
  real("ready: a movement can be started and stopped", await page.waitForFunction(() => !document.querySelector(".sd-clip video").paused, null, { timeout: 5000 }).then(() => true, () => false));
  if (!small) await moving.getByRole("button").click();
  ok("ready: one slider for the speed", (await page.locator(".sd-speed input[type=range]").count()) === 1);
  ok("ready: it can be heard", await page.evaluate(() => document.querySelector(".sd-hear audio")?.src.startsWith("blob:")));
  ok("no lessons until the knowledge admin attaches some", await page.getByText("No lessons yet").isVisible());
  await shot(page, "8-ready-en");
  await go(page, "/studio");
  ok("in the list, ready", await page.locator(".sd-card", { hasText: NAME }).getByText("Ready").isVisible());
  await shot(page, "9-list-en");

  for (const who of ["teacher2@haifa", "admin@haifa", "teacher@bergen"]) {
    const other = await open(who);
    await go(other, "/studio");
    ok(`${who} does not see it in the list`, !(await other.getByText(NAME).count()));
    await go(other, `/studio/avatar/${id}`);
    ok(`${who} cannot open it`, await other.getByText(who.startsWith("admin") ? "You do not have the right for this page." : "This avatar does not exist.").isVisible()); // the office makes no avatars since 31 December 2026
    if (who === "teacher2@haifa") await shot(other, "10-another-teacher-en");
    await other.context().close();
  }
  const student = await open("student1@haifa");
  await go(student, `/studio`);
  ok("a student has no studio", await student.getByText("You do not have the right for this page.").isVisible());
  await student.context().close();
  const cedar = await open("teacher@cedar", "he");
  await go(cedar, "/studio");
  await cedar.waitForTimeout(800);
  if (await cedar.locator(".sd-card:not(.sd-card--example)").count()) {
    ok("the show: teacher@cedar finds one own avatar, finished in practice", (await cedar.locator(".sd-card:not(.sd-card--example)").count()) === 1 && await cedar.locator(".sd-card:not(.sd-card--example)").getByText("מוכן (תרגול)").isVisible());
    ok("the show: the example of the app beside it, never 'failed'", await cedar.locator(".sd-card--example").isVisible() && !/failed|נכשל/i.test(await cedar.locator(".sd-card--example").innerText()));
    await shot(cedar, "16-cedar-he");
    await go(cedar, "/studio/example");
    await cedar.waitForTimeout(800);
    await shot(cedar, "17-example-he");
  }
  await cedar.context().close();

  for (const language of ["he", "ar"]) {
    for (const [screen, viewport] of [["computer", { width: 1366, height: 768 }], ["phone", { width: 390, height: 844 }]]) {
      const there = await open("teacher@haifa", language, viewport);
      await go(there, `/studio/avatar/${id}`);
      await there.waitForTimeout(1200);
      ok(`${language} ${screen}: from right to left, nothing wider than the screen`, await there.evaluate((w) => document.documentElement.dir === "rtl" && document.documentElement.scrollWidth <= w, viewport.width));
      await shot(there, `11-ready-${language}-${screen}`);
      ok(`${language} ${screen}: the ready avatar can be played`, ((await there.evaluate(() => document.querySelector(".sd-hear .sd-play button")?.getBoundingClientRect().width)) ?? 0) >= 40);
      ok(`${language} ${screen}: the note that the voices speak English for now`, await there.locator(".sd-hear__note").isVisible());
      await go(there, "/studio");
      await shot(there, `12-list-${language}-${screen}`);
      await go(there, "/studio/new");
      await there.locator("input[name=person][value=real]").check();
      ok(`${language} ${screen}: the signed form with the kit's field and a form to print`, await there.locator(".sd-consent .ks-drop").isVisible() && await there.locator(".sd-consent a[href*='consent-form']").isVisible());
      await shot(there, `13-new-${language}-${screen}`);
      await go(there, "/studio/consent-form");
      ok(`${language} ${screen}: the consent form to print, ${await there.locator(".sd-form h2").count()} parts`, (await there.locator(".sd-form h2").count()) === 7 && await there.evaluate((w) => document.documentElement.scrollWidth <= w, viewport.width));
      await shot(there, `14-form-${language}-${screen}`);
      ok(`${language} ${screen}: no mistake in the console`, !there.errors.length || console.log(there.errors));
      await there.context().close();
    }
  }
  const phone = await open("teacher@haifa", "en", { width: 390, height: 844 });
  await go(phone, `/studio/avatar/${id}`);
  await phone.waitForTimeout(1200);
  ok("en phone: nothing wider than the screen", await phone.evaluate(() => document.documentElement.scrollWidth <= 390));
  await shot(phone, "14-ready-en-phone");
  await go(phone, "/studio");
  const box = await phone.locator("a.sd-new").boundingBox();
  ok(`en phone: the card "New avatar" is one line (${Math.round(box?.height ?? 0)} px)`, box && box.height >= 44 && box.height < 100);
  await go(phone, "/studio/example");
  await phone.waitForTimeout(800);
  const said = await phone.locator(".ks-notice").evaluateAll((all) => all.map((n) => n.innerText.trim()).filter((s) => /later training/.test(s)).join(" ").match(/later training/g)?.length ?? 0);
  ok(`the example says once what comes later (${said})`, said <= 1);
  await shot(phone, "14a-example-en-phone");
  await phone.context().close();

  await go(page, `/studio/avatar/${id}`);
  await page.getByRole("button", { name: "Delete with all files" }).click();
  ok("the dialog names no signed form: this avatar is made by AI", !/signed form/.test(await page.locator("dialog[open]").innerText()));
  await page.getByLabel(`Type the name: ${NAME}`).fill("Someone else");
  await page.getByRole("button", { name: "Delete everything" }).click();
  ok("a wrong name deletes nothing", await page.getByText("This is not the name of the avatar").waitFor({ timeout: 10000 }).then(() => true, () => false));
  await page.getByLabel(`Type the name: ${NAME}`).fill(NAME);
  await shot(page, "15-delete-en");
  await page.route("**/studio/avatars/*", async (r) => (r.request().method() === "DELETE" && (await new Promise((next) => setTimeout(next, 1500))), r.fallback()));
  await page.getByRole("button", { name: "Delete everything" }).click();
  await page.waitForTimeout(300);
  await page.keyboard.press("Escape");
  ok("while it deletes, the dialog stays and cannot be left", await page.locator("dialog[open]").isVisible() && await page.locator("dialog[open] .uav-dialog__close").isDisabled() && await page.locator("dialog[open]").getByRole("button", { name: "Cancel" }).isDisabled());
  await page.waitForURL(/#\/studio$/, { timeout: 20000 });
  await page.waitForTimeout(800);
  ok("deleted: gone from the list", !(await page.getByText(NAME).count()));
  if (process.env.TRAINER_URL) {
    const left = (await (await fetch(`${process.env.TRAINER_URL}/avatars`)).json()).filter((a) => a.name === NAME);
    ok("deleted: module 1 has nothing of it any more", left.length === 0);
  }
  if (process.env.TRAINER_DATA) { // every file of module 1, also its index, while the service still runs
    const { readdirSync, statSync } = await import("node:fs");
    const files = (readdirSync(process.env.TRAINER_DATA, { recursive: true }) ?? []).map((f) => join(process.env.TRAINER_DATA, String(f))).filter((f) => statSync(f, { throwIfNoEntry: false })?.isFile());
    const read = (f) => { try { return readFileSync(f).toString("latin1"); } catch { return ""; } }; // a lock file of a running worker cannot be read, and holds no name
    const found = files.filter((f) => read(f).toLowerCase().includes(NAME.toLowerCase()));
    ok(`deleted: the name is in no file of module 1 (${files.length} files)`, !found.length || console.log(found));
  }
  ok("en: no mistake in the console", !page.errors.length || console.log(page.errors));
} catch (e) {
  ok(`it went on to the end (${e.message.split("\n")[0]})`, false);
} finally {
  await browser.close();
}
console.log(failed ? `${failed} checks failed` : "All checks passed");
process.exit(failed ? 1 : 0);
