// Walks through the whole website like a visitor: every link and menu, the questions, Back and Forward, the keyboard, eight widths, contrast, pictures.
// Calls: verify-flow.mjs. Sofia: verify-sofia*.mjs. The custom module: verify-studio.mjs.
// Usage: node scripts/verify-site.mjs [outDir]    (npm run dev or npm run preview must be running on BASE_URL; BROWSER=msedge for Edge)
import { chromium } from "playwright-core";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:5173/?session=preview";
const OUT = process.argv[2] && resolve(process.argv[2]);
if (OUT) mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true });
let failed = 0, count = 0;

async function visitor(name, options, run) {
  const ctx = await browser.newContext(options), page = await ctx.newPage(), errors = [];
  // The real site asks for an access code before a call. These tests are about the pages, so here no code is needed.
  await page.route("**/api/access", (r) => r.fulfill({ json: { required: false, ok: true, video_replies: false, live_video: false, calls_available: true } }));
  page.setDefaultTimeout(12000);
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("response", (r) => r.status() >= 400 && !/\/api\/|\/local-media\//.test(r.url()) && errors.push(`${r.status()} ${r.url()}`)); // without a server there is no /api and no private picture
  await page.route("**/faces/*", (r) => r.abort());
  const check = (what, ok, detail = "") => {
    count++;
    if (!ok) failed++;
    console.log(`${ok ? "PASS" : "FAIL"}  [${name}] ${what}${detail ? `  (${detail})` : ""}`);
  };
  const quiet = (ms = 300) => page.waitForTimeout(ms);
  /** Does the page scroll to this part, and stop with its beginning just below the header? */
  const at = (id) =>
    page
      .waitForFunction((id) => {
        const y = scrollY, stands = window.__y === y, top = document.getElementById(id).getBoundingClientRect().top, end = y + innerHeight >= document.documentElement.scrollHeight - 4;
        window.__y = y;
        return stands && ((top > -140 && top < 180) || (end && top < innerHeight));
      }, id, { timeout: 5000, polling: 120 })
      .then(() => true, () => false);
  const first = () => page.getByRole("heading", { name: /Talk live with/ }).waitFor().then(() => true, () => false);
  const heading = (text) => page.getByRole("heading", { name: text }).waitFor().then(() => true, () => false);
  try {
    await page.goto(BASE);
    await first();
    await run({ ctx, page, check, quiet, at, first, heading });
  } catch (e) {
    check("went to the end", false, String(e).split("\n")[0]);
  }
  check("no errors", errors.length === 0, errors.slice(0, 3).join(" | "));
  await ctx.close();
}

const links = () =>
  visitor("links", { viewport: { width: 1440, height: 900 } }, async ({ page, check, quiet, at, first, heading }) => {
    const bar = page.locator(".hm-header .hm-nav");
    for (const [label, id] of [["Modules", "modules"], ["How it works", "how"], ["Use cases", "use-cases"], ["FAQ", "faq"]]) {
      await bar.getByRole("link", { name: label, exact: true }).click();
      check(`header: ${label}`, await at(id));
    }
    for (const [menu, title, id] of [["Avatars", "Sofia", "avatars"], ["Avatars", "Nancy", "calls"], ["Avatars", "Noa and Eitan", "avatars"], ["Features", "What a talk can do", "features"], ["Features", "Speed", "speed"], ["Features", "Example talks", "how"]]) {
      await bar.getByRole("button", { name: menu }).click();
      await bar.locator(".hm-menu__item", { hasText: title }).first().click();
      check(`header: ${menu}, ${title}`, await at(id));
    }
    const cards = await page.locator("#modules .hm-module").evaluateAll((l) => l.map((c) => [c.querySelector("h3").textContent, c.querySelector("img, [role=img]")?.getAttribute("alt") ?? c.querySelector("[role=img]")?.getAttribute("aria-label") ?? "", /AI avatar/.test(c.textContent)]));
    check("three modules: Sales with Nancy, Education with Eitan, Training with Jarvis", cards.length === 3 && [["Sales", "Nancy"], ["Education", "Eitan"], ["Training", "Jarvis"]].every(([t, who], i) => cards[i][0] === t && cards[i][1].startsWith(who) && cards[i][2]), JSON.stringify(cards));
    await page.locator('[data-module="sales"]').getByRole("button", { name: "Talk to Nancy" }).click();
    check("module Sales: the call with Nancy", await heading("Check your microphone"));
    await page.goBack();
    await first();
    await page.locator('[data-module="training"]').getByRole("button", { name: "See all avatars" }).click();
    check("module Training: without public calls it leads to all avatars", await heading(/who would you like/i));
    await page.goBack();
    await first();
    const school = page.locator('[data-module="education"]').getByRole("link", { name: /Education Module/ });
    check("module Education: the sign-in of the education module", /school\.html$/.test((await school.getAttribute("href").catch(() => "")) ?? ""));
    await page.locator(".hm-header .hm-logo").click();
    check("the logo leads to the beginning", await page.waitForFunction(() => scrollY < 2, null, { timeout: 5000 }).then(() => true, () => false));
    for (const [name, id] of [["See example talks", "how"], ["How a call works", "calls"], ["See the use cases", "use-cases"], ["Read the answers", "faq"], ["How a talk works", "how"]]) {
      const link = page.getByRole("link", { name }).first();
      if (!(await link.count())) { check(`link "${name}"`, false, "not found"); continue; }
      const to = (await link.getAttribute("href")).slice(1);
      await link.click();
      check(`link "${name}"`, to === id && (await at(id)), `#${to}`);
    }
    const foot = page.locator(".hm-foot");
    for (const link of await foot.locator('a[href^="#"]').all()) {
      const id = (await link.getAttribute("href")).slice(1), name = await link.innerText();
      await link.click();
      check(`footer: ${name}`, await at(id), `#${id}`);
    }
    check("Privacy opens its answer", await page.locator("#faq-privacy").evaluate((e) => (e.closest("details") ?? e.querySelector("details") ?? e).open === true));
    const credits = await page.request.get(new URL(await foot.getByRole("link", { name: "Credits and licences" }).getAttribute("href"), BASE).href);
    check("footer: Credits and licences", credits.ok() && /CC BY 4\.0/.test(await credits.text()));
    await foot.getByRole("button", { name: "Avatar page" }).click();
    check("footer: Avatar page", await heading(/who would you like/i));
    await page.goBack();
    await first();
    await foot.getByRole("button", { name: "Create your own avatar" }).click();
    check("footer: Create your own avatar", await heading("Create your own avatar"));
    await page.goBack();
    await first();
    await foot.getByRole("button", { name: "Call Nancy" }).click();
    check("footer: Call Nancy", await heading("Check your microphone"));
    await page.goBack();
    check("Back leads to the first page", await first());
    await page.evaluate(() => document.getElementById("speed").scrollIntoView({ behavior: "instant" }));
    await quiet(200);
    const y = await page.evaluate(() => scrollY);
    await page.locator(".hm-header__right").getByRole("button", { name: "Start a call" }).click();
    await heading(/who would you like/i);
    check("a new page begins at its top", (await page.evaluate(() => scrollY)) === 0);
    await page.goBack();
    await first();
    await quiet(300);
    const back = await page.evaluate(() => scrollY);
    check("Back returns to the same place", Math.abs(back - y) < 60, `${y} and ${back} px`);
    await page.goForward();
    check("Forward works", await heading(/who would you like/i));
    await page.reload();
    check("a reload shows the first page", await first());
    await page.goto(new URL("#create", BASE).href);
    await page.reload();
    check("the address with #create opens the custom module", await heading("Create your own avatar"));
    await page.locator(".hm-header .hm-nav").getByRole("link", { name: "FAQ", exact: true }).click();
    await first();
    check("the header leads from another page to a part of the first page", await at("faq"));
  });

const parts = () =>
  visitor("parts", { viewport: { width: 1280, height: 800 } }, async ({ page, check, quiet }) => {
    const questions = page.locator("#faq details");
    const n = await questions.count();
    let good = 0;
    for (const q of await questions.all()) {
      await q.locator("summary").click();
      await quiet(60);
      if ((await q.evaluate((e) => e.open)) && (await q.evaluate((e) => e.querySelector("summary").nextElementSibling.textContent.trim().length > 30))) good++;
    }
    check("every question opens and has an answer", n > 8 && good === n, `${good} of ${n}`);
    for (const list of await page.getByRole("tablist").all()) {
      const tabs = await list.getByRole("tab").all(), name = (await list.getAttribute("aria-label")) ?? "";
      let ok = true;
      await tabs[0].focus();
      for (let i = 0; i < tabs.length; i++) {
        const panel = await tabs[i].getAttribute("aria-controls");
        ok &&= (await tabs[i].getAttribute("aria-selected")) === "true" && (await page.locator(`[id="${panel}"]`).isVisible());
        await page.keyboard.press("ArrowRight");
        await quiet(60);
      }
      check(`tabs "${name}": the arrow keys show every part, then the first again`, ok && (await tabs[0].getAttribute("aria-selected")) === "true", `${tabs.length} parts`);
    }
    const menu = page.locator(".hm-nav").getByRole("button", { name: "Avatars" });
    await menu.focus();
    await page.keyboard.press("Enter");
    await quiet(250);
    const open = await page.locator(".hm-menu__item").first().isVisible();
    await page.keyboard.press("Escape");
    await quiet(250);
    check("a menu opens with Enter and closes with Escape", open && !(await page.locator(".hm-menu__item").first().isVisible()) && (await menu.evaluate((e) => e === document.activeElement)));
    // Every place the Tab key reaches must be visible and show where it is.
    await page.evaluate(() => { scrollTo({ top: 0, behavior: "instant" }); document.activeElement.blur(); });
    const lost = [];
    let steps = 0;
    for (; steps < 45; steps++) {
      await page.keyboard.press("Tab");
      const bad = await page.evaluate(() => { const e = document.activeElement; if (!e || e === document.body) return null; const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width < 1 || r.height < 1 || (s.outlineStyle === "none" && s.boxShadow === "none") ? `${e.tagName} ${(e.ariaLabel ?? e.textContent).trim().slice(0, 30)}` : null; });
      if (bad) lost.push(bad);
    }
    check("the Tab key: every stop is visible and marked", lost.length === 0, lost.slice(0, 4).join(", ") || `${steps} stops`);
  });

const menuOnPhone = () =>
  visitor("phone", { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }, async ({ page, check, quiet, at, heading }) => {
    const burger = page.getByRole("button", { name: "Menu", exact: true });
    await burger.tap();
    await quiet();
    if (OUT) await page.screenshot({ path: `${OUT}/site_phone_menu.png` });
    check("the menu opens", (await burger.getAttribute("aria-expanded")) === "true" && (await page.locator(".hm-mobile__link").first().isVisible()));
    await page.locator(".hm-mobile__link", { hasText: "Use cases" }).tap();
    check("a link closes it and leads to its part", (await at("use-cases")) && (await burger.getAttribute("aria-expanded")) === "false");
    await burger.tap();
    await page.locator(".hm-mobile summary", { hasText: "Avatars" }).tap();
    await page.locator(".hm-mobile .hm-menu__item", { hasText: "Create your own avatar" }).tap();
    check("the menu leads to the custom module", await heading("Create your own avatar"));
  });

/** All three pages in every width. */
const widths = () =>
  visitor("widths", { viewport: { width: 1920, height: 1080 } }, async ({ page, check, quiet, heading }) => {
    const wide = [], small = [];
    const look = async (where) => {
      for (const w of [1920, 1440, 1280, 1024, 768, 640, 390, 360]) {
        await page.setViewportSize({ width: w, height: w < 700 ? 780 : 900 });
        await quiet(130);
        const r = await page.evaluate(() => {
          const far = [...document.querySelectorAll("main *, footer *, header *")].filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.right > innerWidth + 1 && !e.closest(".hm-carousel, .hm-mobile, [hidden]") && getComputedStyle(e).visibility !== "hidden" && !e.closest("svg"); }).filter((e) => { for (let p = e.parentElement; p; p = p.parentElement) if (/hidden|clip|auto|scroll/.test(getComputedStyle(p).overflowX)) return false; return true; });
          const cut = [...document.querySelectorAll("button, h1, h2, h3")].filter((e) => e.clientWidth > 0 && e.scrollWidth > e.clientWidth + 2 && !e.closest(".hm-carousel, .sofia")).map((e) => e.textContent.trim().slice(0, 30));
          return { over: document.documentElement.scrollWidth - innerWidth, far: far.slice(0, 2).map((e) => e.className || e.tagName), cut };
        });
        if (r.over > 0 || r.far.length) wide.push(`${where} ${w}: ${r.over} px ${r.far.join(" ")}`);
        if (r.cut.length) small.push(`${where} ${w}: ${r.cut.slice(0, 2).join(", ")}`);
      }
      await page.setViewportSize({ width: 1440, height: 900 });
    };
    await look("first page");
    await page.locator(".hm-header__right").getByRole("button", { name: "Start a call" }).click();
    await heading(/who would you like/i);
    await look("avatar page");
    await page.goto(new URL("#create", BASE).href);
    await page.reload();
    await heading("Create your own avatar");
    await look("custom module");
    check("eight widths from 360 to 1920: nothing is wider than the screen", wide.length === 0, wide.slice(0, 3).join(" | "));
    check("and no word is cut off", small.length === 0, small.slice(0, 3).join(" | "));
  });

