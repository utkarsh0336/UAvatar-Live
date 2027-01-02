/**
 * What the two scripts about accessibility share (keys.mjs: the keyboard alone; reads.mjs: what a screen reader gets, 400 % zoom, no colours, no movement):
 * it opens a page as somebody, goes through it with the Tab key and looks at every stop, and writes Chrome's own accessibility tree down as the text that is read aloud.
 */
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { createServer } from "node:net";
import { basename, dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { chromium } from "playwright-core";

const repo = join(dirname(fileURLToPath(import.meta.url)), "../../..");
const fromFile = () => { try { return Number(Buffer.from(readFileSync(join(repo, ".module")).filter((b) => b !== 0)).toString("latin1").match(/\d{1,2}/)?.[0] ?? 0); } catch { return 0; } };
const number = Number(basename(repo).match(/^M(\d\d)/)?.[1] ?? fromFile());
export const BASE = process.env.BASE_URL ?? `http://127.0.0.1:${process.env.SCHOOL_PAGE ?? 5300 + number}/school.html`;
const AXE = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");
const SERVICE = process.env.API_URL ?? "http://127.0.0.1:8950";
export const COMPUTER = { width: 1366, height: 768 }, PHONE = { width: 390, height: 844 }, ZOOM = { width: 320, height: 256 }, SIDE = { width: 844, height: 390 }; // 1280 x 1024 at 400 %

/** One browser at a time on a PC, as in verify-school.mjs; BROWSER_PLACE is a file whose place() waits for room, on a PC where more than one fits. No sound, a drawn microphone and camera
 * (the real ones are never opened), and no graphics card. */
export async function start() {
  if (process.env.BROWSER_PLACE) await (await import(pathToFileURL(process.env.BROWSER_PLACE))).place();
  else for (let said = false; ; said = true) {
    const door = createServer().unref();
    if (await new Promise((free) => door.once("error", () => free(false)).listen(5299, "127.0.0.1", () => free(true)))) break;
    if (!said) console.log("Another session is looking at its pages. Waiting ...");
    await new Promise((next) => setTimeout(next, 2000));
  }
  return chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: ["--mute-audio", "--disable-gpu", "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", ...(process.env.CI ? ["--no-sandbox"] : [])] });
}

/** Asks the service itself, as this practice person. */
export async function ask(who, method, path, body) {
  const r = await fetch(SERVICE + path, { method, headers: { "X-Stand-In": who, "content-type": "application/json" }, body: body && JSON.stringify(body) }), text = await r.text();
  if (!r.ok) throw new Error(`${method} ${path}: ${r.status} ${text.slice(0, 200)}`);
  return text ? JSON.parse(text) : undefined;
}
/** A practice lesson of Haifa that runs: for the pages of a class. It has to be ended again. */
export async function aClass() {
  const T = "teacher@haifa", today = await ask(T, "GET", "/classroom/today"), group = today.classes.find((k) => k.name === "8A");
  const session = await ask(T, "POST", "/classroom/sessions", { class_id: group.id, lesson_id: today.lessons[0].id, avatar_id: today.avatars[0]?.id });
  await ask(T, "POST", `/classroom/sessions/${session.id}/do`, { what: "start" });
  return { id: session.id, group, end: () => ask(T, "POST", `/classroom/sessions/${session.id}/do`, { what: "end" }).catch(() => undefined) };
}

/** These pieces of work side by side in the one browser, `side` at a time. Each has a device of its own (a context), and the focus of one page is not the focus of another. */
export async function beside(work, side = Number(process.env.SIDE) || 3) {
  const left = [...work];
  await Promise.all(Array.from({ length: side }, async () => { while (left.length) await left.shift()(); }));
}

