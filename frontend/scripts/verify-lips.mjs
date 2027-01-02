// Voice and lips of a live video call belong together, and there are never two faces over each other: a real browser, the real server, and a made-up face server that is late and
// sends in bursts (backend/tests/late_face_server.py). No GPU, no network. A good minute.
//     npm run build; node scripts/verify-lips.mjs [outDir] [Jarvis|Nancy] [dist]
//   env: BACKEND=<folder>  another copy of the backend, to compare;  ONLY_NUMBERS=1  no verdict, for a state before a change;  KEEP=1  the pictures around the changes as files
import { spawn } from "node:child_process";
import { mkdirSync, readdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { chromium } from "playwright-core";

const [out = "verify-out/lips", name = "Jarvis", dist = "dist"] = process.argv.slice(2);
const OUT = resolve(out), PORT = Number(process.env.PORT ?? 8941);
mkdirSync(OUT, { recursive: true });
const ASKED = { 2: ["a question of the cards", "What sizes does the Brisk Flow come in?"], 3: ["open talk", "Why is the sky so blue today?"], 4: ["first pictures late", "What sizes does the Brisk Flow come in?"], 5: ["a pause in the line", "What sizes does the Brisk Flow come in?"], 6: ["a pause in the voice", "What sizes does the Brisk Flow come in?"], 7: ["a slow line, all late", "What sizes does the Brisk Flow come in?"] };
/** Answer 6 comes to the page like one of two sentences: its first 2 s, and the rest, sound and pictures, only 1.2 s after they were heard. */
const PAUSE = { turn: 6, after: 2, s: 1.2 };
/** Answer 7: the owner's call of 30 December 2026, 8:50. Its first pictures come later than the voice once waited, and the ones after them no quicker. */
const LATE = "4:2.4,5:0:0.9,7:2.6:0:0.7:0.7:0.7:0.7:0.7:0.7";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(f, what, ms = 20000) {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(50)) {
    const v = await f().catch(() => null);
    if (v) return v;
  }
  throw new Error(`waited in vain: ${what}`);
}
let passed = 0;
const failures = [], errors = [];
const check = (what, ok, extra = "") => (console.log(`${ok ? "ok  " : process.env.ONLY_NUMBERS ? "no  " : "FAIL"} ${what}${extra ? `: ${extra}` : ""}`), ok ? passed++ : failures.push(what));

