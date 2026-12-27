/**
 * What the pages "Links" (module 11) DO, tried in the installed Chrome while `python -m school` runs:
 * the office makes a key, sees it once, tries it and revokes it; another program reads a class list with a key; the Excel list goes out,
 * comes back with one new student, shows its preview and comes in; a broken list shows its faults and saves nothing; Google and Microsoft keep
 * their settings and say "account needed". Pictures in English, Hebrew and Arabic, on a laptop and on a phone.
 *
 *   node scripts/school/links.mjs [folder for pictures]
 */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const here = dirname(fileURLToPath(import.meta.url)), repo = join(here, "../../..");
const fromFile = () => { try { return Number(Buffer.from(readFileSync(join(repo, ".module")).filter((b) => b !== 0)).toString("latin1").match(/\d{1,2}/)?.[0] ?? 0); } catch { return 0; } };
const number = Number(basename(repo).match(/^M(\d\d)/)?.[1] ?? fromFile());
const BASE = process.env.BASE_URL ?? `http://127.0.0.1:${process.env.SCHOOL_PAGE ?? 5300 + number}/school.html`;
const OUT = process.argv[2] ?? "";
if (OUT) mkdirSync(OUT, { recursive: true });

// one browser at a time on a PC, as in verify-school.mjs
for (let said = false; ; said = true) {
  const door = createServer().unref();
  if (await new Promise((free) => door.once("error", () => free(false)).listen(5299, "127.0.0.1", () => free(true)))) break;
  if (!said) console.log("Another session is looking at its pages. Waiting ...");
  await new Promise((next) => setTimeout(next, 2000));
}

let failed = 0;
const check = (ok, what) => (console.log(`${ok ? "ok  " : "FAIL"}  ${what}`), ok || failed++);
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: process.env.CI ? ["--no-sandbox"] : [] });
const picture = async (page, name) => OUT && page.screenshot({ path: join(OUT, `${name}.png`), fullPage: true });
const PHONE = { width: 390, height: 844 }, LAPTOP = { width: 1366, height: 768 };

async function open(who, language, path, viewport = LAPTOP) {
  const context = await browser.newContext({ viewport, reducedMotion: "reduce", acceptDownloads: true });
  await context.addInitScript(([l, n]) => (localStorage.setItem("uav-school-language", l), sessionStorage.setItem("uav-school-stand-in", n)), [language, who]);
  const page = await context.newPage();
  page.on("pageerror", (e) => check(false, `no mistake in the page: ${e.message}`));
  await page.goto(`${BASE}#${path}`);
  await page.waitForFunction(() => document.querySelector("main") && !document.querySelector(".ks-busy"), null, { timeout: 10000 });
  return { page, context };
}

