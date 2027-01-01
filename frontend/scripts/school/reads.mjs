/**
 * What keys.mjs does not see: what a screen reader gets, 400 % zoom, wider letters, text of 200 %, no colours, no movement.
 *
 *   node scripts/school/reads.mjs                          everything, English
 *   node scripts/school/reads.mjs read st --he             only this look, only these pages (st te sm um door), in Hebrew (--ar Arabic)
 *   node scripts/school/reads.mjs write /te teacher@cedar  writes the page down as it is read aloud
 *
 * No screen reader is started: it goes by Chrome's own accessibility tree. So it says what a screen reader is given, not how one speaks it: that is for people to try
 * (docs/school/papers/ACCESSIBILITY.md).
 */
import { BASE, COMPUTER, ZOOM, open, reading, start, visit } from "./a11y.mjs";

const args = process.argv.slice(2).filter((x) => !x.startsWith("--")), flag = (x) => process.argv.includes(`--${x}`);
const language = flag("he") ? "he" : flag("ar") ? "ar" : "en";
const PAGES = {
  door: ["", ["/"]],
  st: ["student1@cedar", ["/st", "/st/quizzes", "/st/progress", "/st/things", "/st/settings"]],
  te: ["teacher@cedar", ["/te", "/te/setup", "/te/books", "/te/quizzes", "/te/students", "/te/reports", "/te/tips", "/te/avatar"]],
  sm: ["admin@cedar", ["/sm", "/sm/teachers", "/sm/students", "/sm/rooms", "/sm/books", "/sm/plan", "/sm/teacher", "/sm/reports", "/sm/privacy", "/sm/roles", "/sm/audit"]],
  um: ["platform@uavatar", ["/um", "/um/schools", "/um/plans", "/um/avatar", "/um/languages", "/um/ai", "/um/links", "/um/health", "/um/audit", "/um/books", "/um/users", "/um/help"]],
};
const LOOKS = {
  /** Names, headings, parts of the page, languages. */
  read: { options: {}, look: async (page) => {
    const lines = await reading(page), out = [], names = new Map();
    for (const l of lines) {
      const m = /^\s*(button|link|switch|checkbox|radio|textbox|searchbox|combobox|slider|spinbutton|img|image|table|progressbar|meter|dialog)(?: "(.*?)")?(?= |$)/.exec(l);
      if (m && !m[2]) out.push(`without a name: ${l.trim()}`);
      if (m?.[1] === "button" && m[2] && !/ (not )?(expanded|pressed)/.test(l)) names.set(m[2], (names.get(m[2]) ?? 0) + 1);
    }
    for (const [n, x] of names) if (x > 1) out.push(`${x} buttons with the same name "${n}"`);
    return out.concat(await page.evaluate(() => {
      const out = [], shown = (e) => e.checkVisibility() && !e.closest("[aria-hidden=true]"), heads = [...document.querySelectorAll("h1, h2, h3, h4, h5, h6")].filter((e) => shown(e) && !e.closest("aside, header, .sf-tools")), LETTERS = { he: /[\u0590-\u05ff]/g, ar: /[\u0600-\u06ff]/g, en: /[a-z]/gi };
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
  /** Text of 200 % and nothing else larger, and the wider letters, on a computer. */
  large: { options: { viewport: COMPUTER }, look: async (page) => {
    await wide(page, true);
    const apart = (await page.evaluate(() => window.a11y.narrow())).map((x) => `with wider letters: ${x}`);
    await wide(page, false);
    await page.evaluate(() => (document.documentElement.style.fontSize = "200%"));
    await page.waitForTimeout(250);
    const large = (await page.evaluate(() => window.a11y.narrow())).map((x) => `text of 200 %: ${x}`);
    await page.evaluate(() => (document.documentElement.style.fontSize = ""));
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
  const looks = Object.keys(LOOKS).filter((l) => !args.some((a) => LOOKS[a]) || args.includes(l)), who = Object.keys(PAGES).filter((p) => !args.some((a) => PAGES[a]) || args.includes(p));
  for (const l of looks) for (const w of who) {
    const [person, list] = PAGES[w], { page, context, bad } = await open(browser, person, list[0], { language, ...LOOKS[l].options });
    for (const [i, path] of list.entries()) {
      if (i) await visit(page, path);
      const out = [...new Set([...(await LOOKS[l].look(page)), ...bad.splice(0)])];
      pages++;
      wrong += out.length;
      if (out.length) console.log(`-- ${l} ${path}\n${out.map((x) => `   x ${x}`).join("\n")}`);
    }
    await context.close();
  }
  console.log(`\n${pages} looks at pages, ${wrong} wrong (${looks.join(", ")}; ${language}, ${BASE})`);
}
await browser.close();
process.exit(wrong ? 1 : 0);
