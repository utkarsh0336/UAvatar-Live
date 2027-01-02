// Pictures of pages: node panels/scripts/look.mjs <folder> <width>x<height> <hash> [hash ...]   ("panel:" signs in first)
import { chromium } from "playwright-core";
const [, , out, size, ...pages] = process.argv, [width, height] = size.split("x").map(Number);
const browser = await chromium.launch({ channel: process.env.BROWSER ?? "chrome" }), page = await browser.newPage({ viewport: { width, height } });
page.on("pageerror", (e) => console.log("ERROR", e.message)); page.on("console", (m) => m.type() === "error" && console.log("console", m.text()));
const url = process.env.URL ?? new URL("../dist/index.html", import.meta.url).href; await page.goto(url);
await page.evaluate((look) => { const k = "uav-panels-1", s = JSON.parse(sessionStorage.getItem(k)); localStorage.setItem("uav-panels-look", look); s.me = { admin: "mira", dev: "tomas", quality: "leila", live: "amara" }; sessionStorage.setItem(k, JSON.stringify(s)); }, process.env.LOOK ?? "light");
await page.reload();
for (const p of pages) { await page.evaluate((h) => { location.hash = h; }, p === "door" ? "" : p); await page.waitForTimeout(350); await page.screenshot({ path: `${out}/${p}-${width}.png` }); }
await browser.close();