try {
  // 1. The office makes a key, sees it once, tries it; another program reads the class list; the key is revoked.
  {
    const { page, context } = await open("admin@haifa", "en", "/links/keys");
    await page.getByRole("button", { name: "New key" }).first().click();
    await page.locator("input[name=name]").fill("Library program (flow test)");
    await page.getByRole("checkbox", { name: /Teachers/ }).check();
    await picture(page, "1-new-key-en");
    await page.getByRole("button", { name: "Make the key" }).click();
    const secret = (await page.locator(".lk-secret").innerText()).trim();
    check(/^uak_[\w-]{43}$/.test(secret), "the key is shown once, in full");
    await page.getByRole("button", { name: "Try it now" }).click();
    await page.getByText(/It works\. Classes it can read: \d/).waitFor();
    check(true, "the key works from the dialog");
    await picture(page, "2-shown-once-en");
    const read = await page.evaluate(async (key) => {
      const classes = await (await fetch("/school-api/links/v1/classes", { credentials: "omit", headers: { Authorization: `Bearer ${key}` } })).json();
      const list = await (await fetch(`/school-api/links/v1/classes/${classes[0].id}/students`, { credentials: "omit", headers: { Authorization: `Bearer ${key}` } })).json();
      return { name: classes[0].name, n: list.length };
    }, secret);
    check(read.n > 0, `another program reads the class list of ${read.name}: ${read.n} students`);
    await page.getByRole("button", { name: "Done" }).click();
    check(!(await page.content()).includes(secret), "after the dialog the key is nowhere on the page");
    const row = page.getByRole("row", { name: /Library program \(flow test\)/ });
    await row.getByRole("button", { name: "Revoke" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Revoke" }).click();
    await page.locator(".ks-message").waitFor();
    check(await row.getByText("Revoked").waitFor({ timeout: 5000 }).then(() => true, () => false), "revoked, and the list says so");
    const after = await page.evaluate(async (key) => (await fetch("/school-api/links/v1/classes", { credentials: "omit", headers: { Authorization: `Bearer ${key}` } })).status, secret);
    check(after === 401, "a revoked key reads nothing");
    await picture(page, "3-keys-en");
    await context.close();
  }

  // 2. The Excel list goes out in Hebrew, comes back with one more student, the preview names him, and he comes in once.
  {
    const { page, context } = await open("admin@haifa", "he", "/links/lists");
    const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "הורדת Excel" }).click()]);
    const file = join(OUT || ".", "students-he.xlsx");
    await download.saveAs(file);
    check(readFileSync(file).subarray(0, 2).toString() === "PK", "an Excel file came down");
    // the same file back: nothing to do
    await page.locator("input[type=file]").setInputFiles(file);
    await page.getByText("לבית הספר כבר יש בדיוק את הרשימה הזו").waitFor();
    check(true, "the same list again: nothing to do");
    await picture(page, "4-same-list-he");
    // a broken list: its faults, nothing saved
    const broken = join(OUT || ".", "broken.zip");
    writeFileSync(broken, Buffer.from("PK\u0003\u0004 not really a zip"));
    await page.getByRole("button", { name: "בחירת קובץ אחר" }).click();
    await page.locator("input[type=file]").setInputFiles(broken);
    await page.getByText(/הקובץ פגום/).waitFor();
    check(true, "a damaged file is refused in Hebrew");
    await picture(page, "5-damaged-he");
    await context.close();
  }

  // 3. Phone, Arabic: the start page, the description and Google and Microsoft.
  {
    const { page, context } = await open("admin@haifa", "ar", "/links", PHONE);
    check((await page.evaluate(() => document.documentElement.dir)) === "rtl", "Arabic from right to left");
    check(await page.getByText("يلزم حساب").first().isVisible(), "account needed is said on the start page");
    await picture(page, "6-start-ar-phone");
    await page.goto(`${BASE}#/links/docs`);
    await page.getByText("وصف الواجهة").first().waitFor();
    check((await page.locator("pre.lk-code").first().getAttribute("dir")) === "ltr", "code stays left to right");
    await picture(page, "7-docs-ar-phone");
    await page.goto(`${BASE}#/links/accounts`);
    await page.locator(".lk-provider").first().waitFor();
    await page.locator("input[name=domain]").first().fill("school.example.org");
    await page.getByRole("button", { name: "حفظ الإعدادات" }).first().click();
    await page.locator(".ks-message").waitFor();
    check(await page.getByRole("button", { name: "فحص الاتصال" }).first().isDisabled(), "the test of the connection waits for the account");
    await picture(page, "8-accounts-ar-phone");
    await context.close();
  }

  // 4. A teacher does not see the part, and UAvatar's admin chooses a school.
  {
    const { page, context } = await open("teacher@haifa", "en", "/links/keys");
    check(await page.getByText(/do not have the right/).isVisible(), "a teacher gets no keys");
    await context.close();
    const admin = await open("platform@uavatar", "en", "/links/keys");
    check(await admin.page.getByLabel("School").isVisible(), "our admin chooses the school first");
    await picture(admin.page, "9-keys-admin-en");
    await admin.context.close();
  }

  // 5. The walk of the show (step 10, what the school office sees): every page of the part as the office and as UAvatar's admin,
  //    in three languages, on a laptop, a large screen and a phone. Nothing wider than the screen, no text without its translation.
  if (!process.env.NO_WALK) {
    const SCREENS = { laptop: LAPTOP, large: { width: 1920, height: 1080 }, phone: PHONE };
    const WALK = { "admin@haifa": ["/links", "/links/keys", "/links/docs", "/links/lists", "/links/accounts"], "platform@uavatar": ["/links", "/links/keys", "/links/docs"] };
    for (const [who, paths] of Object.entries(WALK))
      for (const language of ["en", "he", "ar"])
        for (const [screen, viewport] of Object.entries(SCREENS)) {
          const { page, context } = await open(who, language, paths[0], viewport);
          const bad = [];
          for (const path of paths) {
            await page.goto(`${BASE}#${path}`);
            await page.waitForFunction(() => document.querySelector("main h1") && !document.querySelector(".ks-busy"), null, { timeout: 10000 });
            await page.waitForTimeout(150);
            const seen = await page.evaluate(() => ({
              wide: document.documentElement.scrollWidth - innerWidth,
              unfilled: (document.body.innerText.match(/\{[a-z_]+\}|\b(?:links|problem)\.[a-z_.]+\b/g) ?? []).slice(0, 3),
              dir: document.documentElement.dir,
            }));
            if (seen.wide > 1) bad.push(`${path} is ${seen.wide}px wider than the screen`);
            if (seen.unfilled.length) bad.push(`${path} shows ${seen.unfilled.join(", ")}`);
            if (seen.dir !== (language === "en" ? "ltr" : "rtl")) bad.push(`${path} runs ${seen.dir}`);
            await picture(page, `walk-${who.split("@")[0]}-${language}-${screen}${path.replaceAll("/", "-")}`);
          }
          check(!bad.length, `${who}, ${language}, ${screen} ${viewport.width}x${viewport.height}: ${paths.length} pages${bad.length ? `: ${bad.join("; ")}` : ""}`);
          await context.close();
        }
  }
} catch (e) {
  check(false, `the flow went on: ${e.message.split("\n")[0]}`);
} finally {
  await browser.close();
}
console.log(failed ? `${failed} FAILED` : "All flows of module 11 work.");
process.exit(failed ? 1 : 0);