/** In the page: when which sound begins, and with every picture of the screen what the canvas shows. */
const WATCH = (PAUSE) => {
  const w = (window.__w = { sounds: [], turns: {}, seen: [], metrics: {} });
  const Socket = window.WebSocket;
  window.WebSocket = class extends Socket {
    constructor(...a) {
      super(...a);
      this.addEventListener("message", (e) => {
        if (typeof e.data !== "string" || !e.data.includes('"metrics"')) return;
        const m = JSON.parse(e.data);
        if (m.type === "metrics") w.metrics[m.turn_id] = m;
      });
    }
    set onmessage(take) {
      const sound = [], kept = [], cut = 8 + PAUSE.after * 48000;
      let came = false;
      const wait = () => {
        const t = w.turns[PAUSE.turn];
        if (!t || performance.now() < t.from + (PAUSE.after + PAUSE.s) * 1000) return setTimeout(wait, 10);
        came = true;
        for (const data of [...sound, ...kept]) take({ data });
      };
      super.onmessage = (e) => {
        if (came) return take(e);
        if (typeof e.data === "string") return sound.length && e.data.includes('"turn_audio_done"') ? void kept.push(e.data) : take(e);
        const v = new DataView(e.data), face = v.getUint32(0, true) === 0xaf00af00;
        if (face && v.getUint8(4) === 1 && v.getUint32(5, true) === PAUSE.turn && v.getUint32(9, true) >= PAUSE.after * 25) return void kept.push(e.data);
        if (face || v.getUint32(0, true) !== PAUSE.turn) return take(e);
        if (sound.length) return void sound.push(e.data);
        if (e.data.byteLength <= cut) return take(e);
        const head = new Uint8Array(e.data, 0, 8), tail = new Uint8Array(e.data, cut), b = new Uint8Array(8 + tail.length);
        b.set(head);
        b.set(tail, 8);
        sound.push(b.buffer);
        take({ data: e.data.slice(0, cut) });
        wait();
      };
    }
    send(x) {
      if (typeof x === "string" && x.includes('"playback"')) {
        const m = JSON.parse(x);
        if (m.event === "started") w.turns[m.turn_id] = { ctx: w.last, first: w.sounds.length - 1, from: performance.now() };
        else if (w.turns[m.turn_id]) w.turns[m.turn_id].to = performance.now();
      }
      return super.send(x);
    }
  };
  let mic, line;
  const start = AudioBufferSourceNode.prototype.start;
  AudioBufferSourceNode.prototype.start = function (at = 0, ...rest) {
    if (this.context !== mic && !this.loop) { // what goes round is the room, not his voice
      w.last = this.context;
      w.sounds.push({ at, s: this.buffer.duration });
    }
    return start.call(this, at, ...rest);
  };
  /** The second of the answer that is heard at this moment, from its pieces of sound themselves; in a pause it stands still. */
  const heard = (t, now) => {
    let at = -1, before = 0;
    for (const p of w.sounds.slice(t.first)) {
      if (now >= p.at) at = before + Math.min(now - p.at, p.s);
      before += p.s;
    }
    return at;
  };
  const look = () => {
    requestAnimationFrame(look);
    const c = document.querySelector('[data-testid="live-avatar-canvas"]');
    const turn = Object.entries(w.turns).find(([, t]) => t.to === undefined);
    if (!c || !turn || c.closest("[hidden]")) return;
    const layer = getComputedStyle(c.parentElement), own = getComputedStyle(c), g = c.getContext("2d"), [n, t] = turn;
    const dot = (x, y) => [...g.getImageData(Math.round(x * c.width), Math.round(y * c.height), 1, 1).data];
    const [r, gr, b] = dot(0.5, 0.2);
    let k = 0;
    for (let bit = 0; bit < 10; bit++) if (dot((56 + 16 * bit) / 256, 0.5)[0] > 128) k |= 1 << bit;
    const now = t.ctx.getOutputTimestamp();
    w.seen.push({ n: Number(n), ms: performance.now(), at: heard(t, now.contextTime + (performance.now() - now.performanceTime) / 1000), shown: own.visibility === "visible" ? Number(layer.opacity) * Number(own.opacity) : 0, blue: (b - 60) / 140, k: gr > b ? k : null, r });
  };
  requestAnimationFrame(look);
  navigator.mediaDevices.getUserMedia = async () => {
    if (!mic) {
      mic = new AudioContext();
      line = mic.createMediaStreamDestination();
    }
    await mic.resume();
    return new MediaStream(line.stream.getAudioTracks().map((t) => t.clone()));
  };
  window.__speak = async (url) => {
    const s = mic.createBufferSource();
    s.buffer = await mic.decodeAudioData(await (await fetch(url)).arrayBuffer());
    s.connect(line);
    s.start(0, 0, 2.5);
  };
};

