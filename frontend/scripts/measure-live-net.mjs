// How a live video call travels over a slow line: the real server and page, a film in place of the face model (backend/tests/live_net_server.py), a phone-sized
// screen, a fake microphone, and between them a line with a speed, a way and an outage. No network, no GPU.
//     npx vite build; PYTHON=... node scripts/measure-live-net.mjs <film.mp4> <outDir> [line] [seconds of a call] [dist]
//   line: free | 4m (4 Mbit/s, 60 ms) | 1m6 (1.6 Mbit/s, 150 ms) | 700k (0.7 Mbit/s, 200 ms) | cut (4 Mbit/s with an outage of 2 s) | devtools (as 1m6, but by the DevTools of Chrome)
//   env:  FACE_WIRE=jpeg|h264 FACE_LINE=3000,250  the session of the real face server, over a line of its own (kbit/s, ms there and back) to the website's server
//         LIVE_PICTURES=small  the way for slow lines     NO_WEBCODECS=1  a browser that cannot play H.264     SLOW_CPU=4  a processor four times slower
import { spawn } from "node:child_process";
import { mkdirSync, readdirSync, writeFileSync } from "node:fs";
import net from "node:net";
import { resolve } from "node:path";
import { chromium } from "playwright-core";

const [film, out = "verify-out/live-net", name = "4m", seconds = "120", dist = "dist"] = process.argv.slice(2);
const LINES = {
  free: { kbit: 1e6, up: 1e6, way: 0 },
  "4m": { kbit: 4000, up: 1000, way: 60 },
  "1m6": { kbit: 1600, up: 750, way: 150 },
  "700k": { kbit: 700, up: 400, way: 200 },
  cut: { kbit: 4000, up: 1000, way: 60, cut: 2000 },
  devtools: { kbit: 1e6, up: 1e6, way: 0 },
};
const LINE = LINES[name], PORT = Number(process.env.PORT ?? 8971), QUEUE = 64 * 1024; // so much waits in the network before the sender feels it
const OUT = resolve(out);
mkdirSync(OUT, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(f, what, ms = 20000) {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(50)) {
    const v = await f().catch(() => null);
    if (v) return v;
  }
  throw new Error(`waited in vain: ${what}`);
}

// ---- the line ----
let outage = false;
const down = new Map(); // tenth of a second -> bytes that reached the browser
const tenth = () => Math.floor(Date.now() / 100);
const way = (kbit) => ({ kbit, tokens: 0, last: performance.now() }); // all connections share it
const DOWN = way(LINE.kbit), UP = way(LINE.up);
function carry(from, to, line, count) {
  const waiting = [], flying = [];
  let size = 0, over = false;
  from.on("data", (d) => {
    waiting.push(d);
    size += d.length;
    if (size > QUEUE) from.pause();
  });
  from.on("close", () => (over = true));
  const id = setInterval(() => {
    const now = performance.now();
    line.tokens = outage ? 0 : Math.min(line.tokens + (line.kbit * (now - line.last)) / 8, Math.max(3000, (line.kbit * 30) / 8));
    line.last = now;
    while (waiting.length && line.tokens > 0 && !outage) {
      const n = Math.min(waiting[0].length, Math.ceil(line.tokens));
      flying.push([now + LINE.way / 2, waiting[0].subarray(0, n)]);
      if (n === waiting[0].length) waiting.shift();
      else waiting[0] = waiting[0].subarray(n);
      line.tokens -= n;
      size -= n;
    }
    if (size < QUEUE / 2 && from.isPaused()) from.resume();
    while (flying.length && flying[0][0] <= now) {
      const d = flying.shift()[1];
      if (count) down.set(tenth(), (down.get(tenth()) ?? 0) + d.length);
      if (!to.destroyed) to.write(d);
    }
    if ((over && !waiting.length && !flying.length) || to.destroyed) {
      clearInterval(id);
      to.end();
    }
  }, 2);
}
const line = net.createServer((c) => {
  const s = net.connect(PORT + 1, "127.0.0.1");
  c.setNoDelay(true);
  s.setNoDelay(true);
  for (const x of [c, s]) x.on("error", () => x.destroy());
  carry(c, s, UP, false);
  carry(s, c, DOWN, true);
}).listen(PORT + 2, "127.0.0.1");

// ---- the server ----
const server = spawn(process.env.PYTHON ?? "python", ["-m", "tests.live_net_server", String(PORT), resolve(dist), seconds, resolve(film)], { cwd: resolve("../backend"), stdio: ["pipe", "pipe", "pipe"] });
let said = "";
server.stdout.on("data", (d) => (said += d));
server.stderr.on("data", (d) => (said += d));
const cpu = async () => {
  const n = said.length;
  server.stdin.write("!cpu\n");
  return Number(await until(async () => /cpu ([\d.]+)/.exec(said.slice(n))?.[1], "the processor time"));
};

