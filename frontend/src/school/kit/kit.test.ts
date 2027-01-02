/** node --test: the texts of every module are complete in every language, and pages use no word that has no key. */
import assert from "node:assert/strict";
import { readdirSync, readFileSync, existsSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import { LANGUAGES, inOneLine, text, type Language, type Texts } from "./texts-core.ts";

const here = import.meta.dirname, modules = join(here, "../modules");
const folders = [here, ...(existsSync(modules) ? readdirSync(modules).map((m) => join(modules, m)) : [])];
const read = (folder: string, code: string): Texts => (existsSync(join(folder, "texts", `${code}.json`)) ? JSON.parse(readFileSync(join(folder, "texts", `${code}.json`), "utf8")) : {});
const FORM = /\.(zero|one|two|few|many|other)$/;

test("every text is there in every language, with every form of a number", () => {
  for (const folder of folders) {
    const en = read(folder, "en"), name = folder === here ? "kit" : folder.split(/[\\/]/).pop()!;
    for (const key of Object.keys(en)) assert.ok(key.startsWith(`${name}.`) || (name === "kit" && key.startsWith("problem.")) || key.startsWith("problem."), `${name}: the key ${key} has to begin with "${name}."`);
    for (const { code } of LANGUAGES) {
      const own = read(folder, code);
      for (const key of Object.keys(en)) {
        const base = key.replace(FORM, "");
        const wanted = `${base}.other` in en ? new Intl.PluralRules(code).resolvedOptions().pluralCategories.map((c) => `${base}.${c}`) : [key];
        for (const w of wanted) assert.ok(own[w], `${name}/texts/${code}.json has no ${w}`);
        const places = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).filter((p) => p !== "n").sort().join();
        assert.equal(places(own[wanted[0]] ?? ""), places(en[key]), `${name}/texts/${code}.json: ${key} has other places in {…}`);
      }
    }
  }
});

test("numbers choose their form, and nothing is ever empty", () => {
  const all = Object.fromEntries(LANGUAGES.map((l) => [l.code, read(here, l.code)])) as Record<Language, Texts>;
  assert.equal(text(all, "en", "kit.entries", { n: 1 }), "1 entry");
  assert.equal(text(all, "he", "kit.entries", { n: 2 }), "שתי רשומות");
  assert.match(text(all, "ar", "kit.entries", { n: 3 }), /عناصر/);
  assert.equal(text(all, "ar", "no.such.key"), "no.such.key");
  assert.equal(text({ en: { a: "Hello {name}" }, he: {}, ar: {} }, "he", "a", { name: "Dana" }), "Hello Dana");
  assert.equal(text({ en: {}, he: { a: "המורה ה-AI" }, ar: {} }, "he", "a"), "המורה ה-\u2060AI", "no line breaks between the article and AI");
});

test("simple mode (module 8): simpler words where a module gives them, else the text itself", () => {
  const all = { en: { a: "Choose the class of the lesson", "a.simple": "Pick a class", b: "{n} files", "b.simple.one": "One file", "b.simple.other": "{n} files" }, he: { a: "בחרו כיתה" }, ar: {} } as Record<Language, Texts>;
  assert.equal(text(all, "en", "a", {}, true), "Pick a class");
  assert.equal(text(all, "en", "a"), "Choose the class of the lesson", "without simple mode nothing changes");
  assert.equal(text(all, "he", "a", {}, true), "Pick a class", "a simple text that is missing in a language comes in English, like every text");
  assert.equal(text(all, "en", "b", { n: 1 }, true), "One file");
  assert.equal(text(all, "en", "c", {}, true), "c");
});

