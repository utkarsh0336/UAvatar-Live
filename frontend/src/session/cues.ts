/**
 * What the face reacts to while the caller speaks: made by the session (its own ear in the page, and the words the server understood), used by the face (visit/AlivePicture.tsx).
 * A cue says what happened and nothing more; what the face does with it is decided there.
 */
export type Mood = "neutral" | "glad" | "serious";

export type Cue =
  | { type: "speech" } //  the caller has begun to speak, or goes on after a pause
  | { type: "pause"; spokeS: number } // the caller is quiet for a moment (about a quarter of a second) after speaking for so long: here a listener nods
  | { type: "loud"; level: number } // now and then while the caller speaks: how loud, 0 to 1
  | { type: "mood"; mood: Mood }; // what the words were about, as soon as the server knows it

export class Cues {
  private takers = new Set<(cue: Cue) => void>();
  on(take: (cue: Cue) => void): () => void {
    this.takers.add(take);
    return () => void this.takers.delete(take);
  }
  give(cue: Cue): void {
    this.takers.forEach((take) => take(cue));
  }
}