const face = async () => {
  const n = said.length;
  server.stdin.write("!face\n");
  return Number(await until(async () => /face (\d+)/.exec(said.slice(n))?.[1], "the bytes of the face server"));
};

// ---- what the page does, on one clock ----
const WATCH = ({ noDecoder }) => {
  if (noDecoder) delete window.VideoDecoder;
  const w = (window.__w = { draws: [], said: [], spoke: [] });
  const draw = CanvasRenderingContext2D.prototype.drawImage;
  CanvasRenderingContext2D.prototype.drawImage = function (img, ...rest) {
    if (img instanceof ImageBitmap && this.canvas.dataset.testid === "live-avatar-canvas") w.draws.push(performance.now());
    return draw.call(this, img, ...rest);
  };
  const send = WebSocket.prototype.send;
  WebSocket.prototype.send = function (x) {
    if (typeof x === "string" && !x.includes('"ping"')) w.said.push([performance.now(), JSON.parse(x)]);
    return send.call(this, x);
  };
  let ctx, mic;
  navigator.mediaDevices.getUserMedia = async () => {
    if (!ctx) {
      ctx = new AudioContext();
      mic = ctx.createMediaStreamDestination();
    }
    await ctx.resume();
    return new MediaStream(mic.stream.getAudioTracks().map((t) => t.clone()));
  };
  window.__speak = async (url) => {
    const s = ctx.createBufferSource();
    s.buffer = await ctx.decodeAudioData(await (await fetch(url)).arrayBuffer());
    s.connect(mic);
    w.spoke.push(performance.now() + (s.buffer.getChannelData(0).findIndex((x) => Math.abs(x) > 0.02) / s.buffer.sampleRate) * 1000); // the first sound of him
    s.start(0, 0, 2.5);
  };
};

