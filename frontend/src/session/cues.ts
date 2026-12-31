/**
 * What the face reacts to while the caller speaks: made by the session (its own ear in the page, and the words the server understood), used by the face (visit/AlivePicture.tsx).
 * A cue says what happened and nothing more; what the face does with it is decided there.
 */
export type Mood = "neutral" | "glad" | "serious";

export type Cue =
  | { type: "speech" } //  the caller has begun to speak, or goes on after a pause
  | { type: "pause"; spokeS: number } // the caller is quiet for a moment (about a quarter of a second) after speaking for so long: here a listener nods
  | { type: "loud"; level: number } // five times a second while the caller speaks: 0.5 is how he usually speaks, 1 is 12 dB louder, 0 is 12 dB softer
  | { type: "mood"; mood: Mood; keeps?: boolean }; // what the words were about, as soon as the server knows it; keeps: the live face begins to speak with that face too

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
