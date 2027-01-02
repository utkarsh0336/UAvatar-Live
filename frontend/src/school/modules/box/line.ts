/**
 * The line of this device, watched on every page (PDF A5), and the sending of what was kept (PDF A4). One for the whole tab; the sign in the header starts it.
 *
 *   const line = useLine();            line.mode: "online", "weak" or "offline"; line.waiting: what still waits on this device for this person
 *   await keep(me, { to: "box", question: "box-1", answer: { choice: 2 }, session_id });   kept at once, sent when the line is there
 *
 * Every page that is open tells the service every few seconds that it is there and what still waits on its device (say). A page that goes silent has no line: the
 * teacher then reads that it is away since when, not that everything is saved.
 */
import { useSyncExternalStore } from "react";
import { call, Refused, standIn } from "../../kit/api";
import { MINE } from "../../kit/leave";
import { isLasting, kept, keys, seal } from "./kept";
import { belongsTo, wipe } from "./lesson";
import { isDue, sendAll, uuid7, type Kept, type Outcome, type Round, type Taken } from "./outbox";
import { add, Hold, judge, LIMITS, measure, Pause, practised, PRACTISED, type Mode, type Practice, type Probe } from "./watch";

export interface Line {
  mode: Mode;
  /** when this mode began, Date.now() */
  since: number;
  /** something was lost just now, and the sign has not changed yet */
  checking: boolean;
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
  /** so many answers of this person had waited here and have arrived now, and when: it stays on the page until the next one has to wait. old: read again after a reload */
  arrived?: { n: number; at: number; old?: boolean };
  /** the service wants a new sign-in before it takes them */
  signIn: boolean;
  /** practice only: the pages of this person in this browser act as if the line were cut or slow. The line itself is there. */
  practice: Practice;
  /** when the practice ends by itself, Date.now() */
  until: number;
  /** false: this browser keeps nothing when the tab closes */
  lasting: boolean;
}

let state: Line = { mode: "online", since: Date.now(), checking: false, loss: 0, waiting: 0, refused: 0, others: 0, sending: false, signIn: false, practice: "", until: 0, lasting: isLasting() };
const listeners = new Set<() => void>();
const set = (more: Partial<Line>) => {
  if (Object.entries(more).every(([k, v]) => state[k as keyof Line] === v)) return;
  state = { ...state, ...more };
  listeners.forEach((l) => l());
};
export const useLine = () => useSyncExternalStore((l) => (listeners.add(l), () => listeners.delete(l)), () => state);

export interface Who {
  uid: string;
  roles: string[];
}
const BEAT = 7000; // a page speaks at least so often; the service waits 20 seconds before it calls a device away
const probes: Probe[] = [], pause = new Pause();
const channel = typeof BroadcastChannel === "undefined" ? undefined : new BroadcastChannel("uav-school-box");
let hold = new Hold("online"), who: Who | undefined, started = false, probing = false, settled = false, count = 0, probed = 0, spoke = 0, next = Infinity, shut = 0, bye = false; // next: when the first piece may be sent; bye: this person signs out
let standsFor = ""; // the practice stand-in that had this page open (only on a PC)
const isStaff = () => !!who?.roles.some((r) => r === "teacher" || r === "school_admin");
const speaks = () => !!who?.roles.some((r) => r !== "platform_admin");
/** False in the moment when the next stand-in of the practice has been chosen and this page is still that of the one before: it says nothing then, and sends no answer in the wrong name. */
const sameOne = () => standIn.get() === standsFor;

/** The browser's small memory for all pages; without it, this page's own. */
const own = new Map<string, string>();
const memory = {
  get(key: string) {
    try {
      return localStorage.getItem(key) ?? own.get(key) ?? null;
    } catch {
      return own.get(key) ?? null;
    }
  },
  set(key: string, value: string | null) {
    if (value === null) own.delete(key);
    else own.set(key, value);
    try {
      if (value === null) localStorage.removeItem(key);
      else (localStorage.setItem(key, value), own.delete(key));
    } catch {
      // then it holds for this page
    }
  },
};
/** The small memory of this tab: it survives a reload, not a closed tab, and goes at the sign-out. */
const tab = {
  get(key: string) {
    try {
      return sessionStorage.getItem(MINE + key);
    } catch {
      return null;
    }
  },
  set(key: string, value: string | null) {
    try {
      if (value === null) sessionStorage.removeItem(MINE + key);
      else sessionStorage.setItem(MINE + key, value);
    } catch {
      // then a reload forgets it
    }
  },
};
const PRACTICE = (uid: string) => `uav-school-box-practice-${uid}`, SHOWN = (uid: string) => `uav-school-box-line-${uid}`;

