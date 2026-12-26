/** The side note of an answer: on the first free line of the page, or on a clean page if none is free. When the lesson goes on, it is gone and the board is as before. */
import type { Page, Stage } from "./board.ts";
import { canWrite, timed, write, type Stroke } from "./strokes.ts";

export interface Note {
  text: string;
  strokes: Stroke[];
  /** The page had no free line: the note stands alone. */
  alone: boolean;
}

export function layNote(text: string, page: Page, t: number, stage: Stage): Note | null {
  if (!text.trim() || !canWrite(text)) return null; // it stands below the picture in any case
  const { left, right, lines_y, letter_height } = stage.text_area;
  const begun = page.strokes.filter((s) => s.start <= t).flatMap((s) => s.path.map((p) => p[1]));
  const low = begun.length ? Math.max(...begun) : 0;
  const free = lines_y.findIndex((y) => y - letter_height / 2 > low);
  const y = lines_y[free < 0 ? 0 : free], on = (height: number) => write(text, { x: left, y, height, color: "blue", used: new Map() });
  let written = on(letter_height);
  if (written.x > right) written = on((letter_height * (right - left)) / (written.x - left));
  return { text, strokes: timed(written.strokes, 0), alone: free < 0 };
}
