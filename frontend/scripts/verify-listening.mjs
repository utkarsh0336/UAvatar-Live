/**
 * The listening face in the page (visit/AlivePicture.tsx), without a call and without a server: does it come, does it come back after the graphics card was taken away,
 * and does it stay away where it must: less motion wished, or a real person without the private file of her face.
 *
 *   node scripts/verify-listening.mjs          FACE_PORT: the port of the page, 8970. Needs the private portraits in public/local-media.
 */
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const PORT = process.env.FACE_PORT ?? "8970", BASE = `http://127.0.0.1:${PORT}/`, root = fileURLToPath(new URL("..", import.meta.url));
const site = spawn(process.execPath, ["node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", PORT, "--strictPort"], { cwd: root, stdio: ["ignore", "ignore", "inherit"] });
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
let browser, bad = 0;
const say = (ok, text) => (console.log(`${ok ? "PASS" : "FAIL"}  ${text}`), ok || bad++);

async function mount(who, { noKeys = false, still = false } = {}) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 860 }, reducedMotion: still ? "reduce" : "no-preference" }), errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  if (noKeys) await page.route(/-face\.bin/, (r) => r.fulfill({ status: 200, contentType: "text/html", body: "<!doctype html>" })); // what a website gives for a file that is not there
  await page.route(`${BASE}face`, (r) => r.fulfill({ contentType: "text/html", body: "<!doctype html><style>canvas{width:1280px;display:block}</style><div id=root></div>" }));
  await page.goto(`${BASE}face`);
  await page.evaluate(async (who) => {
    Object.assign(window, { $RefreshReg$: () => {}, $RefreshSig$: () => (x) => x, __vite_plugin_react_preamble_installed__: true });
    const from = async (file, name) => (await (await fetch(file)).text()).match(new RegExp(`"([^"]*/${name}\\.js[^"]*)"`))[1]; // the same React as that of the component
    const [react, dom, { AlivePicture }, { visitAvatars }, { Cues }] = await Promise.all([import(await from("/src/visit/AlivePicture.tsx", "react")), import(await from("/src/main.tsx", "react-dom_client")), import("/src/visit/AlivePicture.tsx"), import("/src/avatars.ts"), import("/src/session/cues.ts")]);
    const [avatar] = visitAvatars([who]), cues = new Cues(), root = dom.default.createRoot(document.getElementById("root"));
    window.told = [];
    window.cues = cues;
    window.show = (now) => root.render(react.default.createElement(AlivePicture, { url: avatar.portraitUrl, map: avatar.alive, cues, now, onAlive: (on) => told.push(on) }));
    show({ speaking: false, covered: false, state: "listening" });
  }, who);
  const on = () => page.evaluate(() => document.querySelector("canvas")?.dataset.on === "true");
  const comes = async (ms = 6000) => { for (const t = Date.now(); Date.now() - t < ms; await wait(40)) if (await on()) return Date.now() - t; return 0; };
  return { page, on, comes, errors };
}

try {
  for (let i = 0; !(await fetch(BASE).then((r) => r.ok).catch(() => false)); i++) {
    if (i > 100 || site.exitCode !== null) throw new Error(`The page did not start on port ${PORT}`);
    await wait(200);
  }
  browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome", headless: true, args: ["--enable-gpu", "--ignore-gpu-blocklist"] });
  for (const [who, file] of [["eitan", "jarvis"], ["nancy", "nancy"]]) {
    const has = existsSync(`${root}public/local-media/${file}-face.bin`);
    if (has) {
      const { page, comes, errors } = await mount(who), ms = await comes();
      say(ms, `${file}: the face comes (${ms} ms)`);
      const eye = () => page.locator("canvas").screenshot(), before = await eye();
      await page.evaluate(() => (cues.give({ type: "speech" }), cues.give({ type: "pause", spokeS: 3 })));
      await wait(330);
      say(!before.equals(await eye()), `${file}: it moves`);
      await page.evaluate(() => { window.lose = document.querySelector("canvas").getContext("webgl2").getExtension("WEBGL_lose_context"); lose.loseContext(); });
      await wait(300);
      say((await page.evaluate(() => told.at(-1))) === false, `${file}: without a graphics card the still portrait is seen`);
      await page.evaluate(() => lose.restoreContext());
      say(await comes(), `${file}: and the face comes back with it`);
      await page.evaluate(() => show({ speaking: true, covered: true, state: "speaking" }));
      await wait(600);
      say(!errors.length, `${file}: no error in the page ${errors.join("; ")}`);
      await page.close();
    } else console.log(`----  ${file}-face.bin is not on this PC`);
    const calm = await mount(who, { still: true });
    say(!(await calm.comes(1500)), `${file}: less motion wished: nothing moves`);
    await calm.page.close();
    const plain = await mount(who, { noKeys: true }), ms = await plain.comes(who === "nancy" ? 1500 : 6000);
    say(who === "nancy" ? !ms : ms, who === "nancy" ? "nancy: without her private file her picture stands still" : "jarvis: without his private file he is warped as before");
    say(!plain.errors.length, `${file}: no error without the file ${plain.errors.join("; ")}`);
    await plain.page.close();
  }
} finally {
  await browser?.close();
  site.kill();
}
process.exitCode = bad ? 1 : 0;
