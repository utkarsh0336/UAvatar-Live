// Do the live face and the still photo fit together, and is the change between them seen? A real browser, the real server, and a stand-in that sends the avatar's own portrait, changed
// on purpose (more red, darker, softer, then compressed as in the call: backend/tests/seam_face_server.py). No model, no GPU, no network. Half a minute.
//     npm run build; node scripts/verify-seams.mjs <portrait.png> [outDir] [Jarvis|Nancy] [dist]
//   env: FACE_FILM=<folder with recorded pictures of the real model (512 x 512)> instead of the changed portrait;
//        PORT (uses three); PLAIN=1 without the corrections, to compare; FACE_RED, FACE_LIGHT, FACE_SOFT;  SIZE=1280x800, SCALE=1
//   The pictures in outDir show the portrait: not for git.
import { spawn } from "node:child_process";
import { mkdirSync, readdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { chromium } from "playwright-core";

const [portrait, out = "verify-out/seams", name = "Jarvis", dist = "dist"] = process.argv.slice(2);
if (!portrait) throw new Error("which portrait?");
const OUT = resolve(out), PORT = Number(process.env.PORT ?? 8951), PLAIN = !!process.env.PLAIN, made = ["Jarvis", "Nancy"].includes(name); // both were made by AI, so their picture may be bent; that of a real person never
const [width, height] = (process.env.SIZE ?? "1280x800").split("x").map(Number);
mkdirSync(OUT, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(f, what, ms = 20000) {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(20)) {
    const v = await f().catch(() => null);
    if (v) return v;
  }
  throw new Error(`waited in vain: ${what}`);
}
let passed = 0;
const failures = [], errors = [];
const check = (what, ok, extra = "") => (console.log(`${ok ? "ok  " : PLAIN ? "no  " : "FAIL"} ${what}${extra ? `: ${extra}` : ""}`), ok ? passed++ : failures.push(what));

const PAGE = (plain) => {
  if (plain) { // only the canvas that corrects the live pictures is in no page
    const get = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (kind, ...a) { return kind === "webgl2" && !this.isConnected ? null : get.call(this, kind, ...a); };
  }
  let mic, line;
  navigator.mediaDevices.getUserMedia = async () => {
    mic ??= new AudioContext();
    line ??= mic.createMediaStreamDestination();
    await mic.resume();
    return new MediaStream(line.stream.getAudioTracks().map((t) => t.clone()));
  };
  window.__speak = async (url, s) => {
    const n = mic.createBufferSource();
    n.buffer = await mic.decodeAudioData(await (await fetch(url)).arrayBuffer());
    n.connect(line);
    n.start(0, 0, s);
  };
  const log = (window.__log = []); // when which face is there
  let before = "";
  const look = () => {
    requestAnimationFrame(look);
    const c = document.querySelector('[data-testid="live-avatar-canvas"]'), room = document.querySelector(".vs-call");
    if (!c || !room) return;
    const now = `${room.dataset.state} lips ${c.dataset.lips} live ${getComputedStyle(c).visibility === "visible" && !c.closest("[hidden]") ? "seen" : "hidden"}`;
    if (now !== before) log.push([performance.now(), (before = now)]);
  };
  requestAnimationFrame(look);
};
/** In the page: the live picture as it lies there against the same place of the photo. */
const COMPARE = async ({ url, part }) => {
  const c = document.querySelector('[data-testid="live-avatar-canvas"]'), S = 512, image = new Image();
  image.src = url;
  await image.decode();
  const read = (from, ...at) => {
    const g = Object.assign(document.createElement("canvas"), { width: S, height: S }).getContext("2d", { willReadFrequently: true });
    g.imageSmoothingQuality = "high";
    g.drawImage(from, ...at, 0, 0, S, S);
    return g.getImageData(0, 0, S, S).data;
  };
  const w = image.naturalWidth, live = read(c, 0, 0, c.width, c.height), photo = read(image, part.x * w, part.y * image.naturalHeight, part.width * w, part.width * w);
  const edge = (x, y) => x < 0.14 * S || x >= 0.86 * S || y >= 0.86 * S;
  const mean = (a, b, where) => {
    const sum = [0, 0, 0]; let n = 0, far = 0;
    for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) if (where(x, y)) {
      const i = 4 * (y * S + x);
      for (let k = 0; k < 3; k++) sum[k] += a[i + k] - b[i + k], far += Math.abs(a[i + k] - b[i + k]);
      n++;
    }
    return { rgb: sum.map((s) => +(s / n).toFixed(1)), far: +(far / n / 3).toFixed(2) };
  };
  const fine = (d, x0, y0, side) => { // how much the light differs from its neighbours
    const l = (i) => 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2];
    let s = 0;
    for (let y = y0; y < y0 + side; y++) for (let x = x0; x < x0 + side; x++) { const i = 4 * (y * S + x); s += Math.abs(4 * l(i) - l(i - 4) - l(i + 4) - l(i - 4 * S) - l(i + 4 * S)); }
    return +(s / side / side).toFixed(2);
  };
  return { edge: mean(live, photo, edge), whole: mean(live, photo, () => true), sharp: [fine(live, 160, 100, 192), fine(photo, 160, 100, 192)], wall: [fine(live, 12, 150, 80), fine(photo, 12, 150, 80)] };
};

