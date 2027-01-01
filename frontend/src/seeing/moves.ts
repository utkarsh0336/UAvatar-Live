/**
 * What a second, very small network reads from 146 of the 478 points: how far 52 small movements of a face have gone, each from 0 to 1. Three numbers are kept of them, to tell a frown
 * from a face that talks or smiles. They are movements of a moment; the name of a feeling is not among them. Only for the public call, never in a school (worker.ts).
 */
export interface Moves {
  /** The brows are lowered and the eyes narrowed. */
  frown: number;
  smile: number;
  /** The lips are open or pushed forward: in somebody who talks it changes all the time. */
  mouth: number;
}
/** The points that this network knows, in its order (MediaPipe, face_blendshapes_graph.cc). */
export const KNOWN = [
  0, 1, 4, 5, 6, 7, 8, 10, 13, 14, 17, 21, 33, 37, 39, 40, 46, 52, 53, 54, 55, 58, 61, 63, 65, 66, 67, 70, 78, 80, 81, 82, 84, 87, 88, 91, 93, 95, 103, 105, 107, 109, 127, 132, 133, 136, 144, 145, 146,
  148, 149, 150, 152, 153, 154, 155, 157, 158, 159, 160, 161, 162, 163, 168, 172, 173, 176, 178, 181, 185, 191, 195, 197, 234, 246, 249, 251, 263, 267, 269, 270, 276, 282, 283, 284, 285, 288, 291,
  293, 295, 296, 297, 300, 308, 310, 311, 312, 314, 317, 318, 321, 323, 324, 332, 334, 336, 338, 356, 361, 362, 365, 373, 374, 375, 377, 378, 379, 380, 381, 382, 384, 385, 386, 387, 388, 389, 390,
  397, 398, 400, 402, 405, 409, 415, 454, 466, 468, 469, 470, 471, 472, 473, 474, 475, 476, 477,
];
// the movements by their numbers in the list of MediaPipe, left and right
const BROWS_DOWN = [1, 2], NARROW = [19, 20], SMILE = [44, 45], OPEN = 25, ROUND = 32, LOWER_LIP = [34, 35], FORWARD = 38;

/** x and y of the points that are wanted; `points` holds x, y and depth of all of them. */
export const chosen = (points: Float32Array) => Float32Array.from({ length: KNOWN.length * 2 }, (_, i) => points[3 * KNOWN[i >> 1] + (i & 1)]);

export function moves(of: ArrayLike<number>): Moves {
  const both = ([a, b]: number[]) => (of[a] + of[b]) / 2;
  return { frown: both(BROWS_DOWN) + both(NARROW), smile: both(SMILE), mouth: of[OPEN] + of[ROUND] + of[FORWARD] + both(LOWER_LIP) };
}