/** The name of this browser for the log of the rounds: made once, kept. */
export function device(): string {
  const KEY = "uav-school-device";
  let name = memory.get(KEY);
  if (!name) memory.set(KEY, (name = `d-${uuid7().slice(-12)}`));
  return name;
}

let sealedFor = "", triedAt = 0;
/** Sees to it that what waits here is sealed for this person (seal.ts). Asked with every beat of a line that is there, at most once in half a minute until it has worked. */
async function sealFor(uid: string) {
  if (sealedFor === uid || Date.now() - triedAt < 30_000) return;
  triedAt = Date.now();
  if (await seal(uid)) sealedFor = uid;
}

/** One after the other, also between the pages of this browser. */
const alone = (name: string, work: () => Promise<void>) => (navigator.locks ? navigator.locks.request(name, work) : work());

/** The practice stand-in for whom the service said that it is this person (kept by kit/App.tsx). Not simply the one chosen now: a page without the sign of the line, as a form
 * to print, comes here only when the next page is shown, and the next stand-in may have been chosen by then. */
function chosenFor(me?: Who): string {
  try {
    const kept = JSON.parse(tab.get("me") ?? "null") as { as: string; me: Who } | null;
    if (kept && kept.me.uid === me?.uid) return kept.as;
  } catch {
    // nothing that the app wrote
  }
  return standIn.get();
}

/** Begins to watch the line, once for the tab. `me`: whose kept pieces are sent, and in whose name the page speaks; without it nobody's: after a sign-out nothing is sent. */
export function start(me?: Who) {
  if (me?.uid !== who?.uid) {
    who = me;
    standsFor = chosenFor(me);
    sealedFor = "";
    triedAt = 0;
    bye = false;
    settled = false;
    spoke = 0;
    pause.good();
    set({ signIn: false, last: undefined, arrived: undefined });
    try {
      const was = JSON.parse(tab.get("box-arrived") ?? "null") as { uid: string; n: number; at: number } | null;
      if (me && was?.uid === me.uid && Date.now() - was.at < 12 * 3600_000) set({ arrived: { n: was.n, at: was.at, old: true } });
    } catch {
      // nothing that this page wrote
    }
    const apart = !!me && tab.get("box-practice") !== me.uid; // this tab has not practised: a cut that still stands in the browser is of another page, or of one that was closed
    follow(apart);
    if (me && apart && state.practice) void goesOn(me.uid).then((on) => who?.uid === me.uid && (on ? join(true) : end()));
    void recount().then(() => (state.practice === "cut" ? say() : flush())); // in a practised cut only its last word, with what waits here
    if (me) void belongsTo(me.uid, standsFor).catch(() => undefined); // the lesson of the person before goes from this device
  }
  if (started) return;
  started = true;
  window.addEventListener("online", () => void probe());
  window.addEventListener("offline", () => void probe());
  window.addEventListener("storage", (e) => who && e.key === PRACTICE(who.uid) && follow());
  document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && beat(true));
  window.addEventListener("pagehide", goodbye);
  window.addEventListener("pageshow", (e) => e.persisted && ((spoke = 0), beat(true)));
  channel?.addEventListener("message", (e) => {
    if (typeof e.data?.last === "number") set({ last: e.data.last });
    if (e.data?.uid === who?.uid && "arrived" in (e.data ?? {})) landed(e.data.arrived, false);
    void recount();
  });
  void recount();
  // a browser lets the clock of a hidden page run once a minute, but not that of a worker: a teacher's second window must not look as if its line were cut
  try {
    const clock = new Worker(URL.createObjectURL(new Blob(["setInterval(() => postMessage(0), 1000)"], { type: "text/javascript" })));
    clock.onmessage = () => beat();
    clock.onerror = () => void setInterval(beat, 1000);
  } catch {
    setInterval(beat, 1000);
  }
  beat(true);
  setTimeout(() => void keepPages(), 4000); // first what the person waits for
}

