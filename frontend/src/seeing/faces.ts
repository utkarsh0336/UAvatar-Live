/**
 * Where faces are in a picture, and where a head is turned to: from the two eyes, the tip of the nose and the two corners of the mouth, and from nothing else.
 * No browser is needed here, so the tests can use it. Nothing here could say who somebody is.
 */
export interface Point {
  x: number;
  y: number;
}
/** A face: left, top, width, height in pixels of the picture, how sure the network is, and its five points as we see them: left eye, right eye, nose, left and right corner of the mouth. */
export interface Found {
  x: number;
  y: number;
  w: number;
  h: number;
  sure: number;
  five: Point[];
}
/** A head: degrees to the side (to the right of the picture is more than 0), degrees down (up is less than 0), degrees tilted. */
export interface Turn {
  side: number;
  down: number;
  tilt: number;
}

/** YuNet looks at 640 x 640 pixels (blue, green, red, 0 to 255); its three grids have cells of 8, 16 and 32 pixels. */
export const FACES = 640;
const GRIDS = [8, 16, 32];

const common = (a: Found, b: Found) => {
  const w = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x), h = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
  return w <= 0 || h <= 0 ? 0 : (w * h) / (a.w * a.h + b.w * b.h - w * h);
};

/** The faces that YuNet found, each once, the largest first. `out`: its twelve lists by name; `scale`: pixels of its square for one pixel of the picture. */
export function faces(out: Record<string, { data: Float32Array }>, scale: number, least = 0.6): Found[] {
  const found: Found[] = [];
  for (const cell of GRIDS) {
    const side = FACES / cell, [cls, obj, box, points] = ["cls", "obj", "bbox", "kps"].map((n) => out[`${n}_${cell}`]?.data);
    if (!cls || !obj || !box || !points) throw new Error("This is not the network that was expected.");
    for (let i = 0; i < side * side; i++) {
      const sure = Math.sqrt(Math.min(1, Math.max(0, cls[i])) * Math.min(1, Math.max(0, obj[i])));
      if (sure < least) continue;
      const col = i % side, row = Math.floor(i / side), k = cell / scale, w = Math.exp(box[4 * i + 2]) * k, h = Math.exp(box[4 * i + 3]) * k;
      found.push({
        x: (col + box[4 * i]) * k - w / 2, y: (row + box[4 * i + 1]) * k - h / 2, w, h, sure,
        five: [0, 1, 2, 3, 4].map((p) => ({ x: (points[10 * i + 2 * p] + col) * k, y: (points[10 * i + 2 * p + 1] + row) * k })),
      });
    }
  }
  const kept: Found[] = [];
  for (const f of found.sort((a, b) => b.sure - a.sure)) if (!kept.some((k) => common(k, f) > 0.3)) kept.push(f);
  return kept.sort((a, b) => b.w * b.h - a.w * a.h);
}

const middle = (a: Point, b: Point): Point => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });
const DEGREES = 180 / Math.PI;
/** Where the nose lies between eyes (0) and mouth (1) when somebody looks straight ahead, how far it stands out, and how far the eyes are from each other (measured with the drawn heads,
 * docs/school/modules/M10.md; in lengths from the eyes to the mouth). */
export const STRAIGHT = { nose: 0.52, out: 0.62, eyes: 0.95 };

/** Where the head is turned to, from the five points: to the side within about ten degrees as long as both eyes are seen. From half a profile on the nose says too little: there the eyes
 * come together, and that is measured. Up and down it is only a hint. */
export function turned(five: Point[], straight = STRAIGHT): Turn {
  const [left, right, nose, mouthLeft, mouthRight] = five;
  const eyes = middle(left, right), mouth = middle(mouthLeft, mouthRight), long = Math.max(1e-6, Math.hypot(mouth.x - eyes.x, mouth.y - eyes.y));
  const v = { x: (mouth.x - eyes.x) / long, y: (mouth.y - eyes.y) / long }, u = { x: v.y, y: -v.x }; // down the face, and across it
  const across = ((nose.x - eyes.x) * u.x + (nose.y - eyes.y) * u.y) / long, along = ((nose.x - eyes.x) * v.x + (nose.y - eyes.y) * v.y) / long;
  const asin = (n: number) => Math.asin(Math.max(-1, Math.min(1, n))) * DEGREES;
  const wide = Math.hypot(right.x - left.x, right.y - left.y) / long, tip = asin(across / straight.out), far = wide < 0.5 ? Math.acos(wide / straight.eyes) * DEGREES : 0;
  return { side: (tip < 0 ? -1 : 1) * Math.max(Math.abs(tip), far), down: asin((along - straight.nose) / straight.out), tilt: Math.atan2(right.y - left.y, right.x - left.x) * DEGREES };
}

/** The square around a face for the face mesh: one and a half times as large as the face, turned with the eyes. */
export const around = (f: Found) => {
  const [a, b] = f.five;
  return { x: f.x + f.w / 2, y: f.y + f.h / 2, side: Math.max(f.w, f.h) * 1.5, tilt: Math.atan2(b.y - a.y, b.x - a.x) };
};
