// Gives Sofia's hair its lower half. In the original model the hair ends in a blur below the ears, and the room shines through; the parting has a gap at the crown.
// This removes the blur and adds fine strands made of small, long Gaussians. They turn with the head and end behind her shoulders.
// It also closes the holes in the edge of the jaw, and calms the skin: the original has streaks on the neck and patches on the cheeks, like strokes of a brush.
// Usage: node scripts/sofia/hair.mjs <the face before this step> [<result>]      The face before this step: git show 446315a:frontend/public/assets/sofia/v1/faces/sofia.bin
import { readFileSync, writeFileSync } from "node:fs";
import { gunzipSync, gzipSync } from "node:zlib";

const [, , source, target = new URL("../../public/assets/sofia/v1/faces/sofia.bin", import.meta.url)] = process.argv;
if (!source) throw new Error("Usage: node scripts/sofia/hair.mjs <the face before this step> [<result>]");

// ---------- the file: length of the header, header (JSON), then one array after the other
let file = readFileSync(source);
if (file[0] === 0x1f && file[1] === 0x8b) file = gunzipSync(file);
const headLength = file.readUInt32LE(0), head = JSON.parse(file.subarray(4, 4 + headLength).toString("utf8")), old = head.n;
if (head.hair) throw new Error("This face already has the new hair. Start from the face before this step.");
const field = {};
let at = 4 + headLength;
for (const [name, type, shape] of head.fields) {
  const per = shape.reduce((a, b) => a * b, 1), Kind = type === "f4" ? Float32Array : Uint16Array, bytes = old * per * Kind.BYTES_PER_ELEMENT;
  field[name] = { per, Kind, data: new Kind(file.buffer.slice(file.byteOffset + at, file.byteOffset + at + bytes)) };
  at += bytes;
}
const { mean, cov, dc, op } = Object.fromEntries(Object.entries(field).map(([k, f]) => [k, f.data]));
const half = (x) => {
  const f = new Float32Array([x]), b = new Uint32Array(f.buffer)[0], s = (b >>> 16) & 0x8000, e = ((b >>> 23) & 255) - 112, m = b & 0x7fffff;
  return e <= 0 ? (e < -10 ? s : s | (((m | 0x800000) >> (1 - e)) + 0x1000) >> 13) : s | ((e << 10) + ((m + 0x1000) >> 13));
};

// ---------- small helpers
let seed = 11;
const random = () => ((seed = (seed * 16807) % 2147483647) / 2147483647), spread = () => random() + random() + random() - 1.5; // about -1.5 .. 1.5, mostly near 0
const mix = (a, b, t) => a + (b - a) * t, smooth = (a, b, x) => ((x = Math.min(1, Math.max(0, (x - a) / (b - a)))), x * x * (3 - 2 * x));
/** A soft curve through the points [x, y, z], at t = 0..1. */
const curve = (points, t) => {
  const n = points.length - 1, i = Math.min(n - 1, Math.floor(t * n)), u = t * n - i, p = (k) => points[Math.min(n, Math.max(0, k))];
  return [0, 1, 2].map((k) => {
    const [a, b, c, d] = [p(i - 1)[k], p(i)[k], p(i + 1)[k], p(i + 2)[k]];
    return 0.5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - d) * u * u + (3 * b - a - 3 * c + d) * u * u * u);
  });
};
const added = []; // { p, along, long, wide, colour, alpha, like }      like: a Gaussian of the face that this one moves with
const C0 = 0.28209479177387814;
// Where a point that turns with the head is in the picture (metres at the distance of the eyes, to the right and up), with the zoom of the page (FACE.zoom in sofia.js) and the head straight.
// Measured with 32 test points in the viewer; the largest rest is 0.014 mm. The camera looks down a little, so things further back appear higher.
const VIEW = [[0.95658, -0.012252, 0.005093, -0.000342], [0.012299, 0.956435, -0.018292, 0.009532], [0.000573, -0.001297, -0.058199, 1]];
const seen = (x, y, z) => { const [u, v, w] = VIEW.map((r) => r[0] * x + r[1] * y + r[2] * z + r[3]); return [u / w, v / w]; };
/** The point at the depth z that is seen at u, v in the picture. */
const placed = (u, v, z) => {
  const [a, b] = [u, v].map((s, i) => VIEW[i].map((n, k) => n - s * VIEW[2][k])), c = -(a[2] * z + a[3]), d = -(b[2] * z + b[3]), det = a[0] * b[1] - a[1] * b[0];
  return [(c * b[1] - a[1] * d) / det, (a[0] * d - c * b[0]) / det, z];
};
/** The edge of the face, the neck and the shoulder in the picture: [distance from the middle, height], on her right (picture left) and on her left side. */
const EDGE = [
  [[0.06, -0.0374], [0.0578, -0.045], [0.0553, -0.0532], [0.0525, -0.0593], [0.049, -0.0665], [0.047, -0.0715], [0.0452, -0.08], [0.0449, -0.0873], [0.0452, -0.1031], [0.0464, -0.1104], [0.05, -0.1196], [0.0531, -0.1232], [0.0617, -0.1293], [0.0702, -0.1347], [0.085, -0.142]],
  [[0.0588, -0.0374], [0.0567, -0.045], [0.054, -0.0532], [0.0512, -0.0593], [0.0476, -0.0665], [0.0455, -0.0715], [0.044, -0.08], [0.0437, -0.0873], [0.0443, -0.1055], [0.0473, -0.1165], [0.0505, -0.1226], [0.0601, -0.1305], [0.0675, -0.1341], [0.082, -0.142]],
];
const edge = (x, y) => {
  const line = EDGE[x < 0 ? 0 : 1], i = Math.max(1, line.findIndex((p) => p[1] <= y)), [a, b] = [line[i - 1], line[i]];
  return mix(a[0], b[0], Math.min(1, Math.max(0, (y - a[1]) / (b[1] - a[1]))));
};

