/**
 * What the device of a student says about its own student: one word, and nothing else. No browser is needed here, so attention.test.ts can try it with its own clock.
 * The first word goes out before the camera opens: with it the service asks for every yes. A no closes the camera at once, and so do 12 seconds without an answer.
 */
export type Word = "lesson" | "down" | "away" | "gone" | "phone" | "unknown";

/** From the signs of src/seeing to the one word. Whoever looks at the lesson looks at the lesson, also with a phone in the hand; looking down is its own word, because it may be writing. */
export function word(signs: { name: string }[]): Word {
  const has = (name: string) => signs.some((s) => s.name === name);
  if (has("gone")) return "gone";
  if (has("phone") && (has("away") || has("down") || !has("screen"))) return "phone";
  return has("away") ? "away" : has("down") ? "down" : has("screen") ? "lesson" : "unknown";
}

export const EVERY = 5_000; // the service forgets a device after 20 seconds
export const SOON = 1_000; // a new word goes out sooner, but not more often than this
export const PATIENCE = 12_000; // as the camera of the room (run.ts)

export interface Ways {
  now(): number;
  say(word: Word): Promise<unknown>;
  /** Called once. `why`: a code of this page, what the service said, or nothing: the student switched it off. */
  over(why?: unknown): void;
}

export function telling(ways: Ways) {
  let over = false, now: Word = "unknown", told: Word | undefined, sent = -1e9, heard = ways.now(), waiting = false;
  const finish = (why?: unknown) => {
    if (over) return;
    over = true;
    ways.over(why);
  };
  const send = async () => {
    const at = ways.now(), what = now;
    [sent, told, waiting] = [at, what, true];
    try {
      await ways.say(what);
      heard = Math.max(heard, at);
    } catch (e) {
      const status = (e as { status?: number } | undefined)?.status ?? 0;
      if (status >= 400 && status < 500) finish(e); // no line, or a service that is ill, is no answer: PATIENCE runs on
      else told = undefined;
    } finally {
      waiting = false;
    }
  };
  return {
    is: (what: Word) => void (now = what),
    /** Called by a clock, a few times a second. */
    tick() {
      if (over) return;
      const at = ways.now();
      if (at - heard >= PATIENCE) return finish("camera_silent");
      if (!waiting && (at - sent >= EVERY || (now !== told && at - sent >= SOON))) void send();
    },
    finish,
  };
}

// --- the second AI helper of a class ------------------------------------------------------------------------------------------------------------------------------------

/** What is really on in this lesson now (school/modules/camera/attention.py, `How`). */
export interface How {
  live: boolean;
  camera: boolean;
  room: boolean;
  own: boolean;
  student: boolean;
  may: boolean;
  why: string;
  front: number | null;
  notes: { name: string }[];
}
export type Helping = "own" | "devices" | "room" | "counts" | "off" | "quiet" | "line";

/** What the helper really does now, the most important first. Nothing is ever claimed that is not on. `here`: the camera of this device is on. */
export function helping(how: How | undefined, here: boolean): Helping[] {
  if (!how) return ["line"];
  const does: Helping[] = [];
  if (how.student ? here && how.may : how.own) does.push(how.student ? "own" : "devices");
  if (how.room) does.push("room");
  else if (how.camera) does.push("counts");
  return does.length ? does : [how.live ? "off" : "quiet"];
}

/** The helper is never the one who teaches: when the AI teacher has this name, the other one comes. */
export const helper = (teacher: string): "sofia" | "mira" => (/sofia|sophia|iris|סופיה|סופיא|صوفيا/i.test(teacher) ? "mira" : "sofia");
