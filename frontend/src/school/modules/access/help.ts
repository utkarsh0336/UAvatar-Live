/**
 * Module 8: the help a person chose, and how it is kept. Nothing of a browser in here, so that access.test.ts can try every case; store.ts joins it to the page.
 *
 * What a person chooses works at once, and is his alone:
 *   - `kept` is what the service (or, for UAvatar's own people, this browser) has for him; `part` is what he changed since, until the service said that it has it.
 *   - Only `part` is sent, never everything: a device that was open for a long time cannot put its old choices over newer ones.
 *   - What was chosen on the sign-in page goes to the person who then signs in, but only when he has nothing saved: who has help of his own keeps his own.
 *     Until the service has said so it is only shown (`brought`). Once 15 minutes passed without use, by the clock, it goes to nobody.
 *   - The copy that lets a reload have it before the first picture stands in the storage of this one tab, with the U Avatar ID of the person: for anybody else it is wiped.
 */
export interface Captions {
  on: boolean;
  size: number;
  colour: "light" | "yellow" | "dark";
  place: "bottom" | "top";
  sounds: boolean;
  read: boolean;
}
export interface Settings {
  captions: Captions;
  text_size: number;
  contrast: boolean;
  /** null: no time limit */
  more_time: number | null;
  speech: number;
  simple: boolean;
  answer_by: ("voice" | "text" | "picture")[];
}
/** Only what was changed. */
export type Part = Partial<Omit<Settings, "captions">> & { captions?: Partial<Captions> };
export interface Mine {
  /** whose settings these are */
  uid: string;
  settings: Settings;
  saved: boolean;
  kept: "account" | "browser";
}
export const STANDARD: Settings = {
  captions: { on: true, size: 1, colour: "light", place: "bottom", sounds: true, read: false },
  text_size: 1,
  contrast: false,
  more_time: 1,
  speech: 1,
  simple: false,
  answer_by: ["voice", "text", "picture"],
};
export const SIZES = [1, 1.25, 1.5, 2];
export const SPEEDS = [1, 0.85, 0.7];
export const TIMES: (number | null)[] = [1, 1.5, 2, null];

// --- what is right: an old or broken copy never breaks the page --------------------------------------------------------------------------------------------------

const one = (allowed: readonly unknown[]) => (value: unknown) => allowed.includes(value);
const yes = one([true, false]);
const WAYS = STANDARD.answer_by;
const RIGHT: Record<string, (value: unknown) => boolean> = {
  text_size: one(SIZES), contrast: yes, more_time: one(TIMES), speech: one(SPEEDS), simple: yes,
  answer_by: (value) => Array.isArray(value) && value.length > 0 && value.length <= 3 && new Set(value).size === value.length && value.every(one(WAYS)),
};
const RIGHT_CAPTIONS: Record<string, (value: unknown) => boolean> = {
  on: yes, size: one(SIZES), colour: one(["light", "yellow", "dark"]), place: one(["bottom", "top"]), sounds: yes, read: yes,
};
const object = (raw: unknown) => (raw && typeof raw === "object" && !Array.isArray(raw) ? raw : {}) as Record<string, unknown>;
const only = (raw: unknown, right: typeof RIGHT) => Object.fromEntries(Object.entries(object(raw)).filter(([k, v]) => Object.hasOwn(right, k) && right[k](v)));

/** The right pieces of a change, the others left out. */
export function part(raw: unknown): Part {
  const captions = only(object(raw).captions, RIGHT_CAPTIONS);
  return { ...only(raw, RIGHT), ...(Object.keys(captions).length > 0 && { captions }) };
}
/** These settings with this change. */
export const merge = (s: Settings, p: Part): Settings => ({ ...s, ...p, captions: { ...s.captions, ...p.captions } });
/** Two changes, one after the other. */
const add = (a: Part, b: Part): Part => ({ ...a, ...b, ...((a.captions || b.captions) && { captions: { ...a.captions, ...b.captions } }) });
/** Settings of which everything is right: what is missing or broken is as in the standard. */
export const tidy = (raw: unknown): Settings => structuredClone(merge(STANDARD, part(raw)));
const equal = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
export const same = (a: Settings, b: Settings) => equal(difference(a, b), {});
export const nothing = (p: Part) => equal(p, {});
/** What of `p` is not already so in `than`. */
export function difference(p: Part, than: Part): Part {
  const less = (a: object, b: object = {}) => Object.fromEntries(Object.entries(a).filter(([k, v]) => k !== "captions" && !equal(v, (b as Record<string, unknown>)[k])));
  const captions = less(p.captions ?? {}, than.captions);
  return { ...less(p, than), ...(Object.keys(captions).length > 0 && { captions }) };
}