/** In the page: how much fine detail its own pixels have (variance of the Laplacian) in the hair, at eyes and nose, at cheeks and mouth. `part`: the live square in the picture `png` of the scene. */
const FINE = async ({ png, part }) => {
  const image = await createImageBitmap(await (await fetch(`data:image/png;base64,${png}`)).blob()), W = image.width, H = image.height, side = part.width * W;
  const g = Object.assign(document.createElement("canvas"), { width: W, height: H }).getContext("2d", { willReadFrequently: true });
  g.drawImage(image, 0, 0);
  const fine = ([x0, y0, x1, y1]) => {
    const w = Math.round((x1 - x0) * side), h = Math.round((y1 - y0) * side), d = g.getImageData(Math.round(part.x * W + x0 * side), Math.round(part.y * H + y0 * side), w, h).data;
    const l = Float32Array.from({ length: w * h }, (_, i) => 0.299 * d[4 * i] + 0.587 * d[4 * i + 1] + 0.114 * d[4 * i + 2]);
    let n = 0, s = 0, ss = 0;
    for (let y = 1; y < h - 1; y++) for (let i = y * w + 1; i < (y + 1) * w - 1; i++) { const v = 4 * l[i] - l[i - 1] - l[i + 1] - l[i - w] - l[i + w]; n++, s += v, ss += v * v; }
    return ss / n - (s / n) ** 2;
  };
  return { side: Math.round(side), fine: [[0.37, 0.04, 0.63, 0.15], [0.35, 0.26, 0.65, 0.42], [0.36, 0.42, 0.64, 0.56]].map(fine) };
};

const server = spawn(process.env.PYTHON ?? "python", ["-m", "tests.seam_face_server", String(PORT), resolve(dist), "120"], { cwd: resolve("../backend"), stdio: ["pipe", "pipe", "pipe"],
  env: { ...process.env, FACE: resolve(portrait), FACE_MOVES: made ? "1" : "0", LIVE_PICTURES: "small", LATE_LINE: "100000,60" } });