// ---------- 1. the blur goes: everything outside of the jaw and the neck, and dark, soft or see-through hair below the ears
let removed = 0;
for (let i = 0; i < old; i++) {
  const x = mean[i * 3], y = mean[i * 3 + 1], side = Math.abs(x);
  const red = dc[i * 3] * C0 + 0.5, green = dc[i * 3 + 1] * C0 + 0.5, blue = dc[i * 3 + 2] * C0 + 0.5, light = (red + green + blue) / 3;
  const hair = light < 0.36 && red > blue - 0.015, tall = Math.sqrt(cov[i * 6 + 3]), wide = Math.sqrt(cov[i * 6]);
  const below = y < -0.045 && y > -0.158 && side > mix(0.066, 0.05, smooth(-0.05, -0.1, y));
  const [px, py] = seen(x, y, mean[i * 3 + 2]), out = (u, v) => v < -0.0395 && v > -0.1375 && Math.abs(u) > edge(u, v);
  // Long ones can begin inside and still stick out like a thorn: their two ends count as well.
  const xx = cov[i * 6], xy = cov[i * 6 + 1], yy = cov[i * 6 + 3], turn = 0.5 * Math.atan2(2 * xy, xx - yy), reach = 1.8 * Math.sqrt(Math.max(0, (xx + yy) / 2 + Math.hypot((xx - yy) / 2, xy))), ex = Math.cos(turn) * reach, ey = Math.sin(turn) * reach;
  const thorn = reach > 0.003 && (py > -0.074 || py < -0.118) && [1, -1].some((s) => out(px + s * ex - Math.sign(px) * 0.0022, py + s * ey - 0.0022));
  if (out(px - Math.sign(px) * 0.0012, py) || thorn || (hair && below && (y < -0.075 || tall > 0.0022 || wide > 0.0013 || op[i] < 0.6))) {
    op[i] = -12;
    removed++;
  } else if (light < 0.32 && mean[i * 3 + 2] < -0.05 && py > -0.045) {
    // The hair around the ears is a green black, the hair above it brown: the same brown everywhere, and never quite black.
    const part = smooth(0.056, 0.067, side) * smooth(0.075, 0.045, y), own = 0.03 + 0.62 * light;
    [1.29, 0.975, 0.735].forEach((v, k) => (dc[i * 3 + k] = (mix(dc[i * 3 + k] * C0 + 0.5, v * own, part) - 0.5) / C0));
  } else if (py > -0.042 && py < 0.06 && (Math.abs(px) > (x < 0 ? 0.0835 : 0.081) || (Math.abs(px) > 0.069 && py < -0.012 && Math.max(red, green, blue) - Math.min(red, green, blue) < 0.13))) {
    [1.29, 0.975, 0.735].forEach((v, k) => (dc[i * 3 + k] = (v * 0.085 - 0.5) / C0)); // light and grey dots in the hair around the ears
  }
}

