/**
 * The line of this device, watched on every page (PDF A5), and the sending of what was kept (PDF A4). One for the whole tab; the sign in the header starts it.
 *
 *   const line = useLine();            line.mode: "online", "weak" or "offline"; line.waiting: what still waits on this device for this person
 *   await keep(me, { to: "box", question: "box-1", answer: { choice: 2 }, session_id });   kept at once, sent when the line is there
 */
import { useSyncExternalStore } from "react";
import { call, Refused } from "../../kit/api";
import { kept, lasting } from "./kept";
import { sendAll, uuid7, type Kept, type Round, type Taken } from "./outbox";
import { Hold, judge, measure, type Mode, type Probe } from "./watch";

export interface Line {
  mode: Mode;
  /** when this mode began, Date.now() */
  since: number;
  /** the middle there-and-back, in ms */
  ms?: number;
  /** share of the last probes lost, 0 to 1 */
  loss: number;
  kbps?: number;
  /** pieces of the person signed in that still wait on this device */
  waiting: number;
  /** pieces the service refused: they stay, so that the person sees why */
  refused: number;
  /** pieces of other people who were signed in on this device: they wait until they sign in again */
  others: number;
  sending: boolean;
  /** when a round last reached the service, Date.now() */
  last?: number;
  /** the service wants a new sign-in before it takes them */
  signIn: boolean;
  /** practice only: this tab acts as if the line were cut or slow */
  practice: "" | "cut" | "slow";
  /** false: this browser keeps nothing when the tab closes */
  lasting: boolean;
}

let state: Line = { mode: "online", since: Date.now(), loss: 0, waiting: 0, refused: 0, others: 0, sending: false, signIn: false, practice: "", lasting };
const listeners = new Set<() => void>();
const set = (more: Partial<Line>) => {
  state = { ...state, ...more };
  listeners.forEach((l) => l());
};
export const useLine = () => useSyncExternalStore((l) => (listeners.add(l), () => listeners.delete(l)), () => state);

const probes: Probe[] = [], hold = new Hold("online");
const channel = typeof BroadcastChannel === "undefined" ? undefined : new BroadcastChannel("uav-school-box");
let who: { uid: string; roles: string[] } | undefined, started = false, count = 0;

/** The name of this browser for the log of the rounds: made once, kept. */
export function device(): string {
  const KEY = "uav-school-device";
  try {
    let name = localStorage.getItem(KEY);
    if (!name) localStorage.setItem(KEY, (name = `d-${uuid7().slice(-12)}`));
    return name;
  } catch {
    return "d-no-storage";
  }
}

/** Begins to watch the line, once for the tab. `me`: whose kept pieces are sent; without it nothing is sent. */
export function start(me?: { uid: string; roles: string[] }) {
  if (me && me.uid !== who?.uid) {
    who = me;
    void recount().then(flush);
  }
  if (started) return;
  started = true;
  window.addEventListener("online", () => void probe());
  window.addEventListener("offline", () => void probe());
  document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && void probe());
  channel?.addEventListener("message", () => void recount());
  void recount();
  const loop = () => setTimeout(() => void probe().finally(loop), state.mode === "online" && probes.at(-1)?.ok !== false ? 2500 : 1000);
  void probe().finally(loop);
}

async function probe() {
  const size = ++count % 4 === 1 ? 24_000 : 0, began = performance.now();
  let ok = false;
  try {
    if (state.practice === "cut") throw new Error("practice: the line is cut");
    if (state.practice === "slow") await new Promise((later) => setTimeout(later, 900));
    const answer = await fetch(`/school-api/box/ping?size=${size}`, { cache: "no-store", signal: AbortSignal.timeout(2500) });
    ok = answer.ok && typeof (await answer.json()).at === "string"; // the body too: the speed counts it, and a proxy without our service has none
  } catch {
    ok = false;
  }
  const ms = performance.now() - began;
  probes.push({ ok, ms, kbps: ok && size ? Math.round((size * 8) / ms) : undefined });
  if (probes.length > 20) probes.shift();
  const was = hold.shown, changed = hold.see(judge(probes, navigator.onLine), Date.now());
  set({ ...measure(probes), ...(changed && { mode: hold.shown, since: Date.now() }) });
  if (changed && who?.roles.some((r) => r === "teacher" || r === "school_admin")) {
    const { ms: rtt, loss, kbps } = measure(probes);
    void keep(who, { to: "line", answer: { was, mode: hold.shown, rtt_ms: rtt ?? null, loss, kbps: kbps ?? null } });
  }
  if (state.mode !== "offline" && state.waiting && !state.sending) void flush();
}

const post = (round: Round) => call<Taken>("POST", "/box/answers", round);

/** Sends what waits, if the line lets it. Two tabs never send at the same time; if they did, the service would still keep each piece once. */
export async function flush(): Promise<void> {
  const me = who;
  if (!me || state.sending || state.mode === "offline" || state.practice === "cut") return;
  const run = async () => {
    set({ sending: true });
    try {
      const done = await sendAll(kept, post, me.uid, device(), state.mode, (e) => e instanceof Refused && e.status === 422);
      set({ signIn: done.failed instanceof Refused && done.failed.status === 401, ...(done.sent > 0 && { last: Date.now() }) });
    } finally {
      set({ sending: false });
      await recount();
      channel?.postMessage("changed");
    }
  };
  if (navigator.locks) await navigator.locks.request("uav-school-box", { ifAvailable: true }, async (lock) => void (lock && (await run())));
  else await run();
}

async function recount() {
  const all = await kept.all().catch(() => [] as Kept[]);
  const mine = all.filter((k) => k.by === who?.uid);
  set({ waiting: mine.filter((k) => !k.refused).length, refused: mine.filter((k) => k.refused).length, others: all.length - mine.length });
}

/** Keeps one piece at once on this device and sends it when the line lets it. For other modules through offers.tsx. */
export async function keep(me: { uid: string }, piece: { to: string; question?: string; answer: Record<string, unknown>; session_id?: string | null }): Promise<Kept> {
  const made: Kept = { id: uuid7(), to: piece.to, by: me.uid, session_id: piece.session_id ?? null, question: piece.question ?? "", answer: piece.answer, made_at: new Date().toISOString() };
  await kept.put(made);
  await recount();
  channel?.postMessage("changed");
  void flush();
  return made;
}

/** What this person kept on this device and is not yet in the school, or was refused. */
export async function mine(uid: string, to = "box"): Promise<Kept[]> {
  return (await kept.all()).filter((k) => k.by === uid && k.to === to);
}

/** The person lets a refused piece go. */
export async function forget(id: string) {
  await kept.drop([id]);
  await recount();
  channel?.postMessage("changed");
}

/** Practice only: this tab acts as if the line were cut or slow; "" brings it back. */
export function practise(what: Line["practice"]) {
  set({ practice: what });
  void probe();
}
