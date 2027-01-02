/**
 * The call on other devices than the computer it was made on: a phone, a slow processor, no graphics card or one that is taken away, a hidden tab, five calls in one page, less motion wished.
 * The built page in Chrome with a made-up caller; the server and a face (recorded pictures) must run already.
 *
 *   BASE=http://127.0.0.1:8962/ LINES=<folder with sizes.wav firm.wav how.wav sterile.wav> OUT=<private folder for pictures> node scripts/verify-devices.mjs [phone slow nogl lost upload hidden hangup five calm]
 *
 * The server: backend/tests/film_server.py with PUBLIC_CALL_GAP_S=0 PUBLIC_CALLS_A_DAY=9999. The pictures show private portraits: never into git.
 */
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "playwright-core";

const BASE = process.env.BASE ?? "http://127.0.0.1:8962/", OUT = process.env.OUT ?? "verify-out", LINES = process.env.LINES;
const wanted = process.argv.slice(2), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
mkdirSync(OUT, { recursive: true });
let bad = 0;
const say = (ok, text) => (console.log(`${ok ? "PASS" : "FAIL"}  ${text}`), ok || bad++, ok);
const tell = (text) => console.log(`----  ${text}`);
async function until(f, what, ms = 25000) {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(30)) {
    const v = await f();
    if (v) return v;
  }
  throw new Error(`waited in vain: ${what}`);
}

/** In the page: the made-up microphone, and a count of what is drawn, heard and left behind. */
const PAGE = ({ gl, room }) => {
  delete window.SpeechRecognition;
  delete window.webkitSpeechRecognition;
  if (!room) localStorage.setItem("uav-room-sound", "off");
  const Real = window.AudioContext, link = AudioNode.prototype.connect, seen = (window.__seen = { alive: [], live: [], long: [], blocks: [], rate: 0, gl: [], every: new Set(), raf: 0, sounds: [] });
  new PerformanceObserver((l) => l.getEntries().forEach((e) => seen.long.push([e.startTime, e.duration]))).observe({ entryTypes: ["longtask"] });
  const get = HTMLCanvasElement.prototype.getContext, draw = WebGL2RenderingContext.prototype.drawArrays, paint = CanvasRenderingContext2D.prototype.drawImage, every = window.setInterval, clear = window.clearInterval, raf = window.requestAnimationFrame;
  HTMLCanvasElement.prototype.getContext = function (kind, ...a) {
    if (/webgl/.test(kind) && gl === "none") return null;
    const g = get.call(this, kind, ...a);
    if (g && /webgl/.test(kind) && !seen.gl.some((r) => r.deref() === g)) seen.gl.push(new WeakRef(g));
    return g;
  };
  WebGL2RenderingContext.prototype.drawArrays = function (...a) {
    if (this.canvas.className === "vs-call__alive") seen.alive.push(performance.now());
    return draw.apply(this, a);
  };
  if (gl === "upload") { // as if the card had no room for the poses
    const put = WebGL2RenderingContext.prototype.texImage3D, error = WebGL2RenderingContext.prototype.getError;
    WebGL2RenderingContext.prototype.texImage3D = function () { this.full = true; void put; };
    WebGL2RenderingContext.prototype.getError = function () { if (!this.full) return error.call(this); this.full = false; return this.OUT_OF_MEMORY; };
  }
  CanvasRenderingContext2D.prototype.drawImage = function (...a) {
    if (this.canvas.dataset.testid) seen.live.push(performance.now());
    return paint.apply(this, a);
  };
  window.setInterval = (...a) => { const id = every(...a); seen.every.add(id); return id; };
  window.clearInterval = (id) => { seen.every.delete(id); clear(id); };
  let hidden = false, waits = [];
  window.requestAnimationFrame = (f) => raf((t) => { seen.raf++; if (hidden) waits.push(f); else f(t); });
  window.__hide = (on) => { // no pictures are asked for in a hidden tab
    hidden = on;
    for (const [name, value] of [["hidden", on], ["visibilityState", on ? "hidden" : "visible"]]) Object.defineProperty(document, name, { configurable: true, get: () => value });
    document.dispatchEvent(new Event("visibilitychange"));
    if (!on) for (const f of waits.splice(0)) requestAnimationFrame(f);
  };
  let mic, out;
  const lines = {};
  navigator.mediaDevices.getUserMedia = async () => {
    if (!mic) {
      mic = new Real({ sampleRate: 48000 });
      out = mic.createMediaStreamDestination();
      const n = mic.createBuffer(1, 48000 * 3, 48000), d = n.getChannelData(0), s = mic.createBufferSource();
      for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * 0.0015; // a quiet room
      s.buffer = n, s.loop = true;
      link.call(s, out);
      s.start();
    }
    await mic.resume();
    return new MediaStream(out.stream.getAudioTracks().map((t) => t.clone()));
  };
  window.__say = async (name) => {
    lines[name] ??= await mic.decodeAudioData(await (await fetch(`/__line/${name}.wav`)).arrayBuffer());
    const s = mic.createBufferSource();
    s.buffer = lines[name];
    link.call(s, out);
    s.start();
    return new Promise((r) => (s.onended = r));
  };
  const module = URL.createObjectURL(new Blob([`registerProcessor("keep", class extends AudioWorkletProcessor {
    constructor() { super(); this.b = new Float32Array(4096); this.n = 0; }
    process([i]) { const c = i[0]; for (let k = 0; k < 128; k++) this.b[this.n++] = c ? c[k] : 0;
      if (this.n === 4096) { this.port.postMessage(this.b); this.n = 0; } return true; } })`], { type: "text/javascript" }));
  window.AudioContext = class extends Real {
    constructor(...a) {
      super(...a);
      seen.sounds.push(new WeakRef(this));
      this.tap = this.createGain();
      void this.audioWorklet.addModule(module).then(() => {
        const k = new AudioWorkletNode(this, "keep", { channelCount: 1, channelCountMode: "explicit" });
        k.port.onmessage = ({ data }) => (seen.rate = this.sampleRate, seen.blocks.push(data));
        link.call(this.tap, k);
        link.call(k, this.destination);
      }).catch(() => undefined);
    }
  };
  AudioNode.prototype.connect = function (to, ...a) {
    if (to instanceof AudioDestinationNode && this.context.tap) link.call(this, this.context.tap);
    return link.call(this, to, ...a);
  };
};