// ---------- 2. the hair beside the neck, from behind the ears to behind the shoulders
// The outline (outer edge) and the inner edge on her right (picture left) and her left side: [x, y, z]
const SIDES = [
  { outer: [[-0.0775, 0.05, -0.084], [-0.0908, 0.018, -0.088], [-0.0962, -0.02, -0.094], [-0.0972, -0.06, -0.102], [-0.095, -0.1, -0.118], [-0.0905, -0.135, -0.14], [-0.086, -0.168, -0.168]], inner: [[-0.07, 0.045, -0.096], [-0.07, 0.012, -0.1], [-0.066, -0.025, -0.104], [-0.054, -0.06, -0.112], [-0.045, -0.1, -0.126], [-0.045, -0.135, -0.148], [-0.047, -0.168, -0.172]] },
  { outer: [[0.0725, 0.05, -0.088], [0.0848, 0.018, -0.092], [0.0892, -0.02, -0.098], [0.0905, -0.06, -0.104], [0.0888, -0.1, -0.118], [0.0845, -0.135, -0.138], [0.08, -0.168, -0.168]], inner: [[0.066, 0.045, -0.1], [0.068, 0.012, -0.104], [0.064, -0.025, -0.106], [0.052, -0.06, -0.112], [0.042, -0.1, -0.124], [0.041, -0.135, -0.146], [0.043, -0.168, -0.172]] },
];
const between = (s, across, t) => { const a = curve(s.inner, t), b = curve(s.outer, t); return [0, 1, 2].map((k) => mix(a[k], b[k], across)); };
/** One strand along `path(t)`, as a row of long thin Gaussians that overlap. */
function strand(path, from, to, pieces, wide, colour, alpha) {
  let last = path(from);
  for (let i = 1; i <= pieces; i++) {
    const t = mix(from, to, i / pieces), next = path(t), d = next.map((v, k) => v - last[k]), long = Math.hypot(...d) || 1e-6, u = (i - 0.5) / pieces;
    added.push({ p: next.map((v, k) => (v + last[k]) / 2), along: d.map((v) => v / long), long: long * 0.46, wide: wide * (1 - 0.55 * smooth(0.75, 1, u)), colour: colour(u), alpha: alpha * smooth(0, 0.12, u) * (1 - 0.5 * smooth(0.9, 1, u)) });
    last = next;
  }
}
for (const s of SIDES) {
  // Dark hair in the depth: closes the area, stays inside the outline.
  for (let row = 0; row < 17; row++) for (let k = 0; k < 11; k++) {
    const t = 0.24 + (row / 16) * 0.73, p = between(s, -0.3 + (k / 10) * 1.22, t);
    added.push({ p: [p[0], p[1], p[2] - 0.009], along: [0, -1, 0], long: 0.0056, wide: k > 8 ? 0.0018 : 0.0032, colour: [0.07, 0.052, 0.039], alpha: 0.97 });
  }
  // Strands in locks: each lock has its own bend, its own shade and its own place in the depth.
  for (let lock = 0; lock < 46; lock++) {
    const across = lock < 9 ? 0.9 + 0.095 * random() : Math.sqrt(random()) * 0.97, shade = 0.76 + 0.44 * random(), warm = 0.96 + 0.1 * random(), bend = spread() * 0.0034, phase = random() * 6.3, front = random();
    const from = 0.01 + random() * 0.3, to = 0.93 + random() * 0.07;
    for (let k = 0; k < 9; k++) {
      const off = spread() * 0.035, wave = 0.0005 + random() * 0.0007, own = phase + spread() * 0.5, a = Math.min(1.004, across + off), light = shade * (random() < 0.08 ? 1.4 : 0.8 + 0.4 * random()), begin = from + random() * 0.06;
      const path = (t) => { const p = between(s, a, t); return [p[0] + smooth(0.12, 0.4, t) * (bend * Math.sin(t * 5.2 + phase) + wave * Math.sin(t * 12 + own)), p[1], p[2] + front * 0.007 + 0.0012 * random() - 0.016 * smooth(0.3, 0, a)]; }; // beside the neck they stay behind it
      // Where it begins it is as dark and as even as the hair above it. Below the ears the light of the room lies on it like a soft band; beside the neck and at the ends it is dark.
      const colour = (u) => {
        const y = mix(begin, to, u), band = Math.exp(-(((y - 0.56 - 0.035 * Math.sin(own)) / 0.1) ** 2));
        const l = mix(0.95, light, smooth(0.25, 0.6, y)) * mix(0.62, 1.06, smooth(0.1, 0.95, a)) * (0.72 + 0.26 * smooth(0.3, 0.55, y) + 0.42 * band - 0.34 * smooth(0.66, 1, y));
        return [0.137 * l * warm, 0.1035 * l, 0.078 * l];
      };
      strand(path, begin, to, 13, 0.00017 + random() * 0.00016, colour, 0.92);
    }
  }
  // A few single hairs outside of the outline: without them the edge looks cut.
  for (let k = 0; k < 14; k++) {
    const a = 0.985 + random() * 0.04, own = random() * 6.3, from = 0.2 + random() * 0.4, to = from + 0.18 + random() * 0.3, path = (t) => { const p = between(s, a, Math.min(1, t)); return [p[0] + 0.0019 * Math.sin(t * 8 + own), p[1], p[2]]; };
    strand(path, from, Math.min(0.98, to), 8, 0.0001, () => [0.14, 0.106, 0.08], 0.34);
  }
}