let said = "", browser;
server.stdout.on("data", (d) => (said += d));
server.stderr.on("data", (d) => (said += d));
try {
  await until(async () => said.includes("ready"), "the server", 40000);
  browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--autoplay-policy=no-user-gesture-required", "--mute-audio"] });
  const page = await (await browser.newContext({ viewport: { width, height }, deviceScaleFactor: Number(process.env.SCALE ?? 1) })).newPage();
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.addInitScript(PAGE, PLAIN);
  await page.goto(`http://127.0.0.1:${PORT + 1}/`);
  const spoken = `/assets/sofia/v3/${readdirSync("public/assets/sofia/v3", { recursive: true }).map((f) => String(f).replaceAll("\\", "/")).find((f) => /\.(mp3|m4a|ogg|opus|wav)$/.test(f))}`;
  await page.locator("#modules .hm-module, .vs-card").getByRole("button", { name: `Talk to ${name}` }).click();
  await page.locator(".uav-dialog").getByRole("button", { name: "Start the call" }).click();
  const join = page.getByRole("button", { name: "Join the call", exact: true });
  await until(() => join.isEnabled(), "the microphone");
  const shots = [], cdp = await page.context().newCDPSession(page);
  cdp.on("Page.screencastFrame", (f) => (shots.push([f.metadata.timestamp * 1000, f.data]), void cdp.send("Page.screencastFrameAck", { sessionId: f.sessionId }).catch(() => undefined)));
  await join.click();
  await until(async () => (await page.locator(".vs-call").getAttribute("data-picture")) === "live", "the live picture");
  await cdp.send("Performance.enable");
  const spent = async () => Object.fromEntries((await cdp.send("Performance.getMetrics")).metrics.map((m) => [m.name, m.value])), work = await spent();
  await cdp.send("Page.startScreencast", { format: "jpeg", quality: 92, everyNthFrame: 1 });
  const lips = page.locator('[data-testid="live-avatar-canvas"][data-lips="on"]'), state = (s) => until(async () => (await page.locator(".vs-call").getAttribute("data-state")) === s, s);
  const file = (await page.locator(".vs-call__still").evaluate((e) => (e instanceof HTMLImageElement ? e : e.querySelector("img")).getAttribute("src")));
  const part = await page.locator(".vs-call__live").evaluate((e) => ({ x: parseFloat(e.style.left) / 100, y: parseFloat(e.style.top) / 100, width: parseFloat(e.style.width) / 100 }));
  await until(() => lips.count(), "the first lips");
  await sleep(900);
  const scene = page.locator(".vs-call__scene"), fine = async () => page.evaluate(FINE, { png: (await scene.screenshot()).toString("base64"), part });
  const clear = [];
  for (const end = Date.now() + 2200; Date.now() < end; await sleep(60)) clear.push(await fine()); // done before he stops: for each one the recorded pictures have another size for a moment
  const speaks = await page.evaluate(COMPARE, { url: file, part });
  await page.locator(".vs-call__scene").screenshot({ path: `${OUT}/${name}${PLAIN ? "-plain" : ""}-speaks.png` });
  await state("listening");
  await sleep(1200);
  await page.locator(".vs-call__scene").screenshot({ path: `${OUT}/${name}${PLAIN ? "-plain" : ""}-listens.png` });
  const quiet = [];
  for (let i = 0; i < 9; i++, await sleep(200)) quiet.push(await fine());
  await page.addStyleTag({ content: ".vs-call__alive { display: none } .vs-call__alive ~ .vs-call__live canvas { visibility: hidden !important }" }).then((e) => e.evaluate((s) => (s.id = "plain")));
  const bare = await fine();
  await page.evaluate(() => document.getElementById("plain").remove());
  // an answer, and one that the caller interrupts
  for (const cut of [false, true]) {
    server.stdin.write("What sizes does the Brisk Flow come in?\n");
    await page.evaluate((u) => window.__speak(u, 2.5), spoken);
    await state("speaking");
    await until(() => lips.count(), "the lips");
    if (cut) {
      await sleep(1500);
      server.stdin.write("Stop\n");
      await page.evaluate((u) => window.__speak(u, 1.2), spoken);
    }
    await state("listening");
    await sleep(900);
  }
  const worked = await spent();
  await cdp.send("Page.stopScreencast");
  const { log, origin } = await page.evaluate(() => ({ log: window.__log, origin: performance.timeOrigin }));
  const middle = (list) => bare.fine.map((_, k) => list.map((x) => x.fine[k]).sort((a, b) => a - b)[list.length >> 1]), sharp = { photo: bare.fine, listening: middle(quiet), speaking: middle(clear) }; // a blink or an open mouth is no reason
  console.table(["hair", "eyes and nose", "cheeks and mouth"].map((where, k) => ({ [`fine detail, ${bare.side} points of the screen`]: where, ...Object.fromEntries(Object.entries(sharp).map(([who, v]) => [who, Math.round(v[k])])),
    "speaking / listening": +(sharp.speaking[k] / sharp.listening[k]).toFixed(2) })));
  console.table([{ what: "at the border", "red, green, blue": speaks.edge.rgb.join(", "), "each point": speaks.edge.far }, { what: "whole square", "red, green, blue": speaks.whole.rgb.join(", "), "each point": speaks.whole.far }]);
  console.log(`${name}${PLAIN ? ", without the corrections" : ""}: detail of the face ${speaks.sharp[0]} (photo ${speaks.sharp[1]}), noise on the wall ${speaks.wall[0]} (photo ${speaks.wall[1]}); ${shots.length} pictures of the screen; scripts ${((100 * (worked.ScriptDuration - work.ScriptDuration)) / (worked.Timestamp - work.Timestamp)).toFixed(1)} % of the time`);
  for (const [t, what] of log) console.log(Math.round(t), what);
  // the pictures around every change, the face alone: numbers, and a sheet to look at
  const box = await page.locator(".vs-call__live").evaluate((e) => { const r = e.getBoundingClientRect(); return { x: r.left / innerWidth, y: r.top / innerHeight, w: r.width / innerWidth, h: r.height / innerHeight }; });
  const lab = await (await browser.newContext({ viewport: { width: 1560, height: 1700 } })).newPage();
  const around = log.filter(([, what], i) => i && what.includes("lips on") !== log[i - 1][1].includes("lips on")).map(([t, what]) => ({ what, shots: shots.filter(([s]) => s - origin > t - 200 && s - origin < t + 500).map(([s, data]) => [Math.round(s - origin - t), data]) }));
  const jumps = await lab.evaluate(async ({ around, box }) => { // light of the face, and the largest step from one picture to the next
    const g = Object.assign(document.createElement("canvas"), { width: 48, height: 48 }).getContext("2d", { willReadFrequently: true }), out = [];
    g.imageSmoothingQuality = "high";
    for (const { what, shots } of around) {
      let before = null, step = 0, at = 0, dark = 255, bright = 0;
      for (const [ms, data] of shots) {
        const image = new Image();
        image.src = `data:image/jpeg;base64,${data}`;
        await image.decode();
        const w = image.naturalWidth, h = image.naturalHeight;
        g.drawImage(image, (box.x + box.w * 0.25) * w, (box.y + box.h * 0.05) * h, box.w * 0.5 * w, box.h * 0.65 * h, 0, 0, 48, 48);
        const d = g.getImageData(0, 0, 48, 48).data, light = Float32Array.from({ length: 48 * 48 }, (_, i) => 0.299 * d[4 * i] + 0.587 * d[4 * i + 1] + 0.114 * d[4 * i + 2]), mean = light.reduce((a, b) => a + b) / light.length;
        dark = Math.min(dark, mean), bright = Math.max(bright, mean);
        const far = before ? light.reduce((s, v, i) => s + Math.abs(v - before[i]), 0) / light.length : 0;
        if (far > step) step = far, at = ms;
        before = light;
      }
      out.push({ what, "largest step": +step.toFixed(1), "at ms": at, light: `${dark.toFixed(0)} to ${bright.toFixed(0)}` });
    }
    return out;
  }, { around, box });
  console.table(jumps);
  const turns = log.filter(([, what], i) => i && what.includes("live seen") !== log[i - 1][1].includes("live seen") && !what.startsWith("connecting"));
  const ends = made ? turns : log.filter(([, what], i) => i && what.includes("lips on") !== log[i - 1][1].includes("lips on"));
  await lab.setContent(`<body style="margin:0;background:#fff;font:12px sans-serif">${ends.map(([t, what]) => `<p style="margin:2px">${what}<br>${shots.filter(([s]) => s - origin > t - 150 && s - origin < t + 330).slice(0, 14).map(([s, data]) =>
    `<span style="display:inline-block;margin-right:2px"><span style="display:block;width:108px;height:120px;background:url(data:image/jpeg;base64,${data}) ${-(box.x + box.w * 0.22) * (108 / (box.w * 0.56))}px ${-(box.y + box.h * 0.05) * (108 / (box.w * 0.56)) * (height / width)}px / ${108 / (box.w * 0.56)}px auto"></span>${Math.round(s - origin - t)} ms</span>`).join("")}</p>`).join("")}`);
  await lab.screenshot({ path: `${OUT}/${name}${PLAIN ? "-plain" : ""}-changes.png`, fullPage: true });
  writeFileSync(`${OUT}/${name}${PLAIN ? "-plain" : ""}.json`, JSON.stringify({ speaks, log }, null, 1));
  if (process.env.KEEP) shots.forEach(([t, s]) => writeFileSync(`${OUT}/${name}-${String(Math.round(t - origin)).padStart(6, "0")}.jpg`, Buffer.from(s, "base64")));

  check("the colours at the border are those of the photo (3 of 255)", speaks.edge.rgb.every((x) => Math.abs(x) <= 3), speaks.edge.rgb.join(", "));
  check("the colours of the whole square too (4 of 255)", speaks.whole.rgb.every((x) => Math.abs(x) <= 4), speaks.whole.rgb.join(", "));
  // what the blur and the line took away does not come back; a face that moves loses more of it than one that stands still
  // only the hair looks the same in every picture; eyes and mouth change with every blink and every tooth, so they are for the reader
  const alike = (a, b) => a[0] / b[0] < 1.2 && a[0] / b[0] > 0.8, parts = (a, b) => a.map((v, k) => (v / b[k]).toFixed(2)).join(", ");
  check("on the screen the listening face is as fine as the photo (hair, a fifth at most)", !made || alike(sharp.listening, sharp.photo), parts(sharp.listening, sharp.photo));
  check("and the speaking face too", alike(sharp.speaking, sharp.photo), parts(sharp.speaking, sharp.photo));
  check("no more noise on the wall than in the photo", speaks.wall[0] <= speaks.wall[1] * 1.25 + 0.3, `${speaks.wall[0]} and ${speaks.wall[1]}`);
  check("the light of the face stays the same at every change", jumps.length > 3 && jumps.every((j) => { const [a, b] = j.light.split(" to ").map(Number); return b - a < 6; }), jumps.map((j) => j.light).join(", "));
  check("no error on the page", errors.length === 0, errors.join(" | "));
} catch (e) {
  failures.push(String(e));
  console.log("FAIL", String(e), said.slice(-1500));
} finally {
  await browser?.close();
  server.kill();
}
console.log(`${passed} passed, ${failures.length} failed`);
process.exit(failures.length && !PLAIN ? 1 : 0);
