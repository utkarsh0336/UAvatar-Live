/** The clock of a lesson, worked out without a browser (clock.test.ts). */
export interface Clock {
  t: number;
  playing: boolean;
  wait: number;
  /** How quickly he goes through the lesson: 1, or 0.85 when the teacher has asked for it slower. Every sound of him plays at this speed. */
  rate?: number;
}

/** Where the lesson is now, from the last clock of the service and the time that has gone by since. */
export function clockNow(clock: Clock, since: number, length: number) {
  if (!clock.playing) return { t: clock.t, playing: false, waiting: false };
  const gone = (performance.now() - since) / 1000;
  if (gone < clock.wait) return { t: clock.t, playing: true, waiting: true };
  const t = Math.min(length, clock.t + (gone - clock.wait) * (clock.rate || 1));
  return { t, playing: t < length, waiting: false };
}

/** Is there something left to hear of a sentence, so late after its beginning? Else, after an answer or a reminder, a sentence that is over would begin once more. */
export const audible = (into: number, seconds: number): boolean => into < seconds - 0.15;
/** What a screen wants to see of his live face: large pictures on the big screen, small ones on the device of a person, none when the line is weak or nobody looks. */
export const wish = (screen: "board" | "console" | "student", mode: string, hidden: boolean): "full" | "half" | "none" => (mode !== "online" || hidden ? "none" : screen === "board" ? "full" : "half");
