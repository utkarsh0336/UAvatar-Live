// Build build/web/index.html from the template + lesson (from the handoff page) + media + measurements.
import fs from "node:fs";
const E = "C:/Users/USER/Documents/UAvatar-private/edu-gpu";
const rd = p => fs.readFileSync(p, "utf8");
const j = (p, d = null) => { try { return JSON.parse(rd(p)); } catch { return d; } };
const old = rd(`${E}/handoff/index.html`);
const lesson = old.slice(old.indexOf("const steps=["), old.indexOf("const quiz=[")).trim();
const motion = old.match(/<script type="application\/json" id="motion">([\s\S]*?)<\/script>/)[1];
const media = j(`${E}/build/web/media_manifest.json`);
const mm = j(`${E}/results/media_metrics.json`, { clips: {}, render: {} });
const bench = n => j(`${E}/results/bench/${n}.json`, {});
const B = bench("B_online760_long_rt_nowriter"), C = bench("C_offline760_long_writer"), A = bench("A_online760_writer");
const extra = j(`${E}/results/extra_rows.json`, []);
const ls = (j(`${E}/results/lipsync.json`, {}) || {}).summary;

const ren = Object.values(mm.render || {});
const rf = ren.reduce((s, r) => s + r.frames, 0), rs = ren.reduce((s, r) => s + r.gen_s, 0), ra = ren.reduce((s, r) => s + r.audio_s, 0);
const clips = Object.values(mm.clips || {});
const lags = clips.filter(c => c.lipsync_lag_ms != null).map(c => c.lipsync_lag_ms).sort((a, b) => a - b);
const cav = clips.filter(c => c.container_av_offset_ms != null).map(c => Math.abs(c.container_av_offset_ms));
const jumps = clips.flatMap(c => [c.jump_first, c.jump_last]).filter(v => v != null).sort((a, b) => a - b);
const med = a => a.length ? a[a.length >> 1] : null;
const peak = (() => { try { return Math.max(...rd(`${E}/results/render_all.smi`).trim().split(/\r?\n/).map(l => +l.split(",")[0])); } catch { return null; } })();
const M = "measured", N = "not measured";
const rows = [
  ["GPU", "NVIDIA GeForce RTX 3050, 8,192 MiB (WDDM, driver 610.88)", M],
  ["Free VRAM / GPU use, Unreal Editor open", "3,930 MiB free · 78–80 % busy while idle", M],
  ["Free VRAM / GPU use, Unreal closed", "6,880 MiB free · 6–18 % busy", M],
  ["Ditto online, live-speed feed (16.9 s clip, 760 px)", `${B.fps_steady} fps · first frame ${B.first_frame_s} s · ${B.rtf}× real time`, M],
  ["Ditto online, short clip (3.4 s)", `${A.fps_steady} fps · first frame ${A.first_frame_s} s (was 1.96 fps with Unreal open)`, M],
  ["Ditto offline pre-render (16.9 s clip)", `${C.fps_steady} fps steady`, M],
  ["Ditto GPU memory added", "≈2.5–2.6 GB (2,511–2,635 MiB above idle)", M],
  ["Lesson batch render (all clips)", ren.length ? `${ren.length} clips · ${(ra).toFixed(0)} s of video · ${rf} frames in ${(rs / 60).toFixed(1)} min (${(rf / rs).toFixed(1)} fps)` + (peak ? ` · VRAM peak ${peak.toLocaleString()} MiB total` : "") : "—", ren.length ? M : N],
  ["Kokoro TTS (CPU, af_heart)", "172 s of lesson audio in 36 s (≈0.2× real time, ≈1.2 s per line)", M],
  ...(ls ? [["Lip-sync offset (proxy: lip-region contrast vs audio level)", `${ls.within_1_frame} of ${ls.n} clips peak within ±40 ms (1 frame); median +${ls.lag_median_ms} ms. ${ls.n - ls.within_1_frame} clips inconclusive (weak correlation)`, M]] : []),
  ["Audio/video start offset in the files", cav.length ? `max ${Math.max(...cav)} ms` : "—", cav.length ? M : N],
  ["State-change jump (clip edge vs rest pose, mean abs pixel diff 0–255)", jumps.length ? `first frames ${Math.min(...clips.map(c => c.jump_first))} (the encoding noise floor), last frames ≤ ${Math.max(...clips.map(c => c.jump_last))}; covered by a 0.2 s cross-fade` : "—", jumps.length ? M : N],
  ["Live lip-synced answers", "Not offered: Ditto reaches ≈9 fps here, live needs 25 fps (≈3× more GPU throughput)", M],
  ...extra,
];
const gpu = { rows, note: "Measured on DESKTOP-24Q4PAR on 2026-12-16 with the scripts in edu-gpu/scripts. The browser numbers above are measured live in whatever browser opens this page." };
let out = rd(`${E}/web-src/template.html`)
  .replace("%%LESSON%%", () => lesson)
  .replace("%%MOTION%%", () => motion)
  .replace("%%MEDIA%%", () => JSON.stringify(media))
  .replace("%%GPU%%", () => JSON.stringify(gpu).replace(/</g, "\\u003c"));
fs.writeFileSync(`${E}/build/web/index.html`, out);
// local preview: same page inside a full document skeleton (what the artifact host adds at publish time)
fs.writeFileSync(`${E}/build/web/preview.html`, `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><style>:root{color-scheme:light}body{margin:0}[hidden]{display:none!important}img{max-width:100%}</style></head><body>\n${out}\n</body></html>`);
console.log("wrote index.html", out.length, "bytes;", rows.length, "GPU rows");
