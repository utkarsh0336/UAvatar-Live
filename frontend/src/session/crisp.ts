/**
 * A look at a picture between its points that keeps the fine detail (Catmull and Rom, 1974, with nine looks of the graphics card). The card's own look (linear, and between two sizes
 * of the picture) took half of it away: the face of a call was softer than its photo. For both faces, the still one (visit/facePainter.ts) and the live one (match.ts).
 */
export const CRISP = `
vec3 look(sampler2D from, vec2 uv) {
  vec2 size = vec2(textureSize(from, 0)), p = uv * size, m = floor(p - .5) + .5, f = p - m;
  vec2 one = f * (-.5 + f * (1. - .5 * f)), three = f * (.5 + f * (2. - 1.5 * f)), four = f * f * (-.5 + .5 * f), mid = 1. - one - four;
  vec2 a = (m - 1.) / size, b = (m + three / mid) / size, c = (m + 2.) / size;
  vec3 sum = (textureLod(from, a, 0.).rgb * one.x + textureLod(from, vec2(b.x, a.y), 0.).rgb * mid.x + textureLod(from, vec2(c.x, a.y), 0.).rgb * four.x) * one.y;
  sum += (textureLod(from, vec2(a.x, b.y), 0.).rgb * one.x + textureLod(from, b, 0.).rgb * mid.x + textureLod(from, vec2(c.x, b.y), 0.).rgb * four.x) * mid.y;
  sum += (textureLod(from, vec2(a.x, c.y), 0.).rgb * one.x + textureLod(from, vec2(b.x, c.y), 0.).rgb * mid.x + textureLod(from, c, 0.).rgb * four.x) * four.y;
  return clamp(sum, 0., 1.);
}
vec3 crisp(sampler2D from, vec2 uv, vec2 spread) {
  if (spread.x == 0.) return look(from, uv);
  return (look(from, uv + spread) + look(from, uv - spread) + look(from, uv + spread * vec2(1., -1.)) + look(from, uv - spread * vec2(1., -1.))) / 4.;
}`;

/** Fewer points on the screen (`shown`) than in the picture (`has`): the mean of four looks, so far apart, leaves no point out, and nothing glitters when he moves. With 0.3 of a point of
 *  the screen it is as sharp as the page shows the photo itself (measured with verify-seams.mjs; less is harder). */
export const spread = (shown: number, has: number): number[] => [shown < has ? 0.3 / shown : 0];

