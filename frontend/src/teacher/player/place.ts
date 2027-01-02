/**
 * Where a lesson goes on after a question (docs/STRICT_INTERACTION.md, only with the part "stop"): at the exact place of speech and board. The words that were cut are said again from where
 * they begin, never from the middle of a word. What is on the board stays: his hand waits at the stroke where it stopped, until he has said again what he said before, and writes on from there.
 */
export interface Sentence {
  at: number;
  seconds: number;
}

/** Said so little of it or so little is left: no group of words is worth a second time. */
const LITTLE = 0.12, NEARLY = 0.25;
/** After an answer he takes up a little more than the last words. */
const MORE = 1;

export class Place {
  /** Up to this second of the lesson the board is written already. 0: speech and board are at the same second. */
  board = 0;
  private said = -1; // from here he went on the last time

  /** The second whose board, hand and place in the room are shown while his voice is at `t`. */
  shows(t: number): number {
    if (t > this.board) this.board = 0; // not at the same second: there he stands still and answers
    return Math.max(t, this.board);
  }

  stops(t: number) {
    this.board = this.shows(t);
  }

  /** A button sends him to another place: there is nothing to go on with. */
  forget() {
    this.board = 0;
    this.said = -1;
  }

  /**
   * The second from which he speaks. `sentence`: the one that was cut, null between two of them. `starts`: seconds inside it at which a group of words begins. `how`: "here" after an "okay",
   * "again" after an answer.
   */
  goesOn(t: number, how: "here" | "again", sentence: Sentence | null, starts: readonly number[]): number {
    const into = sentence ? t - sentence.at : 0;
    if (!sentence || into < LITTLE || sentence.seconds - into < NEARLY) return t;
    const last = (upto: number) => Math.max(0, ...starts.filter((s) => s <= upto));
    let from = sentence.at + last(into - (how === "again" ? MORE : 0));
    // Stopped again before he had said anything new: from the same words, not further and further back.
    if (this.said >= sentence.at && this.said <= t && from < this.said && t < this.said + MORE + LITTLE) from = this.said;
    this.said = from;
    return from;
  }
}

/** Where the groups of words of a sentence begin: after each short silence in its sound. */
export function groups(sound: Float32Array, rate: number): number[] {
  const step = Math.round(rate / 100), loud: number[] = [];
  for (let i = 0; i + step <= sound.length; i += step) {
    let sum = 0;
    for (let k = i; k < i + step; k++) sum += sound[k] * sound[k];
    loud.push(Math.sqrt(sum / step));
  }
  const quiet = 0.06 * ([...loud].sort((a, b) => a - b)[Math.floor(loud.length * 0.95)] ?? 0), out = [0];
  let silent = 0;
  loud.forEach((x, i) => {
    if (x > quiet && silent >= 7 && i > silent) out.push(Math.max(0, i / 100 - 0.03));
    silent = x > quiet ? 0 : silent + 1;
  });
  return out;
}
