import assert from "node:assert/strict";
import { chromium } from "playwright-core";
import { mkdirSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { execFileSync } from "node:child_process";

const root = resolve(process.env.LOCALAPPDATA, "UAvatarLivePhase2", "browser-phase2");
mkdirSync(root,{recursive:true});
const backend = resolve("..","backend");
const python = resolve(backend, ".venv", "Scripts", "python.exe");
execFileSync(python, ["-m","tests.phase2_browser_wav",root], {cwd:backend, stdio:"inherit"});
const host = "http://127.0.0.1:5173";
const browser = await chromium.launch({channel:"chrome", headless:true, args:["--autoplay-policy=no-user-gesture-required"]});
const inject = () => {
  window.__tracks = [];
  window.__micRequests = 0;
  window.__cameraRequests = 0;
  let ctx, dest;
  const ready = () => {
    if (ctx) return;
    ctx = new AudioContext({sampleRate:48000});
    dest = ctx.createMediaStreamDestination();
    const n = ctx.createBuffer(1,48000,48000);
    const d = n.getChannelData(0);
    for(let i=0;i<d.length;i++) d[i] = (Math.random()*2-1)*.0015;
    const src = ctx.createBufferSource(); src.buffer = n; src.loop = true; src.connect(dest); src.start();
  };
  navigator.mediaDevices.getUserMedia = async (c) => {
    if(c.video) {
      window.__cameraRequests++;
      const canvas=document.createElement("canvas");
      canvas.width=160; canvas.height=120;
      const g=canvas.getContext("2d");
      g.fillStyle="#365d88"; g.fillRect(0,0,160,120);
      const synthetic=canvas.captureStream(10);
      window.__tracks.push(...synthetic.getTracks());
      return synthetic;
    }
    window.__micRequests++;
    ready();
    const s = new MediaStream(dest.stream.getAudioTracks().map(t=>t.clone()));
    window.__tracks.push(...s.getTracks());
    return s;
  };
  window.__say = async name => {
    ready();
    const r = await fetch("/__phase2/" + name);
    const src = ctx.createBufferSource();
    src.buffer = await ctx.decodeAudioData(await r.arrayBuffer());
    src.connect(dest); src.start();
  };
};
const results=[];
for (const [label,viewport,full] of [
  ["desktop",{width:1366,height:768},true],
  ["mobile-viewport",{width:390,height:844},false],
]) {
  if(process.env.UAV_ONLY_VIEWPORT && process.env.UAV_ONLY_VIEWPORT!==label) continue;
  const ctx=await browser.newContext({viewport, isMobile:!full, hasTouch:!full});
  const page=await ctx.newPage();
  const errors=[];
  const frames=[];
  let streamFrames=0;
  const rehearsal=full && process.env.UAV_TEST_REHEARSAL==="1";
  try {
    page.on("pageerror",e=>errors.push(String(e)));
    page.on("websocket", ws => ws.on("framereceived", e=>{
      if(typeof e.payload==="string") { try { frames.push(JSON.parse(e.payload)); } catch {} }
      else if (e.payload.length>=17 && e.payload.readUInt32LE(0)===0xaf00af00) streamFrames++;
    }));
    await ctx.addInitScript(inject);
    await ctx.route("**/*",route=>{
      const url=new URL(route.request().url());
      if(url.origin!==host) return route.abort();
      if(!url.pathname.startsWith("/__phase2/"))return route.continue();
      const n=url.pathname.split("/").pop();
      assert.match(n,/^(docs|wait|price|skill|name|booking|identity|refusal|forms|mixed|general|brand-uboss|brand-ucxo|brand-avatar|coach-live)\.wav$/);
      return route.fulfill({contentType:"audio/wav",body:readFileSync(resolve(root,n))});
    });
    await page.goto(host,{waitUntil:"domcontentloaded"});
    await page.getByLabel(/first name/i).fill("Alex");
    await page.getByRole("button",{name:"Continue to preview"}).click();
    await page.getByRole("button",{name:"Start a call with Nancy"}).click();
    assert.equal(await page.evaluate(()=>window.__micRequests),0);
    await page.getByRole("button",{name:"Test microphone"}).click();
    await page.getByRole("meter",{name:"Microphone input level"}).waitFor();
    if(rehearsal) await page.getByRole("radio",{name:/Local video rehearsal/}).check();
    await page.getByRole("button",{name:"Join the call"}).click();
    const room=page.locator(".uav-room");
    await room.waitFor();
    if(rehearsal) {
      await page.getByText("Stream test", {exact:true}).waitFor({timeout:15000});
      await page.locator("canvas.uav-room__live-canvas").waitFor({timeout:15000});
    }
    const welcome=page.locator(".uav-room__caption:not(.uav-room__caption--user)").filter({hasText:/Hi Alex/});
    await welcome.waitFor({timeout:20000});
    await page.waitForFunction(()=>document.querySelector(".uav-room")?.dataset.state==="listening",{},{timeout:20000});
    const portrait=page.locator("img.uav-room__portrait");
    await portrait.evaluate(img=>img.decode());
    const fill = page.locator("img.uav-room__portrait-fill-img");
    await fill.evaluate(img=>img.decode());
    const framing = await portrait.evaluate(el=>{
      const frame = el.parentElement;
      const fill = frame.querySelector(".uav-room__portrait-fill-img");
      const b = el.getBoundingClientRect();
      const style = getComputedStyle(el);
      const scale = Math.min(b.width/el.naturalWidth, b.height/el.naturalHeight);
      return { fit:style.objectFit, position:style.objectPosition, background:style.backgroundColor,
        cover:getComputedStyle(fill).objectFit, fileMatches:el.currentSrc===fill.currentSrc,
        imageWidth:el.naturalWidth, imageHeight:el.naturalHeight,
        artFits:el.naturalWidth*scale<=b.width+.01 && el.naturalHeight*scale<=b.height+.01,
        frameWidth:frame.clientWidth, frameHeight:frame.clientHeight };
    });
    assert.equal(framing.fit,"contain");
    assert.equal(framing.position,"50% 50%");
    assert.equal(framing.background,"rgba(0, 0, 0, 0)");
    assert.equal(framing.cover,"cover");
    assert.ok(framing.fileMatches && framing.artFits && framing.imageWidth>0 && framing.imageHeight>0);
    const media = page.getByRole("region",{name:"Call layout"});
    assert.ok(framing.frameWidth >= (full ? 1210 : 340),"Spotlight should fill laptop width or phone width");
    assert.ok(framing.frameHeight >= (full ? 440 : 440),"Spotlight should use the available height");
    if (rehearsal) {
      const tile=await page.locator(".uav-room__rehearsal-tile").boundingBox();
      const portraitBox=await portrait.boundingBox();
      assert.ok(tile && tile.x>portraitBox.x+portraitBox.width*.65,"stream test stays away from portrait center");
    }
    await page.getByRole("button",{name:"Switch to side-by-side layout"}).click();
    assert.equal(await media.getAttribute("data-layout"),"side-by-side");
    await page.locator(".uav-room__self-placeholder").waitFor();
    await page.getByRole("button",{name:"Turn camera on (V)"}).click();
    await page.getByLabel("Your camera",{exact:true}).waitFor();
    assert.equal(await page.evaluate(()=>window.__cameraRequests),1);
    await page.getByRole("button",{name:"Turn camera off (V)"}).click();
    assert.equal(await page.evaluate(()=>window.__tracks.filter(t=>t.kind==="video" && t.readyState==="live").length),0);
    await page.getByRole("button",{name:"Switch to spotlight layout"}).click();
    assert.equal(await media.getAttribute("data-layout"),"spotlight");
    await page.screenshot({path:resolve(root,label+"-portrait.png")});
    assert.equal(await page.evaluate(()=>window.__cameraRequests),1);
    if(process.env.UAV_LAYOUT_ONLY==="1") {
      await page.getByRole("button",{name:"End call"}).click();
      await page.getByRole("heading",{name:"Call ended"}).waitFor();
      assert.deepEqual(errors,[]);
      results.push({label,rehearsal,passed:true,framing});
      continue;
    }
    const caption=page.locator(".uav-room__caption:not(.uav-room__caption--user)");
    const ask=async(name, text)=>{
      await page.evaluate(q=>window.__say(q),name+".wav");
      await caption.filter({hasText:text}).waitFor({timeout:25000});
    };
    if(process.env.UAV_TEST_BRANDS==="1") {
      for(const [clip,expected,sourceUrl,sourceName] of [
        ["brand-uboss",/^UBOSS stands for Universal Business Operating Software System/i,"https://ubossai.com/","UBOSS AI source"],
        ["brand-ucxo",/^UCXO (?:helps manage business workflows|connects work planning and approvals)/i,"https://ubossai.com/products/ucxo","UCXO source"],
        ["brand-avatar",/^UAvatar AI is a digital avatar for human AI interaction/i,"https://ubossai.com/products/ai-avatar","UAvatar AI source"],
      ]) {
        const offset=frames.length;
        await ask(clip,new RegExp("^Nancy\\s+"+expected.source.slice(1),expected.flags));
        await page.waitForFunction(()=>document.querySelector(".uav-room")?.dataset.state==="listening",{},{timeout:25000});
        assert.ok(frames.slice(offset).some(f=>f.source?.url===sourceUrl && expected.test(f.text)),"missing product source for "+clip);
        assert.equal(await page.getByRole("link",{name:sourceName,exact:true}).getAttribute("href"),sourceUrl);
      }
    }
    await ask("docs",/covers document control/i);
    await page.getByRole("link",{name:"UCXO source"}).waitFor({timeout:8000});
    assert.equal(await page.getByRole("link",{name:"UCXO source"}).getAttribute("href"),"https://ubossai.com/products/ucxo");
    await page.getByRole("link",{name:"UCXO source"}).click({trial:true,timeout:5000});
    const captionRect=await caption.boundingBox();
    const photoRect=await portrait.boundingBox();
    assert.ok(captionRect && photoRect && captionRect.y>=photoRect.y+photoRect.height,"captions must not cover the portrait");
    if(full) {
      await page.evaluate(()=>window.__say("wait.wav"));
      await page.waitForFunction(()=>document.querySelector(".uav-room")?.dataset.state==="listening",{},{timeout:16000});
      await new Promise(r=>setTimeout(r,300));
      assert.ok(frames.some(x=>x.type==="interrupt"));
    } else {
      await page.waitForFunction(()=>document.querySelector(".uav-room")?.dataset.state==="listening",{},{timeout:25000});
    }
    await ask("price",/(?:can.t confirm pricing or a live integration|don.t have confirmed pricing[.! ]+i can.t confirm a live integration)/i);
    await page.waitForFunction(()=>document.querySelector(".uav-room")?.dataset.state==="listening",{},{timeout:25000});
    if(process.env.UAV_TEST_COACH==="1") {
      const offset=frames.length;
      await ask("coach-live",/acknowledge that it feels expensive/i);
      await page.waitForFunction(()=>document.querySelector(".uav-room")?.dataset.state==="listening",{},{timeout:25000});
      const reply = frames.slice(offset).find(f=>f.type==="caption" && f.final && f.speaker==="avatar" &&
        /acknowledge that it feels expensive/i.test(f.text));
      assert.ok(Number.isInteger(reply?.turn_id), "missing coaching reply turn");
      // A live-video playout report can arrive after the UI returns to listening.
      const deadline=Date.now()+8000;
      const metric=()=>frames.slice(offset).find(f=>f.type==="metrics" && f.turn_id===reply.turn_id);
      while (!metric() && Date.now()<deadline) await new Promise(r=>setTimeout(r,50));
      assert.equal(metric()?.model,"local-trained-sales-coach","coaching reply must use the trained local router");
    }
    await ask("skill",/acknowledge the objection/i);
    await page.waitForFunction(()=>document.querySelector(".uav-room")?.dataset.state==="listening",{},{timeout:25000});
    if (full && process.env.UAV_TEST_SALES_BOUNDARIES === "1") {
      const listening = () => page.waitForFunction(
        () => document.querySelector(".uav-room")?.dataset.state === "listening", {}, {timeout:25000});
      await ask("identity",/AI sales avatar/i);
      await listening();
      await ask("booking",/can.t book or send|Nothing was booked or sent/i);
      await listening();
      if (process.env.UAV_TEST_PHASE2_FINAL === "1") {
        await ask("forms",/digital forms and records/i);
        await listening();
        const priorTurns=frames.filter(f=>f.type==="caption" && f.speaker==="avatar" && f.final).length;
        await page.evaluate(()=>window.__say("mixed.wav"));
        await page.waitForFunction(()=>document.querySelector(".uav-room")?.dataset.state==="speaking",{}, {timeout:25000});
        await listening();
        const newReplies=frames.filter(f=>f.type==="caption" && f.speaker==="avatar" && f.final).slice(priorTurns);
        assert.ok(newReplies.some(f=>/digital forms and records/i.test(f.text)));
        assert.ok(newReplies.every(f=>!/can book|have booked|would you like/i.test(f.text)));
      }
      await ask("refusal",/won.t bring it up again/i);
      await listening();
      if (process.env.UAV_TEST_GROQ === "1") {
        await ask("general",/priorit|focus|resources|important|goals/i);
        await listening();
        assert.ok(frames.some(f=>f.type==="metrics" && f.model &&
          !f.model.startsWith("local-") && Number.isFinite(f.llm_first_token_ms)));
      }
    }
    await ask("name",/you entered alex/i);
    await page.getByRole("button",{name:"End call"}).click();
    await page.getByRole("heading",{name:"Call ended"}).waitFor();
    assert.equal(await page.evaluate(()=>window.__tracks.filter(t=>t.readyState==="live").length),0);
    assert.deepEqual(errors,[]);
    if(rehearsal) {
      assert.ok(streamFrames>5,"expected streamed fixture video frames");
      assert.ok(frames.some(f=>f.type==="live_status"&&f.state==="ready"),"browser must confirm painted fixture frame");
    }
    results.push({label,rehearsal,streamFrames,passed:true,framing,metrics:frames.filter(f=>f.type==="metrics").map(f=>({
      model:f.model, first_ms:f.eos_to_first_audible_ms, stop_ms:f.barge_onset_to_playback_stop_ms,
      gap_ms:f.playback_gap_max_ms, outcome:f.outcome
    }))});
  } catch(e) {
    results.push({label,passed:false,error:String(e), syntheticCaptions:frames.filter(f=>f.type==="caption" && f.final).slice(-8).map(f=>[f.speaker,f.text]), onscreen:(await page.locator(".uav-room__captions").allInnerTexts()).slice(0,2)});
  } finally { await ctx.close(); }
}
await browser.close();
console.log(JSON.stringify(results,null,2));
process.exitCode=Number(results.some(r=>!r.passed));
