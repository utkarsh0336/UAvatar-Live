// Take the resting portrait from the same layers as the live page. Run with Vite on 5290.
import { chromium } from "playwright-core";
import { readFileSync, writeFileSync } from "node:fs";

const site = process.env.BASE_URL ?? "http://127.0.0.1:5290";
const folder = new URL("../../public/assets/sofia/v1/", import.meta.url);
const zoom = Number(readFileSync(new URL("sofia.js", folder), "utf8").match(/zoom: ([\d.]+)/)[1]);
const browser = await chromium.launch({ channel: "chrome", args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist"] });
const page = await browser.newPage({ viewport: { width: 1600, height: 900 } });
await page.goto(`${site}/assets/sofia/v1/credits.html`);

const save = (name, url) => writeFileSync(new URL(`img/${name}`, folder), Buffer.from(url.split(",")[1], "base64"));

// Her still picture is the first moment of the live face, so nothing jumps when the face takes over.
await page.evaluate(async (zoom) => {
  document.body.innerHTML = '<canvas style="position:fixed;inset:0;width:1600px;height:900px"></canvas><div class="sofia__body" style="position:absolute;inset:0;display:flex;justify-content:center;align-items:flex-start;overflow:hidden"><img style="height:106.6667%;width:auto;max-width:none;flex:none" src="/assets/sofia/v1/img/sofia_body.png"></div>'; document.body.style.cssText = "margin:0;max-width:none;padding:0";
  const { createFace } = await import("/assets/sofia/v1/face.js"), base = "/assets/sofia/v1/";
  const face = (window.face = await createFace(document.querySelector("canvas"), { model: `${base}faces/sofia.bin`, room: `${base}img/room.jpg?${Date.now()}`, zoom, seed: 3 }));
  face.show(false);
}, zoom);
const shot = await page.screenshot({ type: "png" });
save("poster.jpg", await page.evaluate(async (png) => {
  const i = new Image(); i.src = `data:image/png;base64,${png}`; await i.decode(); const c = Object.assign(document.createElement("canvas"), { width: 1600, height: 900 }); c.getContext("2d").drawImage(i, 0, 0); return c.toDataURL("image/jpeg", 0.88);
}, shot.toString("base64")));
await browser.close();
for (const name of ["room.jpg", "poster.jpg"]) console.log(name, readFileSync(new URL(`img/${name}`, folder)).length, "bytes");
