/** What the page says while a class waits at the door (school/modules/online/door.py): one friendly sentence, or nothing. It never holds the lesson up. */
export interface Door {
  lesson: "planned" | "running" | "paused" | "taken_over" | "ended";
  /** Seconds until the planned time; below zero: it should have begun. */
  begins_in: number | null;
  face: "soon" | "starting" | "ready" | "waiting" | "full" | "limit" | "none" | "over";
  /** How long "starting" still takes. */
  seconds: number;
}
export interface Words {
  key: string;
  values?: { n: number };
}

const minutes = (seconds: number) => Math.max(1, Math.ceil(seconds / 60));

/** When the lesson begins. Nothing when it runs or is over. */
export function begins(d: Door): Words | null {
  if (d.lesson !== "planned" || d.begins_in === null) return null;
  if (d.begins_in > 90 * 60) return { key: "online.begins.later" };
  return d.begins_in > 30 ? { key: "online.begins.in", values: { n: minutes(d.begins_in) } } : { key: "online.begins.now" };
}

/** How it is with his live face. Nothing when it is there, or when this lesson has none: there is nothing to wait for then. */
export function waits(d: Door): Words | null {
  if (d.lesson === "ended") return null;
  if (d.face === "starting") return d.seconds > 0 ? { key: "online.face.starting", values: { n: minutes(d.seconds) } } : { key: "online.face.soon" };
  return d.face === "waiting" || d.face === "full" || d.face === "limit" ? { key: `online.face.${d.face}` } : null;
}

/** So long until the page asks again, in seconds; 0: not any more. Every page a little apart, so that a class does not ask in one moment. */
export function asksAgain(d: Door | undefined, chance: number): number {
  if (d?.lesson === "ended") return 0;
  const often = !d || waits(d) || (d.lesson === "planned" && (d.begins_in ?? 0) < 360) ? 10 : d.lesson === "planned" ? 30 : 60;
  return often * (0.8 + 0.4 * chance);
}
