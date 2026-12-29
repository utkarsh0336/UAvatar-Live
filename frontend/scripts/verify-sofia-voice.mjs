// Runs against a file checkout. No dev server, network, model or microphone.
import assert from "node:assert/strict";
import { chromium } from "playwright-core";
import { LINES } from "../public/assets/sofia/v2/lines.js";

const browser = await chromium.launch({
  channel: process.env.BROWSER ?? "chrome",
  args: ["--disable-gpu", "--autoplay-policy=no-user-gesture-required"],
});
try {
  const page = await browser.newPage({ viewport: { width: 1200, height: 860 }, offline: true });
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("request", request => {
    if (request.url().startsWith("http")) errors.push("Unexpected network request");
  });
  await page.goto(new URL("./sofia/preview.html", import.meta.url).href);
  assert.deepEqual(await page.locator("img").evaluate(img => [img.naturalWidth, img.naturalHeight]), [1600, 900]);
  const samples = page.locator("button[data-id]");
  assert.equal(await samples.count(), 6);
  for (const button of await samples.all()) {
    const id = await button.getAttribute("data-id");
    assert.ok(LINES[id], id);
    await button.click();
    await page.waitForFunction(id => {
      const audio = document.querySelector("audio");
      return audio.currentSrc.endsWith("/v/" + id + ".mp3") && !audio.paused && audio.currentTime > .1;
    }, id, { timeout: 10000 });
    assert.equal(await page.locator('[aria-pressed="true"]').count(), 1);
    assert.equal(await page.locator("#label").innerText(), await button.innerText());
  }
  await page.setViewportSize({ width: 390, height: 840 });
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  assert.deepEqual(errors, []);
  console.log("PASS Offline portrait, six playable voice clips, 390px layout");
} finally {
  await browser.close();
}
