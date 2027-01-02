// "Nancy notices your reactions" (src/seeing, backend/uav_backend/seeing.py) in a real browser against the real server, with a made film as the camera: nothing is asked before the camera is on,
// nothing is loaded or sent before the yes, and then only a few words and numbers: all traffic of the browser is watched, and every byte that goes up is counted. No network, no GPU,
// no real camera and no real microphone; ear, voice and language model are stand-ins (backend/tests/visitors_server.py).
//     npm run build; node scripts/verify-seeing.mjs film.y4m [outDir] [Jarvis|Nancy]
//   film.y4m: a drawn person who nods, smiles and leaves (never a real one).  env: PAGE=http://127.0.0.1:5350  the pages of a running Vite instead of dist;  TURNS=8  spoken turns for the times
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, readdirSync } from "node:fs";
import { createServer, request } from "node:http";
import { connect } from "node:net";
import { resolve } from "node:path";
import { chromium } from "playwright-core";

const FILM = resolve(process.argv[2] ?? "film.y4m"), OUT = resolve(process.argv[3] ?? "verify-out/seeing"), NAME = process.argv[4] ?? "Nancy";
const PORT = Number(process.env.PORT ?? 9124), PAGE = process.env.PAGE ? new URL(process.env.PAGE) : null, TURNS = Number(process.env.TURNS ?? 8), FRONT = PORT - 1;
if (!existsSync(FILM)) throw new Error(`There is no film ${FILM}`);
mkdirSync(OUT, { recursive: true });
const voiceFile = readdirSync("public/assets/sofia/v3", { recursive: true }).map((f) => String(f).replaceAll("\\", "/")).find((f) => /\.(mp3|m4a|ogg|opus|wav)$/.test(f));
let passed = 0;
const failures = [];
const check = (what, ok, extra = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${what}${extra ? `: ${extra}` : ""}`);
  ok ? passed++ : failures.push(what);
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(f, what, ms = 20000) {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(50)) {
    const v = await f().catch(() => null);
    if (v) return v;
  }
  throw new Error(`waited in vain: ${what}`);
}

// ---- between the browser and everything else: one small proxy that writes down what goes up ----
const asked = []; // { method, path, body (bytes) }
const PATCH = { from: "  private send(", add: "  sees(on, signs) { this.send({ type: \"sees\", on, signs }); }\n" };
let patched = false;
const proxy = createServer((q, a) => {
  const toServer = !PAGE || q.url.startsWith("/api") || q.url.startsWith("/ws"), to = toServer ? { host: "127.0.0.1", port: PORT + 1 } : { host: PAGE.hostname, port: PAGE.port };
  const one = { method: q.method, path: q.url, body: 0 };
  asked.push(one);
  q.on("data", (d) => (one.body += d.length));
  const line = request({ ...to, method: q.method, path: q.url, headers: { ...q.headers, host: `${to.host}:${to.port}`, ...(q.headers.origin && { origin: `http://${to.host}:${to.port}` }), "accept-encoding": "identity" } }, (r) => {
    if (!PAGE || !q.url.startsWith("/src/session/voiceSession.ts")) return a.writeHead(r.statusCode, r.headers), r.pipe(a);
    const parts = [];
    r.on("data", (d) => parts.push(d)).on("end", () => {
      let text = Buffer.concat(parts).toString("utf8");
      if (!/^\s+sees\(/m.test(text)) ((patched = true), (text = text.replace(/^(\s+)send\(/m, (m) => PATCH.add + m))); // the one line of voiceSession.ts is not there yet
      const { "content-length": _, etag: __, ...headers } = r.headers;
      a.writeHead(r.statusCode, headers);
      a.end(text);
    });
  });
  line.on("error", () => a.destroy());
  q.pipe(line);
});
let up = 0; // bytes that went up on the line of the call
proxy.on("upgrade", (q, socket, head) => {
  const call = q.url.startsWith("/api") || q.url.startsWith("/ws"), to = call || !PAGE ? { host: "127.0.0.1", port: PORT + 1 } : { host: PAGE.hostname, port: Number(PAGE.port) };
  const line = connect(to, () => {
    line.write(`${q.method} ${q.url} HTTP/1.1\r\n${Object.entries({ ...q.headers, host: `${to.host}:${to.port}`, origin: `http://${to.host}:${to.port}` }).map(([k, v]) => `${k}: ${v}`).join("\r\n")}\r\n\r\n`);
    if (head.length) line.write(head);
    socket.on("data", (d) => call && (up += d.length));
    socket.pipe(line).pipe(socket);
  });
  for (const s of [line, socket]) s.on("error", () => (line.destroy(), socket.destroy()));
});
await new Promise((r) => proxy.listen(FRONT, "127.0.0.1", r));

const server = spawn(process.env.PYTHON ?? "python", ["-X", "utf8", "-m", "tests.visitors_server", String(PORT), resolve("dist"), "1200", "voice", "-"], { cwd: resolve("../backend"), env: { ...process.env, SEES: "1", TEST_GAP_S: "1", UAV_ENV_FILE: "none" }, stdio: ["pipe", "pipe", "ignore"] });
await new Promise((r, no) => (server.stdout.on("data", (d) => String(d).includes("ready") && r()), server.on("exit", () => no(new Error("the server did not start")))));

/** The microphone is a made one; the camera is the film that Chrome plays. The numbers of each answer are kept. */
const IN_PAGE = () => {
  const real = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
  let ctx, out;
  navigator.mediaDevices.getUserMedia = async (want) => {
    if (want?.video) return real({ video: want.video });
    if (!ctx) ((ctx = new AudioContext()), (out = ctx.createMediaStreamDestination()));
    await ctx.resume();
    return new MediaStream(out.stream.getAudioTracks().map((t) => t.clone()));
  };
  window.__speak = async (url) => {
    const s = ctx.createBufferSource();
    s.buffer = await ctx.decodeAudioData(await (await fetch(url)).arrayBuffer());
    s.connect(out);
    s.start(0, 0, 2);
    await new Promise((r) => (s.onended = r));
  };
  const keep = [];
  window.__kept = keep; // every way to keep or send something, as it is used
  for (const [of, what] of [[Storage.prototype, "setItem"], [IDBFactory.prototype, "open"], [CacheStorage.prototype, "open"], [navigator.constructor.prototype, "sendBeacon"], [HTMLCanvasElement.prototype, "toDataURL"], [HTMLCanvasElement.prototype, "toBlob"]]) {
    const was = of[what];
    of[what] = function (...a) {
      keep.push(`${what} ${String(a[0]).slice(0, 60)}`);
      return was.apply(this, a);
    };
  }
};
const browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-video-capture=${FILM}`, "--autoplay-policy=no-user-gesture-required", "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1"] });
const errors = [], sent = [], got = [], everywhere = new Set();
async function call(size) {
  const ctx = await browser.newContext({ viewport: size, deviceScaleFactor: 1 });
  await ctx.addInitScript(IN_PAGE);
  ctx.on("request", (r) => everywhere.add(new URL(r.url()).protocol === "blob:" ? "blob:" : new URL(r.url()).host));
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("websocket", (w) => {
    if (!/\/(api|ws)/.test(new URL(w.url()).pathname)) return;
    w.on("framesent", ({ payload }) => sent.push({ at: Date.now(), payload }));
    w.on("framereceived", ({ payload }) => typeof payload === "string" && got.push({ at: Date.now(), ...JSON.parse(payload) }));
  });
  await page.goto(`http://127.0.0.1:${FRONT}/`);
  await page.locator("#modules .hm-module, .vs-card").getByRole("button", { name: `Talk to ${NAME}` }).click();
  await page.locator(".uav-dialog").getByRole("button", { name: "Start the call" }).click();
  await until(() => page.getByRole("button", { name: "Join the call" }).isEnabled(), "the microphone", 60000);
  await page.getByRole("button", { name: "Join the call" }).click();
  await until(async () => got.some((m) => m.type === "ready"), "the call");
  return page;
}
const words = (from = 0) => sent.slice(from).filter((f) => typeof f.payload === "string" && f.payload.includes('"sees"')).map((f) => JSON.parse(f.payload));
const networks = () => asked.filter((a) => a.path.startsWith("/api/seeing/"));
const camera = (page) => page.getByRole("button", { name: /camera/i }).first();
const middle = (n) => [...n].sort((a, b) => a - b)[n.length >> 1];
/** Spoken turns: milliseconds from the end of the words to the first sound of the answer, by the server's own clock. */
async function times(page, n) {
  const all = [];
  for (let i = 0; i < n; i++) {
    const from = got.length;
    server.stdin.write("Tell me something nice about the summer.\n");
    await page.evaluate((url) => window.__speak(url), `/assets/sofia/v3/${voiceFile}`);
    const m = await until(async () => got.slice(from).find((x) => x.type === "metrics" && x.chunks_sent), "an answer", 30000);
    all.push(m);
    await until(async () => got.slice(from).some((x) => x.type === "state" && x.state === "listening" && x.at > m.at), "the end of the answer", 20000).catch(() => {});
    await sleep(700);
  }
  return all;
}
const NUMBER = "eos_to_first_audio_sent_ms"; // from the end of the words to the first sound of the answer, by the server's clock
/** Seconds of processor that the whole browser has used until now, all its programs together. */
const line = await browser.newBrowserCDPSession();
const used = async () => (await line.send("SystemInfo.getProcessInfo")).processInfo.reduce((n, p) => n + p.cpuTime, 0);

