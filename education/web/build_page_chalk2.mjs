// Build build/chalk2/web/index.html (artifact) + preview.html (local) for the chalkboard scene.
import fs from "node:fs";
const E = "C:/Users/USER/Documents/UAvatar-private/edu-gpu";
const rd = p => fs.readFileSync(p, "utf8");
const j = (p, d = null) => { try { return JSON.parse(rd(p)); } catch { return d; } };
const old = rd(`${E}/handoff/index.html`);
const lesson = old.slice(old.indexOf("const steps=["), old.indexOf("const quiz=[")).trim();
const motion = old.match(/<script type="application\/json" id="motion">([\s\S]*?)<\/script>/)[1];
const cm = j(`${E}/build/chalk2/web/chalk_manifest.json`);
const media = { scene: { W: cm.W, H: cm.H }, box: [0, 0, cm.W, cm.H], clips: cm.lines,
  chalk: { rows: cm.rows, x0: cm.x0, board_inner: cm.board_inner, png: cm.png } };
const cloud = j(`${E}/results/cloud_runs2.json`, { rows: [] });
const rows = [
  ["Local GPU", "NVIDIA GeForce RTX 3050, 8 GB: lip-synced talking parts (Ditto TensorRT)", "measured"],
  ["Ditto in this scene", cloud.ditto || "—", cloud.ditto ? "measured" : "not measured"],
  ...cloud.rows,
  ["Live lip-synced answers", "Not offered: Ditto reaches ≈9 fps on the local GPU, live needs 25 fps", "measured"],
  ["Live writing motion", "Not possible: ≈25 min of cloud A40 time per 5-second clip", "measured"],
];
const gpu = { rows, note: "Measured on 2026-12-16/17 with the scripts in edu-gpu/scripts (local) and on RunPod A40 pods (cloud). Browser numbers above are measured live in whatever browser opens this page." };
const out = rd(`${E}/web-src/template_chalk2.html`)
  .replace("%%LESSON%%", () => lesson).replace("%%MOTION%%", () => motion)
  .replace("%%MEDIA%%", () => JSON.stringify(media)).replace("%%GPU%%", () => JSON.stringify(gpu).replace(/</g, "\\u003c"));
fs.writeFileSync(`${E}/build/chalk2/web/index.html`, out);
fs.writeFileSync(`${E}/build/chalk2/web/preview.html`, `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><style>:root{color-scheme:light}body{margin:0}[hidden]{display:none!important}img{max-width:100%}</style></head><body>\n${out}\n</body></html>`);
console.log("built", out.length, "bytes;", Object.keys(cm.lines).length, "clips");