const sum = (a) => a.reduce((x, y) => x + y, 0);
const part = (a, p) => [...a].sort((x, y) => x - y)[Math.min(a.length - 1, Math.floor(a.length * p))] ?? null;
const round = (x, n = 0) => (x === null || x === undefined || Number.isNaN(x) ? null : Number(x.toFixed(n)));
let browser;
try {
  await until(async () => said.includes("ready"), "the server", 60000);
  browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"] });
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
  await context.addInitScript(WATCH, { noDecoder: !!process.env.NO_WEBCODECS });
  const page = await context.newPage(), errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  const loads = [];
  page.on("requestfinished", async (r) => loads.push([Date.now(), r.url().split("/").pop(), (await r.sizes().catch(() => null))?.responseBodySize]));
  await page.goto(`http://127.0.0.1:${PORT + 2}/`, { timeout: 120000, waitUntil: "networkidle" });
  const voice = readdirSync("public/assets/sofia/v3", { recursive: true }).map((f) => String(f).replaceAll("\\", "/")).find((f) => /\.(mp3|m4a|ogg|opus|wav)$/.test(f));
  await page.evaluate(async (u) => (await fetch(u)).arrayBuffer(), `/assets/sofia/v3/${voice}`); // in the cache before the line is measured
  await page.locator("#modules .hm-module, .vs-card").getByRole("button", { name: "Talk to Nancy" }).click();
  await page.locator(".uav-dialog").getByRole("button", { name: "Start the call" }).click();
  const join = page.getByRole("button", { name: "Join the call", exact: true });
  await until(() => join.isEnabled(), "the microphone");
  const cdp = await context.newCDPSession(page);
  if (name === "devtools") {
    await cdp.send("Network.enable");
    await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 150, downloadThroughput: 200000, uploadThroughput: 93750 });
  }
  if (process.env.SLOW_CPU) await cdp.send("Emulation.setCPUThrottlingRate", { rate: Number(process.env.SLOW_CPU) });
  const joined = Date.now();
  await join.click();
  // what the session itself says, not how the page looks
  const state = () => page.evaluate(() => {
    const said = window.__w.said.map(([, m]) => m);
    const last = said.filter((m) => m.type === "playback").at(-1);
    return last?.event === "started" ? "speaking" : said.some((m) => m.type === "live_media") ? "listening" : "preparing";
  });
  await until(async () => (await state()) !== "preparing", "the video", 60000);
  const from = tenth(), cpu0 = await cpu(), face0 = await face(), t0 = Date.now(), w0 = await page.evaluate(() => performance.now());
  const say = () => page.evaluate((u) => window.__speak(u), `/assets/sofia/v3/${voice}`);
  const asked = [], cuts = [];
  let gaveUp = "";
  for (let n = 1; Date.now() - t0 < Number(seconds) * 1000 - 25000; n++) {
    try {
      await until(async () => (await state()) === "listening", "his turn to listen", 40000);
    } catch (e) {
      gaveUp = e.message;
      break;
    }
    await sleep(800);
    server.stdin.write("How are you today?\n");
    await say();
    asked.push(n);
    try {
      await until(async () => (await state()) === "speaking", "an answer", 30000);
    } catch (e) {
      gaveUp = e.message; // the call is of no use any more: the numbers until here count
      break;
    }
    if (name === "cut" && n % 2) {
      await sleep(n % 4 === 1 ? 1500 : 4000);
      cuts.push(await page.evaluate(() => performance.now()));
      outage = true;
      await sleep(LINE.cut);
      outage = false;
    } else if (n % 2 === 0) {
      await sleep(n % 4 ? 1500 : 3500);
      server.stdin.write("And tomorrow?\n");
      await say();
      await sleep(1500);
    }
    if (n === 1) await page.screenshot({ path: `${OUT}/${name}.png` });
  }
  const took = (Date.now() - t0) / 1000, used = (await cpu()) - cpu0, came = (await face()) - face0, to = tenth();
  const w = await page.evaluate(() => window.__w);
  // ---- the numbers ----
  const bits = [];
  for (let i = from; i + 10 <= to; i += 10) bits.push((sum(Array.from({ length: 10 }, (_, j) => down.get(i + j) ?? 0)) * 8) / 1e6);
  const turns = new Map();
  for (const [t, m] of w.said) {
    if (m.type === "playback") Object.assign(turns.get(m.turn_id) ?? turns.set(m.turn_id, {}).get(m.turn_id), { [m.event]: t }, m.event === "ended" ? { gaps: m.gap_count, gap: m.gap_max_ms } : {});
    if (m.type === "avatar_stats") Object.assign(turns.get(m.turn_id) ?? turns.set(m.turn_id, {}).get(m.turn_id), { stats: m });
  }
  const own = [...turns.values()].filter((t) => t.started > w0), still = [], quiet = []; // a pause of the picture belongs to where it begins
  const draws = w.draws.filter((t) => t > w0);
  for (let i = 1; i < draws.length; i++) {
    const talks = own.some((t) => draws[i - 1] >= t.started && draws[i - 1] < (t.ended ?? t.stopped ?? Infinity) - 60);
    (talks ? still : quiet).push(draws[i] - draws[i - 1]);
  }
  const silent = own.filter((t) => t.stopped).map((t) => t.stopped - part(w.spoke.filter((s) => s < t.stopped), 1));
  const stats = own.map((t) => t.stats).filter(Boolean);
  const result = {
    line: name, way: process.env.LIVE_PICTURES === "small" ? (process.env.NO_WEBCODECS ? "small JPEG" : "small H.264") : "today", seconds: round(took), answers: own.length,
    ...(process.env.FACE_LINE ? { face_line: process.env.FACE_LINE, face_wire: process.env.FACE_WIRE, face_mbit_mean: round((came * 8) / 1e6 / took, 2) } : {}),
    mbit_mean: round(sum(bits) / bits.length, 2), mbit_most: round(Math.max(...bits), 2),
    pictures_a_second: round(sum(stats.map((s) => s.fps_delivered ?? 0)) / stats.length, 1),
    late_draws: sum(stats.map((s) => s.late_draws)), missing: sum(stats.filter((s) => !s.interrupted).map((s) => Math.max(0, s.expected_frames - s.frames_drawn))),
    stalls_talking: still.filter((x) => x > 250).length, longest_talking_ms: round(Math.max(0, ...still)), stalls_listening: quiet.filter((x) => x > 400).length, longest_listening_ms: round(Math.max(0, ...quiet)),
    sound_gaps: sum(own.map((t) => t.gaps ?? 0)), longest_gap_ms: Math.max(0, ...own.map((t) => t.gap ?? 0)),
    hold_ms: round(part(stats.map((s) => s.hold_ms).filter((x) => x !== null), 0.5)), started_without_picture: stats.filter((s) => s.released_by === "timeout").length,
    lips_off_ms_mean: round(sum(stats.map((s) => s.offset_ms_mean_abs ?? 0)) / stats.length), lips_off_ms_p95: round(Math.max(0, ...stats.map((s) => s.offset_ms_p95_abs ?? 0))),
    silent_after_ms: silent.map((x) => round(x)), loaded_in_the_call: loads.filter(([t]) => t > joined).map(([, u, n]) => `${u} ${n}`), server_cpu_percent: round((used * 100) / took, 1), outages: cuts.length, gave_up: gaveUp, page_errors: errors,
  };
  writeFileSync(`${OUT}/${name}-${result.way.replaceAll(/\W/g, "")}${process.env.FACE_WIRE ? "-face-" + process.env.FACE_WIRE : ""}.json`, JSON.stringify({ result, bits, turns: own }, null, 1));
  console.log(JSON.stringify(result));
  await page.getByRole("button", { name: "End", exact: true }).click().catch(() => undefined);
  await sleep(1500);
  console.log(said.split("\n").filter((l) => /lane|relayed|Error|Traceback/.test(l)).join("\n"));
} catch (e) {
  console.error(e, said.slice(-3000));
  process.exitCode = 1;
} finally {
  await browser?.close();
  server.kill();
  line.close();
}
process.exit();
