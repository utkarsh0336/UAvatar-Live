/**
 * What the pages "Links" (module 11) DO, tried in the installed Chrome while `python -m school` runs:
 * the office makes a key, sees it once, tries it and revokes it; every example of the page is copied as it stands and run in PowerShell, cmd, bash and
 * Python; the Excel list goes out and comes back, a second student with the name of one who is there is a question to the office, and both come in;
 * a broken list shows its faults and saves nothing; a slipped column and the list of another school are asked about; a school without the interface reads why before it makes a key; UAvatar's admin sees which schools
 * may use it; Google and Microsoft keep their settings and say that this is being built. Pictures in English, Hebrew and Arabic, on a laptop and on a phone.
 * It adds one student and three keys to the practice data of this PC.
 *
 *   node scripts/school/links.mjs [folder for pictures]
 */
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { crc32 } from "node:zlib";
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

async function open(who, language, path, viewport = LAPTOP, more = {}) {
  const context = await browser.newContext({ ...more, viewport, reducedMotion: "reduce", acceptDownloads: true });
  await context.addInitScript(([l, n]) => (localStorage.setItem("uav-school-language", l), sessionStorage.setItem("uav-school-stand-in", n)), [language, who]);
  const page = await context.newPage();
  page.on("pageerror", (e) => check(false, `no mistake in the page: ${e.message}`));
  await page.goto(`${BASE}#${path}`);
  await page.waitForFunction(() => document.querySelector("main") && !document.querySelector(".ks-busy"), null, { timeout: 10000 });
  return { page, context };
}

/** An example as somebody copies it: PowerShell and cmd get it as one line typed at the prompt, bash and Python as it stands. "" where this PC has no such shell. */
function run(shell, text, folder) {
  const windows = process.platform === "win32", git = "C:/Program Files/Git/bin/bash.exe";
  const file = join(folder, shell === "python" ? "example.py" : shell === "cmd" ? "example.cmd" : "example.sh");
  writeFileSync(file, shell === "cmd" ? `@${text}\r\n` : text);
  const [program, words] = shell === "powershell" ? [windows ? "powershell.exe" : "pwsh", ["-NoProfile", "-NonInteractive", "-Command", text]]
    : shell === "cmd" ? [windows ? "cmd.exe" : "", ["/d", "/c", file]]
    : shell === "bash" ? [windows ? (existsSync(git) ? git : "") : "bash", [file.replaceAll("\\", "/")]]
    : [process.env.PYTHON ?? (windows ? "python" : "python3"), [file]];
  if (!program) return null;
  const done = spawnSync(program, words, { cwd: folder, encoding: "utf8", timeout: 90000, windowsHide: true });
  return done.error?.code === "ENOENT" ? null : { status: done.status, said: `${done.stdout}${done.stderr}` };
}

/** A zip of small texts, unpacked: enough for a list, and node has no zip of its own. */
function zipOf(files) {
  const parts = [], ends = [];
  let at = 0;
  for (const [name, text] of Object.entries(files)) {
    const data = Buffer.from(text), title = Buffer.from(name), head = Buffer.alloc(26);
    head.writeUInt16LE(20, 0), head.writeUInt32LE(crc32(data), 10), head.writeUInt32LE(data.length, 14), head.writeUInt32LE(data.length, 18), head.writeUInt16LE(title.length, 22);
    const place = Buffer.alloc(14);
    place.writeUInt32LE(at, 10);
    parts.push(Buffer.from("PK\x03\x04"), head, title, data);
    ends.push(Buffer.concat([Buffer.from("PK\x01\x02\x14\x00"), head, place, title]));
    at += 30 + title.length + data.length;
  }
  const list = Buffer.concat(ends), end = Buffer.alloc(18);
  end.writeUInt16LE(ends.length, 4), end.writeUInt16LE(ends.length, 6), end.writeUInt32LE(list.length, 8), end.writeUInt32LE(at, 12);
  return Buffer.concat([...parts, list, Buffer.from("PK\x05\x06"), end]);
}

