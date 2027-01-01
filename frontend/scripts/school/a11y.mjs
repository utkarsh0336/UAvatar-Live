/**
 * What the two scripts about accessibility share (keys.mjs: the keyboard alone; reads.mjs: what a screen reader gets, 400 % zoom, no colours, no movement):
 * it opens a page as somebody, goes through it with the Tab key and looks at every stop, and writes Chrome's own accessibility tree down as the text that is read aloud.
 */
import { readFileSync } from "node:fs";
import { createServer } from "node:net";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const repo = join(dirname(fileURLToPath(import.meta.url)), "../../..");
const fromFile = () => { try { return Number(Buffer.from(readFileSync(join(repo, ".module")).filter((b) => b !== 0)).toString("latin1").match(/\d{1,2}/)?.[0] ?? 0); } catch { return 0; } };
const number = Number(basename(repo).match(/^M(\d\d)/)?.[1] ?? fromFile());
export const BASE = process.env.BASE_URL ?? `http://127.0.0.1:${process.env.SCHOOL_PAGE ?? 5300 + number}/school.html`;
export const COMPUTER = { width: 1366, height: 768 }, PHONE = { width: 390, height: 844 }, ZOOM = { width: 320, height: 256 }; // 1280 x 1024 at 400 %

/** One browser at a time on a PC, as in verify-school.mjs. No sound, and a drawn microphone and camera: the real ones are never opened. */
export async function start() {
  for (let said = false; ; said = true) {
    const door = createServer().unref();
    if (await new Promise((free) => door.once("error", () => free(false)).listen(5299, "127.0.0.1", () => free(true)))) break;
    if (!said) console.log("Another session is looking at its pages. Waiting ...");
    await new Promise((next) => setTimeout(next, 2000));
  }
  return chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: ["--mute-audio", "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", ...(process.env.CI ? ["--no-sandbox"] : [])] });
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
  const land = (e) => { const l = e.closest("dialog, nav, main, aside, header, footer, section.sf-drop, [role=dialog], [role=toolbar], .sf-tools"); return l ? path(l).split(" > ").pop() : "body"; };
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
      return { id: e.dataset.a11y, tag: e.tagName.toLowerCase(), type: e.getAttribute("type") ?? "", role: e.getAttribute("role") ?? "", name: nameOf(e), path: path(e), land: land(e), x: box.left, y: box.top + down, w: box.width, h: box.height, ring: ring(e), seen: seen(e, box), inline, place: e.getAttribute("tabindex") === "-1" };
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
        if (text && !aside(e)) {
          if (e.scrollWidth > e.clientWidth + 2 && /hidden|clip/.test(s.overflowX) && s.display !== "inline") out.push(`cut at the side: ${path(e)} "${words(e).slice(0, 40)}"`);
          if (e.scrollHeight > e.clientHeight + 4 && /hidden|clip/.test(s.overflowY) && s.display !== "inline") out.push(`cut below: ${path(e)} "${words(e).slice(0, 40)}"`);
          for (let x = e.parentElement; x && x !== root; x = x.parentElement) { const o = getComputedStyle(x); if (/hidden|clip/.test(o.overflowX + o.overflowY)) { const b = x.getBoundingClientRect(); if (r.right > b.right + 3 || r.left < b.left - 3 || r.bottom > b.bottom + 4) { out.push(`cut by ${path(x)}: ${path(e)} "${words(e).slice(0, 40)}"`); break; } } if (/auto|scroll/.test(o.overflowX + o.overflowY)) break; }
        }
      }
      const h = innerHeight, bars = [...root.querySelectorAll("*")].filter((e) => shown(e) && /fixed|sticky/.test(getComputedStyle(e).position) && !e.matches("dialog, .ks-skip, .ks-messages")).map((e) => [path(e), e.getBoundingClientRect()]).filter(([, r]) => r.width > w * 0.5 && r.height > h * 0.3).map(([p, r]) => `a bar of ${Math.round((r.height / h) * 100)} % of the height: ${p}`);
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
    if (!s.seen && s.w > 2) out.push(`hidden behind something: ${call(s)}`);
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