// --- how it is kept ------------------------------------------------------------------------------------------------------------------------------------------------

/** What the panel says about it. "Kept with you" is `kept` and nothing else: the service has answered that it has everything. */
export type Standing =
  | "signed_out" // nobody signed in: it belongs to the person who signs in next, within 15 minutes
  | "asking" // the service has not answered yet what he chose before
  | "saving" // changes on their way
  | "not_saved" // changes that the service did not take yet: tried again by itself
  | "not_there" // the service did not answer what he chose before: asked again by itself
  | "standard" // nothing chosen: what he will choose is kept with him
  | "kept" // the service has all of it
  | "browser"; // a person of UAvatar itself: this browser keeps it for him
export interface Shown {
  settings: Settings;
  standing: Standing;
  /** something is there that "Back to the standard" would take away */
  chosen: boolean;
}
interface Store {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}
interface Ways {
  /** the service, for this person and no other; it throws an error with `status` (0: no line, 409: somebody else is signed in by now) */
  call(method: "GET" | "PATCH" | "DELETE", who: string, body?: Part): Promise<Mine>;
  /** the storage of this tab, and that of the browser */
  tab: () => Store;
  browser: () => Store;
  /** puts the settings onto the page */
  show(s: Settings): void;
  /** the changes are kept, or a try did not work */
  told?(done: boolean): void;
}
export const KEPT = "uav-school-access";
export const UNUSED = 15 * 60_000;
const PATIENCE = 10_000; // a call without an answer counts as failed after this time, so that it never holds up the next one
const again = (tries: number) => Math.min(60_000, 1000 * 2 ** tries);

