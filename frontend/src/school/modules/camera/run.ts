import { settled, type Counted, type Numbers } from "./counting.ts";

/**
 * One count of a class, from the click to the closed camera. Everything outside comes in as `ways`, so run.test.ts can try it without a camera, a service or a clock.
 *
 * The models are loaded first, then the service is asked, then the camera is opened. From the answer of the service on, a sign of life goes out every 4 seconds, whether anything
 * is counted or not: with it the service asks for every yes and for the lesson again. A no closes the camera at once, and so do 12 seconds after the last sign of life that was answered
 * (two without an answer). The service keeps the sign on the big screen for 30 seconds: so the camera is never open longer than the sign stands there.
 * Only time in which this page was awake counts as waiting: when the computer stood still or its lid was closed, nobody was silent. It asks at once then, and because the sign may be
 * gone from the big screen meanwhile, no picture is taken until the service has said yes again.
 * Nothing is waited for without an end: loading may take 20 seconds, one count 10. Only the question of the browser "may this page use the camera?" waits for a person.
 */
export interface Lesson {
  id: string;
  title: string;
}
export interface Run {
  run: string;
  lesson: Lesson;
  /** The heads that are turned to the front may be counted too. Said anew with every sign of life. */
  front?: boolean;
}
export type { Numbers };
export interface Now {
  step: "loading" | "opening" | "on";
  lesson?: Lesson;
  seen?: Numbers;
}
interface Picture {
  close(): void;
}
/** An open camera. `close` stops every track of it. */
export interface Eye<P extends Picture> {
  picture(): Promise<P>;
  close(): void;
}
/** Why it ended: a code of this page (its text is `problem.<code>`), or what the service said. */
export type Why = undefined | "stopped" | `camera_${string}` | { status: number; problem: { code: string } };
export interface Ways<P extends Picture> {
  now(): number;
  load(): Promise<void>;
  begin(): Promise<Run>;
  life(run: string, seen?: Numbers): Promise<Run>;
  /** `opened`: a camera was open. The log of the school does not say that it counted when none was. */
  end(run: string, opened: boolean): void;
  camera(): Promise<Eye<P>>;
  count(picture: P, front: boolean): Promise<Counted>;
  tell(now: Now): void;
  over(why: Why): void;
}

export const BEAT = 4_000; // a sign of life at least this often
export const SOON = 2_000; // new numbers go out sooner, but not more often than this
export const PATIENCE = 12_000; // so long the camera stays open after the last sign of life that was answered
export const FRESH = 10_000; // older numbers do not go out any more
export const LOADING = 20_000; // the two models
export const ASKING = 15_000; // the yes of the service
export const ONE = 10_000; // one picture and its count
const STOOD = 1_000; // of a longer pause between two ticks only so much counts: this page stood still, not the service

/** For the practice picture, which has no clock of its own: whoever does not answer in time has failed. */
export function within<T>(work: Promise<T>, ms: number, code: string): Promise<T> {
  let clock: ReturnType<typeof setTimeout>;
  return Promise.race([work, new Promise<never>((_, failed) => (clock = setTimeout(() => failed({ status: 400, problem: { code } }), ms)))]).finally(() => clearTimeout(clock));
}

const said = (e: unknown): Exclude<Why, string | undefined> | undefined => (e && typeof e === "object" && "problem" in e && "status" in e ? (e as Exclude<Why, string | undefined>) : undefined);

export function counting<P extends Picture>(ways: Ways<P>) {
  let over = false, run = "", front = false, lesson: Lesson | undefined, eye: Eye<P> | undefined;
  let last = ways.now(), awake = 0; // how long this page was awake
  let heard = 0, yes = 0, sent = 0, waiting = 0, newest: { seen: Numbers; at: number } | undefined, told: Numbers | undefined;
  let rest: { until: number; done: () => void } | undefined;
  let limit: { at: number; why: Why } | undefined;
  /** What runs now must be through in `ms`; without a number: nothing is waited for. */
  const until = (ms = 0, why?: Why) => void (limit = ms ? { at: awake + ms, why } : undefined);
  /** The last yes is so old that the sign may be gone from the big screen. */
  const old = () => ways.now() - yes >= PATIENCE;

  const finish = (why?: Why) => {
    if (over) return;
    over = true;
    eye?.close(); // first the camera, then the words
    if (run) ways.end(run, !!eye);
    ways.over(why);
  };

  const life = async () => {
    const at = ways.now(), asked = awake, seen = newest && at - newest.at < FRESH ? newest.seen : undefined;
    sent = at;
    waiting++;
    if (seen) told = seen;
    try {
      const answer = await ways.life(run, seen);
      lesson = answer.lesson;
      front = !!answer.front;
      heard = Math.max(heard, asked); // the moment it was sent: the service has heard it then or later
      yes = Math.max(yes, at);
    } catch (e) {
      const no = said(e);
      if (no && no.status >= 400 && no.status < 500) finish(no);
      // no line, or a service that is ill: that is no answer, and PATIENCE runs on
    } finally {
      waiting--;
    }
  };

  /** Called by a clock, several times a second. */
  const tick = () => {
    if (over) return;
    const now = ways.now();
    awake += Math.min(now - last, STOOD);
    last = now;
    if (rest && now >= rest.until) {
      const { done } = rest;
      rest = undefined;
      done();
    }
    if (limit && awake >= limit.at) return finish(limit.why);
    if (!run) return;
    if (awake - heard >= PATIENCE) return finish("camera_silent");
    const news = !!newest && (newest.seen.people !== told?.people || newest.seen.hands !== told?.hands || newest.seen.front !== told?.front || newest.seen.aside !== told?.aside);
    if (now - sent >= BEAT || (news && !waiting && now - sent >= SOON)) void life();
  };

  const work = async () => {
    ways.tell({ step: "loading", lesson });
    until(LOADING, "camera_loading");
    await ways.load();
    if (over) return;
    until(ASKING, "camera_silent");
    const begun = await ways.begin();
    if (over) return ways.end(begun.run, false);
    until();
    ({ run, lesson } = begun);
    front = !!begun.front;
    heard = awake;
    yes = sent = ways.now();
    ways.tell({ step: "opening", lesson });
    const opened = await ways.camera();
    if (over) return opened.close();
    eye = opened;
    const few: Numbers[] = [];
    while (!over) {
      if (old()) {
        await new Promise<void>((done) => (rest = { until: ways.now() + 250, done }));
        continue;
      }
      until(ONE, newest ? "camera_stuck" : "camera_loading");
      const began = ways.now(), picture = await eye.picture();
      if (over) return picture.close();
      const counted = await ways.count(picture, front); // the picture is gone after this
      if (over) return;
      until();
      if (old()) continue; // a picture from before the sleep
      few.push({ people: counted.people, hands: counted.hands, ...(front && counted.front !== undefined && { front: counted.front, aside: counted.aside }) });
      if (few.length > 3) few.shift();
      newest = { seen: settled(few), at: ways.now() };
      ways.tell({ step: "on", lesson, seen: newest.seen });
      await new Promise<void>((done) => (rest = { until: Math.max(ways.now(), began + 1000), done }));
    }
  };
  work().catch((e) => finish(said(e) ?? "camera_counting"));
  return { tick, finish };
}