/** A reload without a line shows the page all the same: public/school-sw.js keeps the program of the pages (never what a call of the service said). */
async function keepPages() {
  const at = new URL("school.html", window.location.href).pathname;
  if (!("serviceWorker" in navigator) || window.location.pathname !== at) return;
  try {
    await navigator.serviceWorker.register(new URL("school-sw.js", window.location.href), { scope: at });
    const loaded = performance.getEntriesByType("resource") as PerformanceResourceTiming[];
    const program = (r: PerformanceResourceTiming) => ["script", "link", "css", "other"].includes(r.initiatorType) && new URL(r.name).origin === window.location.origin && !/^\/(school-api|trainer|api)\//.test(new URL(r.name).pathname);
    const keep = loaded.filter(program).map((r) => r.name);
    (await navigator.serviceWorker.ready).active?.postMessage({ keep: [at, ...keep] });
  } catch {
    // a browser that does not allow it: the answers are safe, only a reload without a line shows the page of the browser
  }
}

/** Once a second: what is due now? */
function beat(now = false) {
  const at = Date.now();
  if (state.practice && state.until <= at) end();
  if (state.practice === "cut") return; // as without line: nothing is asked and nothing is sent
  if (now || at - probed >= (state.mode === "online" && !state.checking ? 2500 : 1000)) void probe();
  if (at - spoke >= BEAT && state.mode !== "offline") void say();
  if (who && !bye && sameOne() && !state.checking && state.mode !== "offline") void sealFor(who.uid);
  if (at >= next && !state.checking && state.mode !== "offline") void flush();
}

/** How long the line itself took. The clock of the page also counts the time in which a slow computer was busy with the picture of the teacher, and then a good line would be called weak. */
function took(address: string, clock: number): number {
  const r = (performance.getEntriesByName(new URL(address, window.location.href).href, "resource") as PerformanceResourceTiming[]).at(-1);
  if (count % 60 === 0) performance.clearResourceTimings(); // the browser keeps only 250 of them
  return r?.requestStart && r.responseEnd > r.requestStart ? Math.min(clock, r.responseEnd - r.requestStart) : clock;
}

async function probe() {
  if (probing || state.practice === "cut") return;
  probing = true;
  const size = ++count % 4 === 1 ? 24_000 : 0, address = `/school-api/box/ping?size=${size}&n=${count}`;
  let began = performance.now();
  let ok = false;
  try {
    if (state.practice === "slow") await new Promise((later) => setTimeout(later, 900));
    began = performance.now();
    const answer = await fetch(address, { cache: "no-store", signal: AbortSignal.timeout(2500) });
    ok = answer.ok && typeof (await answer.json()).at === "string"; // the body too: the speed counts it, and a proxy without our service has none
  } catch {
    ok = false;
  }
  probing = false;
  probed = Date.now();
  if ((state.practice as Practice) === "cut") return; // cut meanwhile
  const ms = Math.max(1, took(address, performance.now() - began) + (state.practice === "slow" ? 900 : 0));
  add(probes, { ok, ms, kbps: ok && size ? Math.round((size * 8) / ms) : undefined }, hold.shown);
  const was = hold.shown, raw = judge(probes, navigator.onLine);
  const changed = hold.see(raw, probed, navigator.onLine ? LIMITS.hold : 0); // the browser itself says that there is no network: no need to wait
  set({ ...measure(probes), checking: !ok || raw !== hold.shown, ...(changed && { mode: hold.shown, since: probed }) });
  if (changed) {
    settled = true;
    if (hold.shown !== "offline") pause.good();
    void note(was);
  } else if (!settled && probes.length > 1 && raw === hold.shown) {
    settled = true; // a page that opens after a cut: the last word of this person may still be "offline"
    if (memory.get(SHOWN(who?.uid ?? "")) && memory.get(SHOWN(who?.uid ?? "")) !== hold.shown) void note(was);
  }
  if (ok && hold.shown === "offline") void flush({ now: true }); // the line is back, the sign follows in a moment
}

