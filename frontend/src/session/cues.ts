/**
 * What the face reacts to while the caller speaks: made by the session (its own ear in the page, and the words the server understood), used by the face (visit/AlivePicture.tsx).
 * A cue says what happened and nothing more; what the face does with it is decided there.
 */
import type { ReactionMessage } from "./reactions";

export type Mood = "neutral" | "glad" | "serious";

export type Cue =
  | { type: "onset"; ago: number } // the first loud sound after silence, so many samples (16 kHz) ago: a voice or not, that is not known yet
  | { type: "calm" } // no voice came of it
  | { type: "speech" } //  the caller has begun to speak, or goes on after a pause
  | { type: "pause"; spokeS: number } // the caller is quiet for a moment (about a quarter of a second) after speaking for so long: here a listener nods
  | { type: "loud"; level: number } // five times a second while the caller speaks: 0.5 is how he usually speaks, 1 is 12 dB louder, 0 is 12 dB softer
  | { type: "reacts" } // from now on the server chooses reactions from the words: the face guesses less by itself (docs/REACTIONS.md, off unless UAV_REACTIONS=1)
  | { type: "listens" } // from now on he listens while the caller speaks (docs/STRICT_INTERACTION.md, off unless UAV_INTERACTION): the first sound is answered, and the words may change their meaning
  | { type: "off"; line: number; from: number } // the words were corrected: what was shown to this clause of the line and to later ones goes softly
  | { type: "over" } // nothing of the caller's words counts any more: mute, the end of the line without an answer
  | { type: "stopped" } // the caller has interrupted him: he listens at once
  | { type: "reaction"; what: ReactionMessage } // now is the moment for it
  | { type: "cut"; turn: number } // this turn was cancelled: what is still held of it ends
  | { type: "mood"; mood: Mood; keeps?: boolean }; // what the words were about, as soon as the server knows it; keeps: the live face begins to speak with that face too

export class Cues {
  private takers = new Set<(cue: Cue) => void>();
  /** Also for a face that comes in the middle of the call. */
  reacts = false;
  listens = false;
  /** A face tells what it has just drawn for the first time: "attentive", or line/clause/reaction (session/times.ts). */
  seen: ((what: string) => void) | null = null;
  /** A face has drawn a picture. */
  drew: (() => void) | null = null;
  /** The page's own resting picture, just drawn: into it the lips go over when he is interrupted (liveAvatar.ts). */
  under: ((picture: HTMLCanvasElement) => void) | null = null;
  on(take: (cue: Cue) => void): () => void {
    this.takers.add(take);
    return () => void this.takers.delete(take);
  }
  give(cue: Cue): void {
    if (cue.type === "reacts") this.reacts = true;
    if (cue.type === "listens") this.listens = true;
    this.takers.forEach((take) => take(cue));
  }
}