// ---------- 3. the parting: hair that falls from the parting to her left closes the gap at the crown
const CROWN = [[0.013, 0.1045, -0.056], [0.0245, 0.1098, -0.06], [0.0352, 0.108, -0.062], [0.0465, 0.1008, -0.064], [0.0575, 0.0885, -0.066], [0.0665, 0.0725, -0.068]];
for (let k = 0; k < 130; k++) {
  const down = random() ** 1.4 * 0.012, own = random() * 6.3, light = random() < 0.12 ? 1.7 : 0.45 + 0.75 * random(), from = random() * 0.25, to = 0.5 + random() * 0.5;
  const path = (t) => { const p = curve(CROWN, t); return [p[0] - down * 0.55 + 0.0007 * Math.sin(t * 8 + own), p[1] - down * 0.85, p[2] + down * 0.9]; };
  strand(path, from, to, 9, 0.00015 + random() * 0.00014, (u) => { const l = light * (0.8 + 0.4 * Math.sin(Math.min(1, u * 1.3) * 3.1)); return [0.145 * l, 0.112 * l, 0.085 * l]; }, 0.9);
}

// ---------- 4. the edge of the jaw and of the shoulder: skin behind the skin that is there, so that no dark hair shines through its holes
EDGE.forEach((line, n) => {
  const s = n ? 1 : -1, near = [];
  for (let i = 0; i < old; i++) {
    const [x, y] = seen(mean[i * 3], mean[i * 3 + 1], mean[i * 3 + 2]);
    if (op[i] > -1 && x * s > 0.03 && x * s < 0.09 && y < -0.028 && dc[i * 3] * C0 + 0.5 > 0.42 && dc[i * 3] > dc[i * 3 + 2]) near.push([i, x, y]);
  }
  for (let j = 1; j < line.length; j++) {
    const [a, b] = [line[j - 1], line[j]], long = Math.hypot(b[0] - a[0], b[1] - a[1]), inwards = [(b[1] - a[1]) / long, -(b[0] - a[0]) / long]; // the face lies on this side of the line
    for (let t = 0; t < long; t += 0.001) for (let k = 0; k < 11; k++) {
      const inside = 0.0003 + k * 0.001, u = mix(a[0], b[0], t / long) + inwards[0] * inside, y = mix(a[1], b[1], t / long) + inwards[1] * inside, x = s * u, colour = [0, 0, 0], around = [];
      const shown = Math.max(smooth(-0.077, -0.066, y), smooth(-0.112, -0.122, y)) * smooth(-0.142, -0.137, y);
      if (shown < 0.02) continue;
      let sum = 0;
      for (const [i, a, b] of near) {
        const d = (a - x) ** 2 + (b - y) ** 2;
        if (d > 0.000049) continue;
        const w = Math.exp(-d / 0.0000125) / (1 + Math.exp(-op[i]));
        sum += w;
        around.push([mean[i * 3 + 2], w, i, d]);
        for (let c = 0; c < 3; c++) colour[c] += w * (dc[i * 3 + c] * C0 + 0.5);
      }
      if (sum < 0.05) continue;
      around.sort((a, b) => a[0] - b[0]);
      let part = 0;
      const depth = around.find((a) => (part += a[1]) > sum * 0.4)[0], like = around.reduce((a, b) => (b[3] < a[3] ? b : a))[2], shadow = 1 - 0.2 * smooth(0.0035, 0, inside);
      added.push({ p: placed(x, y, depth - 0.001), along: [0, 1, 0], long: 0.00105, wide: 0.00095, colour: colour.map((v) => (v / sum) * shadow), alpha: 0.93 * shown, like });
    }
  }
});

