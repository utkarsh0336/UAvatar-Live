/**
 * The listening and thinking face as a film, picture by picture with the real code of the page (visit/alive.ts, visit/facePainter.ts), without a call and without a server.
 *
 *   node scripts/film-face.mjs film <avatar id> <film.mp4> [seconds, 60] [seed, 7]   a caller who is only written down (SCRIPT below); his turns stand in the corner
 *   node scripts/film-face.mjs poses <avatar id> <sheet.jpg> [head | eyes | mouth]   single poses beside each other, to be looked at closely
 *   node scripts/film-face.mjs load <avatar id>                                      what it costs, live for 12 seconds
 *
 * PLAIN=1: without the private keys (the warping of before). FACE_PORT: the port of the page, 8970. The films show a face: they stay on this PC.
 */
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const [what, who, out, more, seed = "7"] = process.argv.slice(2), PORT = process.env.FACE_PORT ?? "8970", BASE = `http://127.0.0.1:${PORT}/`, RATE = 30;
const root = fileURLToPath(new URL("..", import.meta.url));
if (!/^(film|poses|load)$/.test(what ?? "") || !who || (what !== "load" && !out)) {
  console.error("node scripts/film-face.mjs film|poses|load <avatar id> [file]");
  process.exit(2);
}
// [second, what happens]: a state of the call, or a cue of the session
const SCRIPT = [
  [0, "listening"], [2.5, { type: "speech" }], [5.1, { type: "pause", spokeS: 2.4 }], [5.6, { type: "speech" }], [9.2, { type: "pause", spokeS: 3.5 }], [9.6, "thinking"], [9.7, { type: "mood", mood: "glad" }],
  [11.6, "speaking"], [15.5, "listening"], [17.5, { type: "speech" }], [21, { type: "pause", spokeS: 3.3 }], [21.5, { type: "speech" }], [24.6, { type: "pause", spokeS: 2.9 }], [25.1, { type: "speech" }], [28.7, { type: "pause", spokeS: 3.4 }],
  [29, { type: "mood", mood: "serious" }], [29.1, "thinking"], [31.4, "speaking"], [35.4, "listening"], [37.6, { type: "speech" }], [38.4, { type: "pause", spokeS: 0.7 }], [38.9, { type: "speech" }], [43.5, { type: "pause", spokeS: 4.4 }],
  [43.9, { type: "speech" }], [46.7, { type: "pause", spokeS: 2.6 }], [47.1, { type: "speech" }], [50.2, { type: "pause", spokeS: 2.9 }], [50.4, "thinking"], [50.5, { type: "mood", mood: "neutral" }], [55.4, "speaking"], [58, "listening"],
];
const POSES = {
  portrait: {}, "down 4": { down: 4 }, "down 7": { down: 7 }, "up 4": { down: -4 }, "left 4": { turn: 4 }, "right 4": { turn: -4 }, "tilt 3": { tilt: 3 }, "tilt -3": { tilt: -3 },
  "lids .35": { lids: 0.35 }, "lids .5": { lids: 0.5 }, "lids .8": { lids: 0.8 }, "lids 1": { lids: 1 }, "look right .5": { lookX: 0.5 }, "look left .5": { lookX: -0.5 }, "look right": { lookX: 1 }, "look left": { lookX: -1 },
  "look up": { lookY: 0.7 }, "look down": { lookY: -0.8 }, "up right": { lookX: 0.6, lookY: 0.45, turn: -2, down: -1 }, "down left": { lookX: -0.55, lookY: -0.6, turn: 2, down: 2 }, "glad .5": { glad: 0.5 }, glad: { glad: 1 }, "serious .5": { serious: 0.5 }, serious: { serious: 1 },
  brows: { brows: 1 }, "nod": { down: 5.5, lookY: 0.32, lids: 0.1 }, "nod, blink": { down: 5, lids: 1 }, "blink .9, nod": { down: 3, lids: 0.9, lookY: 0.2 }, "glad, blink": { glad: 1, lids: 1 }, "glad, nod": { glad: 0.9, down: 4, lookY: 0.24 }, "serious, tilt": { serious: 0.9, tilt: 2, down: 1 }, "all": { down: 2, turn: 2, tilt: 2, lookX: 0.12, serious: 0.3, breath: 1, sway: 5, lean: 1 }, "all right": { down: 2, turn: -2.5, tilt: -2, lookX: -0.15, glad: 0.4, breath: 1, sway: -5, lean: 1 },
};
const site = spawn(process.execPath, ["node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", PORT, "--strictPort"], { cwd: root, stdio: ["ignore", "ignore", "inherit"] });
let browser;
try {
  for (let i = 0; !(await fetch(BASE).then((r) => r.ok).catch(() => false)); i++) {
    if (i > 100 || site.exitCode !== null) throw new Error(`The page did not start on port ${PORT}`);
    await new Promise((r) => setTimeout(r, 200));
  }
  browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: ["--enable-gpu", "--ignore-gpu-blocklist"] });
  const page = await browser.newPage({ viewport: { width: 1536, height: 1024 } });
  page.on("console", (m) => m.type() !== "debug" && console.log("page:", m.text()));
  page.on("pageerror", (e) => console.log("page error:", e.message));
  await page.route(`${BASE}face`, (r) => r.fulfill({ contentType: "text/html", body: "<!doctype html><body style='margin:0;background:#202124'><canvas style='width:1536px;display:block'></canvas>" }));
  await page.goto(`${BASE}face`);
  const about = await page.evaluate(async ({ who, plain, seed }) => {
    const [{ createPainter, loadKeys }, { Life }, { visitAvatars }] = await Promise.all(["/src/visit/facePainter.ts", "/src/visit/alive.ts", "/src/avatars.ts"].map((f) => import(f)));
    const [avatar] = visitAvatars([who]);
    if (!avatar?.alive) throw new Error(`Nothing is known about the face of ${who}`);
    const image = new Image();
    image.src = avatar.portraitUrl;
    await image.decode();
    const t = performance.now(), keys = !plain && avatar.alive.keys ? await loadKeys(avatar.alive.keys) : null, loaded = performance.now() - t;
    const canvas = document.querySelector("canvas");
    canvas.style.width = `${avatar.alive.size[0]}px`; // one to one
    const painter = createPainter(canvas, avatar.alive, image, keys);
    if (!painter) throw new Error("It cannot be drawn here");
    let s = Number(seed);
    const random = () => ((s = (s * 16807) % 2147483647) - 1) / 2147483646, g = canvas.getContext("webgl2"), info = g.getExtension("WEBGL_debug_renderer_info");
    const REST = { breath: 0, sway: 0, lean: 0, down: 0, turn: 0, tilt: 0, lids: 0, lookX: 0, lookY: 0, glad: 0, serious: 0, brows: 0, hands: [0, 1].map(() => ({ roll: 0, x: 0, y: 0 })) };
    Object.assign(window, { painter, life: new Life(random), canvas, REST, g });
    return { keyed: painter.keyed, size: avatar.alive.size, loaded: Math.round(loaded), start: Math.round(performance.now() - t), card: info && g.getParameter(info.UNMASKED_RENDERER_WEBGL), face: keys?.face.area ?? null, eyes: keys?.eyes ?? null };
  }, { who, plain: !!process.env.PLAIN, seed });
  console.log(JSON.stringify(about));

  if (what === "poses") {
    const all = Object.entries(POSES), [w, h] = about.size, f = about.face ?? [w * 0.42, h * 0.15, w * 0.17, h * 0.26];
    const area = { head: [f[0] - f[2] * 0.42, Math.max(0, f[1] - f[3] * 0.62), f[2] * 1.84, f[3] * 2.02], eyes: [f[0] + 8, f[1] + 4, f[2] - 16, f[3] * 0.44], mouth: [f[0] + 16, f[1] + f[3] * 0.45, f[2] - 32, f[3] * 0.55] }[more ?? "head"];
    const url = await page.evaluate(({ all, area: [x, y, w, h], across, zoom }) => {
      const tile = [Math.round(w * zoom), Math.round(h * zoom)], sheet = Object.assign(document.createElement("canvas"), { width: tile[0] * across, height: tile[1] * Math.ceil(all.length / across) }), c = sheet.getContext("2d");
      c.font = "bold 18px sans-serif";
      all.forEach(([name, pose], i) => {
        painter.draw({ ...REST, ...pose });
        const left = (i % across) * tile[0], top = Math.floor(i / across) * tile[1];
        c.drawImage(canvas, x, y, w, h, left, top, ...tile);
        c.fillStyle = "#d00";
        c.fillText(name, left + 6, top + 20);
      });
      return sheet.toDataURL("image/jpeg", 0.93);
    }, { all, area, across: more === "eyes" ? 4 : 6, zoom: { head: 0.72, eyes: 1.9, mouth: 1.4 }[more ?? "head"] });
    mkdirSync(dirname(resolve(out)), { recursive: true });
    writeFileSync(out, Buffer.from(url.split(",")[1], "base64"));
  }

  if (what === "film") {
    const seconds = Number(more ?? 60), tiles = [], log = [];
    mkdirSync(dirname(resolve(out)), { recursive: true });
    const film = spawn("ffmpeg", ["-v", "error", "-y", "-f", "image2pipe", "-c:v", "mjpeg", "-r", String(RATE), "-i", "-", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "medium", "-crf", "15", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], { stdio: ["pipe", "inherit", "inherit"] });
    const script = SCRIPT.filter(([at]) => at < seconds);
    for (let i = 0, state = "listening", next = 0, line = ""; i < seconds * RATE; i++) {
      const t = i / RATE, cues = [];
      for (; next < script.length && script[next][0] <= t; next++) {
        const x = script[next][1];
        if (typeof x === "string") line = state = x;
        else { cues.push(x); line = x.type === "mood" ? `heard: ${x.mood}` : x.type === "speech" ? "the caller speaks" : "the caller pauses"; }
      }
      const { url, pose } = await page.evaluate(({ t, state, cues, line }) => {
        cues.forEach((c) => life.take(c));
        const pose = life.step(100 + t, { speaking: state === "speaking", covered: false, state });
        painter.draw(pose);
        const film = (window.film ??= document.createElement("canvas")), c = film.getContext("2d");
        if (!film.width || film.width !== canvas.width) Object.assign(film, { width: canvas.width, height: canvas.height });
        c.drawImage(canvas, 0, 0);
        c.font = "22px sans-serif"; c.fillStyle = "#0009"; c.fillRect(12, 12, 380, 66); c.fillStyle = "#fff";
        c.fillText(`AI avatar · ${state}`, 24, 38); c.fillText(`${t.toFixed(1)} s · ${line}`, 24, 66);
        return { url: film.toDataURL("image/jpeg", 0.95), pose };
      }, { t, state, cues, line });
      log.push({ t, state, ...pose });
      if (!film.stdin.write(Buffer.from(url.split(",")[1], "base64"))) await new Promise((r) => film.stdin.once("drain", r));
    }
    film.stdin.end();
    await new Promise((r) => film.on("close", r));
    writeFileSync(out.replace(/\.mp4$/, ".json"), JSON.stringify(log));
  }

  if (what === "load") {
    console.log(JSON.stringify(await page.evaluate(async () => {
      const cpu = [], gaps = [];
      let last = 0;
      const until = performance.now() + 12000, px = new Uint8Array(4);
      await new Promise((done) => {
        const draw = (ms) => {
          if (ms > until) return done();
          requestAnimationFrame(draw);
          if (ms - last < 30) return;
          if (last) gaps.push(ms - last);
          last = ms;
          const t = performance.now();
          painter.draw(life.step(ms / 1000, { speaking: false, covered: false, state: "listening" }));
          cpu.push(performance.now() - t);
        };
        requestAnimationFrame(draw);
      });
      // The card: many pictures and then one pixel read back, so that all of them are done.
      const busy = { ...REST, down: 3, turn: 2, tilt: 2, lids: 0.5, lookX: 0.3, lookY: 0.2, glad: 0.5, serious: 0.2, brows: 0.3 }, runs = [];
      for (let k = 0; k < 3; k++) {
        const t = performance.now();
        for (let i = 0; i < 60; i++) painter.draw(busy);
        g.readPixels(0, 0, 1, 1, g.RGBA, g.UNSIGNED_BYTE, px);
        runs.push((performance.now() - t) / 60);
      }
      const sort = (v) => [...v].sort((a, b) => a - b), at = (v, q) => Number(sort(v)[Math.floor(q * (v.length - 1))].toFixed(2));
      return { pictures: cpu.length, "main thread ms, middle": at(cpu, 0.5), "ms, 95 of 100": at(cpu, 0.95), "gap ms, middle": at(gaps, 0.5), "gap ms, 95 of 100": at(gaps, 0.95), "card ms a picture, most work": runs.map((r) => Number(r.toFixed(2))), canvas: [canvas.width, canvas.height] };
    })));
  }
} finally {
  await browser?.close();
  site.kill();
}