test("no page names left or right: it has to work in both directions", () => {
  for (const folder of folders)
    for (const file of readdirSync(folder, { recursive: true }) as string[])
      if (file.endsWith(".css"))
        for (const [i, line] of readFileSync(join(folder, file), "utf8").split("\n").entries())
          assert.ok(!/(margin|padding|border)-(left|right)|text-align:\s*(left|right)|(^|[;{\s])(left|right):/.test(line) || line.includes('[dir="rtl"]'), `${file}:${i + 1} use inline-start and inline-end`);
});

// The newer parts (module 7). What they decide is in parts.ts; ui-more.tsx only shows it.
import { boardDir, bytes, checkFiles, keepMath, ltr, messages, nextTab, onlyHere, pageCount, pageNumbers, pageOf, scale, share } from "./parts.ts";

test("a time on his board stands at the side of the Hebrew or Arabic words over it; arithmetic stays left to right", () => {
  const he = ["\u05de\u05ea\u05de\u05d8\u05d9\u05e7\u05d4", "08:15"];
  assert.deepEqual(he.map((l) => boardDir(l, he)), ["auto", "rtl"]);
  for (const all of [["Maths", "08:15"], [he[0], "15 : 3 = 5"], [he[0], "3x = 15"], ["08:15"]]) assert.deepEqual(all.map((l) => boardDir(l, all)), all.map(() => "auto"), all.join());
  assert.match(readFileSync(join(here, "simple.tsx"), "utf8"), /dir=\{boardDir\(l, said\)\}/);
});

test("the page knows when a phone cannot open its address", () => {
  for (const host of ["127.0.0.1", "localhost", "uav.localhost", "[::1]"]) assert.ok(onlyHere(host), host);
  for (const host of ["192.168.1.20", "10.0.0.4", "school.example", "127.example.org", "localhost.example"]) assert.ok(!onlyHere(host), host);
});

test("Formula and ltr(): mathematics stays left to right inside Hebrew and Arabic", () => {
  assert.equal(ltr("2x + 3 = 11"), "\u20662x + 3 = 11\u2069");
  assert.match(readFileSync(join(here, "ui-more.tsx"), "utf8"), /<bdi dir="ltr" className="ks-formula">/);
});

test("keepMath(): an equation inside a Hebrew or Arabic sentence stays whole, the sentence keeps its full stop and its brackets", () => {
  const L = "\u2066", R = "\u2069";
  const keep = (text: string) => keepMath(text).replace(/\u00a0/g, " ");
  assert.equal(keepMath("פתרו x = 4"), `פתרו ${L}x\u00a0=\u00a04${R}`, "spaces that do not break: a formula never stands on two lines");
  assert.equal(keep("حلّ المعادلة 2x + 3 = 11 من فضلك."), `حلّ المعادلة ${L}2x + 3 = 11${R} من فضلك.`);
  assert.equal(keep("שטח העיגול הוא A = πr², ולכן A ≈ 28.3."), `שטח העיגול הוא ${L}A = πr²${R}, ולכן ${L}A ≈ 28.3${R}.`);
  assert.equal(keep("(ראו x = 2)"), `(ראו ${L}x = 2${R})`);
  assert.equal(keep("פתרו (a + b)² = 9"), `פתרו ${L}(a + b)² = 9${R}`);
  assert.equal(keep("(x = 2 כאן)"), `(${L}x = 2${R} כאן)`);
  assert.equal(keep("כש-r = 3 ס״מ"), `כש-${L}r = 3${R} ס״מ`, "the hyphen of a Hebrew prefix is no minus");
  assert.equal(keep("הטמפרטורה -5° בלילה"), `הטמפרטורה ${L}-5°${R} בלילה`);
  assert.equal(keep("الناتج 12 − 5 = 7، صحيح"), `الناتج ${L}12 − 5 = 7${R}، صحيح`, "numbers alone would be read from right to left");
  assert.equal(keep("(ראו למטה)"), "(ראו למטה)", "a bracket alone belongs to the sentence");
  assert.equal(keep("Solve 2x + 3 = 11."), "Solve 2x + 3 = 11.", "English stays as it is");
});

test("keepMath(): a colon or a full stop between two pieces of mathematics belongs to the sentence; a ratio, a time and English words stay whole", () => {
  const L = "\u2066", R = "\u2069";
  const keep = (text: string) => keepMath(text).replace(/\u00a0/g, " ");
  assert.equal(keep("נחלק את שני האגפים ב-2: x = 4."), `נחלק את שני האגפים ב-${L}2${R}: ${L}x = 4${R}.`, "we divide by 2, and then x = 4");
  assert.equal(keep("نقسم الطرفين على 3: x = 5."), `نقسم الطرفين على ${L}3${R}: ${L}x = 5${R}.`);
  assert.equal(keep("نضرب الطرفين في −2: -x = 4."), `نضرب الطرفين في ${L}−2${R}: ${L}-x = 4${R}.`);
  assert.equal(keep("לשורות אין אותו פתרון. 2x + 3 = 11: x = 4. 2x = 9: x = 9/2."), `לשורות אין אותו פתרון. ${L}2x + 3 = 11${R}: ${L}x = 4${R}. ${L}2x = 9${R}: ${L}x = 9/2${R}.`);
  assert.equal(keep("(נחלק ב-2: x = 4)"), `(נחלק ב-${L}2${R}: ${L}x = 4${R})`);
  for (const whole of ["3 : 5", "12:30", "2.5", "f(x) = 2x, x = 4", "Prealgebra 2e: Whole numbers", "Hello. I am Eitan"]) assert.equal(keep(`הנה ${whole} כאן`), `הנה ${L}${whole}${R} כאן`, whole);
});

test("keepMath(): 100,000 signs, also the worst ones, in less than 50 ms; a longer text comes back as it is", () => {
  const fill = (head: string, sign: string, tail = "") => head + sign.repeat(Math.floor((100_000 - head.length - tail.length) / sign.length)) + tail;
  const worst = [fill("א x", ")"), fill("א ", "(", "x"), fill("א x", "."), fill("א x", " ", "y"), fill("א x", "]"), fill("", "א 1 = 2, "), fill("א ", "2x = 4: "), fill("א x", ":"), fill("א ", "ab: abc. ")];
  keepMath(worst[0]); // the first call also builds the patterns
  for (const text of worst) {
    let out = "", took = Infinity;
    for (let n = 0; n < 15 && took >= 50; n++) { // the fastest of fifteen counts: other programs on this PC must not make it red, a slow pattern is slow every time
      const start = performance.now();
      out = keepMath(text);
      took = Math.min(took, performance.now() - start);
    }
    assert.ok(took < 50, `${took.toFixed(1)} ms for ${JSON.stringify(text.slice(0, 6))}…`);
    assert.equal(out.replace(/[\u2066\u2069]/g, "").replace(/\u00a0/g, " "), text, "nothing but the marks and the spaces that do not break");
  }
  const long = "א x" + ")".repeat(100_000);
  assert.equal(keepMath(long), long);
});

test("Tabs: the arrows follow the eye in both directions, and go round", () => {
  assert.equal(nextTab(0, "ArrowRight", 3, false), 1);
  assert.equal(nextTab(0, "ArrowLeft", 3, false), 2);
  assert.equal(nextTab(0, "ArrowLeft", 3, true), 1, "from right to left, the arrow to the left is the next tab");
  assert.equal(nextTab(0, "ArrowRight", 3, true), 2);
  assert.equal(nextTab(1, "Home", 3, true), 0);
  assert.equal(nextTab(1, "End", 3, false), 2);
  assert.equal(nextTab(1, "Enter", 3, false), undefined, "other keys do what they always do");
});

test("FileDrop: what does not fit is named, the rest goes on", () => {
  const f = (name: string, size = 10, type = "") => ({ name, size, type });
  const rules = { accept: [".pdf", ".docx", "image/*"], max: 2, maxBytes: 1000 };
  const { ok, faults } = checkFiles([f("Chapter.PDF"), f("photo.jpg", 10, "image/jpeg"), f("run.exe"), f("big.pdf", 5000)], rules);
  assert.deepEqual(ok.map((x) => x.name), ["Chapter.PDF", "photo.jpg"]);
  assert.deepEqual(faults, [{ name: "run.exe", why: "kind" }, { name: "big.pdf", why: "size" }]);
  const many = checkFiles([f("a.pdf"), f("b.pdf"), f("c.pdf")], rules);
  assert.equal(many.ok.length, 0, "too many: nothing goes, so that nobody wonders which went");
  assert.deepEqual(many.faults, [{ name: "", why: "many" }]);
  const heavy = checkFiles([f("a.pdf", 600), f("b.pdf", 600)], { ...rules, maxTotal: 1000 });
  assert.deepEqual([heavy.ok.length, heavy.faults], [0, [{ name: "", why: "total" }]], "too large together: nothing goes");
  assert.equal(checkFiles([f("anything.xyz")], {}).ok.length, 1, "without rules every file may go");
  assert.equal(bytes(1_572_864), "1.5\u00a0MB", "1 MB = 1024 × 1024 bytes, as in the service; a space that does not break");
  assert.equal(bytes(30 * 1024 * 1024), "30\u00a0MB");
  assert.equal(bytes(69, "en"), "69\u00a0bytes", "small files in bytes");
  assert.equal(bytes(1, "en"), "1\u00a0byte");
  assert.equal(bytes(69, "he"), "69\u00a0בתים");
  assert.equal(bytes(2048, "he"), "2\u00a0kB");
  assert.match(bytes(69, "ar"), /^(69|٦٩)\u00a0بايت$/);
  assert.match(bytes(25 * 1024 * 1024, "ar"), /^(25|٢٥)\u00a0م\.ب$/, "in the digits and short letters of the language");
  assert.match(bytes(2048, "ar"), /\u00a0ك\.ب$/);
});

test("Progress: always between nothing and all", () => {
  assert.equal(share(3, 4), 0.75);
  assert.equal(share(7, 4), 1);
  assert.equal(share(-1), 0);
  assert.equal(share(1, 0), 0);
  assert.equal(share(Number.NaN), 0);
});

test("Pager: long lists in pages", () => {
  assert.equal(pageCount(0, 10), 1);
  assert.equal(pageCount(21, 10), 3);
  assert.deepEqual(pageOf([1, 2, 3, 4, 5], 2, 2), [3, 4]);
  assert.deepEqual(pageNumbers(1, 1), [1]);
  assert.deepEqual(pageNumbers(1, 5), [1, 2, "…", 5]);
  assert.deepEqual(pageNumbers(4, 5), [1, 2, 3, 4, 5]);
  assert.deepEqual(pageNumbers(10, 20), [1, "…", 9, 10, 11, "…", 20]);
  assert.deepEqual(pageNumbers(20, 20), [1, "…", 19, 20]);
});

test("BarChart: a round end of the scale a little above the largest value", () => {
  assert.deepEqual(scale([3, 7, 41]), { end: 50, ticks: [0, 10, 20, 30, 40, 50] });
  assert.deepEqual(scale([0.3]), { end: 0.3, ticks: [0, 0.1, 0.2, 0.3] });
  assert.deepEqual(scale([]), { end: 1, ticks: [0, 1] });
  assert.deepEqual(scale([100]), { end: 100, ticks: [0, 20, 40, 60, 80, 100] });
  for (const values of [[1], [9], [12], [99], [1234], [0.07]]) {
    const { end, ticks } = scale(values);
    assert.ok(end >= Math.max(...values) && end < Math.max(...values) * 2.6 && ticks.length >= 3 && ticks.length <= 6, `${values}: ${end} ${ticks}`);
  }
});

test("Messages after saving go by themselves, a mistake stays longer", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const told = messages(5000);
  let changes = 0;
  told.listen(() => changes++);
  told.tell("Saved.");
  told.tell("It did not work.", "bad");
  assert.deepEqual(told.now().map((m) => m.kind), ["good", "bad"]);
  t.mock.timers.tick(5000);
  assert.deepEqual(told.now().map((m) => m.text), ["It did not work."]);
  t.mock.timers.tick(5000);
  assert.deepEqual(told.now(), []);
  for (const n of [1, 2, 3, 4]) told.tell(`${n}`);
  assert.deepEqual(told.now().map((m) => m.text), ["2", "3", "4"], "at most three at a time");
  told.close(told.now()[0].id);
  assert.equal(told.now().length, 2);
  assert.ok(changes >= 8);
});

