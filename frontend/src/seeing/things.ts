/**
 * What NanoDet says: a person, a phone, a cup. Of its 80 things only these are read, all others are not even looked at. No browser is needed here.
 */
export interface Thing {
  what: "person" | "phone" | "cup";
  x: number;
  y: number;
  w: number;
  h: number;
  sure: number;
}
export const THINGS = 416;
const GRIDS = [8, 16, 32], CLASSES = 80, STEPS = 8;
/** The numbers of the things in its list, and from when on they count. A bottle and a wine glass are a cup too: something to drink. */
const READ: [number, Thing["what"], number][] = [[0, "person", 0.4], [67, "phone", 0.4], [39, "cup", 0.4], [40, "cup", 0.4], [41, "cup", 0.4]];

/** `outputs`: its six lists; `scale`: pixels of its square for one pixel of the picture. Each thing once, the surest first. */
export function things(outputs: { data: Float32Array; dims: readonly number[] }[], scale: number, read = READ): Thing[] {
  const found: Thing[] = [];
  for (const cell of GRIDS) {
    const side = THINGS / cell, cells = side * side;
    const scores = outputs.find((o) => o.dims[1] === cells && o.dims[2] === CLASSES)?.data, edges = outputs.find((o) => o.dims[1] === cells && o.dims[2] === 4 * STEPS)?.data;
    if (!scores || !edges) throw new Error("This is not the network that was expected.");
    for (let i = 0; i < cells; i++)
      for (const [n, what, least] of read) {
        const sure = scores[i * CLASSES + n];
        if (sure < least) continue;
        // the distance to each of the four edges comes as eight shares: their middle, in cells
        const edge = [0, 1, 2, 3].map((e) => {
          let all = 0, sum = 0;
          for (let k = 0; k < STEPS; k++) {
            const share = Math.exp(edges[i * 4 * STEPS + e * STEPS + k]);
            all += share;
            sum += share * k;
          }
          return (sum / all) * cell;
        });
        const x = (i % side) * cell + (cell - 1) / 2, y = Math.floor(i / side) * cell + (cell - 1) / 2;
        found.push({ what, x: (x - edge[0]) / scale, y: (y - edge[1]) / scale, w: (edge[0] + edge[2]) / scale, h: (edge[1] + edge[3]) / scale, sure });
      }
  }
  const kept: Thing[] = [];
  for (const f of found.sort((a, b) => b.sure - a.sure)) {
    const same = kept.some((k) => {
      const w = Math.min(f.x + f.w, k.x + k.w) - Math.max(f.x, k.x), h = Math.min(f.y + f.h, k.y + k.h) - Math.max(f.y, k.y);
      return k.what === f.what && w > 0 && h > 0 && ((w * h) / (f.w * f.h + k.w * k.h - w * h) > 0.5 || (w * h) / Math.min(f.w * f.h, k.w * k.h) > 0.8);
    });
    if (!same) kept.push(f);
  }
  return kept;
}