/** A new device of this person with this page. `forced`: as with the high contrast of Windows. */
export async function open(browser, who, path, { language = "en", viewport = COMPUTER, motion = "reduce", forced, touch = false } = {}) {
  const context = await browser.newContext({ viewport, reducedMotion: motion, forcedColors: forced ? "active" : undefined, hasTouch: touch });
  await context.addInitScript(([l, n]) => {
    if (sessionStorage.getItem("uav-test-begun")) return; // only the first time: a reload keeps what the page did
    sessionStorage.setItem("uav-test-begun", "1");
    localStorage.setItem("uav-school-language", l);
    if (n) sessionStorage.setItem("uav-school-stand-in", n);
  }, [language, who]);
  await context.addInitScript(inPage);
  const page = await context.newPage(), bad = [];
  page.loads = 0;
  // Vite loads a page anew when somebody writes a file of it: what was seen from the first moment of that to its end does not count.
  page.on("request", (r) => { if (r.isNavigationRequest() && r.frame() === page.mainFrame()) { page.loads++; page.loading = true; } });
  page.on("load", () => (page.loading = false));
  page.on("console", (m) => m.text().startsWith("[vite] hot updated") && page.loads++); // or it changes a part of the page and leaves the rest: buttons are new ones then
  page.on("pageerror", (e) => bad.push(`mistake in the page: ${e.message.slice(0, 160)}`));
  page.setDefaultTimeout(25_000);
  await page.goto(`${BASE}#${path}`);
  await calm(page);
  return { page, context, bad };
}
/** Goes to another page of the same person. */
export async function visit(page, path) {
  await page.evaluate((p) => { if (location.hash === `#${p}`) location.hash = "/-"; }, path); // the same page once more: as if it were new
  await page.evaluate((p) => void (location.hash = p), path);
  await calm(page);
}
/** What axe-core finds against WCAG 2.2 A and AA, and with `open` also what it could not decide (words on a picture or on a run of colours). */
export async function axe(page, { open = false } = {}) {
  await page.evaluate((code) => window.axe ?? void (0, eval)(code), AXE);
  return page.evaluate(async (open) => {
    const r = await window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"], resultTypes: ["violations", "incomplete"] });
    const say = (v, n) => { const d = [...n.any, ...n.all, ...n.none].map((c) => c.data).find((x) => x?.contrastRatio); return `${v.id}: ${d ? `${d.contrastRatio}:1, ${d.fgColor} on ${d.bgColor}` : v.help} at ${n.target.join(" ")} "${document.querySelector(n.target[0])?.textContent?.trim().slice(0, 40) ?? ""}"`; };
    return [...r.violations.flatMap((v) => v.nodes.map((n) => say(v, n))), ...(open ? r.incomplete.flatMap((v) => v.nodes.map((n) => `not decided, ${say(v, n)}`)) : [])];
  }, open);
}
/** Nothing is loaded any more. A page with an open line to the class is never quiet: then a short while is enough. */
export async function calm(page) {
  await page.waitForFunction(() => [...document.querySelectorAll("h1")].some((h) => h.checkVisibility()), undefined, { timeout: 15_000 }).catch(() => undefined);
  await page.waitForFunction(() => !document.querySelector(".ks-busy"), undefined, { timeout: 12_000 }).catch(() => undefined);
  await page.waitForTimeout(350);
}

