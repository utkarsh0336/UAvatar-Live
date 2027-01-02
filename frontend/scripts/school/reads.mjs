/**
 * What keys.mjs does not see: what a screen reader gets, 400 % zoom, wider letters, text of 200 %, no colours, no movement.
 *
 *   node scripts/school/reads.mjs                          everything, English
 *   node scripts/school/reads.mjs read st --he             only this look, only these pages (door st te sm um fa more class), in Hebrew (--ar Arabic)
 *   node scripts/school/reads.mjs te2 sm2 um2              the pages behind them, which a main page or an old address leads to: only when they are asked for
 *   node scripts/school/reads.mjs write /te teacher@cedar  writes the page down as it is read aloud
 *
 * No screen reader is started: it goes by Chrome's own accessibility tree. So it says what a screen reader is given, not how one speaks it: that is for people to try
 * (docs/school/papers/ACCESSIBILITY.md).
 */
import { BASE, COMPUTER, PHONE, ZOOM, aClass, ask, axe, beside, calm, open, reading, start, visit } from "./a11y.mjs";

const args = process.argv.slice(2).filter((x) => !x.startsWith("--")), flag = (x) => process.argv.includes(`--${x}`);
const language = flag("he") ? "he" : flag("ar") ? "ar" : "en";
const needs = process.argv.slice(2).filter((a) => ["door", "st", "te", "sm", "um", "fa", "more", "class", "te2", "sm2", "um2"].includes(a)), lesson = (!needs.length || needs.includes("class")) && !process.argv.includes("write") ? await aClass() : undefined;
if (lesson) await ask("student3@haifa", "POST", `/classroom/sessions/${lesson.id}/enter`); // one is in the class, one stands before its door
/** Who, and which pages. A page of the class that runs brings its own person. */
const PAGES = {
  door: ["", ["/"]],
  st: ["student1@cedar", ["/st", "/st/quizzes", "/st/progress", "/st/things", "/st/settings"]],
  te: ["teacher@cedar", ["/te", "/te/setup", "/te/books", "/te/quizzes", "/te/students", "/te/reports", "/te/tips", "/te/avatar"]],
  sm: ["admin@cedar", ["/sm", "/sm/teachers", "/sm/students", "/sm/rooms", "/sm/books", "/sm/plan", "/sm/teacher", "/sm/reports", "/sm/privacy", "/sm/roles", "/sm/audit"]],
  um: ["platform@uavatar", ["/um", "/um/schools", "/um/plans", "/um/avatar", "/um/languages", "/um/ai", "/um/links", "/um/health", "/um/audit", "/um/books", "/um/users", "/um/help"]],
  fa: ["parent@cedar", ["/home/start", "/reports", "/safety/map", "/access"]],
  more: ["teacher@cedar", ["/people/mine", "/home/help", "/acceptance/guides", "/access", "/safety/notice"]],
  class: ["teacher@haifa", lesson ? [`/te/live?id=${lesson.id}`, `/classroom/screen/${lesson.id}`, ["student3@haifa", `/st/class/${lesson.id}`], ["student6@haifa", `/st/class/${lesson.id}`]] : []],
};
const DEEP = {
  te2: ["teacher@cedar", ["/classes", "/classroom", "/knowledge/material", "/learning", "/learning/bank", "/learning/papers", "/lessons", "/lessons/new", "/lessons/review", "/languages/lessons", "/reports/day", "/links/rooms", "/access/students", "/links/docs", "/home/teacher", "/professions", "/studio/new"]],
  sm2: ["admin@cedar", ["/masters", "/masters/excel", "/masters/timetable", "/people/accounts", "/people/start", "/licences/mine", "/links", "/links/accounts", "/links/keys", "/links/lists", "/links/source", "/links/moodle", "/oneroster", "/sm/here", "/safety", "/safety/keep", "/box", "/camera", "/camera/sheet", "/reports/school", "/reports/trustee"]],
  um2: ["platform@uavatar", ["/people/schools", "/licences", "/home/modules", "/home/show", "/home/look", "/acceptance", "/machines", "/studio", "/studio/queue", "/studio/consent-form", "/studio/film-form", "/languages", "/languages/parts", "/languages/simple", "/knowledge", "/lessons/review"]],
};
const LOOKS = {
  /** Colours: words 4.5:1 (large ones 3:1) and everything else of WCAG 2.2 A and AA that axe-core knows; fields, signs and what is chosen 3:1. Computer and phone. `--open`: also what axe could not decide. */
  colours: { options: {}, look: async (page) => {
    const look = async () => [...(await axe(page, { open: flag("open") })), ...(await page.evaluate(() => window.a11y.marks()))], computer = await look();
    await page.setViewportSize(PHONE);
    await page.waitForTimeout(300);
    const phone = (await look()).filter((x) => !computer.includes(x)).map((x) => `on a phone: ${x}`);
    await page.setViewportSize(COMPUTER);
    await page.waitForTimeout(200);
    return [...computer, ...phone];
  } },
  /** The same colours with "High contrast" and with "Simple mode" of the platform's own button for accessibility. */
  strong: { options: {}, look: async (page) => {
    const out = [];
    for (const mode of ["contrast", "simple"]) {
      await page.evaluate((m) => (document.documentElement.dataset[m] = ""), mode);
      await page.waitForTimeout(300);
      out.push(...[...(await axe(page)), ...(await page.evaluate(() => window.a11y.marks()))].map((x) => `${mode}: ${x}`));
      await page.evaluate((m) => delete document.documentElement.dataset[m], mode);
    }
    return out;
  } },
  /** Names, headings, parts of the page, languages. */
  read: { options: {}, look: async (page) => {
    const lines = await reading(page), out = [], names = new Map();
    for (const l of lines) {
      const m = /^\s*(button|link|switch|checkbox|radio|textbox|searchbox|combobox|slider|spinbutton|img|image|table|progressbar|meter|dialog)(?: "(.*?)")?(?= |$)/.exec(l);
      if (m && !m[2]) out.push(`without a name: ${l.trim()}`);
      const more = / \((.*)\)$/.exec(l)?.[1]; // what it says beside its name: of which row it is
      if (m?.[1] === "button" && m[2] && !/ (not )?(expanded|pressed)/.test(l) && !m[2].startsWith("Show date picker")) { // "Show date picker" is Chrome's own, inside a field that has a name
        const n = `${m[2]}${more ? ` (${more})` : ""}`;
        names.set(n, (names.get(n) ?? 0) + 1);
      }
    }
    for (const [n, x] of names) if (x > 1) out.push(`${x} buttons with the same name "${n}"`);
    return out.concat(await page.evaluate(() => {
      const out = [], shown = (e) => e.checkVisibility() && !e.closest("[aria-hidden=true]"), heads = [...document.querySelectorAll("h1, h2, h3, h4, h5, h6")].filter((e) => shown(e) && !e.closest("aside, .ks-header, .sf-tools")), LETTERS = { he: /[\u0590-\u05ff]/g, ar: /[\u0600-\u06ff]/g, en: /[a-z]/gi };
      const one = heads.filter((h) => h.tagName === "H1").length;
      if (one !== 1) out.push(`${one} headings of the first order`);
      heads.forEach((h, i) => { const n = +h.tagName[1], p = i ? +heads[i - 1].tagName[1] : 0; if (i && n > p + 1) out.push(`from heading ${p} to heading ${n}: "${h.textContent.slice(0, 40)}"`); });
      for (const part of document.querySelectorAll("nav")) if (shown(part) && !part.getAttribute("aria-label") && !part.getAttribute("aria-labelledby")) out.push("a menu without a name");
      if (!document.querySelector("main")) out.push("no main part");
      for (const t of document.querySelectorAll("table")) if (shown(t) && !t.querySelector("th")) out.push("a table without headings");
      const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let n = walk.nextNode(); n; n = walk.nextNode()) {
        const words = n.textContent, e = n.parentElement;
        if (!e || e.closest("script, style, svg") || !shown(e)) continue;
        const own = (e.closest("[lang]")?.lang ?? "").slice(0, 2), count = Object.entries(LETTERS).map(([l, r]) => [l, (words.match(r) ?? []).length]).sort((a, b) => b[1] - a[1])[0];
        if (count[1] >= 4 && count[0] !== own && !(count[0] === "en" && !/[a-z]{3,} [a-z]{2,}/i.test(words))) out.push(`"${words.trim().slice(0, 40)}" is read as ${own}, and it is ${count[0]}`);
      }
      return [...new Set(out)];
    }));
  } },
  /** 1280 px at 400 %: nothing is cut or beside the screen, and no bar takes a third of it. Then letters, words and lines as far apart as WCAG 1.4.12 says. */
  zoom: { options: { viewport: ZOOM }, look: async (page) => {
    const plain = await page.evaluate(() => window.a11y.narrow());
    await wide(page, true);
    const apart = (await page.evaluate(() => window.a11y.narrow())).filter((x) => !plain.includes(x)).map((x) => `with wider letters: ${x}`);
    await wide(page, false);
    return [...plain, ...apart];
  } },
  /** Text of 150 % and 200 % and nothing else larger, and the wider letters, on a computer. */
  large: { options: { viewport: COMPUTER }, look: async (page) => {
    await wide(page, true);
    const apart = (await page.evaluate(() => window.a11y.narrow())).map((x) => `with wider letters: ${x}`);
    await wide(page, false);
    const large = [];
    for (const size of ["150%", "200%"]) {
      await page.evaluate((s) => (document.documentElement.style.fontSize = s), size);
      await page.waitForTimeout(350);
      large.push(...(await page.evaluate(() => window.a11y.narrow())).map((x) => `text of ${size}: ${x}`));
    }
    await page.evaluate(() => (document.documentElement.style.fontSize = ""));
    await page.waitForTimeout(200);
    return [...apart, ...large];
  } },
  /** The high contrast of Windows: what is chosen is still to be told from what is not. */
  forced: { options: { forced: true }, look: (page) => page.evaluate(() => {
    const out = [], look = (e) => [e, ...e.querySelectorAll("*")].flatMap((x) => [null, "::before"].map((p) => { const s = getComputedStyle(x, p); return [s.backgroundColor, s.borderTopColor, s.borderTopWidth, s.outlineStyle, s.fontWeight, s.marginInlineStart].join(); })).join(" ") + e.querySelectorAll("svg").length;
    for (const a of ["aria-pressed", "aria-checked", "aria-selected", "aria-current"]) for (const on of document.querySelectorAll(`[${a}]:not([${a}=false])`)) {
      if (!on.checkVisibility()) continue;
      const off = [...(on.parentElement.parentElement ?? on.parentElement).querySelectorAll(on.tagName)].find((e) => e !== on && e.className === on.className && (!e.hasAttribute(a) || e.getAttribute(a) === "false") && e.checkVisibility());
      if (off && look(on) === look(off)) out.push(`chosen and not chosen look the same: ${a} "${on.textContent.trim().slice(0, 40)}"`);
    }
    return out;
  }) },
  /** `prefers-reduced-motion`: nothing of the page moves. The film of the teacher and the writing on the board are the lesson itself. */
  motion: { options: { motion: "reduce" }, look: async (page) => {
    await page.waitForTimeout(500);
    return page.evaluate(() => document.getAnimations().filter((a) => a.playState === "running" && a.effect.getComputedTiming().activeDuration > 5).map((a) => `moves: ${a.animationName ?? a.transitionProperty} at .${a.effect.target?.className}`));
  } },
};
const wide = (page, on) => page.evaluate((on) => {
  document.getElementById("a11y-wide")?.remove();
  if (on) document.head.append(Object.assign(document.createElement("style"), { id: "a11y-wide", textContent: "* { line-height: 1.5 !important; letter-spacing: 0.12em !important; word-spacing: 0.16em !important; } p { margin-block-end: 2em !important; }" }));
  return new Promise((r) => setTimeout(r, 250));
}, on);