test("More time (module 8): a message stays as much longer as the person chose, or until it is closed", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const double = messages(5000, () => 2);
  double.tell("Saved.");
  t.mock.timers.tick(9999);
  assert.equal(double.now().length, 1);
  t.mock.timers.tick(1);
  assert.deepEqual(double.now(), []);
  const open = messages(5000, () => null);
  open.tell("Saved.");
  t.mock.timers.tick(10 ** 7);
  assert.equal(open.now().length, 1, "no time limit: it waits for the close button");
  open.tell("Saved.");
  open.tell("It did not work.", "bad");
  open.tell("Saved.");
  assert.deepEqual(open.now().map((m) => m.text), ["It did not work.", "Saved."], "the same message never stands there twice, the newest is the last");
  open.close(open.now()[0].id);
  open.close(open.now()[0].id);
  assert.deepEqual(open.now(), []);
});

test("every part of the kit is used on a page, so that everybody sees how", () => {
  const ui = readFileSync(join(here, "ui.tsx"), "utf8");
  const parts = [...ui.matchAll(/export function (\w+)/g), ...ui.matchAll(/export \{([^}]+)\} from "\.\/ui-more"/g)]
    .flatMap((m) => m[1].split(","))
    .map((p) => p.trim())
    .filter((p) => p && !p.startsWith("type ") && p !== "Messages" && p !== "tell");
  const pages = folders.slice(1).flatMap((f) => (existsSync(join(f, "pages.tsx")) ? [readFileSync(join(f, "pages.tsx"), "utf8")] : [])).join("\n");
  for (const part of parts) assert.match(pages, new RegExp(`<${part}[\\s>]`), `${part} is used on no page: show it on the page of the module languages`);
  assert.match(pages, /tell\(/, "the message after saving");
  assert.match(readFileSync(join(here, "App.tsx"), "utf8"), /<Messages \/>/, "the app has one place for the messages");
});