/** Everything that is asked inside of the page; it stands in window.a11y. */
function inPage() {
  const shown = (e) => !!e && e.checkVisibility?.({ checkVisibilityCSS: true, checkOpacity: false }) && e.getClientRects().length > 0;
  const modal = () => [...document.querySelectorAll("dialog[open]")].filter((d) => d.matches(":modal")).pop();
  const TAB = "a[href], button, input, select, textarea, summary, [tabindex], audio[controls], video[controls], [contenteditable=true]";
  const words = (e) => e.innerText?.replace(/\s+/g, " ").trim() ?? "";
  const nameOf = (e) => {
    const by = e.getAttribute("aria-labelledby")?.split(" ").map((i) => document.getElementById(i)?.textContent ?? "").join(" ").trim();
    return (by || e.getAttribute("aria-label") || (e.labels?.length ? [...e.labels].map(words).join(" ") : "") || words(e) || e.getAttribute("title") || e.querySelector?.("img[alt]")?.alt || e.getAttribute("placeholder") || "").replace(/\s+/g, " ").trim();
  };
  const path = (e) => {
    const part = (x) => x.id === "content" ? "main" : `${x.tagName.toLowerCase()}${typeof x.className === "string" && x.className.trim() ? `.${x.className.trim().split(/\s+/).slice(0, 2).join(".")}` : ""}`;
    const out = [];
    for (let x = e; x && x !== document.body && out.length < 3; x = x.parentElement) out.unshift(part(x));
    return out.join(" > ");
  };
  // colours: as they are on the screen, over everything that lies behind
  const canvas = new OffscreenCanvas(1, 1).getContext("2d", { willReadFrequently: true });
  const rgba = (c) => { canvas.clearRect(0, 0, 1, 1); canvas.fillStyle = "#000"; canvas.fillStyle = c; canvas.fillRect(0, 0, 1, 1); const d = canvas.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
  const over = (a, b) => [0, 1, 2].map((i) => a[i] * a[3] + b[i] * (1 - a[3])).concat(1);
  const light = (c) => { const [r, g, b] = c.map((v) => ((v /= 255), v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const contrast = (a, b) => { const [x, y] = [light(a), light(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const ground = (e) => { const all = []; for (let x = e; x; x = x.parentElement) { const s = getComputedStyle(x), c = rgba(s.backgroundColor); if (s.backgroundImage !== "none" && c[3] < 1) { const g = /(rgba?\([^)]*\)|#[0-9a-f]{3,8})/i.exec(s.backgroundImage); if (g) all.push(rgba(g[1])); } if (c[3]) all.push(c); if (c[3] === 1) break; } return all.reverse().reduce((b, c) => over(c, b), [255, 255, 255, 1]); };
  /** The strongest line around what has the focus: an outline, or a ring of shadow. 0: nothing that can be seen. */
  const ring = (e) => {
    const near = [e, ...e.querySelectorAll(":scope > *"), e.nextElementSibling, e.closest("label"), e.parentElement].filter(Boolean);
    let best = 0;
    for (const x of near) {
      const s = getComputedStyle(x), behind = ground(x.parentElement ?? x), found = [];
      if (s.outlineStyle !== "none" && parseFloat(s.outlineWidth) >= 2) found.push([s.outlineColor, parseFloat(s.outlineOffset) < 0 ? ground(x) : behind]);
      if (s.boxShadow !== "none") for (const m of s.boxShadow.matchAll(/(rgba?\([^)]*\)|color\([^)]*\)|#\w+)\s+(-?[\d.]+)px\s+(-?[\d.]+)px\s+(-?[\d.]+)px\s+(-?[\d.]+)px( inset)?/g)) if (!+m[2] && !+m[3] && !+m[4] && +m[5] >= 2) found.push([m[1], m[6] ? ground(x) : behind]);
      if (x !== e && x.contains(e) && !x.matches(":has(:focus-visible)")) continue;
      for (const [c, g] of found) best = Math.max(best, contrast(over(rgba(c), g), g));
    }
    return Math.round(best * 10) / 10;
  };
  /** How much of it can be seen: 1 all of five points, 0 none. */
  const seen = (e, r) => {
    const at = [[0.5, 0.5], [0.08, 0.15], [0.92, 0.15], [0.08, 0.85], [0.92, 0.85]].map(([x, y]) => document.elementFromPoint(r.left + r.width * x, r.top + r.height * y));
    const own = e.closest("label") ?? e.labels?.[0];
    return at.filter((x) => x && (e.contains(x) || x.contains(e) && x !== document.body && x !== document.documentElement && !x.matches("main, .sf-body, .sf-app") || own?.contains(x))).length / 5;
  };
  /** What lies over the middle of it. */
  const over_ = (e, r) => { const x = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return x ? path(x).split(" > ").pop() : `the edge of the screen, at ${Math.round(r.left)},${Math.round(r.top)}`; };
  // a message ("Saved") lies over the page for a while and is no part of a row in it
  const land = (e) => { const l = e.closest("dialog, nav, main, aside, header, footer, section.sf-drop, [role=dialog], [role=toolbar], .sf-tools, .ks-messages"); return l ? path(l).split(" > ").pop() : "body"; };
  let marks = 0;
  window.a11y = {
    /** What has the focus now. */
    stop() {
      const e = document.activeElement;
      if (!e || e === document.body) return null;
      const r = e.getBoundingClientRect(), box = e.labels?.[0] && (r.width < 2 || /^(checkbox|radio)$/.test(e.type)) ? e.labels[0].getBoundingClientRect() : r;
      e.dataset.a11y ??= String(++marks);
      let down = 0; // where it stands in the page, also when the page has moved since the stop before
      for (let x = e.parentElement; x; x = x.parentElement) down += x.scrollTop;
      const inline = e.tagName === "A" && getComputedStyle(e).display === "inline";
      return { id: e.dataset.a11y, tag: e.tagName.toLowerCase(), type: e.getAttribute("type") ?? "", role: e.getAttribute("role") ?? "", name: nameOf(e), path: path(e), land: land(e), x: box.left, y: box.top + down, w: box.width, h: box.height, ring: ring(e), seen: seen(e, box), over: seen(e, box) ? "" : over_(e, box), inline, place: e.getAttribute("tabindex") === "-1" };
    },
    /** What can be pressed with the mouse and not be reached with the keyboard: React keeps the handler at the element. */
    mouseOnly() {
      const root = modal() ?? document.body;
      return [...root.querySelectorAll("*")].filter((e) => {
        const key = Object.keys(e).find((k) => k.startsWith("__reactProps$"));
        if (!key || !shown(e)) return false;
        const p = e[key];
        if (!(p.onClick || p.onPointerDown || p.onMouseDown || p.onDoubleClick)) return false;
        return !e.matches(TAB) && !e.matches("dialog, label, form, option, [data-freehand]") /* drawing with a pen: beside it stands a key to type */ && e.getAttribute("aria-hidden") !== "true";
      }).map((e) => `${path(e)} "${nameOf(e).slice(0, 50)}"`);
    },
    /** Everything that the Tab key should reach. Of a group of radios only one. */
    wanted() {
      const root = modal() ?? document.body, radios = new Set();
      return [...root.querySelectorAll(TAB)].filter((e) => {
        if (e.tabIndex < 0 || e.disabled || !shown(e) || e.closest("[inert]")) return false;
        if (e.type === "radio") { if (radios.has(e.name)) return false; radios.add(e.name); const on = root.querySelector(`input[type=radio][name="${CSS.escape(e.name)}"]:checked`); if (on) { on.dataset.a11y ??= String(++marks); return on === e || true; } }
        e.dataset.a11y ??= String(++marks);
        return true;
      }).map((e) => ({ id: e.dataset.a11y, radio: e.type === "radio" ? e.name : "", path: path(e), name: nameOf(e) }));
    },
    radio: (id) => document.querySelector(`[data-a11y="${id}"]`)?.name ?? "",
    /** The colours of what is no text (WCAG 1.4.11), which axe does not look at: the edge of a field, a sign without words, and the chosen one beside the others. Each has to stand out by 3:1. */
    marks() {
      const out = [], root = modal() ?? document.body, all = (q) => [...root.querySelectorAll(q)].filter((e) => shown(e) && !e.disabled && !e.closest("[inert], [aria-hidden=true]")), n1 = (x) => Math.round(x * 10) / 10;
      const edges = (e) => { const s = getComputedStyle(e), g = ground(e), behind = ground(e.parentElement), b = parseFloat(s.borderTopWidth) && s.borderTopStyle !== "none" ? over(rgba(s.borderTopColor), behind) : null; const rings = [...s.boxShadow.matchAll(/(rgba?\([^)]*\)|color\([^)]*\))\s+0px\s+0px\s+0px\s+([\d.]+)px( inset)?/g)].filter((m) => +m[2] >= 1).map((m) => over(rgba(m[1]), m[3] ? g : behind)); return { g, behind, lines: [b, ...rings].filter(Boolean), weight: s.fontWeight, colour: over(rgba(s.color), g) }; };
      for (const e of all("input:not([type=checkbox], [type=radio], [type=range], [type=file], [type=hidden], [type=color]), select, textarea")) {
        const x = edges(e), best = Math.max(contrast(x.g, x.behind), ...x.lines.map((l) => contrast(l, x.behind)));
        if (best < 3) out.push(`the edge of a field is ${n1(best)}:1: ${path(e)} "${nameOf(e).slice(0, 40)}"`);
      }
      for (const e of all("button, a[href]")) {
        if (words(e) || !e.querySelector("svg")) continue;
        const svg = e.querySelector("svg"), g = ground(svg), best = contrast(over(rgba(getComputedStyle(svg).color), g), g);
        if (best < 3) out.push(`a sign without words is ${n1(best)}:1: ${path(e)} "${nameOf(e).slice(0, 40)}"`);
      }
      for (const a of ["aria-pressed", "aria-checked", "aria-selected"]) for (const on of all(`[${a}=true]`)) {
        const off = [...(on.parentElement.parentElement ?? on.parentElement).querySelectorAll(`[${a}=false]`)].find((e) => e !== on && e.className.split(" ")[0] === on.className.split(" ")[0] && shown(e));
        if (!off) continue;
        let best = 0;
        for (const q of [null, ":scope > span"]) {
          const p = q ? on.querySelector(q) : on, o = q ? off.querySelector(q) : off;
          if (!p || !o) continue;
          const x = edges(p), y = edges(o), line = (z) => Math.max(1, ...z.lines.map((l) => contrast(l, z.behind)));
          best = Math.max(best, contrast(x.g, y.g), line(x) >= 3 && line(y) < 3 ? line(x) : 0, line(x) >= 3 && contrast(x.lines[0] ?? x.g, y.lines[0] ?? y.g) >= 3 ? line(x) : 0);
        }
        if (on.querySelector("svg path")?.getAttribute("d") !== off.querySelector("svg path")?.getAttribute("d") && on.querySelectorAll("svg").length !== off.querySelectorAll("svg").length || on.classList.contains("sf-chip--many")) best = 21; // another sign stands in it: a tick and no plus
        if (best < 3) out.push(`chosen and not chosen differ by ${n1(best)}:1: ${path(on)} "${nameOf(on).slice(0, 40)}"`);
      }
      return [...new Set(out)];
    },
    /** Wider than the screen, cut off, or lying over something: for 320 px and for larger spaces between letters. */
    narrow() {
      const out = [], w = document.documentElement.clientWidth, root = modal() ?? document.body;
      const aside = (e) => e.closest("table, .ks-scroll, [data-scrolls], .sf-stage, .cl-stage, .st-view, .te-slate, svg, video, canvas");
      for (const e of root.querySelectorAll("*")) {
        if (!shown(e) || e.closest("svg") && e.tagName !== "svg") continue;
        const r = e.getBoundingClientRect(), s = getComputedStyle(e);
        if (r.width < 2 || r.height < 2 || e.closest(".ks-hidden, .ks-skip")) continue;
        const text = [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
        let inside = true;
        for (let x = e.parentElement; x; x = x.parentElement) if (/auto|scroll/.test(getComputedStyle(x).overflowX) && x.scrollWidth > x.clientWidth) inside = false;
        if ((r.right > w + 1 || r.left < -1) && inside && !aside(e) && (text || e.matches("button, a, input, img"))) out.push(`beside the screen: ${path(e)} "${words(e).slice(0, 40)}" ${Math.round(r.left)}..${Math.round(r.right)}`);
        if (text && !aside(e) && !/inline/.test(s.display)) { // words that leave their own box and lie over what stands beside it
          const range = document.createRange(), box = e.closest("button, a, .sf-card, td, th") ?? e, b = box.getBoundingClientRect();
          for (const n of e.childNodes) if (n.nodeType === 3 && n.textContent.trim()) { range.selectNodeContents(n); const t = range.getBoundingClientRect(), where = s.overflowX === "visible"; if (where && inside && t.width && (t.right > b.right + 3 || t.left < b.left - 3)) { out.push(`runs out of its box: ${path(e)} "${words(e).slice(0, 40)}"`); break; } }
        }
        if (text && !aside(e)) {
          if (e.scrollWidth > e.clientWidth + 2 && /hidden|clip/.test(s.overflowX) && s.display !== "inline") out.push(`cut at the side: ${path(e)} "${words(e).slice(0, 40)}"`);
          if (e.scrollHeight > e.clientHeight + 4 && /hidden|clip/.test(s.overflowY) && s.display !== "inline") out.push(`cut below: ${path(e)} "${words(e).slice(0, 40)}"`);
          for (let x = e.parentElement; x && x !== root; x = x.parentElement) { const o = getComputedStyle(x); if (o.display === "contents") continue; /* it has no box and cuts nothing */ if (/hidden|clip/.test(o.overflowX + o.overflowY)) { const b = x.getBoundingClientRect(); if (r.right > b.right + 3 || r.left < b.left - 3 || r.bottom > b.bottom + 4) { out.push(`cut by ${path(x)}: ${path(e)} "${words(e).slice(0, 40)}"`); break; } } if (/auto|scroll/.test(o.overflowX + o.overflowY)) break; }
        }
      }
      // a picture that stays beside the page while it is scrolled takes no room from it: nothing else stands in its column
      const beside = (e) => { const r = e.getBoundingClientRect(); return getComputedStyle(e).position === "sticky" && [...(e.parentElement?.children ?? [])].every((x) => x === e || !shown(x) || x.getBoundingClientRect().left >= r.right - 1 || x.getBoundingClientRect().right <= r.left + 1); };
      // and a page that is itself laid over the whole screen (the class of a student) is no bar: everything stands in it
      const whole = (e) => e.parentElement?.matches("main") && [...e.parentElement.children].every((x) => x === e || !shown(x));
      const h = innerHeight, bars = [...root.querySelectorAll("*")].filter((e) => shown(e) && /fixed|sticky/.test(getComputedStyle(e).position) && !e.matches("dialog, .ks-skip, .ks-messages") && !beside(e) && !whole(e)).map((e) => [path(e), e.getBoundingClientRect()]).filter(([, r]) => r.width > w * 0.5 && r.height > h * 0.3).map(([p, r]) => `a bar of ${Math.round((r.height / h) * 100)} % of the height: ${p}`);
      return [...new Set(out), ...bars, ...(document.documentElement.scrollWidth > w + 1 ? [`the page is ${document.documentElement.scrollWidth - w} px too wide`] : [])];
    },
  };
}

/** From here with the Tab key until it begins again: every stop, in order. `back`: with Shift+Tab. */
export async function tabs(page, { most = 260, back = false } = {}) {
  const out = [], had = new Set();
  let empty = 0;
  for (let i = 0; i < most; i++) {
    await page.keyboard.press(back ? "Shift+Tab" : "Tab");
    const s = await page.evaluate(() => window.a11y.stop());
    if (!s) { if (++empty > 3) break; continue; } // the end of the page: it begins again at the top
    if (s.id === out.at(-1)?.id && (s.type === "date" || s.type === "time" || s.tag === "video" || s.tag === "audio")) continue; // day, month and year are three stops of one field
    if (had.has(s.id)) { out.again = s.id; break; }
    empty = 0;
    had.add(s.id);
    out.push(s);
  }
  return out;
}

/** What is wrong with these stops, as sentences. `rtl`: one reads from right to left. */
export function faults(stops, { rtl = false } = {}) {
  const out = [], call = (s) => `${s.path} "${s.name.slice(0, 50)}"`;
  stops.forEach((s, i) => {
    if (!s.name) out.push(`without a name: ${call(s)}`);
    if (!s.place && s.ring < 3) out.push(`the focus cannot be seen (${s.ring}): ${call(s)}`);
    if (!s.seen && s.w > 2) out.push(`hidden behind ${s.over}: ${call(s)}`);
    if (!s.inline && !s.place && s.w > 2 && (s.w < 24 || s.h < 24)) out.push(`smaller than 24 px (${Math.round(s.w)} x ${Math.round(s.h)}): ${call(s)}`);
    const p = stops[i - 1];
    if (!p || p.land !== s.land || p.place) return;
    const row = Math.min(p.y + p.h, s.y + s.h) - Math.max(p.y, s.y) > Math.min(p.h, s.h) * 0.6;
    if (row && (rtl ? s.x + s.w > p.x + p.w + 4 && s.x > p.x : s.x < p.x - 4 && s.x + s.w < p.x + p.w)) out.push(`against the reading direction: ${call(p)} then ${call(s)}`);
  });
  return out;
}

/** Chrome's accessibility tree as the lines that a screen reader goes through: role, name, state, value. `root`: only what is in the open dialog. */
export async function reading(page) {
  const cdp = await page.context().newCDPSession(page);
  const { nodes } = await cdp.send("Accessibility.getFullAXTree");
  await cdp.detach();
  const by = new Map(nodes.map((n) => [n.nodeId, n])), out = [], QUIET = new Set(["none", "generic", "InlineTextBox", "LineBreak", "RootWebArea", "ListMarker", "paragraph", "LabelText", "LayoutTable", "Section", "HTMLHtml", "HTMLBody"]);
  const LEAF = new Set(["button", "link", "switch", "checkbox", "radio", "menuitem", "tab", "option", "heading", "img", "image", "textbox", "searchbox", "combobox", "spinbutton", "slider", "StaticText", "meter", "progressbar", "Canvas", "Video", "Audio"]);
  const prop = (n, k) => n.properties?.find((p) => p.name === k)?.value?.value;
  const go = (n, depth) => {
    if (!n) return;
    const role = n.role?.value ?? "", name = (n.name?.value ?? "").replace(/\s+/g, " ").trim();
    let next = depth;
    if (!n.ignored && !QUIET.has(role) && (name || role !== "StaticText")) {
      const say = [];
      if (role !== "StaticText") say.push(role === "heading" ? `heading ${prop(n, "level")}` : role);
      if (name) say.push(`"${name}"`);
      for (const k of ["pressed", "checked", "selected", "expanded", "disabled", "invalid", "required", "busy", "live", "modal", "focused"]) { const v = prop(n, k); if (v !== undefined && v !== false && v !== "false" && v !== "off" && v !== "") say.push(v === true || v === "true" ? k : `${k}=${v}`); else if ((k === "pressed" || k === "checked" || k === "expanded") && v !== undefined) say.push(`not ${k}`); }
      const here = prop(n, "current"); if (here && here !== "false") say.push(here === "page" ? "current page" : "current step");
      if (n.value?.value !== undefined && String(n.value.value) !== "") say.push(`value "${n.value.value}"`);
      if (n.description?.value) say.push(`(${n.description.value})`);
      out.push(`${"  ".repeat(depth)}${say.join(" ")}`);
      next++;
      if (LEAF.has(role) && !(role === "button" && false)) return;
    }
    for (const c of n.childIds ?? []) go(by.get(c), next);
  };
  go(nodes[0], 0);
  return out;
}