const browser = await start();
let wrong = 0, pages = 0;
if (args[0] === "write") {
  const { page } = await open(browser, args[2] ?? "", args[1], { language });
  console.log((await reading(page)).join("\n"));
} else {
  const looks = Object.keys(LOOKS).filter((l) => !args.some((a) => LOOKS[a]) || args.includes(l)), all = { ...PAGES, ...DEEP }, who = Object.keys(all).filter((p) => (args.some((a) => all[a]) ? args.includes(p) : PAGES[p]));
  await beside(looks.flatMap((l) => who.map((w) => async () => {
    const [person, list] = all[w];
    let { page, context, bad } = await open(browser, person, list[0], { language, ...LOOKS[l].options });
    for (const [i, one] of list.entries()) {
      const path = typeof one === "string" ? one : one[1];
      if (typeof one !== "string") { await context.close(); ({ page, context, bad } = await open(browser, one[0], path, { language, ...LOOKS[l].options })); } else if (i) await visit(page, path);
      let out = [];
      for (let turn = 1; turn < 4; turn++) {
        const loads = page.loads;
        out = await LOOKS[l].look(page).then((x) => [...new Set([...x, ...bad.splice(0)])], (e) => { if (page.loads === loads && !page.loading && !/context was destroyed/.test(e.message)) throw e; return []; });
        await page.waitForTimeout(50);
        if (page.loads === loads && !page.loading && page.url().startsWith(BASE)) break;
        console.log(`   (${l} ${path}: the page was loaded anew in the middle, it is looked at once more)`);
        out = ["loaded anew three times while it was looked at"]; // never green without a look
        await page.reload().catch(() => undefined); // cut off by the next one: then the next turn sees that it still loads
        await calm(page);
      }
      pages++;
      wrong += out.length;
      if (out.length) console.log(`-- ${l} ${path.replace(/[\da-f-]{30,}/, ":id")}\n${out.map((x) => `   x ${x}`).join("\n")}`);
    }
    await context.close();
  })));
  console.log(`\n${pages} looks at pages, ${wrong} wrong (${looks.join(", ")}; ${language}, ${BASE})`);
}
await lesson?.end();
await browser.close();
process.exit(wrong ? 1 : 0);