test("one page shows every part of the kit with every state: /languages/parts", () => {
  const ui = readFileSync(join(here, "ui.tsx"), "utf8");
  const parts = [...ui.matchAll(/export function (\w+)/g), ...ui.matchAll(/export \{([^}]+)\} from "\.\/ui-more"/g), ...ui.matchAll(/export \{ (\w+) \}/g)]
    .flatMap((m) => m[1].split(","))
    .map((p) => p.trim())
    .filter((p) => p && !p.startsWith("type ") && p !== "Messages" && p !== "tell");
  const gallery = readFileSync(join(here, "../modules/languages/parts.tsx"), "utf8");
  for (const part of parts) assert.match(gallery, new RegExp(`<${part}[\\s>]`), `${part} is missing on /languages/parts`);
  for (const call of ["tell(", "keepMath(", "disabled", "error="]) assert.ok(gallery.includes(call), call);
});

test("one page shows every part of the simple look: /languages/simple", () => {
  const parts = [...readFileSync(join(here, "simple.tsx"), "utf8").matchAll(/export (?:function|const) ([A-Z]\w+)/g)].map((m) => m[1]).filter((p) => p !== "SUBJECTS" && p !== "Go"); // Go: the arrow inside Line and Need
  const gallery = readFileSync(join(here, "../modules/languages/Simple.tsx"), "utf8");
  for (const part of parts) assert.match(gallery, new RegExp(`<${part}[\\s>]`), `${part} is missing on /languages/simple`);
});