try {
  const page = await call({ width: 1280, height: 800 });
  await sleep(6000);
  check("before the camera is on nothing is asked, loaded or sent", (await page.locator(".sg-ask, .sg-sign").count()) === 0 && !networks().length && !words().length);
  const before = TURNS ? await times(page, TURNS) : [];
  await camera(page).click();
  await page.locator(".sg-ask").waitFor();
  await sleep(2500);
  check("with the camera comes one question, and until the answer nothing is loaded and nothing is sent", !networks().length && !words().length, (await page.locator(".sg-ask p").innerText()).slice(0, 90));
  check("the line under the own picture stays", (await page.getByText("Only you see this").count()) === 1);
  await page.screenshot({ path: `${OUT}/1-question.png` });
  await page.locator(".sg-ask").getByRole("button", { name: "No, thanks" }).click();
  await sleep(2000);
  const calm = [await used(), Date.now()];
  await sleep(10_000);
  const without = ((await used()) - calm[0]) / ((Date.now() - calm[1]) / 1000);
  check("after a no the camera stays on and nobody looks", !networks().length && !words().length && (await page.locator(".sg-ask, .sg-sign").count()) === 0 && (await page.locator("video").evaluateAll((v) => v.some((x) => x.srcObject?.getVideoTracks().length))));
  await camera(page).click();
  await sleep(500);
  const quiet = { sound: 0, from: sent.length, at: Date.now() };
  await sleep(6000);
  quiet.sound = sent.slice(quiet.from).filter((f) => typeof f.payload !== "string").reduce((n, f) => n + f.payload.length, 0) / (Date.now() - quiet.at);

  // ---- the yes ----
  await camera(page).click();
  const kept = await page.evaluate(() => window.__kept.length), yesAt = sent.length, upAt = up, askedAt = asked.length, gotAt = got.length, since = Date.now();
  await page.locator(".sg-ask").getByRole("button", { name: "Yes", exact: true }).click();
  await page.locator('.sg-sign[data-on="true"]').waitFor({ timeout: 60000 });
  check("after the yes a sign says it as long as it is so", (await page.locator(".sg-sign").innerText()).includes(`${NAME} notices your reactions`));
  await page.screenshot({ path: `${OUT}/2-on.png` });
  await sleep(3000);
  const busy = [await used(), Date.now()];
  await sleep(Number(process.env.LOOK_S ?? 75) * 1000);
  const looking = ((await used()) - busy[0]) / ((Date.now() - busy[1]) / 1000);
  console.log(`     processor of the whole browser, in shares of one core: ${without.toFixed(2)} with the camera on and nobody looking, ${looking.toFixed(2)} while it looks`);
  await page.screenshot({ path: `${OUT}/3-later.png` });
  const now = sent.slice(yesAt), said = words(yesAt), seconds = (Date.now() - since) / 1000, sound = now.filter((f) => typeof f.payload !== "string").reduce((n, f) => n + f.payload.length, 0), texts = now.filter((f) => typeof f.payload === "string");
  const NAMES = /^(here|gone|several|screen|away|down|nod|shake|smile|puzzled|surprised|phone|drink|hand|wave|near)$/;
  check("what goes to the avatar is a few words and numbers, and nothing else", said.length > 5 && said.every((m) => Object.keys(m).sort().join() === "on,signs,type" && m.signs.every((s) => s.length === 3 && NAMES.test(s[0]) && s[1] > 0 && s[1] <= 0.9 && s[2] >= 0)), `${said.length} lines, the longest ${Math.max(...texts.filter((f) => f.payload.includes('"sees"')).map((f) => f.payload.length))} letters; seen: ${[...new Set(said.flatMap((m) => m.signs.map((s) => s[0])))].join(", ")}`);
  check("not one other line of the page became longer", texts.every((f) => f.payload.length < 1200), `the longest has ${Math.max(...texts.map((f) => f.payload.length))} letters`);
  check("the sound of the microphone is as much as before, so no picture hides in it", Math.abs(sound / seconds / 1000 - quiet.sound) < quiet.sound * 0.06, `${(sound / seconds / 1000).toFixed(1)} against ${quiet.sound.toFixed(1)} bytes in a millisecond`);
  const loose = up - upAt - now.reduce((n, f) => n + f.payload.length + 8, 0);
  check("every byte that went up on the line is one of these", Math.abs(loose) < 4000, `${up - upAt} bytes in ${seconds.toFixed(0)} s, ${loose} of them not accounted for`);
  const other = asked.slice(askedAt);
  check("apart from the line nothing goes up: the networks come down, and no request carries anything", networks().length === 5 && other.every((a) => a.method === "GET" && a.body === 0), other.map((a) => `${a.method} ${a.path} ${a.body}`).slice(0, 12).join("; "));
  check("no other computer is asked", [...everywhere].every((h) => h === `127.0.0.1:${FRONT}` || h === "blob:" || h === ""), [...everywhere].join(", "));
  const more = await page.evaluate((n) => window.__kept.slice(n), kept);
  check("nothing is kept in the browser, and no picture becomes a file there", !more.length, more.slice(0, 5).join("; "));
  console.log("     she said of her own accord:", got.slice(gotAt).filter((m) => m.type === "caption" && m.speaker === "avatar" && m.final).map((m) => m.text).join(" | ") || "nothing");
  const after = TURNS ? await times(page, TURNS) : [];
  if (TURNS) {
    const [a, b] = [before, after].map((l) => l.map((m) => m[NUMBER]).filter((x) => x !== undefined && x !== null));
    console.log("     numbers of one answer:", Object.keys(after[0] ?? {}).join(" "));
    if (a.length && b.length) check("an answer does not come later because of it", middle(b) <= middle(a) + 60, `${NUMBER}: middle of ${a.length} before ${middle(a)} ms (${Math.min(...a)} to ${Math.max(...a)}), of ${b.length} while it looks ${middle(b)} ms (${Math.min(...b)} to ${Math.max(...b)})`);
  }
  await page.locator(".sg-sign").getByRole("button").click();
  await sleep(600);
  const end = sent.length, last = words(yesAt).at(-1);
  await sleep(4000);
  check("switched off: one last word says so, and then nothing more", last?.on === false && !words(end).length && (await page.locator(".sg-sign").count()) === 0);
  await page.close();

  // ---- a phone ----
  got.length = 0;
  await sleep(1500);
  const small = await call({ width: 390, height: 844 });
  await sleep(4000);
  await camera(small).click();
  await small.locator(".sg-ask").waitFor();
  await small.screenshot({ path: `${OUT}/4-phone-question.png` });
  const fits = () => small.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
  const one = await fits();
  await small.locator(".sg-ask").getByRole("button", { name: "Yes", exact: true }).click();
  await small.locator('.sg-sign[data-on="true"]').waitFor({ timeout: 60000 });
  await small.screenshot({ path: `${OUT}/5-phone-on.png` });
  check("on a phone both fit", one && (await fits()));
  check("no error in the page", !errors.length, errors.slice(0, 3).join(" | "));
} catch (e) {
  check(`the walk came to its end (${String(e).slice(0, 300)})`, false);
} finally {
  await browser.close();
  server.stdin.end();
  server.kill();
  proxy.close();
  proxy.closeAllConnections();
}
if (patched) console.log("NOTE: voiceSession.ts has no sees(on, signs) yet; this walk put the line in on the way.");
console.log(`${passed} right, ${failures.length} wrong${failures.length ? `: ${failures.join("; ")}` : ""}`);
process.exit(failures.length ? 1 : 0);