/** A change of the line, for the log of the school: once for one person, however many pages saw it. */
async function note(was: Mode) {
  const me = who, mode = hold.shown;
  if (!me || !isStaff()) return;
  const { ms, loss, kbps } = measure(probes);
  await alone("uav-school-box-line", async () => {
    const last = memory.get(SHOWN(me.uid));
    if (last === mode) return;
    memory.set(SHOWN(me.uid), mode);
    await keep(me, { to: "line", answer: { was: (last as Mode | null) ?? was, mode, rtt_ms: ms ?? null, loss, kbps: kbps ?? null } });
  }).catch(() => undefined);
}

/** The name of this page: it is the name of its tab, so a page that is loaded again takes its own place and no old word of it stands there as "silent". */
const PAGE = uuid7();
function page() {
  if (!tab.get("box-page")) tab.set("box-page", PAGE);
  return tab.get("box-page") ?? PAGE;
}
const word = (open: boolean) => ({ device: device(), page: page(), mode: state.mode, practice: state.practice, waiting: state.waiting, refused: state.refused, open });

/** "I am here, and so much still waits on this device." */
async function say(open = true) {
  if (!who || !speaks() || !sameOne() || (bye && open)) return;
  spoke = Date.now();
  try {
    await call("POST", "/box/here", word(open), { seconds: 5 });
    if (state.signIn) set({ signIn: false });
  } catch (e) {
    if (e instanceof Refused && e.status === 401) set({ signIn: true });
  }
}
/** What had waited and has arrived now, for every page of this person in this browser. */
function landed(arrived: Line["arrived"], tellOthers = true) {
  if (!arrived && !state.arrived) return;
  set({ arrived });
  tab.set("box-arrived", arrived && who ? JSON.stringify({ uid: who.uid, ...arrived }) : null);
  if (tellOthers) channel?.postMessage({ uid: who?.uid, arrived });
}

/** The page is being closed: it says so with what still waits here, in a practised cut too. (As navigator.sendBeacon, but that cannot send the name of a practice stand-in.) */
function goodbye() {
  if (!who || !speaks()) return;
  void fetch("/school-api/box/here", {
    method: "POST",
    keepalive: true,
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(standsFor && { "X-Stand-In": standsFor }) }, // the one who had this page open, also when the next one has been chosen already
    body: JSON.stringify(word(false)),
  }).catch(() => undefined);
}
/** Before a sign-out: what waits stays on this device, and the teacher hears so. Nothing is sent any more in this name, also when the sign-out ends a practised cut:
 * the sign-in page says how many answers wait here, and that has to be true. Never longer than a moment. */
export async function leaving() {
  bye = true;
  if (state.practice) end();
  await Promise.race([Promise.allSettled([say(false), wipe(standsFor), keys.clear()]), new Promise((later) => setTimeout(later, 1500))]); // without the key what waits stays sealed until this person signs in here again
}

const post = (round: Round) => call<Taken>("POST", "/box/answers", round, { seconds: 10 });
/** To the call of its own module (module 5: a quiz). A "no" of that module is shown to the person; no line, a sign-in that ran out or a mistake there is none. */
async function toItsModule(piece: Kept): Promise<Outcome> {
  try {
    const send = () => call<{ already?: boolean } | undefined>("POST", piece.call!, { ...piece.answer, id: piece.id }, { seconds: 20 });
    const said = await send().catch(async (no) => {
      // a quiz for home that was opened without a line (ahead.ts): it is begun now, and then the answer is taken
      if (!(no instanceof Refused) || no.problem.code !== "not_started" || !/^\/learning\/quizzes\/[^/]+\/answers$/.test(piece.call!)) throw no;
      await call("POST", piece.call!.replace(/answers$/, "start"), undefined, { seconds: 20 });
      return send();
    });
    return { state: said?.already ? "had" : "saved" };
  } catch (e) {
    if (!(e instanceof Refused) || e.status === 0 || e.status === 401 || e.status === 408 || e.status === 429 || e.status >= 500) throw e;
    return { state: "refused", code: e.problem.code, say: e.problem.say };
  }
}

/** Sends what waits, if the line lets it. `now`: without the pause after a sending that broke; `all`: also what the service could not take yet ("Send now").
 * Two pages never send at the same time for long: a page that hangs holds the others up for half a minute at most, and the service keeps each piece once anyway. */