export function keeper({ call, tab, browser, show, told }: Ways) {
  /** Whose help this is: the ID of a person, null: nobody signed in. `here`: who sits in front of the page now, undefined: not known yet. */
  let of: string | null = null, here: string | null | undefined;
  let kept = structuredClone(STANDARD), change: Part = {}, back = false; // back: "Back to the standard" goes first, then the changes after it
  let brought: Part = {}; // from the sign-in page: his only if the service has nothing of his own
  let where: "" | "service" | "browser" = "", row = false, failed = false, busy = false, look = false, tries = 0, used = Date.now(), asked = 0;
  let next: ReturnType<typeof setTimeout> | undefined, over: ReturnType<typeof setTimeout> | undefined;
  let shown: Shown;
  const listeners = new Set<() => void>();

  const read = (from: () => Store, key: string) => {
    try {
      return object(JSON.parse(from().getItem(key) ?? "null"));
    } catch {
      return {}; // a browser that keeps nothing, or a broken copy
    }
  };
  const write = (to: () => Store, key: string, value: object | null) => {
    try {
      if (value) to().setItem(key, JSON.stringify(value));
      else to().removeItem(key);
    } catch {
      // then it holds until the page is closed
    }
  };
  const settings = () => merge(merge(back ? STANDARD : kept, brought), change);
  const open = () => back || !nothing(change);
  const standing = (): Standing =>
    here === null ? "signed_out" : here === undefined || where === "" ? (open() ? (failed ? "not_saved" : "saving") : failed ? "not_there" : "asking")
      : where === "browser" ? "browser" : open() ? (failed ? "not_saved" : "saving") : row ? "kept" : "standard";
  /** Onto the page, into the copy of this tab, and to the panel. */
  const put = () => {
    const now = settings();
    shown = { settings: now, standing: standing(), chosen: row || open() || !same(now, STANDARD) };
    show(now);
    write(tab, KEPT, of === null && same(now, STANDARD) ? null : { of, kept, change, back, brought, used });
    listeners.forEach((l) => l());
  };
  const plain = (whose: string | null) => ([of, kept, change, back, brought] = [whose, structuredClone(STANDARD), {}, false, {}]);
  /** The clock decides, not the timer below: a computer that slept wakes up with the timer still waiting. */
  const over15 = () => Date.now() - used >= UNUSED;

  // The copy of this tab, before the first picture. Of whom it is shows when the service has said who sits here.
  const copy = read(tab, KEPT);
  if (typeof copy.of === "string" || (copy.of === null && Date.now() - Number(copy.used) < UNUSED)) {
    [of, kept, change, back] = [copy.of as string | null, tidy(copy.kept), part(copy.change), copy.back === true];
    [brought, used] = [part(copy.brought), Math.min(Date.now(), Number(copy.used) || 0)];
  }
  put();

  /** The sign-in page: what was chosen there and never used ends by itself. The next person must not find it. */
  const watch = () => {
    clearTimeout(over);
    if (here === null && !same(settings(), STANDARD)) over = setTimeout(() => (end(), watch()), Math.max(1000, used + UNUSED - Date.now()));
  };
  const end = () => {
    if (here !== null || !over15()) return;
    plain(null);
    put();
  };

  const patient = (ask: Promise<Mine>) => {
    let bell: ReturnType<typeof setTimeout>;
    return Promise.race([ask, new Promise<never>((_, no) => (bell = setTimeout(() => no({ status: 0 }), PATIENCE)))]).finally(() => clearTimeout(bell));
  };
  /** One call after the other: first what he chose before, then what he changed. Whatever fails is tried again by itself. */
  async function work(): Promise<void> {
    if (busy || !here) return;
    const who = here;
    clearTimeout(next);
    busy = true;
    try {
      if (where === "" || look) {
        const mine = await patient(call("GET", who));
        if (here !== who) return;
        if (mine.uid !== who) return stranger();
        [look, asked, row] = [false, Date.now(), mine.saved];
        where = mine.kept === "browser" ? "browser" : "service";
        const his = where === "browser" ? read(browser, `${KEPT}-${who}`) : mine.settings;
        kept = tidy(his);
        if (!(where === "browser" ? Object.keys(his).length : row)) change = add(brought, change); // nothing of his own: what he chose on the sign-in page is his
        brought = {};
      }
      if (where === "browser") keepHere();
      while (open()) {
        const sent = change, first = back;
        const mine = await patient(first ? call("DELETE", who) : call("PATCH", who, sent));
        if (here !== who) return;
        if (first) back = false;
        else change = difference(change, sent); // what he changed while it was on its way goes next
        [kept, row] = [tidy(mine.settings), mine.saved];
        put();
        if (!open()) told?.(true);
      }
      [failed, tries] = [false, 0];
    } catch (e) {
      if (here !== who) return;
      if ((e as { status?: number }).status === 409) return stranger();
      if (!failed && (open() || where === "")) told?.(false); // else it was only a new look at what another device chose: the next one will do
      if ((e as { status?: number }).status === 422) change = {}; // the service will never take it: what it has holds
      [failed, look] = [open() || where === "", false];
      if (failed) next = setTimeout(() => void work(), again(++tries));
    } finally {
      busy = false;
      put();
      if (here !== who) void work(); // somebody else sits here now
    }
  }
  /** An old page: somebody else is signed in on this computer by now. Nothing of the one before may reach him. */
  const stranger = () => {
    here = null;
    plain(null);
  };
  const keepHere = () => {
    kept = settings();
    [change, back] = [{}, false];
    write(browser, `${KEPT}-${of}`, same(kept, STANDARD) ? null : kept);
  };

  return {
    now: () => shown,
    listen: (l: () => void) => (listeners.add(l), () => void listeners.delete(l)),
    /** The header says who sits here: his U Avatar ID, or null on the sign-in page. */
    sits(who: string | null) {
      if (here === who) return;
      here = who;
      [where, row, failed, tries, look] = ["", false, false, 0, false];
      clearTimeout(next);
      if (of === null && who !== null) {
        // chosen on the sign-in page a moment ago, by him or by somebody before him: `work` asks first whether he has help of his own
        const chosen = over15() ? {} : difference(settings(), STANDARD);
        plain(who);
        brought = chosen;
      } else if (of !== who) plain(who); // the copy of somebody else: wiped
      put();
      watch();
      void work();
    },
    /** A change: on the page at once, in the service as soon as it answers. */
    change(new_: Part) {
      end();
      change = add(change, part(new_));
      used = Date.now();
      if (where === "browser") keepHere();
      put();
      watch();
      void work();
    },
    standard() {
      [change, back, brought] = [{}, here !== null, {}];
      if (here === null) kept = structuredClone(STANDARD);
      if (where === "browser") keepHere();
      put();
      watch();
      void work();
    },
    /** He signs out: what he just chose goes first, for a moment. */
    async leaves(patience = 3000) {
      void work();
      for (const end_ = Date.now() + patience; here && open() && Date.now() < end_; ) await new Promise((go) => setTimeout(go, 50));
    },
    /** The line is back. */
    line: () => void (failed && work()),
    /** The page is looked at again after a while: another device may have chosen something. */
    look: () => void (where === "service" && !open() && Date.now() - asked > PATIENCE && ((look = true), work())),
    /** Somebody still uses the sign-in page; after 15 minutes he is somebody else. */
    used() {
      end();
      if (here === null) used = Date.now();
    },
  };
}