const python = process.env.PYTHON ?? "python";
const server = spawn(python, ["-m", "tests.late_face_server", String(PORT), resolve(dist), "120"], { cwd: resolve(process.env.BACKEND ?? "../backend"), stdio: ["pipe", "pipe", "pipe"], env: { ...process.env, LATE } });
let said = "";
server.stdout.on("data", (d) => (said += d));
server.stderr.on("data", (d) => (said += d));
let browser;
try {
  await until(async () => said.includes("ready"), "the server", 30000);
  browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required", "--mute-audio"] });
  const page = await (await browser.newContext({ viewport: { width: 1000, height: 640 } })).newPage();
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.addInitScript(WATCH, PAUSE);
  await page.goto(`http://127.0.0.1:${PORT + 1}/`);
  const spoken = `/assets/sofia/v3/${readdirSync("public/assets/sofia/v3", { recursive: true }).map((f) => String(f).replaceAll("\\", "/")).find((f) => /\.(mp3|m4a|ogg|opus|wav)$/.test(f))}`;
  await page.locator("#modules .hm-module, .vs-card").getByRole("button", { name: `Talk to ${name}` }).click();
  await page.locator(".uav-dialog").getByRole("button", { name: "Start the call" }).click();
  const join = page.getByRole("button", { name: "Join the call", exact: true });
  await until(() => join.isEnabled(), "the microphone");
  const cdp = await page.context().newCDPSession(page);
  const shots = [];
  cdp.on("Page.screencastFrame", (f) => {
    shots.push([f.metadata.timestamp * 1000, f.data]);
    void cdp.send("Page.screencastFrameAck", { sessionId: f.sessionId }).catch(() => undefined);
  });
  await join.click();
  const joined = Date.now();
  await until(async () => (await page.locator(".vs-call").getAttribute("data-picture")) === "live", "the live picture");
  const pictureAt = Date.now();
  const spot = await page.evaluate(() => { // the wall beside the head: nothing moves there, so only a change of the picture changes its colour
    const r = document.querySelector(".vs-call__live").getBoundingClientRect();
    return [r.left + r.width * 0.15, r.top + r.height * 0.3].map((x, i) => x / [innerWidth, innerHeight][i]);
  });
  const origin = await page.evaluate(() => performance.timeOrigin);
  await cdp.send("Page.startScreencast", { format: "jpeg", quality: 70, everyNthFrame: 1 });
  await cdp.send("Performance.enable");
  const spent = async () => Object.fromEntries((await cdp.send("Performance.getMetrics")).metrics.filter((m) => /^(ScriptDuration|TaskDuration|Timestamp)$/.test(m.name)).map((m) => [m.name, m.value]));
  const work0 = await spent();
  const notices = new Set();
  const over = (n) => until(async () => {
    const x = await page.locator(".vs-caption--notice").innerText({ timeout: 20 }).catch(() => "");
    if (x) notices.add(x);
    return page.evaluate((m) => window.__w.turns[m]?.to, n);
  }, `the end of answer ${n}`, 30000);
  await over(1);
  for (const [n, [, words]] of Object.entries(ASKED)) {
    await sleep(700);
    server.stdin.write(`${words}\n`);
    await page.evaluate((u) => window.__speak(u), spoken);
    await over(Number(n));
  }
  await sleep(700);
  const work1 = await spent();
  await cdp.send("Page.stopScreencast");
  const w = await page.evaluate(() => ({ seen: window.__w.seen, metrics: window.__w.metrics, turns: Object.fromEntries(Object.entries(window.__w.turns).map(([n, t]) => [n, { from: t.from, to: t.to }])) }));

  // ---- what the eyes got: the wall in the film of the screen is the room, green (speaks), blue (listens) or something between ----
  const lab = await (await browser.newContext()).newPage();
  const colours = [];
  for (let i = 0; i < shots.length; i += 60) {
    colours.push(...await lab.evaluate(async ({ part, spot }) => {
      const g = new OffscreenCanvas(8, 8).getContext("2d", { willReadFrequently: true });
      return Promise.all(part.map(async (s) => {
        const im = await createImageBitmap(await (await fetch(`data:image/jpeg;base64,${s}`)).blob());
        g.drawImage(im, spot[0] * im.width - 2, spot[1] * im.height - 2, 4, 4, 0, 0, 1, 1);
        return [...g.getImageData(0, 0, 1, 1).data].slice(0, 3);
      }));
    }, { part: shots.slice(i, i + 60).map((s) => s[1]), spot }));
  }
  const far = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]), GREEN = [30, 180, 60], BLUE = [20, 60, 200];
  const plain = colours.filter((c) => far(c, GREEN) > 60 && far(c, BLUE) > 60);
  const room = [0, 1, 2].map((i) => plain.map((c) => c[i]).sort((a, b) => a - b)[Math.floor(plain.length / 2)] ?? 0);
  const pure = [GREEN, BLUE, ...(name === "Jarvis" ? [room] : [])];
  const mixed = shots.map(([ms], i) => [ms - origin, colours[i]]).filter(([, c]) => Math.min(...pure.map((p) => far(c, p))) > 34);

  /** So long he was heard while no lips were seen: the voice went on between two pictures of the screen, and the face rested. */
  const alone = (mine) => Math.round(mine.reduce((s, x, i) => s + (i && x.at > mine[i - 1].at && !(x.shown > 0.02 && x.k !== null) ? x.at - mine[i - 1].at : 0), 0) * 1000);
  const rows = [];
  for (let n = 1; n <= 7; n++) {
    const mine = w.seen.filter((s) => s.n === n && s.at >= 0), m = w.metrics[n] ?? {}, c = m.live_avatar?.client ?? {};
    const lips = mine.filter((s) => s.shown > 0.02 && s.k !== null);
    const moves = lips.filter((s, i) => i === 0 || s.k !== lips[i - 1].k).map((s) => (s.at - s.k / 25) * 1000);
    rows.push({ n, what: n === 1 ? "the greeting" : ASKED[n][0], "from the end of his words (ms)": Math.round(m.eos_to_first_audible_ms ?? 0) || null, "voice held (ms)": Math.round(c.hold_ms ?? 0), "voice made (ms)": Math.round(m.first_tts_ms ?? 0), "ear (ms)": Math.round(m.stt_ms ?? 0) || null,
      "lips come": mine.filter((s, i) => s.shown > 0.02 && s.k !== null && (i === 0 || mine[i - 1].shown <= 0.02 || mine[i - 1].k === null)).length, "lips behind, most (ms)": Math.round(Math.max(0, ...moves)), "lips early, most (ms)": Math.round(Math.max(0, ...moves.map((x) => -x))), "lips moved too late": moves.filter((x) => x > 140).length, "lips moved too early": moves.filter((x) => x < -60).length, "with lips (%)": Math.round((100 * lips.length) / Math.max(1, mine.length)), "stood still (ms)": Math.round(m.playback_gap_ms ?? 0), "speaks without lips (ms)": alone(mine),
      "two faces (pictures)": mixed.filter(([t]) => t > w.turns[n].from - 400 && t < w.turns[n].to + 900).length });
  }
  console.table(rows);
  const share = (what) => ((100 * (work1[what] - work0[what])) / (work1.Timestamp - work0.Timestamp)).toFixed(1);
  console.log(`${name}: greeting heard ${Math.round(origin + w.turns[1].from - pictureAt)} ms after the live picture was there (${pictureAt - joined} ms after "Join"); ${shots.length} pictures of the screen; main thread ${share("TaskDuration")} % busy, ${share("ScriptDuration")} % in scripts; colour of the room ${room}`);
  writeFileSync(`${OUT}/${name}.json`, JSON.stringify({ rows, mixed, metrics: w.metrics }, null, 1));
  // the pictures around the first change of answer 2, to look at
  const [a, b] = [w.turns[2].from - 100, w.turns[2].from + 500].map((t) => t + origin), [a2, b2] = [w.turns[2].to - 100, w.turns[2].to + 500].map((t) => t + origin);
  await lab.setContent(`<body style="margin:0;background:#fff;font:12px sans-serif">${[[a, b], [a2, b2]].map(([x, y]) => `<p>${shots.filter(([t]) => t > x && t < y).slice(0, 16).map(([t, s]) => `<span style="display:inline-block"><img width="170" src="data:image/jpeg;base64,${s}"><br>${Math.round(t - x - 100)} ms</span>`).join("")}</p>`).join("")}`);
  await lab.setViewportSize({ width: 1400, height: 600 });
  await lab.screenshot({ path: `${OUT}/${name}-changes.png` });

  if (process.env.KEEP) shots.filter(([t]) => (t > a && t < b) || (t > a2 && t < b2)).forEach(([t, s]) => writeFileSync(`${OUT}/${String(Math.round(t - a - 100)).padStart(5, "0")}.jpg`, Buffer.from(s, "base64")));

  // Nancy has no resting picture of the page: there the face server itself goes from its listening picture to the first six of the answer
  if (name === "Jarvis") check("never two faces over each other", mixed.length === 0, `${mixed.length} of ${shots.length} pictures`);
  check("no lips more than 120 ms behind the voice (and one picture of the screen)", rows.every((r) => r["lips moved too late"] === 0), rows.map((r) => r["lips behind, most (ms)"]).join(", "));
  check("no lips before the voice, also after a pause in the voice (60 ms)", rows.every((r) => r["lips moved too early"] === 0), rows.map((r) => r["lips early, most (ms)"]).join(", "));
  check("with pictures in time he speaks with lips", rows.slice(0, 3).every((r) => r["with lips (%)"] >= 85), rows.map((r) => `${r["with lips (%)"]} %`).join(", "));
  check("after a pause in the line the lips come back, and they do not come and go", rows[4]["with lips (%)"] >= 60 && rows.every((r) => r["lips come"] <= 2), `${rows[4]["with lips (%)"]} %, ${rows.map((r) => r["lips come"]).join(", ")} times`);
  check("after a pause in the voice he goes on speaking with lips", rows[5]["with lips (%)"] >= 60, `${rows[5]["with lips (%)"]} %, ${w.metrics[6]?.playback_gap_ms ?? "?"} ms of pause`);
  check("on a slow line, too, he does not speak with a still face", rows.every((r) => r["speaks without lips (ms)"] <= 600), rows.map((r) => r["speaks without lips (ms)"]).join(", ") + " ms");
  check("the voice always starts", rows.every((r) => r["voice held (ms)"] <= 8100) && Object.keys(w.turns).length === 7, rows.map((r) => r["voice held (ms)"]).join(", ") + " ms held");
  check("no line about technical things for the visitor", notices.size === 0, [...notices].join(" | "));
  check("no error on the page", errors.length === 0, errors.join(" | "));
} catch (e) {
  failures.push(String(e));
  console.log("FAIL", String(e), said.slice(-1500));
} finally {
  await browser?.close();
  server.kill();
}
console.log(`${passed} passed, ${failures.length} failed`);
process.exit(failures.length && !process.env.ONLY_NUMBERS ? 1 : 0);
