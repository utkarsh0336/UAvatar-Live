import { useEffect, useState } from "react";
import { call } from "../../kit/api";

/** What the human teacher writes while the board is the teacher's (school/modules/classroom/helps.py): lines, and strokes of a pen in a field of 1600 x 900. */
export interface Written {
  lines: string[];
  strokes: string[];
  on: boolean;
}

/** The teacher's own board on the big screen and on the devices of the class. `turn`: something new was written. Nothing is written yet: nothing is shown, and the sign says who leads. */
export function OwnBoard({ session, turn, label }: { session: string; turn: number; label: string }) {
  const [board, setBoard] = useState<Written | null>(null);
  useEffect(() => {
    let here = true;
    call<Written>("GET", `/classroom/sessions/${session}/board`).then((b) => here && setBoard(b), () => undefined);
    return () => void (here = false);
  }, [session, turn]);
  if (!board?.on || (!board.lines.length && !board.strokes.length)) return null;
  return (
    <div className="cl-own" role="img" aria-label={`${label}: ${board.lines.join(", ")}`}>
      <div className="cl-own__lines" dir="ltr">{board.lines.map((l, i) => <span key={i} dir="auto" data-last={i === board.lines.length - 1 || undefined}>{l}</span>)}</div>
      <svg viewBox="0 0 1600 900" preserveAspectRatio="none" aria-hidden="true">{board.strokes.map((d, i) => <path key={i} d={d} vectorEffect="non-scaling-stroke" />)}</svg>
    </div>
  );
}