const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: [...(process.env.CHROME_ARGS ?? "").split(" ").filter(Boolean), "--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required", "--mute-audio", "--enable-gpu", "--ignore-gpu-blocklist", "--js-flags=--expose-gc", "--enable-precise-memory-info"] });
async function open({ gl = "", room = false, ...options } = {}) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 720 }, ...options }), page = await ctx.newPage(), errors = [];
  await ctx.addInitScript(PAGE, { gl, room });
  await ctx.route("**/__line/*.wav", (r) => r.fulfill({ contentType: "audio/wav", body: readFileSync(join(LINES, r.request().url().split("/").pop())) }));
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && !/favicon|404/.test(m.text()) && errors.push(m.text()));
  await page.goto(BASE);
  const call = page.locator(".vs-call"), of = (name) => call.getAttribute(name, { timeout: 500 }).catch(() => "gone");
  const me = {
    ctx, page, errors, state: () => of("data-state"), picture: () => of("data-picture"), cdp: await ctx.newCDPSession(page),
    alive: () => page.evaluate(() => document.querySelector(".vs-call__alive")?.dataset.on === "true"),
    until: (state, ms) => until(async () => (await of("data-state")) === state, state, ms),
    shot: (name) => page.screenshot({ path: join(OUT, `${name}.png`) }),
    line: (name) => page.evaluate((n) => window.__say(n), name),
    async start(name = "Jarvis", again = false) {
      if (again) await page.getByRole("button", { name: "Call again" }).click();
      else await page.locator("#modules .hm-module, .vs-card").getByRole("button", { name: `Talk to ${name}` }).click();
      await page.locator(".uav-dialog").getByRole("button", { name: "Start the call" }).click({ timeout: 8000 }).catch(async (e) => { await me.shot("no-sheet"); throw e; });
      const go = page.getByRole("button", { name: "Join the call", exact: true });
      await until(() => go.isEnabled(), "the microphone");
      await go.click();
      await until(async () => (await call.count()) > 0, "the call");
      if (name === "Jarvis") await until(async () => (await me.picture()) === "live", "the live picture", 30000);
      else await page.getByRole("button", { name: "Talk by voice now" }).click({ timeout: 20000 }).catch(() => tell(`${name}: no line about the video`));
      await me.until("speaking");
    },
    end: () => page.getByRole("button", { name: "End", exact: true }).click({ timeout: 1500 }),
    close: async () => { // hung up first: a place that is left without a word makes the next visitor wait
      await me.end().catch(() => undefined);
      await sleep(900);
      await ctx.close();
    },
  };
  return me;
}