export async function flush({ now = false, all = false }: { now?: boolean; all?: boolean } = {}): Promise<void> {
  const me = who;
  if (!me || bye || !sameOne() || state.sending || state.practice === "cut" || (!now && !all && (state.mode === "offline" || Date.now() < pause.until))) return;
  if ((await kept.all()).some((k) => k.by === me.uid && k.locked)) await sealFor(me.uid); // kept here before a sign-out: the key first
  if (!(await kept.all()).some((k) => k.by === me.uid && !k.locked && (all ? !k.refused : isDue(k, Date.now())))) return;
  if (state.sending) return;
  const run = async () => {
    set({ sending: true });
    try {
      const done = await sendAll(kept, post, me.uid, device(), state.mode, { bad: (e) => e instanceof Refused && e.status === 422, own: toItsModule, practice: state.practice, all, until: Date.now() + 20_000 });
      if (done.failed) pause.failed(Date.now());
      else pause.good();
      const last = done.sent > 0 ? Date.now() : state.last, before = state.arrived;
      if (done.came) landed({ n: done.came + (before && Date.now() - before.at < 60_000 ? before.n : 0), at: Date.now() }); // several rounds of one return are one number
      set({ signIn: done.failed instanceof Refused && done.failed.status === 401, last });
      if (done.sent > 0) channel?.postMessage({ last });
    } finally {
      set({ sending: false });
      await recount();
      channel?.postMessage({});
      if (state.practice === "") void say(); // the teacher sees at once that nothing waits any more
    }
  };
  if (!navigator.locks || (shut && Date.now() - shut > 30_000)) return ((shut = 0), run());
  await navigator.locks.request(`uav-school-box-${me.uid}`, { ifAvailable: true }, async (lock) => {
    if (!lock) return void (shut ||= Date.now()); // another page of this person sends
    shut = 0;
    await run();
  });
}

const changes = new Set<() => void>();
/** Calls `on` when something was kept, sent or refused on this device, also by another page. */
export const onKept = (on: () => void) => (changes.add(on), () => void changes.delete(on));

async function recount() {
  const all = await kept.all(), mine = all.filter((k) => k.by === who?.uid);
  next = Math.min(Infinity, ...mine.filter((k) => !k.refused).map((k) => k.later?.until ?? 0));
  // a change of the line is a note of the page itself and no answer: it is sent too, but nobody is told that it waits
  const count = (some: Kept[]) => some.filter((k) => k.to !== "line").length;
  set({ waiting: count(mine.filter((k) => !k.refused)), refused: count(mine.filter((k) => k.refused)), others: count(all.filter((k) => k.by !== who?.uid && !k.refused)), lasting: isLasting() });
  changes.forEach((on) => on());
}

export interface Piece {
  to: string;
  question?: string;
  answer: Record<string, unknown>;
  session_id?: string | null;
  /** the call of the module itself that takes it, e.g. "/learning/quizzes/…/answers": `answer` is its body, `id` is added */
  call?: string;
  /** when the person did it, if that was before this moment */
  made_at?: string;
}
/** Keeps one piece at once on this device and sends it when the line lets it. For other modules through offers.tsx. */
export async function keep(me: { uid: string }, piece: Piece): Promise<Kept> {
  const made: Kept = {
    id: uuid7(), to: piece.to, by: me.uid, session_id: piece.session_id ?? null, question: piece.question ?? "", answer: piece.answer, made_at: piece.made_at ?? new Date().toISOString(),
    waited: state.mode === "offline" || !!piece.made_at, ...(piece.call && { call: piece.call }),
  };
  await kept.put(made);
  if (made.waited && made.to !== "line") landed(undefined); // now something waits again
  await recount();
  channel?.postMessage({});
  if (state.mode !== "offline") void flush({ now: true });
  return made;
}

const gone = () => state.mode === "offline" || state.practice === "cut";
/** Resolves when the line is gone. `end` takes the ear away again. */
function whenGone() {
  let look = () => undefined as void;
  const found = new Promise<"gone">((done) => listeners.add((look = () => void (gone() && done("gone")))));
  return { found, end: () => void listeners.delete(look) };
}
/**
 * What a student does in a running class: "here" (comes in), "hand", "question". The call of the class goes first, because its answer counts now. When none comes (no line,
 * or the service is away) the piece is kept with the moment in which it was done, and the class gets it once when the line is back (`classroom/offline.py`).
 * Gives back what the class said, or undefined: kept on this device. A "no" of the class is thrown, as by `call`.
 */
