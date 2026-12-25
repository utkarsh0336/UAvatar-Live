// Puts the room behind Sofia (img/room.jpg) and takes her still picture (img/poster.jpg), both 16:9.
// The room itself is rendered with Blender: see room.py. Her model ends below the collar, so the rest of her top is painted into this picture.
// It fits only to the zoom in sofia.js (FACE.zoom): the picture and her face always have the same height, so they stay together in every frame.
// Usage, while `npm run dev` is running: node scripts/sofia/room.mjs [<the render of room.py>]      Without a render only the still picture is taken again.
import { chromium } from "playwright-core";
import { readFileSync, writeFileSync } from "node:fs";

const site = process.env.BASE_URL ?? "http://127.0.0.1:5173", render = process.argv[2];
const folder = new URL("../../public/assets/sofia/v1/", import.meta.url);
const zoom = Number(readFileSync(new URL("sofia.js", folder), "utf8").match(/zoom: ([\d.]+)/)[1]);
const browser = await chromium.launch({ channel: "chrome", args: ["--enable-gpu", "--use-angle=d3d11", "--ignore-gpu-blocklist"] });
const page = await browser.newPage({ viewport: { width: 1600, height: 900 } });
await page.goto(`${site}/assets/sofia/v1/credits.html`);

const save = (name, url) => writeFileSync(new URL(`img/${name}`, folder), Buffer.from(url.split(",")[1], "base64"));

if (render) {
  const picture = `data:image/png;base64,${readFileSync(render).toString("base64")}`;
  save("room.jpg", await page.evaluate(async (picture) => {
    const W = 1920, H = 1080, c = Object.assign(document.createElement("canvas"), { width: W, height: H }), g = c.getContext("2d", { willReadFrequently: true });
    const image = new Image(); image.src = picture; await image.decode();
    g.imageSmoothingQuality = "high"; g.drawImage(image, 0, 0, W, H);
    g.scale(W / 1600, H / 900); // from here on all numbers are in units of 1600 x 900
    let seed = 7; const random = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    const grade = (x0, y0, x1, y1, ...stops) => { const f = g.createLinearGradient(x0, y0, x1, y1); stops.forEach((s, i) => f.addColorStop(i / (stops.length - 1), s)); return f; };

    // A little darker towards the edges, as every lens does it: the eye stays with her.
    const dark = g.createRadialGradient(800, 400, 380, 800, 450, 1010); dark.addColorStop(0, "rgba(24,14,10,0)"); dark.addColorStop(1, "rgba(24,14,10,.3)"); g.fillStyle = dark; g.fillRect(0, 0, 1600, 900);

    // Her top below the collar. The outline runs 2 units above the shoulders of the model, which end at (500, 699) and (1096, 692).
    const LEFT = [[640, 646], [624, 651], [590, 663], [556, 670], [523, 680], [499, 692], [480, 709], [464, 735], [452, 772], [443, 826], [436, 920]], RIGHT = [[1156, 920], [1149, 820], [1139, 764], [1127, 727], [1110, 702], [1088, 685], [1063, 674], [1029, 667], [995, 658], [961, 648], [945, 644]];
    const top = new Path2D(), line = (points) => { for (let i = 1; i < points.length - 1; i++) top.quadraticCurveTo(...points[i], (points[i][0] + points[i + 1][0]) / 2, (points[i][1] + points[i + 1][1]) / 2); top.lineTo(...points.at(-1)); };
    top.moveTo(...LEFT[0]); line(LEFT); top.lineTo(...RIGHT[0]); line(RIGHT); top.closePath();
    g.save(); g.shadowColor = "rgba(20,12,10,.35)"; g.shadowBlur = 34; g.shadowOffsetY = 6; g.filter = "blur(1.1px)"; g.fillStyle = grade(0, 655, 0, 900, "#1c1d2a", "#191a26", "#13131c"); g.fill(top); g.restore();
    g.save(); g.clip(top);
    // The light: cool from the window on the left, warm from the lamp on the right, and the soft folds of a thin knitted top.
    g.fillStyle = grade(430, 0, 640, 0, "rgba(150,165,205,.20)", "rgba(150,165,205,0)"); g.fillRect(400, 600, 800, 320);
    g.fillStyle = grade(1160, 0, 1010, 0, "rgba(205,160,110,.13)", "rgba(205,160,110,0)"); g.fillRect(400, 600, 800, 320);
    g.lineCap = "round";
    const fold = (blur, width, color, ...p) => { g.filter = `blur(${blur}px)`; g.strokeStyle = color; g.lineWidth = width; g.beginPath(); g.moveTo(p[0], p[1]); g.bezierCurveTo(...p.slice(2)); g.stroke(); };
    fold(13, 30, "rgba(0,0,0,.42)", 556, 760, 578, 800, 584, 850, 572, 920); fold(13, 30, "rgba(0,0,0,.42)", 1036, 752, 1016, 800, 1010, 850, 1024, 920);
    fold(9, 12, "rgba(132,140,180,.20)", 530, 742, 548, 790, 552, 850, 540, 920); fold(9, 12, "rgba(150,140,160,.14)", 1066, 736, 1046, 790, 1042, 850, 1054, 920);
    fold(8, 9, "rgba(0,0,0,.32)", 590, 748, 640, 786, 690, 806, 742, 812); fold(8, 9, "rgba(0,0,0,.30)", 1006, 742, 960, 782, 912, 804, 858, 812);
    fold(8, 8, "rgba(132,138,175,.16)", 594, 760, 642, 798, 692, 818, 744, 822); fold(8, 8, "rgba(140,136,165,.13)", 1002, 754, 958, 794, 910, 816, 856, 822);
    fold(10, 12, "rgba(0,0,0,.26)", 632, 830, 700, 862, 780, 872, 850, 866); fold(10, 10, "rgba(128,134,172,.11)", 640, 846, 706, 878, 782, 888, 852, 880); fold(16, 40, "rgba(120,126,165,.10)", 690, 742, 770, 760, 850, 760, 920, 740);
    g.restore(); g.filter = "none";

    // The knit of the top and a trace of noise everywhere: without it the soft areas show steps.
    const all = g.getImageData(0, 0, W, H), d = all.data;
    const mask = Object.assign(document.createElement("canvas"), { width: W, height: H }), m = mask.getContext("2d", { willReadFrequently: true }); m.scale(W / 1600, H / 900); m.fill(top);
    const cloth = m.getImageData(0, 0, W, H).data;
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const i = (y * W + x) * 4, knit = cloth[i + 3] ? (Math.sin(x * 1.9 + Math.sin(y * 0.11)) * 0.9 + (random() - 0.5) * 3.2) * (cloth[i + 3] / 255) : 0, n = (random() - 0.5) * 2.2 + knit; for (let k = 0; k < 3; k++) d[i + k] += n; }
    g.putImageData(all, 0, 0);
    return c.toDataURL("image/jpeg", 0.9);
  }, picture));
}

// Her still picture is the first moment of the live face, so nothing jumps when the face takes over.
await page.evaluate(async (zoom) => {
  document.body.innerHTML = '<canvas style="position:fixed;inset:0;width:1600px;height:900px"></canvas>'; document.body.style.cssText = "margin:0;max-width:none;padding:0";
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