let elsewhere; // the ID of a student of Haifa: in a list of Cedar Hill it is refused
let known; // the first student of Cedar Hill, as a program reads him: 1b finds him, 2 brings in another one with his name
try {
  // 1. The office makes a key, sees it once, tries it; another program reads the class list; the key is revoked.
  {
    const { page, context } = await open("admin@haifa", "en", "/links/keys");
    await page.getByRole("button", { name: "New key" }).first().click();
    await page.locator("input[name=name]").fill("Library program (flow test)");
    await page.getByRole("checkbox", { name: /Teachers/ }).check();
    const boxes = await page.locator(".lk-rights input").evaluateAll((all) => all.map((b) => `${Math.round(b.getBoundingClientRect().width)}x${Math.round(b.getBoundingClientRect().height)}`));
    check(boxes.length === 4 && boxes.every((b) => b === "22x22"), `the boxes of the four rights have one size (${boxes.join(", ")})`);
    await picture(page, "1-new-key-en");
    await page.getByRole("button", { name: "Make the key" }).click();
    const secret = (await page.locator(".lk-secret").innerText()).trim();
    check(/^uak_[\w-]{43}$/.test(secret), "the key is shown once, in full");
    check(await page.evaluate(() => document.activeElement?.textContent === "Copy the key"), "the focus begins on Copy");
    await page.keyboard.press("Escape");
    await page.keyboard.press("Escape");
    await page.mouse.click(4, 4);
    await page.waitForTimeout(300);
    check(await page.locator(".lk-secret").isVisible() && !(await page.locator("dialog[open] .uav-dialog__close").count()), "Esc, Esc again and a click beside it do not lose the key, and there is no X");
    await page.getByRole("button", { name: "Try it now" }).click();
    await page.getByText(/It works\. Classes it can read: \d/).waitFor();
    check(true, "the key works from the dialog");
    await picture(page, "2-shown-once-en");
    check((await page.getByRole("dialog").locator("[data-shell=powershell] pre").innerText()).includes(secret), "the example in the dialog has the key in it");
    const read = await page.evaluate(async (key) => {
      const classes = await (await fetch("/school-api/links/v1/classes", { credentials: "omit", headers: { Authorization: `Bearer ${key}` } })).json();
      const list = await (await fetch(`/school-api/links/v1/classes/${classes[0].id}/students`, { credentials: "omit", headers: { Authorization: `Bearer ${key}` } })).json();
      return { name: classes[0].name, n: list.length, id: list[0]?.id };
    }, secret);
    elsewhere = read.id;
    check(read.n > 0, `another program reads the class list of ${read.name}: ${read.n} students`);
    await page.getByRole("button", { name: "I have copied it" }).click();
    check(!(await page.content()).includes(secret), "after the dialog the key is nowhere on the page");
    const row = page.getByRole("row").filter({ hasText: secret.slice(0, 10) }); // by the key itself: a walk before this one has left keys with the same name
    await row.getByRole("button", { name: "Revoke" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Revoke" }).click();
    await page.locator(".ks-message").waitFor();
    check(await row.getByText("Revoked").waitFor({ timeout: 5000 }).then(() => true, () => false), "revoked, and the list says so");
    const after = await page.evaluate(async (key) => (await fetch("/school-api/links/v1/classes", { credentials: "omit", headers: { Authorization: `Bearer ${key}` } })).status, secret);
    check(after === 401, "a revoked key reads nothing");
    await picture(page, "3-keys-en");
    await context.close();
  }

  // 1b. Every example of the description, copied as it stands, in four shells.
  {
    const { page, context } = await open("admin@cedar", "en", "/links/keys");
    await page.getByRole("button", { name: "New key" }).first().click();
    await page.locator("input[name=name]").fill("Examples (flow test)");
    for (const right of [/Teachers/, /OneRoster list/]) await page.getByRole("checkbox", { name: right }).check();
    await page.getByRole("button", { name: "Make the key" }).click();
    const secret = (await page.locator(".lk-secret").innerText()).trim();
    await page.getByRole("button", { name: "I have copied it" }).click();
    await page.goto(`${BASE}#/links/docs`);
    await page.locator(".lk-examples").first().waitFor();
    check((await page.locator("[data-shell=powershell] pre").first().innerText()).includes("PASTE-YOUR-KEY-HERE"), "without a key the example says where it goes");
    known = await page.evaluate(async (key) => {
      const ask = async (path) => (await fetch(`/school-api/links/v1${path}`, { credentials: "omit", headers: { Authorization: `Bearer ${key}` } })).json();
      const classes = await ask("/classes"), students = await ask(`/classes/${classes[0].id}/students`);
      return { school: (await ask("/school")).id, given: students[0].given_name, family: students[0].family_name, classes, students };
    }, secret);
    await page.locator("input[name=your-key]").fill(secret);
    const examples = await page.locator(".lk-call").evaluateAll((calls) => calls.map((c) => ({ call: c.querySelector("h2 code").textContent, shells: [...c.querySelectorAll("[data-shell]")].map((s) => [s.dataset.shell, s.querySelector("pre").textContent]) })));
    check(examples.length === 6 && examples.every((e) => e.shells.length === 4), "six calls, each for four shells");
    for (const shell of ["powershell", "cmd", "bash", "python"]) {
      const folder = mkdtempSync(join(tmpdir(), "uav-links-")), bad = [];
      let ran = 0;
      for (const { call, shells } of examples) {
        const text = Object.fromEntries(shells)[shell], zip = join(folder, "OneRoster.zip");
        const done = run(shell, text, folder);
        if (!done) break;
        ran++;
        const right = call.endsWith("oneroster") ? existsSync(zip) && readFileSync(zip).subarray(0, 2).toString() === "PK" : /[HCST]-[0-9A-Z]{4}-[0-9A-Z]{4}/.test(done.said);
        if (done.status !== 0 || !right) bad.push(`${call}: ${done.status} ${done.said.slice(0, 300)}`);
      }
      rmSync(folder, { recursive: true, force: true });
      if (ran) check(!bad.length, `${shell}: ${ran - bad.length} of ${ran} examples work as they are copied${bad.length ? `\n      ${bad.join("\n      ")}` : ""}`);
      else console.log(`--    ${shell} is not on this PC`);
    }
    await picture(page, "1b-docs-with-key-en");
    // the key turns up in an address: it ends at once, and the list says it without becoming wider than the page
    await page.evaluate((key) => fetch(`/school-api/links/v1/classes?key=${key}`, { credentials: "omit" }), secret);
    await page.goto(`${BASE}#/links/keys`);
    await page.getByText("Revoked: seen outside the header").first().waitFor();
    check(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth <= 1 && [...document.querySelectorAll("main .ks-card")].every((c) => c.scrollWidth - c.clientWidth <= 1)), "a key that was seen outside the header: the table of the keys is not wider than the page");
    await picture(page, "1c-keys-seen-outside-en");
    await context.close();
    // the line is broken: it is said, and no example shows an address that may be wrong
    const broken = await open("admin@cedar", "en", "/links/keys");
    await broken.page.route("**/links/overview*", (r) => r.abort());
    await broken.page.goto(`${BASE}#/links/docs`);
    await broken.page.getByRole("button", { name: "Try again" }).waitFor();
    check(!(await broken.page.locator("main").innerText()).includes("127.0.0.1") && !(await broken.page.locator("[data-shell]").count()), "without the service the description says so and shows no example");
    await picture(broken.page, "1d-docs-broken-line-en");
    await broken.page.unroute("**/links/overview*");
    await broken.page.getByRole("button", { name: "Try again" }).click();
    await broken.page.locator("[data-shell=powershell] pre").first().waitFor();
    check((await broken.page.locator("[data-shell=powershell] pre").first().innerText()).includes("/links/v1/"), "Try again brings the examples");
    await broken.context.close();
    // the clock of the school, wherever somebody looks at it
    const seen = [];
    for (const timezoneId of ["Pacific/Auckland", "America/Los_Angeles"]) {
      const far = await open("admin@cedar", "en", "/links/keys", LAPTOP, { timezoneId });
      await far.page.locator("tbody tr").first().waitFor();
      seen.push(await far.page.locator("tbody").innerText());
      await far.page.goto(`${BASE}#/links/lists`);
      await far.page.locator(".lk-fact--words").waitFor();
      seen.push(await far.page.locator(".lk-fact--words").innerText());
      await far.context.close();
    }
    check(seen[0] === seen[2] && seen[1] === seen[3], "the same dates and times in Auckland and in Los Angeles");
  }

  // 2. The Excel list goes out in Hebrew, comes back unchanged; a damaged one is refused; then a list with a second student of a name that is there.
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
    await page.locator("input[type=file]").setInputFiles({ name: "students.csv", mimeType: "text/csv", buffer: Buffer.from("ID,Given name\r\n,Ada\r\n") });
    await page.getByText(/שמרו אותו/).first().waitFor({ timeout: 10000 }).then(() => check(true, "a .csv: how it becomes a list that can be read"), () => check(false, "a .csv: how it becomes a list that can be read"));
    await picture(page, "5a-csv-he");
    await context.close();
    // a list with one student who has the name of one who is there: the office says who he is, and only then he comes in
    const office = await open("admin@cedar", "en", "/links/lists");
    const list = join(OUT || tmpdir(), "namesake.zip"), mail = `flow-${Date.now()}@example.org`;
    writeFileSync(list, zipOf({
      "manifest.csv": "propertyName,value\r\noneroster.version,1.2\r\nfile.academicSessions,absent\r\nfile.classes,absent\r\nfile.enrollments,absent\r\n",
      "orgs.csv": `sourcedId,name,type\r\n${known.school},Cedar Hill,school\r\n`,
      "users.csv": `sourcedId,givenName,familyName,email,role\r\nflow-${Date.now()},${known.given},${known.family},${mail},student\r\n`,
    }));
    await office.page.locator("input[type=file]").setInputFiles(list);
    await office.page.getByText("Open questions: 1").waitFor({ timeout: 30000 });
    check(!(await office.page.getByRole("button", { name: "Bring the list in" }).isVisible()), `a second ${known.given} ${known.family} is a question, and nothing can be saved before the answer`);
    await picture(office.page, "5b-question-en");
    await office.page.getByRole("radio", { name: "Another student", exact: true }).check();
    await office.page.getByRole("button", { name: "Show the preview with these answers" }).click();
    await office.page.getByText("New: 1").waitFor({ timeout: 30000 });
    await picture(office.page, "5c-answered-en");
    await office.page.getByRole("button", { name: "Bring the list in" }).click();
    await office.page.getByText("The list is in.").waitFor({ timeout: 30000 });
    check(true, "answered as another student: he comes in, and the first one stays as he is");
    await office.page.locator("input[type=file]").setInputFiles(list);
    await office.page.getByText("The school already has this list exactly").waitFor({ timeout: 30000 });
    check(true, "the same list again: nothing to do and nothing to ask");
    await office.context.close();
  }

  // 2b. A list that changes something of every kind: the preview says it name by name, in three languages, on a laptop and on a phone. Nothing is saved.
  {
    const [a, b] = known.classes, [one, two, three] = known.students, year = a.year;
    const rows = (...lines) => lines.map((l) => l.join(",")).join("\r\n") + "\r\n";
    const list = join(OUT || tmpdir(), "everything.zip"), faulty = join(OUT || tmpdir(), "faulty.zip");
    const parts = {
      "manifest.csv": rows(["propertyName", "value"], ["oneroster.version", "1.2"]),
      "academicSessions.csv": rows(["sourcedId", "title", "type", "startDate", "endDate"], ["y1", year, "schoolYear", "2026-09-01", "2027-06-30"]),
      "orgs.csv": rows(["sourcedId", "name", "type"], [known.school, "Cedar Hill", "school"]),
      "classes.csv": rows(["sourcedId", "title", "grades", "termSourcedIds"], [a.id, `${a.name} new`, a.grade, "y1"], [b.id, b.name, b.grade, "y1"], ["flow-class", "12Z", "12", "y1"]),
      "users.csv": rows(["sourcedId", "givenName", "familyName", "email", "enabledUser"], [one.id, one.given_name, "Changed", "changed@example.org", ""], [two.id, two.given_name, two.family_name, "", ""],
        [three.id, three.given_name, three.family_name, "", "false"], ["flow-1", "נועה", "כהן-לוי", "noa@example.org", ""], ["flow-2", "يوسف", "حداد", "", ""], ["flow-3", "Off", "There", "", "false"]),
      "roles.csv": rows(["userSourcedId", "role"], ...[one.id, two.id, three.id, "flow-1", "flow-2", "flow-3"].map((id) => [id, "student"])),
      "enrollments.csv": rows(["classSourcedId", "userSourcedId", "role", "beginDate", "endDate"], [a.id, one.id, "student", "", ""], [a.id, two.id, "student", "2026-09-01", "2026-10-15"], [b.id, two.id, "student", "2026-10-15", ""],
        [a.id, three.id, "student", "", ""], ["flow-class", "flow-1", "student", "", ""], ["flow-class", "flow-2", "student", "", ""]),
    };
    writeFileSync(list, zipOf(parts));
    writeFileSync(faulty, zipOf({ ...parts, "classes.csv": rows(["sourcedId", "title", "grades", "termSourcedIds"], [a.id, b.name, "99", "y1"], [b.id, b.name, b.grade, "y7"]) }));
    for (const [language, viewport, screen] of [["en", LAPTOP, "laptop"], ["he", LAPTOP, "laptop"], ["ar", PHONE, "phone"], ["en", PHONE, "phone"]]) {
      const { page, context } = await open("admin@cedar", language, "/links/lists", viewport);
      await page.locator("input[type=file]").setInputFiles(list);
      await page.locator(".lk-counts").waitFor({ timeout: 30000 });
      await page.locator(".lk-more").evaluateAll((all) => all.forEach((d) => (d.open = true)));
      const said = await page.locator("main").innerText();
      check([`${a.name} new`, "12Z", "changed@example.org", "Changed", "כהן-לוי", "حداد", "Off There"].every((x) => said.includes(x)), `${language}, ${screen}: every change stands there by name, from and to`);
      check(!(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth > 1)), `${language}, ${screen}: the preview is not wider than the screen`);
      check(await page.locator(".lk-fact--words b").evaluate((b) => b.scrollWidth <= b.clientWidth && (screen.width > 400 || b.offsetHeight < 2 * parseFloat(getComputedStyle(b).fontSize))), `${language}, ${screen}: the date of the last list is not broken inside`);
      await picture(page, `5d-everything-${language}-${screen}`);
      await page.locator("input[type=file]").setInputFiles(faulty);
      await page.locator(".ks-notice--bad").first().waitFor({ timeout: 30000 });
      await picture(page, `5e-faults-${language}-${screen}`);
      await context.close();
    }
  }

  // 2c. A column that slipped, the list of another school: questions and faults. Nothing is saved.
  {
    const five = known.students.slice(0, 5), folder = OUT || tmpdir();
    const users = (ids) => [["sourcedId", "givenName", "familyName", "email", "role"], ...five.map((x, i) => [ids[i], x.given_name, x.family_name, "", "student"])].map((l) => l.join(",")).join("\r\n") + "\r\n";
    const zip = (name, org, ids) => {
      const file = join(folder, name);
      writeFileSync(file, zipOf({
        "manifest.csv": "propertyName,value\r\noneroster.version,1.2\r\nfile.academicSessions,absent\r\nfile.classes,absent\r\nfile.enrollments,absent\r\n",
        "orgs.csv": `sourcedId,name,type\r\n${org},school\r\n`, "users.csv": users(ids),
      }));
      return file;
    };
    const ids = five.map((x) => x.id), slipped = zip("slipped.zip", `${known.school},Cedar Hill`, [ids.at(-1), ...ids.slice(0, -1)]);
    const theirs = zip("theirs.zip", "org-77,Another School", ids), foreign = zip("foreign.zip", `${known.school},Cedar Hill`, [elsewhere, ...ids.slice(1)]);
    for (const [language, viewport, screen] of [["en", LAPTOP, "laptop"], ["he", LAPTOP, "laptop"], ["ar", PHONE, "phone"]]) {
      const { page, context } = await open("admin@cedar", language, "/links/lists", viewport);
      const fits = async (what) => check(!(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth > 1)), `${language}, ${screen}: ${what} is not wider than the screen`);
      await page.locator("input[type=file]").setInputFiles(slipped);
      await page.locator(".lk-question").first().waitFor({ timeout: 30000 });
      if (language === "en") check((await page.locator(".lk-question").first().innerText()).includes("Was only one column sorted?"), "a slipped column of IDs is one question about the whole list, before each row");
      check((await page.locator(".lk-question").count()) === 6 && !(await page.locator("main .uav-btn--primary").count()), `${language}, ${screen}: five children with the ID of another are questions, and nothing can be saved`);
      await picture(page, `5f-slipped-${language}-${screen}`), await fits("a slipped list");
      await page.locator("input[type=file]").setInputFiles(theirs);
      await page.locator(".lk-question input").first().waitFor({ timeout: 30000 });
      await page.waitForFunction(() => document.querySelector("main").innerText.includes("Another School"));
      await picture(page, `5g-other-school-${language}-${screen}`), await fits("the question about the school");
      await page.locator("input[type=file]").setInputFiles(foreign);
      await page.locator(".ks-notice--bad").first().waitFor({ timeout: 30000 });
      await picture(page, `5h-foreign-ids-${language}-${screen}`), await fits("the refusal of another school's list");
      await context.close();
    }
  }

  // 3. Phone, Arabic: the start page, the description and Google and Microsoft.
  {
    const { page, context } = await open("admin@haifa", "ar", "/links", PHONE);
    check((await page.evaluate(() => document.documentElement.dir)) === "rtl", "Arabic from right to left");
    check(await page.getByText("قيد الإنشاء").first().isVisible(), "being built is said on the start page");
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
    await admin.page.goto(`${BASE}#/links`);
    const bergen = admin.page.getByRole("row", { name: /Bergen/ });
    await bergen.waitFor();
    check(await bergen.getByText("Switched off").isVisible(), "our admin sees at once which school may not use the interface");
    check((await admin.page.locator(".lk-redirect code").allInnerTexts()).filter((a) => a.endsWith("/back")).length === 2, "our admin sees the two addresses that he enters at Google and Microsoft");
    await picture(admin.page, "9b-start-admin-en");
    await admin.page.getByRole("button", { name: /Keys of Cedar Hill/ }).click();
    check(await admin.page.locator(".lk-school select").evaluate((s) => s.selectedOptions[0].text).then((n) => n.startsWith("Cedar Hill")), "from a row to the keys of that school");
    await admin.context.close();
    const plain = await open("admin@bergen", "en", "/links/keys");
    check(await plain.page.getByText(/the interface is not switched on for it/).isVisible(), "a school without the interface reads why");
    check(await plain.page.getByRole("button", { name: "New key" }).first().isDisabled(), "and it cannot make a key that would not work");
    await picture(plain.page, "9c-no-interface-en");
    await plain.context.close();
  }

  // 5. The walk of the show (step 10, what the school office sees): every page of the part as the office and as UAvatar's admin,
  //    in three languages, on a laptop, a large screen and a phone. Nothing wider than the screen, no text without its translation.
  if (!process.env.NO_WALK) {
    const SCREENS = { laptop: LAPTOP, large: { width: 1920, height: 1080 }, phone: PHONE };
    const WALK = { "admin@cedar": ["/links", "/links/keys", "/links/docs", "/links/lists", "/links/accounts"], "platform@uavatar": ["/links", "/links/keys", "/links/docs"], "admin@bergen": ["/links", "/links/keys", "/links/docs"] };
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
            await picture(page, `walk-${who.replace("@", "-")}-${language}-${screen}${path.replaceAll("/", "-")}`);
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
