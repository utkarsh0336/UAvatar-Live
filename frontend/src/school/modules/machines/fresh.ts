/**
 * What the page "Servers and GPUs" may still say. A state counts only as long as its answer is fresh: the page itself knows when the last good answer came, so an
 * open page never goes on saying "Works" when the service, the database or the line is gone. Tested in fresh.test.ts.
 */
export type StateWord = "works" | "slow" | "down" | "off" | "not_checked" | "not_set_up";
export interface Thing {
  what: string;
  group: "school" | "module1" | "gpu" | "money" | "pc";
  state: StateWord;
  why: string;
  since: string;
  checked_at: string;
  /** When it really answered the last time. */
  answered_at: string | null;
  practice: boolean;
  numbers: Record<string, unknown>;
}
/** What the page has heard: times of its own clock, in milliseconds. */
export interface Heard {
  things: Thing[];
  /** When the last good answer came. */
  goodAt: number;
  /** Since when every try failed, and with which code; nothing: the last try was good. */
  failed?: { code: string; since: number; at: number };
}

export const ASK_EVERY = 15_000; // milliseconds between two questions of an open page
export const GIVE_UP_AFTER = 20_000; // a question without any answer is given up, so that the page asks again when the service is back
export const OLD_AFTER = 40_000; // an answer older than this says nothing about now: with one lost question in between, well within a minute

/** fresh: as the service said. no_database: the service answers, its database does not. silent: nobody answers. */
export type Line = "fresh" | "no_database" | "silent";
export function lineOf(heard: Heard, now: number): Line {
  if (heard.failed?.code === "no_database" && now - heard.failed.at <= OLD_AFTER) return "no_database";
  return heard.failed || now - heard.goodAt > OLD_AFTER ? "silent" : "fresh";
}

const FACTS = new Set<StateWord>(["not_set_up"]); // not a state of now: whether something is installed does not change when the line is gone
export function shown(heard: Heard, now: number): Thing[] {
  const line = lineOf(heard, now);
  if (line === "fresh") return heard.things;
  const at = new Date(heard.failed?.at ?? now).toISOString(), since = new Date(heard.failed?.since ?? heard.goodAt).toISOString();
  return heard.things.map((x) => {
    if (line === "no_database" && x.what === "school") return { ...x, state: "works", why: "", checked_at: at, answered_at: at };
    if (line === "no_database" && x.what === "database") return { ...x, state: "down", why: "database_gone", since: x.state === "down" ? x.since : since, checked_at: at };
    if (FACTS.has(x.state)) return x;
    // "something may still run" is no good news that gets old: it stays until a real look clears it
    if (x.what === "modal" && x.state === "down") return x;
    return { ...x, state: "not_checked", why: line === "silent" ? "no_line" : "no_database", since };
  });
}

export type TabId = "services" | "gpus" | "pc" | "money" | "alarms";
export const TABS: TabId[] = ["services", "gpus", "pc", "money", "alarms"];
/** The tab stands in the address: school.html#/machines?tab=alarms. Anything else is the first tab. */
export const tabIn = (address: string): TabId => TABS.find((t) => t === new URLSearchParams(address.split("?")[1] ?? "").get("tab")) ?? "services";

/** The one sentence on top of the page: what needs a look now, the worst first, and on which tab it stands. */
export interface Trouble {
  what: string;
  why: string;
  bad: boolean;
  tab: TabId;
}
export const TAB_OF: Record<Thing["group"], TabId> = { school: "services", module1: "services", gpu: "gpus", money: "money", pc: "pc" };
export function troubles(things: Thing[], money?: { why?: string }): Trouble[] {
  const found = things.filter((x) => x.state === "slow" || x.state === "down").map((x): Trouble => ({ what: x.what, why: x.why, bad: x.state === "down", tab: TAB_OF[x.group] }));
  if (money?.why === "near" || money?.why === "very_near") found.push({ what: "money", why: money.why, bad: money.why === "very_near", tab: "money" });
  return found.sort((a, b) => Number(b.bad) - Number(a.bad));
}
/** Nobody has looked for a while: then "everything works" would be a guess. */
export const unsure = (things: Thing[]) => things.some((x) => x.state === "not_checked" && ["old_look", "no_line", "no_database"].includes(x.why));

/** A name inside a sentence of the other direction: without this a Latin name and the date after it run into each other in Hebrew and Arabic. */
export const apart = (name: string) => (name ? `\u2068${name}\u2069` : name);

/** After an answer or a failed try: what the page knows now. */
export function heardGood(things: Thing[], now: number): Heard {
  return { things, goodAt: now };
}
export function heardNothing(heard: Heard, code: string, now: number): Heard {
  return { ...heard, failed: { code, since: heard.failed?.since ?? now, at: now } };
}
