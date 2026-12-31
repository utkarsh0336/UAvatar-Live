import { useState } from "react";
import { Btn, Sheet } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Said, type Script } from "../classroom/offers";
import { Blocks, Chalk } from "./parts";

/** A sentence of the AI teacher, and what stood on the board with it. */
export interface Line {
  say: string;
  write: string;
}
/** The words of a lesson, to the sentence number `most`. */
export const linesOf = (script: Script, most = script.steps.length): Line[] => script.steps.slice(0, most).map((s) => ({ say: s.say, write: s.parts.map((p) => p.write).join("").replace(/\s+/g, " ").trim() })).filter((l) => l.say);
/** What stands on the board, each line once. */
export const boardOf = (lines: Line[]) => [...new Set(lines.map((l) => l.write).filter(Boolean))];

/** A piece of the lesson: one line of the board and what he says about it. What he says before he writes for the first time is a piece without a line. */
export interface Piece {
  write: string;
  says: string[];
}
export function piecesOf(lines: Line[]): Piece[] {
  const all: Piece[] = [];
  for (const l of lines) {
    if (l.write || !all.length) all.push({ write: l.write, says: [l.say] });
    else all[all.length - 1].says.push(l.say);
  }
  return all;
}

/** Canvas "StSteps": one piece of the lesson at a time, as slowly as the student likes. `say`: the voice of this device, where it has one. */
export function Walk({ pieces, first = 0, say, end, onEnd }: { pieces: Piece[]; first?: number; say?: (text: string) => void; end: string; onEnd: () => void }) {
  const { t } = useTexts();
  const [at, setAt] = useState(Math.min(first, pieces.length - 1)), last = at >= pieces.length - 1, piece = pieces[at];
  return (
    <div className="st-walk">
      <Blocks n={pieces.length} done={at + 1} label={t("st.walk.at", { at: at + 1, of: pieces.length })} />
      <div className="st-walk__piece" aria-live="polite">
        {piece.write && <Chalk text={piece.write} gold={last} />}
        {piece.says.map((s, i) => <p key={i} dir="auto"><Said text={s} /></p>)}
      </div>
      <div className="st-walk__foot">
        {at > 0 && <Btn round onClick={() => setAt(at - 1)}>{t("st.walk.before")}</Btn>}
        {say && <Btn round icon="sound" onClick={() => say(piece.says.join(" "))}>{t("st.walk.hear")}</Btn>}
        {last ? <Btn kind="primary" icon="check" round onClick={onEnd}>{end}</Btn> : <Btn kind="primary" round onClick={() => setAt(at + 1)}>{t("st.walk.next")}</Btn>}
      </div>
    </div>
  );
}

/** Canvas "StText": the whole lesson so far in writing. */
export const InWriting = ({ pieces }: { pieces: Piece[] }) => (
  <ol className="st-writing">
    {pieces.map((p, i) => <li key={i}>{p.write && <Chalk text={p.write} />}{p.says.map((s, k) => <p key={k} dir="auto"><Said text={s} /></p>)}</li>)}
  </ol>
);

/** A lesson to read again, over the page. */
export function Reading({ title, sub, lines, onClose }: { title: string; sub?: string; lines: Line[]; onClose: () => void }) {
  const { t } = useTexts();
  return <Sheet title={title} sub={sub} width={620} onClose={onClose}><Walk pieces={piecesOf(lines)} end={t("st.walk.got")} onEnd={onClose} /></Sheet>;
}