export async function inClass<T>(me: { uid: string }, session: string, what: "here" | "hand" | "question", said: Record<string, unknown>, path: string): Promise<T | undefined> {
  const made_at = new Date().toISOString();
  if (!gone()) {
    const line = whenGone();
    try {
      const first = await Promise.race([call<T>("POST", path, said, { seconds: what === "question" ? 25 : 8 }), line.found]);
      if (first !== "gone") return first as T;
    } catch (e) {
      if (!(e instanceof Refused) || (e.status && e.status < 500)) throw e;
    } finally {
      line.end();
    }
  }
  await keep(me, { to: "classroom", question: what, answer: said, session_id: session, made_at });
  return undefined;
}

/** What this person kept on this device and is not yet in the school, or was refused. */
export async function mine(uid: string, to = "box"): Promise<Kept[]> {
  return (await kept.all()).filter((k) => k.by === uid && k.to === to && !k.locked);
}
/** What was refused, of every kind: the person sees why and lets it go. */
export async function refusals(uid: string): Promise<Kept[]> {
  return (await kept.all()).filter((k) => k.by === uid && !!k.refused);
}

/** The person lets a refused piece go. */
export async function forget(id: string) {
  await kept.drop([id]);
  await recount();
  channel?.postMessage({});
}

// ---- practice: as if the line were cut or slow

const JOINED = (uid: string) => `uav-school-box-practises-${uid}`;
let release: (() => void) | undefined;
/** While a page practises it says so to the browser (a lock that all pages of this person share) and to its own tab (after a reload it still does). */
function join(on: boolean) {
  tab.set("box-practice", on && who ? who.uid : null);
  if (!on) release = void release?.();
  else if (who && !release && navigator.locks) void navigator.locks.request(JOINED(who.uid), { mode: "shared" }, () => new Promise<void>((go) => (release = go))).catch(() => undefined);
}
/** Is a page of this person still practising? A practised cut ends with the last page that knew of it. An old browser cannot tell: there the quarter of an hour ends it. */
const goesOn = async (uid: string) => !navigator.locks?.query || !!(await navigator.locks.query()).held?.some((l) => l.name === JOINED(uid));

/** Takes over what stands in the browser for this person: the button was pressed here, on another page, or before a reload. `apart`: a new page asks first whether it goes on. */
function follow(apart = false) {
  const { what, until } = who ? practised(memory.get(PRACTICE(who.uid)), Date.now()) : { what: "" as Practice, until: 0 };
  if (what === state.practice) return void set({ until });
  probes.length = 0;
  const mode: Mode = what === "cut" ? "offline" : what === "slow" ? "weak" : "online";
  hold = new Hold(mode);
  set({ practice: what, until, mode, since: Date.now(), checking: false, ms: undefined, kbps: undefined, loss: 0 });
  if (!apart) join(!!what);
  if (what === "cut") return;
  pause.good();
  spoke = 0;
  beat(true);
  void flush({ now: true });
}

/** Practice only: this person's pages in this browser act as if the line were cut or slow; "" brings it back. It ends by itself after a quarter of an hour, or with the last page. */
export function practise(what: Practice) {
  if (!who || what === state.practice) return;
  const me = who, was = state.mode;
  memory.set(PRACTICE(me.uid), what ? JSON.stringify({ what, until: Date.now() + PRACTISED }) : null);
  follow();
  if (what === "cut") void say(); // the last word before the cut, so that the teacher reads "practice" and takes it for no outage
  if (isStaff()) void keep(me, { to: "line", answer: { was, mode: state.mode, practice: true } });
}
/** The quarter of an hour is over, or the person signs out: the first page that sees it ends it for all. */
function end() {
  const there = who && memory.get(PRACTICE(who.uid)), me = who, was = state.mode;
  if (who) memory.set(PRACTICE(who.uid), null);
  follow();
  if (there && me && isStaff()) void keep(me, { to: "line", answer: { was, mode: "online", practice: true } });
}
