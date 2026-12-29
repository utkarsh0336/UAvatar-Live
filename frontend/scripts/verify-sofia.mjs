// Checks Sofia, the avatar of the home page, in the installed Chrome (headless) with a silent microphone. What she answers is checked in verify-sofia-talk.mjs.
// Usage: node scripts/verify-sofia.mjs [outDir]    (npm run dev or npm run preview must be running on BASE_URL)
// ONLY=face,talk,typed,cards,code,phone picks some of the visitors; BROWSER=msedge takes Edge; a computer without a graphics card: SOFTWARE_GL=1
import { chromium } from "playwright-core";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:5290/?session=preview";
const OUT = resolve(process.argv[2] ?? "verify-out");
const ONLY = process.env.ONLY?.split(",");
mkdirSync(OUT, { recursive: true });
// The microphone of the test is one second of silence (48 kHz, 16 bit, mono), in a loop. Chrome's own fake microphone beeps every 500 ms; with
// echo cancelling a beep lasts about 160 ms (Chrome 158, Windows), so Sofia hears a visitor who never stops talking and keeps stopping for them.
const SILENCE = resolve(OUT, "silence.wav");
const wav = Buffer.alloc(44 + 96000);
wav.write("RIFF", 0);
wav.writeUInt32LE(36 + 96000, 4);
wav.write("WAVEfmt ", 8);
[[16, 16, 4], [1, 20, 2], [1, 22, 2], [48000, 24, 4], [96000, 28, 4], [2, 32, 2], [16, 34, 2]].forEach(([value, at, size]) => wav.writeUIntLE(value, at, size));
wav.write("data", 36);
wav.writeUInt32LE(96000, 40);
writeFileSync(SILENCE, wav);

const LINES = Object.entries(JSON.parse(readFileSync(new URL("./sofia/lines.json", import.meta.url), "utf8"))).map(([id, text]) => [id, text.replace(/\[[^\]]*\]\s*/g, "").trim()]);
const GL = process.env.SOFTWARE_GL ? ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] : ["--enable-gpu", "--ignore-gpu-blocklist"];
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: ["--use-fake-device-for-media-stream", `--use-file-for-fake-audio-capture=${SILENCE}`, "--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required", ...GL] });
let failed = 0, count = 0;