test("the letters for Hebrew and Arabic are in the project, with their licence", () => {
  const css = readFileSync(join(here, "kit.css"), "utf8");
  for (const font of ["rubik-hebrew-v1.woff2", "rubik-arabic-v1.woff2"]) {
    assert.ok(existsSync(join(here, "fonts", font)), font);
    assert.match(css, new RegExp(`url\\("\\./fonts/${font.replace(".", "\\.")}"\\)`));
  }
  assert.match(readFileSync(join(here, "fonts/OFL.txt"), "utf8"), /SIL Open Font License, Version 1\.1/);
  assert.doesNotMatch(css, /https?:\/\//, "nothing from the internet: the show runs offline");
  assert.match(css, /--uav-font: "Cal Sans UI", "UAV Hebrew", "UAV Arabic"/);
});

test("the colours of each role are strong enough: words 4.5:1; the edge of a field, a sign, the chosen one and the ring of the keyboard 3:1 (WCAG 2.2, 1.4.3 and 1.4.11)", () => {
  const theme = readFileSync(join(here, "../../theme.css"), "utf8"), css = readFileSync(join(here, "simple.css"), "utf8");
  const values = (block = "") => Object.fromEntries([...block.matchAll(/(--[\w-]+):\s*(#[0-9a-f]{6}|#[0-9a-f]{3})\b/gi)].map((m) => [m[1], m[2].length === 4 ? `#${[...m[2].slice(1)].map((c) => c + c).join("")}` : m[2]]));
  const block = (start: string) => (assert.ok(css.includes(start), start), css.split(start)[1].split("}")[0]);
  const light = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)).reduce((n, v, i) => n + v * [0.2126, 0.7152, 0.0722][i], 0);
  const contrast = (a: string, b: string) => { const [x, y] = [light(a), light(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const all = { ...values(theme.split("@media")[0]), ...values(block("html[data-mod] { --sf-tint")), ...values(block("html[data-mod]:not([data-contrast]) {")) }, ground = /\.sf-views \{[^}]*background: (#\w{6})/.exec(css)![1];
  for (const role of ["um", "sm", "te", "st"]) {
    const c: Record<string, string> = { ...all, ...(role === "um" ? {} : values(block(`html[data-mod="${role}"]:not([data-contrast]) {`))), white: "#ffffff", dark: "#17141f", ground };
    const strong = (least: number, front: string, ...behind: string[]) => behind.forEach((b) => {
      assert.ok(c[front] && c[b], `${role}: no value for ${front} or ${b}`);
      assert.ok(contrast(c[front], c[b]) >= least, `${role}: ${front} on ${b} is ${contrast(c[front], c[b]).toFixed(2)}:1 and not ${least}:1`);
    });
    for (const words of ["--uav-ink", "--uav-ink-2", "--uav-muted", "--uav-violet-800", "--uav-violet-700"]) strong(4.5, words, "--uav-surface", "--uav-bg", "--uav-violet-50");
    for (const words of ["--uav-ink-2", "--uav-violet-800"]) strong(4.5, words, "ground");
    for (const button of ["--uav-violet-700", "--uav-violet-800", "--uav-danger"]) strong(4.5, "white", button);
    for (const kind of ["good", "warn", "bad"]) strong(4.5, `--sf-${kind}`, "--uav-surface", "--uav-bg", `--sf-${kind}-bg`);
    strong(4.5, "dark", "--sf-yellow");
    strong(3, "--sf-field", "--uav-surface", "--uav-bg");
    strong(3, "--uav-violet-600", "--uav-surface", "--uav-bg", "ground"); // the ring of the keyboard
    strong(3, "--uav-violet-700", "ground"); // the line around the chosen one
  }
});

import { allowed, inMenu } from "./parts.ts";
test("the menu: a page can be open to everybody and still not be offered to a student", () => {
  const demo = { roles: ["student", "teacher"], open: true, menu: { not: ["student"] } };
  assert.equal(allowed(demo, { roles: ["student"] }), true, "by address it stays open");
  assert.equal(inMenu(demo, { roles: ["student"] }), false);
  assert.equal(inMenu(demo, { roles: ["teacher"] }), true);
  assert.equal(inMenu({ roles: ["teacher"], menu: {} }, { roles: ["student"] }), false);
  assert.equal(inMenu({ roles: ["teacher"] }, { roles: ["teacher"] }), false, "no place in the menu");
});
test("open pages: a visitor who is not signed in sees only them, a signed-in person sees them and his own", () => {
  const closed = { roles: ["teacher"] }, open = { roles: ["teacher"], open: true };
  assert.equal(allowed(closed), false);
  assert.equal(allowed(open), true);
  assert.equal(allowed(closed, { roles: ["student"] }), false);
  assert.equal(allowed(closed, { roles: ["teacher"] }), true);
  assert.equal(allowed(open, { roles: ["guardian"] }), true);
});
test("every place in a menu has its name and a short one for a phone: UMaster can take others away, so each of them can stand at the bottom", () => {
  const menu = readFileSync(join(here, "menu.ts"), "utf8").split("export const MENU")[1].split("\n};")[0], en = read(here, "en");
  let mod = "", places = 0;
  for (const line of menu.split("\n")) {
    mod = /^ {2}(\w+): \[/.exec(line)?.[1] ?? mod;
    const key = /key: "(\w+)"/.exec(line)?.[1];
    if (!key) continue;
    places++;
    for (const name of [`kit.tab.${mod}.${key}`, `kit.tab.${mod}.${key}.short`]) assert.ok(en[name], `kit/texts/en.json has no ${name}`);
  }
  assert.ok(places > 30, "the menus were not found");
});

test("nothing is said by colour alone: each kind of pill has a sign of its own, and no pill stands without a word", () => {
  const sign = /const SIGN\b[^=]*= \{([^}]*)\}/.exec(readFileSync(join(here, "ui.tsx"), "utf8"))![1];
  const signs = [...sign.matchAll(/(\w+): "(\w+)"/g)];
  assert.deepEqual(signs.map((m) => m[1]).sort(), ["bad", "good", "info", "warning"]);
  assert.equal(new Set(signs.map((m) => m[2])).size, 4, "four kinds, four signs");
  let pills = 0;
  for (const folder of folders) for (const file of readdirSync(folder).filter((f) => f.endsWith(".tsx"))) {
    const code = readFileSync(join(folder, file), "utf8");
    pills += code.match(/<Pill\b/g)?.length ?? 0;
    assert.ok(!/<Pill\b[^<]*(\/>|><\/Pill>)/.test(code.replace(/=>/g, "")), `${file}: a pill without a word`);
  }
  assert.ok(pills > 50, `${pills} pills read`);
});

test("thirty hands at once: one load at a time, one more for all that came meanwhile, and a load that broke does not end it", async () => {
  const code = readFileSync(join(here, "api.ts"), "utf8").replaceAll("\r", "").split("export function oneByOne")[1].split("\n}\n")[0];
  const oneByOne = new Function(`return function oneByOne${code.replace("(load: () => Promise<unknown>): () => void", "(load)")}\n}`)() as (load: () => Promise<unknown>) => () => void;
  let loads = 0, now = 0, most = 0, end = () => {};
  const load = oneByOne(() => (loads++, (most = Math.max(most, ++now)), new Promise((_, broke) => (end = () => (now--, broke(new Error("no line")))))));
  for (let hand = 0; hand < 30; hand++) load();
  assert.equal(loads, 1);
  end();
  await new Promise(setImmediate);
  assert.equal(loads, 2, "the last hand is in it too");
  end();
  await new Promise(setImmediate);
  load();
  assert.deepEqual([loads, most], [3, 1]);
  for (const page of ["te/Live.tsx", "classroom/pages.tsx"]) assert.doesNotMatch(readFileSync(join(modules, page), "utf8"), /const load(People|Questions|Answers) = (?!useMemo\(\(\) => oneByOne)/, `${page}: a list that is loaded with every hand`);
});

test("a line of several parts runs as the page does, and each part in its own direction", () => {
  assert.equal(inOneLine("ltr", ["\u05e2\u05d1\u05e8\u05d9\u05ea", "", "2 minutes"], ", "), "\u200e\u2068\u05e2\u05d1\u05e8\u05d9\u05ea\u2069, \u20682 minutes\u2069", "Hebrew first on an English page: the browser takes the first letter for the direction of the whole line");
  assert.equal(inOneLine("rtl", ["Haifa", "\u05de\u05d5\u05e8\u05d4"]), "\u200f\u2068Haifa\u2069 \u00b7 \u2068\u05de\u05d5\u05e8\u05d4\u2069");
  assert.equal(inOneLine("rtl", ["", undefined, false]), "");
});
