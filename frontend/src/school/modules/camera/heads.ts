import { FACES, turned, type Found } from "../../../seeing/faces.ts";
import type { Frame } from "./counting";

/**
 * Of a whole room: how many heads are turned to the front, and how many clearly aside. Only where that is allowed (school/modules/camera/attention.py). Nobody is recognised:
 * each body that was counted is cut out, nine of them stand side by side in one square, and YuNet says where a face is and where its nose points. No browser is needed here.
 * Who is seen from behind, bends over the desk or is too far away is in neither number: of them nobody knows.
 */
export const GRID = 3;
const CELL = FACES / GRID;
/** Degrees. The camera stands at the front, but not in the middle for everybody: so only a head that is turned far from it counts as aside. */
export const ASIDE = 40;

/** Where each body of one square stands in it: nine cells. `k`: pixels of the square for one pixel of the picture. */
export const cells = (bodies: Frame[]) =>
  bodies.slice(0, GRID * GRID).map((b, i) => {
    const k = Math.min((CELL - 8) / b.w, (CELL - 8) / b.h);
    return { body: b, k, x: (i % GRID) * CELL + (CELL - b.w * k) / 2, y: Math.floor(i / GRID) * CELL + 4 };
  });

/** `found`: the faces of this square. Of each cell the largest face counts, and only when it lies in the upper two thirds of its body. */
export function front(found: Found[], of: ReturnType<typeof cells>): ("front" | "aside" | undefined)[] {
  return of.map((c, i) => {
    const [x, y] = [(i % GRID) * CELL, Math.floor(i / GRID) * CELL];
    const face = found.find((f) => f.x + f.w / 2 > x && f.x + f.w / 2 < x + CELL && f.y + f.h / 2 > y && f.y + f.h / 2 < c.y + c.body.h * c.k * 0.7 && f.h > 14);
    return face && (Math.abs(turned(face.five).side) > ASIDE ? "aside" : "front");
  });
}