// ---------- 5. calmer skin: each skin Gaussian moves towards the mean colour of the skin around it; lips, brows, lashes and shadows differ too much and stay
const CELL = 0.005, cells = new Map(), key = (x, y) => Math.floor(x / CELL) * 4096 + Math.floor(y / CELL), tone = new Float32Array(old * 3), skin = [];
for (let i = 0; i < old; i++) {
  for (let k = 0; k < 3; k++) tone[i * 3 + k] = dc[i * 3 + k] * C0 + 0.5;
  const [r, g, b] = tone.subarray(i * 3, i * 3 + 3);
  if (op[i] > -3 && r > 0.34 && r > g && g > b && mean[i * 3 + 2] > -0.17) {
    skin.push(i);
    const c = key(mean[i * 3], mean[i * 3 + 1]);
    if (!cells.has(c)) cells.set(c, []);
    cells.get(c).push(i);
  }
}
for (const i of skin) {
  const x = mean[i * 3], y = mean[i * 3 + 1], z = mean[i * 3 + 2], neck = Math.max(smooth(-0.068, -0.082, y), 0.85 * smooth(0.022, 0.036, Math.abs(x)) * smooth(-0.012, -0.03, y)), strength = mix(0.34, 0.8, neck), far = mix(0.0032, 0.006, neck), near = mix(0.05, 0.1, neck); // neck: 1 there, .85 on the cheeks beside the jaw
  let sum = 0;
  const middle = [0, 0, 0];
  for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) for (const j of cells.get(key(x + a * CELL, y + b * CELL)) ?? []) {
    const d = (mean[j * 3] - x) ** 2 + (mean[j * 3 + 1] - y) ** 2 + (mean[j * 3 + 2] - z) ** 2, e = (tone[j * 3] - tone[i * 3]) ** 2 + (tone[j * 3 + 1] - tone[i * 3 + 1]) ** 2 + (tone[j * 3 + 2] - tone[i * 3 + 2]) ** 2;
    const w = Math.exp(-d / (2 * far * far) - e / (2 * near * near)) / (1 + Math.exp(-op[j]));
    sum += w;
    for (let k = 0; k < 3; k++) middle[k] += w * tone[j * 3 + k];
  }
  for (let k = 0; k < 3; k++) dc[i * 3 + k] = (mix(tone[i * 3 + k], middle[k] / sum, strength) - 0.5) / C0;
}

// ---------- write
const n = old + added.length, out = Object.fromEntries(Object.entries(field).map(([k, f]) => { const d = new f.Kind(n * f.per); d.set(f.data); return [k, d]; }));
added.forEach((g, j) => {
  const i = old + j, l2 = g.long ** 2, w2 = g.wide ** 2, [a, b, c] = g.along, m = l2 - w2;
  out.mean.set(g.p, i * 3);
  out.cov.set([w2 + m * a * a, m * a * b, m * a * c, w2 + m * b * b, m * b * c, w2 + m * c * c], i * 6);
  out.dc.set(g.colour.map((v) => (Math.min(1, v) - 0.5) / C0), i * 3);
  out.op[i] = Math.log(Math.max(0.004, g.alpha) / (1 - Math.min(0.996, g.alpha)));
  out.hw[i] = half(smooth(-0.158, -0.098, g.p[1])); // turns with the head, rests on the shoulders
  if (g.like !== undefined) for (const name of ["mot", "cc", "hw"]) { const f = field[name]; out[name].set(f.data.subarray(g.like * f.per, (g.like + 1) * f.per), i * f.per); }
});
head.n = n;
head.hair = { from: old, added: added.length, removed };
let text = JSON.stringify(head);
while ((4 + Buffer.byteLength(text)) % 4) text += " ";
const length = Buffer.alloc(4);
length.writeUInt32LE(Buffer.byteLength(text));
const whole = Buffer.concat([length, Buffer.from(text), ...head.fields.map(([name]) => Buffer.from(out[name].buffer))]);
writeFileSync(target, target.toString().endsWith(".raw") ? whole : gzipSync(whole, { level: 9 }));
console.log(`${old} + ${added.length} Gaussians, ${removed} blurred ones removed, ${(readFileSync(target).length / 1e6).toFixed(1)} MB`);