/** Boxes on the page, and which button can be hit. */
const LAYOUT = () => {
  const box = (e) => { const r = e?.getBoundingClientRect(); return r && r.width ? [r.left, r.top, r.right, r.bottom].map(Math.round) : null; };
  const scene = document.querySelector(".vs-call__scene"), at = (s) => box(document.querySelector(s));
  const free = (e) => { const r = e.getBoundingClientRect(), hit = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2); return !!hit && (e === hit || e.contains(hit)); };
  return {
    screen: [innerWidth, innerHeight], scroll: [document.documentElement.scrollWidth, document.documentElement.scrollHeight], scene: box(scene), picture: at(".vs-call__picture"), words: [...document.querySelectorAll(".vs-caption")].map(box), table: at(".uav-room__table"), you: at(".vs-call__you"),
    label: at(".vs-call__label"), seen: free(document.querySelector(".vs-call__label")), alive: (({ width, height }) => [width, height])(document.querySelector(".vs-call__alive") ?? {}),
    buttons: [...document.querySelectorAll(".vs-round")].map((b) => [b.getAttribute("aria-label"), Math.round(b.getBoundingClientRect().width), free(b)]),
  };
};
/** The sound of the page since block `from`: its silences between loud parts, in ms. */
const SILENT = (from) => {
  const { blocks, rate } = window.__seen, out = [];
  let quiet = 0, loud = false;
  for (const b of blocks.slice(from)) for (const x of b) if (Math.abs(x) < 1e-5) quiet++;
    else { if (loud && quiet > rate * 0.02) out.push(Math.round((1000 * quiet) / rate)); quiet = 0; loud = true; }
  return out;
};