/** One visitor in a window of their own. `face: false` leaves out her 24 MB face where the check does not need it. */
async function visitor(name, { face = true, locked = false, ...options }, run) {
  if (ONLY && !ONLY.includes(name)) return;
  const ctx = await browser.newContext({ permissions: ["microphone"], ...options });
  await ctx.addInitScript(() => {
    window.__tracks = [];
    const ask = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
    navigator.mediaDevices.getUserMedia = async (c) => {
      const s = await ask(c);
      s.getTracks().forEach((t) => window.__tracks.push(t));
      return s;
    };
  });
  const page = await ctx.newPage(), errors = [];
  page.setDefaultTimeout(20000);
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("response", (r) => r.status() >= 400 && !r.url().includes("/api/access") && errors.push(`${r.status()} ${r.url()}`));
  if (!face) await page.route(/\/faces\/|\/local-media\/sofia\/.*\.bin/, (r) => r.abort());
  let open = !locked;
  // The unrelated local pilot runs only in the trainer. Supply an image in the isolated preview.
  if (new URL(BASE).port === "5290") await page.route("**/api/local-pilot/portrait.png*", r =>
    r.fulfill({ contentType: "image/png", body: Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=", "base64") }));
  // Exercise the default, built-in replies independently of any running local model.
  await page.route("**/api/sofia/ask", r => r.fulfill({ json: { live: false } }));
  await page.route("**/api/access", (r) => {
    if (r.request().method() === "POST") {
      open = r.request().postDataJSON().code === "right-code";
      return r.fulfill({ status: open ? 200 : 401, json: { ok: open } });
    }
    return r.fulfill({ json: { required: locked, ok: open, video_replies: false } });
  });
  const check = (what, ok, detail = "") => {
    count++;
    if (!ok) failed++;
    console.log(`${ok ? "PASS" : "FAIL"}  [${name}] ${what}${detail ? `  (${detail})` : ""}`);
  };
  const v = {
    ctx, page, check,
    shot: (n) => page.screenshot({ path: `${OUT}/sofia_${name}_${n}.png` }),
    microphones: () => page.evaluate(() => window.__tracks.filter((t) => t.readyState === "live").length),
    /** Waits until her caption is one of the recorded lines whose name fits. */
    says: (names, timeout = 20000) => page.waitForFunction((texts) => { const said = document.querySelector(".sofia__caption")?.textContent.replace(/^Sofia: /, ""); return !!said && texts.some((t) => t.startsWith(said) || said.startsWith(t)); }, LINES.filter(([id]) => names.test(id)).map(([, text]) => text), { timeout, polling: 50 }).then(() => true, () => false),
    async type(text) {
      const field = page.locator("input[aria-label=\"Type to Sofia\"]:visible"); // the window and the corner have one each
      if (!(await field.count())) await page.getByRole("button", { name: "Type", exact: true }).click();
      await field.fill(text);
      await field.press("Enter");
    },
    heading: (text, timeout = 15000) => page.getByRole("heading", { name: text }).waitFor({ timeout }).then(() => true, () => false),
    drawn: (timeout = 60000) => page.waitForFunction(() => document.querySelector('.sofia__still[data-shown="false"]'), null, { timeout, polling: 30 }).then(() => true, () => false),
    unnamed: () => page.evaluate(() => !/open\s*iris/i.test(document.documentElement.outerHTML)),
  };
  try {
    await page.goto(BASE, { waitUntil: "commit" });
    await run(v);
  } catch (e) {
    check("went to the end", false, String(e).split("\n")[0]);
  }
  check("no errors", errors.length === 0, errors.slice(0, 3).join(" | "));
  await ctx.close();
}

/** The card is filmed while the live face takes over from the still picture: there must be no black moment and no jump. */
const face = () =>
  visitor("face", { viewport: { width: 1440, height: 900 } }, async ({ ctx, page, check, shot, drawn, microphones, unnamed }) => {
    await page.locator(".sofia-slot > img").waitFor();
    await page.waitForFunction(() => document.querySelector(".sofia-slot > img").complete);
    await page.waitForTimeout(300);
    const film = await ctx.newCDPSession(page), frames = [];
    film.on("Page.screencastFrame", (f) => {
      frames.push(f.data);
      void film.send("Page.screencastFrameAck", { sessionId: f.sessionId });
    });
    await film.send("Page.startScreencast", { format: "jpeg", quality: 60, maxWidth: 1440, maxHeight: 900, everyNthFrame: 1 });
    const live = await drawn();
    await page.waitForTimeout(1200);
    await film.send("Page.stopScreencast");
    check("her live face is drawn", live);
    const box = await page.locator('.hm-card[data-place="0"]').boundingBox();
    const light = await page.evaluate(async ({ frames, box }) => {
      const c = Object.assign(document.createElement("canvas"), { width: 40, height: 40 }), g = c.getContext("2d", { willReadFrequently: true }), out = [];
      let last;
      for (const f of frames) {
        const i = new Image();
        i.src = `data:image/jpeg;base64,${f}`;
        await i.decode();
        g.drawImage(i, box.x + box.width * 0.2, box.y + box.height * 0.15, box.width * 0.6, box.height * 0.4, 0, 0, 40, 40);
        const d = g.getImageData(0, 0, 40, 40).data;
        let sum = 0, change = 0;
        for (let k = 0; k < d.length; k += 4) {
          sum += d[k + 1];
          if (last) change += Math.abs(d[k + 1] - last[k + 1]);
        }
        last = d;
        out.push([sum / 1600, change / 1600]);
      }
      return out;
    }, { frames: [...frames], box });
    const levels = light.map((l) => l[0]), jump = Math.max(...light.map((l) => l[1]));
    check("from the still picture to the live face: no dark moment, no jump", light.length > 20 && Math.min(...levels) > Math.max(...levels) * 0.93 && jump < 9, `${light.length} pictures, brightness ${Math.min(...levels).toFixed(0)} to ${Math.max(...levels).toFixed(0)}, largest change ${jump.toFixed(1)}`);
    const shape = await page.locator('.hm-card[data-place="0"]').evaluate((e) => [e.clientWidth / e.clientHeight, getComputedStyle(e).borderRadius]);
    check("her card has the shape 3:4 with round corners", Math.abs(shape[0] - 0.75) < 0.01 && shape[1] === "24px", `${shape[0].toFixed(3)}, ${shape[1]}`);
    const card = await page.locator('.hm-card[data-place="0"]').innerText();
    check("her card says that she is an AI avatar", /AI avatar/.test(card));
    check("her card has no credits button; the footer has the credits", !/credits/i.test(card) && (await page.locator(".hm-foot a", { hasText: "Credits and licences" }).getAttribute("href")).endsWith("credits.html"));
    check("the page asks for no name and no code", (await page.locator("input, textarea").count()) === 0);
    check("the page does not name the project her face comes from", await unnamed());
    check("no microphone before a click", (await microphones()) === 0);
    await shot("card");
  });

const talk = () =>
  visitor("talk", { viewport: { width: 1440, height: 900 } }, async ({ page, check, shot, says, type, heading, drawn, microphones, unnamed }) => {
    await page.getByRole("button", { name: "Talk to Sofia live" }).first().click();
    check("she greets the visitor", await says(/^hi_/, 60000));
    check("the microphone is open during the talk", (await microphones()) === 1);
    check("starts in the corner", await page.locator('.sofia[data-place="corner"]').isVisible() && !await page.locator('.sofia-window[open]').count());
    await page.getByRole("button", { name: "Make the talk large" }).click();
    await type("What is UAvatar?");
    check("a typed question interrupts her and is answered", await says(/^what_/));
    await page.waitForTimeout(700);
    await shot("window");
    check("all controls are inside the window", await page.evaluate(() => { const inside = (r, f) => r.width > 0 && r.left >= f.left - 1 && r.right <= f.right + 1 && r.top >= f.top - 1 && r.bottom <= f.bottom + 1, f = document.querySelector(".sofia-window__panel").getBoundingClientRect(); return inside(f, { left: 0, top: 0, right: innerWidth, bottom: innerHeight }) && [...document.querySelectorAll(".sofia-window button, .sofia-window input")].every((e) => inside(e.getBoundingClientRect(), f)); }));
    await type("open the avatar page");
    check("she opens the avatar page", await heading(/who would you like/i));
    check("the talk goes on in the corner", await page.locator('.sofia-corner .sofia[data-place="corner"]').waitFor().then(() => true, () => false));
    check("the avatar page does not name the project either", await unnamed());
    await says(/^select_/);
    await page.waitForTimeout(400);
    await shot("corner");
    await type("I want to create my own avatar");
    check("she opens the custom module", await page.waitForURL(/#create$/, { timeout: 20000 }).then(() => heading("Create your own avatar"), () => false));
    await type("start a call with Nancy");
    check("she opens Nancy's microphone check", await heading("Check your microphone", 25000));
    await page.waitForTimeout(500);
    check("then she is gone and the microphone is free", (await page.locator(".sofia").count()) === 0 && (await microphones()) === 0, `${await microphones()} open microphones`);
    for (let i = 0; i < 3; i++) {
      await page.goBack();
      await page.waitForTimeout(250);
    }
    check("three times Back leads to the first page, with her live face", (await heading(/Talk live with/)) && (await drawn(20000)));
    check("and she does not start to talk again by herself", (await microphones()) === 0 && (await page.locator(".sofia-window[open]").count()) === 0);
  });

const typed = () =>
  visitor("typed", { viewport: { width: 1280, height: 632 }, face: false }, async ({ page, check, shot, says, microphones }) => {
    await page.getByRole("button", { name: /What can you do/ }).first().click();
    check("a question on a button is answered", await says(/^help_/, 40000));
    check("and the microphone stays closed", (await microphones()) === 0);
    check("starts in the corner", await page.locator('.sofia[data-place="corner"]').isVisible() && !await page.locator('.sofia-window[open]').count());
    await page.getByRole("button", { name: "Make the talk large" }).click();
    check("the still picture stands in when the face cannot be loaded", await page.locator('.sofia__still[data-shown="true"]').isVisible());
    await page.waitForTimeout(300);
    await shot("window");
    await page.keyboard.press("Escape");
    check("Escape ends the talk", await page.locator(".sofia-window[open]").waitFor({ state: "detached", timeout: 4000 }).then(() => true, () => false));
    await page.getByRole("button", { name: "Talk to Sofia live" }).first().click();
    await says(/^(hi|back)_/, 40000);
    const open = await microphones();
    check("starts in the corner", await page.locator('.sofia[data-place="corner"]').isVisible() && !await page.locator('.sofia-window[open]').count());
    await page.getByRole("button", { name: "Make the talk large" }).click();
    await page.getByRole("button", { name: "End call" }).click();
    await page.waitForTimeout(400);
    check("End call closes the microphone", open === 1 && (await microphones()) === 0, `${open} before, ${await microphones()} after`);
  });

/** What stands in the middle of the cards. */
const middle = (page) => page.evaluate(() => { const c = document.querySelector('.hm-card[data-place="0"]'), t = document.querySelector(".hm-carousel__track").getBoundingClientRect(), r = c.getBoundingClientRect(); return { name: c.querySelector("h2").textContent, straight: Math.abs(r.x + r.width / 2 - t.x - t.width / 2) < 1.5, dot: [...document.querySelectorAll(".hm-dot")].findIndex((x) => x.ariaCurrent === "true"), y: Math.round(scrollY) }; });
const cards = () =>
  visitor("cards", { viewport: { width: 1440, height: 900 }, face: false }, async ({ page, check, shot }) => {
    await page.locator(".hm-card").first().waitFor();
    await page.waitForTimeout(500);
    const names = await page.locator(".hm-card h2").allTextContents(), t = await page.locator(".hm-carousel__track").boundingBox(), x = t.x + t.width / 2, y = t.y + 120;
    const pull = async (from, to, at) => {
      await page.mouse.move(from, at);
      await page.mouse.down();
      await page.mouse.move(to, at, { steps: 10 });
      await page.waitForTimeout(90);
      await page.mouse.up();
      await page.waitForTimeout(650);
      return middle(page);
    };
    check("nine cards, Sofia first", names.length === 9 && (await middle(page)).name === "Sofia", names.join(", "));
    let m = await pull(x, x - 130, y);
    check("a pull with the mouse shows the next card", m.name === names[1] && m.straight, m.name);
    const go = await page.locator('.hm-card[data-place="0"] .hm-card__go').boundingBox();
    m = await pull(go.x + 160, go.x + 20, go.y + 20);
    check("a pull that starts on a button does not press it", m.name === names[2] && (await page.locator(".hm-carousel").count()) === 1, m.name);
    await page.mouse.move(x, y);
    for (let i = 0; i < 4; i++) {
      await page.mouse.wheel(28, 2);
      await page.waitForTimeout(16);
    }
    await page.waitForTimeout(800);
    m = await middle(page);
    check("a trackpad moves them sideways", m.name === names[3] && m.y === 0 && m.straight, m.name);
    await page.mouse.wheel(0, 200);
    await page.waitForTimeout(500);
    m = await middle(page);
    check("up and down still scrolls the page", m.y > 100 && m.name === names[3], `${m.y} px`);
    await page.evaluate(() => scrollTo({ top: 0, behavior: "instant" }));
    await page.getByRole("button", { name: `Show ${names[8]}` }).first().click();
    await page.waitForTimeout(650);
    m = await middle(page);
    check("a dot shows its card", m.name === names[8] && m.dot === 8, m.name);
    await page.keyboard.press("ArrowRight");
    await page.waitForTimeout(650);
    m = await middle(page);
    check("arrow key, and after the last card comes the first", m.name === names[0] && m.dot === 0, m.name);
    await page.getByRole("button", { name: "Next avatar" }).click();
    await page.waitForTimeout(650);
    check("the arrow button", (await middle(page)).name === names[1]);
    await shot("nancy");
  });

const code = () =>
  visitor("code", { viewport: { width: 1280, height: 720 }, face: false, locked: true }, async ({ page, check, shot, says, type, heading }) => {
    const field = page.getByLabel("Access code"), go = page.getByRole("button", { name: "Go on to the call" });
    await page.getByRole("button", { name: "Talk to Sofia live" }).first().click();
    await says(/^hi_/, 40000);
    await type("start a call with Nancy");
    check("a private server: she asks for the access code", await says(/^locked$/));
    check("and the field for it is open", await field.waitFor().then(() => true, () => false));
    await page.waitForTimeout(500);
    await shot("field");
    await go.click();
    check("no code: a hint", await page.getByRole("alert").filter({ hasText: "Enter the access code" }).isVisible());
    await field.fill("wrong");
    await go.click();
    check("a wrong code: a hint, and the call stays closed", await page.getByRole("alert").filter({ hasText: "access code isn't right" }).waitFor().then(() => true, () => false));
    await field.fill("right-code");
    await go.click();
    check("the right code opens the microphone check", await heading("Check your microphone"));
  });

const phone = () =>
  visitor("phone", { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 }, async ({ ctx, page, check, shot, says, microphones }) => {
    const button = page.locator('.hm-card[data-place="0"] .hm-card__go');
    await button.waitFor();
    await page.waitForTimeout(1500);
    check("her large face is not loaded before a tap", await page.evaluate(() => !performance.getEntriesByType("resource").some((r) => r.name.includes("/faces/"))));
    const touch = await ctx.newCDPSession(page);
    await page.evaluate(() => document.querySelector(".hm-carousel").scrollIntoView({ block: "center", behavior: "instant" }));
    const t = await page.locator(".hm-carousel__track").boundingBox(), x = t.x + t.width / 2, y = t.y + 140;
    const swipe = async (dx, dy) => {
      await touch.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] });
      for (let i = 1; i <= 8; i++) {
        await touch.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: x + (dx * i) / 8, y: y + (dy * i) / 8 }] });
        await page.waitForTimeout(16);
      }
      await touch.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
      await page.waitForTimeout(800);
      return middle(page);
    };
    const next = await swipe(-110, 4), back = await swipe(110, 0);
    check("a swipe moves the cards", next.name === "Nancy" && next.straight && back.name === "Sofia", `${next.name}, ${back.name}`);
    await button.tap();
    check("a tap opens the talk, and she greets the visitor", await says(/^hi_/, 60000));
    check("starts in the corner", await page.locator('.sofia[data-place="corner"]').isVisible() && !await page.locator('.sofia-window[open]').count());
    await page.getByRole("button", { name: "Make the talk large" }).click();
    await page.waitForTimeout(500);
    await shot("talk");
    check("the talk fits on the screen", await page.evaluate(() => [...document.querySelectorAll(".sofia-window button")].every((e) => { const r = e.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight && r.height >= 40; })));
    await page.getByRole("button", { name: "Make the talk small and see the page" }).tap();
    await page.waitForTimeout(600);
    await shot("small");
    check("small: she stays at the edge, the page can be used", await page.locator('.sofia[data-place="corner"]').isVisible());
    const contrast = await page.evaluate(() => {
      const light = (e, what) => getComputedStyle(e)[what].match(/[\d.]+/g).slice(0, 3).map((v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4)).reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0.05);
      const bar = document.querySelector('.sofia[data-place="corner"]'), back = light(bar, "backgroundColor");
      return [...bar.querySelectorAll(".sofia__caption, .sofia__caption b")].map((e) => light(e, "color") / back);
    });
    check("her words in the small bar can be read", contrast.length > 1 && Math.min(...contrast) >= 4.5, `contrast ${contrast.map((c) => c.toFixed(1)).join(" and ")}`);
    await page.getByRole("button", { name: "End the talk with Sofia" }).tap();
    check("End puts the page back and closes the microphone", (await page.locator('.sofia[data-place="corner"]').waitFor({ state: "detached", timeout: 4000 }).then(() => true, () => false)) && (await microphones()) === 0);
    await page.evaluate(() => document.getElementById("features").scrollIntoView({ behavior: "instant" }));
    await page.waitForTimeout(600);
    check("further down a round button leads to her", await page.locator('.sofia-bubble[data-shown="true"]').isVisible());
    check("nothing is wider than the screen", await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  });

// Not all at once: three visitors draw her face, and the computer has one graphics chip.
// Keep card gestures in a separate browser run from the frame-by-frame capture.
await face();
await cards();
await Promise.all([talk(), code()]);
await Promise.all([phone(), typed()]);
await browser.close();
console.log(failed ? `${failed} of ${count} checks failed` : `All ${count} checks passed. Pictures: ${OUT}`);
process.exit(failed ? 1 : 0);