const reading = () =>
  visitor("reading", { viewport: { width: 1440, height: 900 } }, async ({ page, check, quiet }) => {
    const shift = await page.evaluate(() => new Promise((r) => { let sum = 0; new PerformanceObserver((l) => l.getEntries().forEach((e) => { if (!e.hadRecentInput) sum += e.value; })).observe({ type: "layout-shift", buffered: true }); setTimeout(() => r(sum), 1500); }));
    check("nothing jumps while the page loads", shift < 0.02, `layout shift ${shift.toFixed(4)}`);
    for (let y = 0; y < (await page.evaluate(() => document.documentElement.scrollHeight)); y += 700) {
      await page.evaluate((y) => scrollTo({ top: y, behavior: "instant" }), y);
      await quiet(70);
    }
    await quiet(600);
    const r = await page.evaluate(() => {
      const ids = [...document.querySelectorAll("[id]")].map((e) => e.id), name = (e) => (e.ariaLabel || e.textContent || e.title || [...e.querySelectorAll("img[alt]")].map((i) => i.alt).join("")).trim();
      const pictures = [...document.images].filter((i) => i.getBoundingClientRect().width > 0);
      // Contrast of every text against the plain colour behind it. Texts on pictures and gradients are left out: they are looked at.
      const rgb = (s) => (s.match(/[\d.]+/g) ?? []).map(Number), lum = (c) => { const [r, g, b] = c.map((v) => ((v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
      const weak = [];
      let texts = 0;
      const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let t = walk.nextNode(); t; t = walk.nextNode()) {
        const e = t.parentElement;
        if (!t.data.trim() || !e.checkVisibility({ opacityProperty: true, visibilityProperty: true }) || e.closest(".hm-carousel, .hm-hidden, .sofia, [aria-hidden=true], :disabled")) continue;
        const s = getComputedStyle(e), back = [];
        let plain = true;
        for (let p = e; p; p = p.parentElement) {
          const b = getComputedStyle(p), c = rgb(b.backgroundColor), a = c[3] ?? 1;
          if (b.backgroundImage !== "none" && !(p.classList.contains("hm") || p === document.body)) { plain = false; break; }
          if (a > 0) back.push([c, a]);
          if (a === 1) break;
        }
        if (!plain) continue;
        let under = [255, 255, 255];
        for (const [c, a] of back.reverse()) under = under.map((v, i) => v * (1 - a) + c[i] * a);
        const front = rgb(s.color), fa = front[3] ?? 1, ink = under.map((v, i) => v * (1 - fa) + front[i] * fa), [x, y] = [lum(ink), lum(under)].sort((a, b) => b - a), ratio = (x + 0.05) / (y + 0.05), size = parseFloat(s.fontSize), large = size >= 24 || (size >= 18.66 && +s.fontWeight >= 700);
        texts++;
        if (ratio < (large ? 3 : 4.5) - 0.02) weak.push(`${ratio.toFixed(2)} "${t.data.trim().slice(0, 24)}"`);
      }
      return { h1: document.querySelectorAll("h1").length, twice: ids.filter((id, i) => ids.indexOf(id) !== i), nameless: [...document.querySelectorAll("button, a[href]")].filter((e) => e.checkVisibility() && !name(e)).length, noAlt: pictures.filter((i) => !i.hasAttribute("alt")).length, broken: pictures.filter((i) => i.complete && !i.naturalWidth).map((i) => i.src.split("/").pop()), pictures: pictures.length, weak: [...new Set(weak)], texts, levels: [...document.querySelectorAll("h1, h2, h3, h4")].filter((e) => e.checkVisibility()).map((e) => +e.tagName[1]) };
    });
    check("one main heading, and no level is left out", r.h1 === 1 && r.levels.every((l, i) => !i || l <= r.levels[i - 1] + 1));
    check("no id twice, no button without a name, no picture without a description", !r.twice.length && !r.nameless && !r.noAlt, `${r.twice.join(" ")} ${r.nameless} ${r.noAlt}`);
    check("all pictures are there", r.broken.length === 0, r.broken.slice(0, 5).join(", ") || `${r.pictures} pictures`);
    check("all texts can be read (contrast)", r.weak.length === 0, r.weak.slice(0, 5).join(" | ") || `${r.texts} texts`);
  });

await Promise.all([links(), parts(), menuOnPhone()]);
await Promise.all([widths(), reading()]);
await browser.close();
console.log(failed ? `${failed} of ${count} checks failed` : `All ${count} checks passed`);
process.exit(failed ? 1 : 0);