const TESTS = {
  async phone() {
    for (const [w, h] of [[390, 844], [844, 390]]) for (const who of ["Jarvis", "Nancy"]) {
      const c = await open({ viewport: { width: w, height: h }, deviceScaleFactor: 3, isMobile: true, hasTouch: true }), name = `${who.toLowerCase()}-${w}x${h}`;
      await c.start(who);
      await sleep(1500);
      await c.shot(`${name}-speaks`);
      await c.until("listening");
      await sleep(600);
      await c.line("sizes");
      await c.until("speaking");
      await sleep(1800);
      await c.shot(`${name}-table`);
      const l = await c.page.evaluate(LAYOUT);
      tell(`${name} ${JSON.stringify(l)}`);
      say(l.seen, `${name}: the label "AI avatar" is seen`);
      say(l.buttons.every((b) => b[2] && b[1] >= 44), `${name}: every button can be touched, none below 44 points`);
      say(l.scroll[0] <= l.screen[0] && l.scroll[1] <= l.screen[1], `${name}: nothing stands beyond the screen`);
      say(!c.errors.length, `${name}: no error ${c.errors.join("; ")}`);
      await c.close();
    }
  },
  async slow() {
    for (const rate of (process.env.RATES ?? "1,4,6").split(",").map(Number)) {
      const c = await open({ viewport: { width: 1280, height: 720 } });
      await c.start();
      await c.until("listening");
      await c.cdp.send("Emulation.setCPUThrottlingRate", { rate });
      const mark = () => c.page.evaluate(() => [performance.now(), window.__seen.blocks.length]);
      const since = (from) => c.page.evaluate(([t]) => { const s = window.__seen, d = (performance.now() - t) / 1000, after = (l) => l.filter((x) => (x[0] ?? x) >= t), long = after(s.long).map((x) => Math.round(x[1])); return { alive: +(after(s.alive).length / d).toFixed(1), live: +(after(s.live).length / d).toFixed(1), long: long.length, most: Math.max(0, ...long), share: +(long.reduce((a, b) => a + b, 0) / d / 10).toFixed(0) }; }, from);
      let from = await mark();
      await sleep(5000);
      const rest = await since(from);
      await c.line("firm");
      await c.until("speaking", 40000);
      from = await mark();
      await sleep(1000);
      await until(async () => (await c.state()) !== "speaking", "the end of the answer", 40000);
      const talk = await since(from), holes = await c.page.evaluate(SILENT, from[1]);
      tell(`processor ${rate}x slower: listening ${JSON.stringify(rest)}, speaking ${JSON.stringify(talk)}, silences ${JSON.stringify(holes)}, points ${await c.page.evaluate(() => document.querySelector(".vs-call__alive")?.width)}, face ${await c.alive()}`);
      say(!c.errors.length, `slow ${rate}: no error ${c.errors.join("; ")}`);
      await c.close();
    }
  },
  async nogl() {
    const c = await open({ gl: "none" });
    await c.start();
    await c.until("listening");
    await c.line("how");
    await c.until("speaking");
    await sleep(900);
    await c.shot("nogl-speaks");
    await c.until("listening");
    await sleep(500);
    await c.shot("nogl-listens");
    say(!(await c.alive()) && !c.errors.length, `without WebGL: the photo, no error ${c.errors.join("; ")}`);
    await c.close();
  },
  async upload() {
    const c = await open({ gl: "upload" });
    await c.start();
    await c.until("listening");
    await sleep(700);
    await c.shot("upload-listens");
    say(!(await c.alive()), "no room for the poses on the card: the photo stays");
    say(!c.errors.length, `upload: no error ${c.errors.join("; ")}`);
    await c.close();
  },
  async lost() {
    const c = await open(), all = (what) => c.page.evaluate((what) => { window.__lose ??= window.__seen.gl.map((r) => r.deref()).filter((g) => g && !g.isContextLost()).map((g) => g.getExtension("WEBGL_lose_context")); for (const l of window.__lose) try { l[what](); } catch { /* it may not come back */ } return window.__lose.length; }, what);
    await c.start();
    await c.until("listening");
    await sleep(500);
    say(await c.alive(), "the listening face is there");
    tell(`${await all("loseContext")} WebGL contexts taken away while he listens`);
    await sleep(400);
    await c.shot("lost-listens");
    say(!(await c.alive()), "WebGL lost: the photo is seen");
    await c.line("how");
    await c.until("speaking");
    await sleep(900);
    await c.shot("lost-speaks");
    await c.until("listening");
    await all("restoreContext");
    say(await until(() => c.alive(), "the face", 6000).catch(() => false), "WebGL is back: the face moves again");
    await c.page.evaluate(() => (window.__lose = null));
    await c.line("firm");
    await c.until("speaking");
    await sleep(1200);
    await all("loseContext");
    await sleep(300);
    await c.shot("lost-in-a-word");
    await all("restoreContext");
    await c.until("listening");
    await sleep(900);
    await c.shot("lost-after");
    say(await c.alive(), "lost and back in the middle of a word: he listens again");
    say(!c.errors.length, `lost: no error ${c.errors.join("; ")}`);
    await c.close();
  },
  async hidden() {
    const c = await open(), hide = (on) => c.page.evaluate((on) => window.__hide(on), on); // headless Chrome hides no page: what a hidden one does is made up
    await c.start();
    await c.until("listening");
    await hide(true);
    await c.line("firm");
    await c.until("speaking");
    await sleep(2500);
    await hide(false);
    await sleep(400);
    await c.shot("hidden-back-in-a-word");
    await c.until("listening");
    await sleep(800);
    await c.shot("hidden-after");
    say(await c.alive() && !c.errors.length, `hidden and shown again in the middle of an answer: he listens, no error ${c.errors.join("; ")}`);
    await c.close();
  },
  async hangup() {
    for (const when of ["listening", "thinking", "speaking"]) {
      const c = await open();
      await c.start();
      await c.until("listening");
      if (when !== "listening") {
        await c.line("firm");
        await c.until(when);
        if (when === "speaking") await sleep(900);
      }
      await c.end();
      await sleep(900);
      const left = await c.page.evaluate(async () => { const s = window.__seen, n = s.raf, t = [s.alive.length, s.live.length]; await new Promise((r) => setTimeout(r, 1000)); return { drawings: s.alive.length + s.live.length - t[0] - t[1], raf: s.raf - n, intervals: s.every.size, sounds: s.sounds.filter((x) => x.deref() && x.deref().state !== "closed").length, gl: s.gl.filter((x) => x.deref() && !x.deref().isContextLost()).length }; });
      say(!left.drawings && !left.raf && !left.gl && !left.sounds && !c.errors.length, `hung up while ${when}: ${JSON.stringify(left)} ${c.errors.join("; ")}`);
      await c.close();
    }
  },
  async five() {
    const c = await open(), rows = [];
    for (let i = 0; i < 5; i++) {
      await c.start("Jarvis", i > 0);
      await c.until("listening");
      await c.line("how");
      await c.until("speaking");
      await sleep(800);
      say(await c.alive(), `call ${i + 1}: the listening face runs`);
      await c.end();
      await sleep(1200);
      rows.push(await c.page.evaluate(async () => { const s = window.__seen; const live = s.gl.filter((x) => x.deref() && !x.deref().isContextLost()).length; window.__seen.blocks.length = 0; gc(); await new Promise((r) => setTimeout(r, 300)); gc(); return { "MB": +(performance.memory.usedJSHeapSize / 1e6).toFixed(1), "WebGL left": live, "after gc": s.gl.filter((x) => x.deref() && !x.deref().isContextLost()).length, intervals: s.every.size, sounds: s.sounds.filter((x) => x.deref() && x.deref().state !== "closed").length }; }));
    }
    console.table(rows);
    say(rows.at(-1)["WebGL left"] === 0 && rows.at(-1).MB - rows[0].MB < 8 && !c.errors.length, `five calls in one page: ${(rows.at(-1).MB - rows[0].MB).toFixed(1)} MB more after the fifth than after the first ${c.errors.join("; ")}`);
    await c.close();
  },
  async calm() {
    const c = await open({ reducedMotion: "reduce" });
    await c.start();
    await c.until("listening");
    await c.line("how");
    await c.until("speaking");
    await sleep(900);
    await c.shot("calm-speaks");
    await c.until("listening");
    await sleep(500);
    await c.shot("calm-listens");
    say(!(await c.alive()) && !c.errors.length, `less motion wished: the photo stands still, the lips move ${c.errors.join("; ")}`);
    await c.close();
  },
};
try {
  for (const name of wanted.length ? wanted : Object.keys(TESTS)) await TESTS[name]().catch((e) => say(false, `${name}: ${String(e).slice(0, 300)}`));
} finally {
  await browser.close();
}
process.exitCode = bad ? 1 : 0;
