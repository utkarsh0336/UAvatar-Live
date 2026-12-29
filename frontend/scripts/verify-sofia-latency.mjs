// Simulated hardware delay, including switching outputs during a sentence.
// The browser's actual device and system volume are never changed.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { chromium } from 'playwright-core';
import { visitor } from './sofia/visitor.mjs';
import { LINES } from '../public/assets/sofia/v2/lines.js';

const file = ext => readFileSync(new URL('../public/assets/sofia/v2/v/nice_1.' + ext, import.meta.url));
const row = {text: LINES.nice_1, audio: file('mp3').toString('base64'), ...JSON.parse(file('json'))};
const browser = await chromium.launch({channel:'chrome', args:['--autoplay-policy=no-user-gesture-required']});
try {
  const page = await browser.newPage({viewport:{width:1272,height:720}});
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.addInitScript(visitor);
  await page.addInitScript(() => {
    window.delay = .015;
    Object.defineProperty(AudioContext.prototype, 'outputLatency', {get: () => window.delay});
    const start = AudioBufferSourceNode.prototype.start;
    AudioBufferSourceNode.prototype.start = function (when, ...args) {
      if (!this.loop) {
        window.source = this;
        window.begin = when - (args[0] || 0);
      }
      return start.call(this, when, ...args);
    };
  });
  await page.route('**/api/access', r => r.fulfill({json:{ok:true,required:false}}));
  await page.route('**/api/sofia/ask', r => r.request().postDataJSON().probe
    ? r.fulfill({json:{live:true}})
    : r.fulfill({contentType:'application/x-ndjson',body:JSON.stringify(row)+'\n'}));
  await page.route('**/assets/sofia/v2/face.js',async route => {
    const response = await route.fetch();
    const body = (await response.text()).replace('quietViewer(v);','quietViewer(v); window.avatarViewer = v;');
    await route.fulfill({response,body});
  });
  await page.goto(process.env.BASE_URL ?? 'http://127.0.0.1:5290/?session=preview');
  await page.getByRole('button',{name:'Talk to Sofia live'}).first().click();
  await page.waitForFunction(()=>window.avatarViewer && window.sofia?.line?.startsWith('hi_'));
  const results = [];
  for (const [initial,changed] of [[.015,.015],[.24,.24],[.015,.24],[.24,.015]]) {
    if (results.length===2) await page.getByRole('button',{name:'Make the talk large'}).click();
    const sample = await page.evaluate(async ([before,after])=>{
      window.delay=before;
      const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
      const until = performance.now()+8000;
      sofia.ask('Why does ice float on water?');
      while (!sofia.line?.startsWith('live_')) {
        if (performance.now()>until) throw Error('Live audio missing');
        await frame();
      }
      const clip=source, ctx=clip.context, end=begin+clip.buffer.duration;
      let maxError=0, frames=0;
      while (sofia.line?.startsWith('live_')) {
        if (performance.now()>until) throw Error('Playback timeout');
        if (ctx.currentTime-begin>.7) window.delay=after;
        if (ctx.currentTime>begin+delay && ctx.currentTime<end+delay-.05) {
          const expected=ctx.currentTime-begin-delay;
          maxError=Math.max(maxError,Math.abs(sofia.place-expected),Math.abs(avatarViewer.audioLatency-delay));
          frames++;
        }
        await frame();
      }
      return {before,after,frames,clockError:Math.round(maxError*1000),endGap:Math.round((ctx.currentTime-end-after)*1000)};
    }, [initial,changed]);
    results.push(sample);
    console.log(sample);
  }
  assert.deepEqual(errors,[]);
  for (const r of results) {
    assert.ok(r.frames>=10 && r.clockError<=20,'Face and caption clocks differ from simulated output');
    assert.ok(r.endGap>=-20 && r.endGap<=130,'Listening transition missed audible end');
  }
  console.log('PASS simulated audio delay and output changes');
} finally {await browser.close();}
