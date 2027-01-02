/**
 * The page of a classroom PC that has an ear (module 9, point 439), in the installed Chrome: the big screen of a class says whose voice answers, a question goes in by the button and the
 * answer is fetched as a sound. Called by `python -m school.boxed.spoken --pages <built pages>` while the box runs and the centre has ended; never by hand.
 * The microphone is a file with a made-up voice: Chrome's own stand-in device. No real microphone is opened.
 *
 *   BASE_URL, COOKIES (json: name -> value), SESSION, SOUND (wav), [OUT] node scripts/school/box-spoken.mjs
 */
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "playwright-core";

const { BASE_URL, COOKIES, SESSION, SOUND, OUT = "" } = process.env;
if (OUT) mkdirSync(OUT, { recursive: true });
let failed = 0;
const check = (ok, what) => (console.log(`${ok ? "ok  " : "FAIL"}  ${what}`), ok || failed++);
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true,
  args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-audio-capture=${SOUND}%noloop`, "--autoplay-policy=no-user-gesture-required"] });
const SAYS = {
  en: ["What nobody recorded is said by the voice of this PC", "does not understand speech in this language"],
  he: ["נאמר בקול של המחשב הזה", "לא מבין דיבור בשפה הזאת"],
  ar: ["يقوله صوت هذا الحاسوب", "لا يفهم الكلام بهذه اللغة"],
};
async function screen(language, change) {
  const made = await browser.newContext({ viewport: { width: 1366, height: 768 }, reducedMotion: "reduce", permissions: ["microphone"] });
  await made.addCookies(Object.entries(JSON.parse(COOKIES)).map(([name, value]) => ({ name, value, url: new URL(BASE_URL).origin })));
  await made.addInitScript((l) => localStorage.setItem("uav-school-language", l), language);
  const page = await made.newPage();
  page.on("pageerror", (e) => check(false, `no mistake in the page: ${e.message}`));
  const sounds = [];
  page.on("response", (r) => r.url().includes("/teacher/live/") && sounds.push(r.status()));
  if (change) await page.route("**/classroom/sessions/*/script", async (route) => {
    const answer = await route.fetch(), body = await answer.json();
    change(body.teacher);
    await route.fulfill({ response: answer, json: body });
  });
  await page.goto(`${BASE_URL}#/classroom/screen/${SESSION}`);
  return { page, sounds, close: () => made.close() };
}
const there = (where, seconds = 20) => where.first().waitFor({ timeout: seconds * 1000 }).then(() => true, () => false);

const { page, sounds, close } = await screen("en");
check(await there(page.getByText(SAYS.en[0])), "the screen says that the voice of this PC speaks, not his own");
const mic = page.locator("button.cl-room");
check(await there(mic), "there is a button to ask aloud");
const answered = page.waitForResponse((r) => r.url().includes("/ask-voice"), { timeout: 60000 }).catch(() => null), began = Date.now();
await mic.click();
const answer = await answered, asked = answer ? await answer.json() : {};
console.log(`      understood: ${JSON.stringify(asked.text)}, ${asked.state}, ${((Date.now() - began) / 1000).toFixed(1)} s after the press (the question itself is ${process.env.SECONDS} s long)`);
check(/3x mean/i.test(asked.text ?? ""), "a question from the stand-in microphone is understood");
for (let i = 0; i < 40 && !sounds.length; i++) await page.waitForTimeout(250);
check(sounds.length > 0 && sounds.every((s) => s === 200), `the page fetched the spoken answer (${sounds.length} sounds)`);
if (OUT) await page.screenshot({ path: join(OUT, "ear-en.png") });
await close();
// The lesson in Hebrew and Arabic: what the service says there is put in by this program, because the practice lesson is in English. So this tries the page alone
for (const language of ["he", "ar"]) {
  const other = await screen(language, (teacher) => Object.assign(teacher, { hears: false, this_pc: { voice: false, ear: "language" } }));
  check(await there(other.page.getByText(SAYS[language][1])), `${language}: the page says that this PC does not understand the language, and to type`);
  check(!(await other.page.locator("button.cl-room").count()), `${language}: no button to ask aloud`);
  if (OUT) await other.page.screenshot({ path: join(OUT, `ear-${language}.png`) });
  await other.close();
}
await browser.close();
process.exit(failed ? 1 : 0);
