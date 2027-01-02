/**
 * From one picture of a face to another one without a second outline: every place goes its way from here to there, and the colours change over meanwhile. The way (flow) is found by
 * comparing the two pictures, coarse first and then finer (Lucas and Kanade, 1981), on so small a size that it takes a few ms. Numbers only; match.ts draws.
 */
export const FLOW = 128;

/** The mean of the neighbours up to `r` away, in both directions. */
function soft(a: Float32Array, n: number, r: number): Float32Array {
  const line = new Float32Array(n * n), out = new Float32Array(n * n), by = 1 / (2 * r + 1);
  for (const [from, to, step, next] of [[a, line, 1, n], [line, out, n, 1]] as const) for (let k = 0; k < n; k++) {
    let sum = 0;
    const at = (i: number) => from[k * next + Math.min(n - 1, Math.max(0, i)) * step];
    for (let i = -r; i <= r; i++) sum += at(i);
    for (let i = 0; i < n; i++) {
      to[k * next + i * step] = sum * by;
      sum += at(i + r + 1) - at(i - r);
    }
  }
  return out;
}
const half = (a: Float32Array, n: number) => Float32Array.from({ length: (n * n) / 4 }, (_, i) => {
  const at = 2 * (i % (n / 2)) + 2 * n * Math.floor(i / (n / 2));
  return (a[at] + a[at + 1] + a[at + n] + a[at + n + 1]) / 4;
});
function look(a: Float32Array, n: number, x: number, y: number): number {
  const u = Math.min(n - 1.001, Math.max(0, x)), v = Math.min(n - 1.001, Math.max(0, y)), i = Math.floor(u), j = Math.floor(v), p = u - i, q = v - j, at = j * n + i;
  return (a[at] * (1 - p) + a[at + 1] * p) * (1 - q) + (a[at + n] * (1 - p) + a[at + n + 1] * p) * q;
}

/** As `flow`, from pictures of half the size: a quarter of the work, for a moment in which nobody may wait. */
export const quickFlow = (from: Float32Array, to: Float32Array): Float32Array => flow(half(from, FLOW), half(to, FLOW), FLOW / 2);

/** For every place of `to`: where in `from` it was, as a way (x and y in turn) in points. Both FLOW x FLOW, light only. */
export function flow(from: Float32Array, to: Float32Array, size = FLOW): Float32Array {
  const steps: [Float32Array, Float32Array, number][] = [[from, to, size]];
  while (steps[0][2] > 16) steps.unshift([half(steps[0][0], steps[0][2]), half(steps[0][1], steps[0][2]), steps[0][2] / 2]);
  let x = new Float32Array(16 * 16), y = new Float32Array(16 * 16);
  for (const [a, b, n] of steps) {
    if (n > 16) [x, y] = [x, y].map((v) => Float32Array.from({ length: n * n }, (_, i) => 2 * look(v, n / 2, (i % n) / 2 - 0.25, Math.floor(i / n) / 2 - 0.25)));
    for (let round = n > 64 ? 2 : 0; round < 4; round++) {
      const w = Float32Array.from(a, (_, i) => look(a, n, (i % n) + x[i], Math.floor(i / n) + y[i]));
      const xx = new Float32Array(n * n), xy = xx.slice(), yy = xx.slice(), xd = xx.slice(), yd = xx.slice();
      for (let r = 1; r < n - 1; r++) for (let i = r * n + 1; i < (r + 1) * n - 1; i++) {
        const gx = (w[i + 1] - w[i - 1] + b[i + 1] - b[i - 1]) / 4, gy = (w[i + n] - w[i - n] + b[i + n] - b[i - n]) / 4, d = b[i] - w[i], by = 1 / (1 + (d / 24) ** 2); // what is only in one of them (teeth) says little
        xx[i] = by * gx * gx, xy[i] = by * gx * gy, yy[i] = by * gy * gy, xd[i] = by * gx * d, yd[i] = by * gy * d;
      }
      const [A, B, C, D, E] = [xx, xy, yy, xd, yd].map((v) => soft(soft(v, n, 2), n, 2)), sure = new Float32Array(n * n);
      for (let i = 0; i < x.length; i++) {
        const a1 = A[i] + 2, c1 = C[i] + 2, det = a1 * c1 - B[i] * B[i], most = 1.5;
        x[i] += Math.min(most, Math.max(-most, (c1 * D[i] - B[i] * E[i]) / det));
        y[i] += Math.min(most, Math.max(-most, (a1 * E[i] - B[i] * D[i]) / det));
        sure[i] = A[i] + C[i] + 0.5;
      }
      // where nothing is seen (a plain wall, a cheek) the way is that of the places around
      const all = soft(sure, n, 2), [sx, sy] = [x, y].map((v) => soft(v.map((s, i) => s * sure[i]), n, 2));
      for (let i = 0; i < x.length; i++) x[i] = sx[i] / all[i], y[i] = sy[i] / all[i];
    }
  }
  const out = new Float32Array(2 * size * size);
  for (let i = 0; i < x.length; i++) out[2 * i] = x[i], out[2 * i + 1] = y[i];
  return out;
}
