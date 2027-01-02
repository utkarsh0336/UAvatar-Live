/**
 * What a page keeps on the device until the service has it (PDF A2.2, A4). Pure, so that node --test can try it; the browser keeps it in IndexedDB (kept.ts).
 *
 * Every piece gets its id on the spot. It is sent in rounds to POST /box/answers and deleted only when the service names its id as saved or had.
 * A round that breaks (the line, the service, a lost answer after the save) changes nothing here: the piece comes again and the service keeps it once.
 */
import type { Mode } from "./watch.ts";

export interface Kept {
  id: string;
  /** box: a practice answer; line: a change of the line; or the module whose take_answer stores it (docs/school/CONTRACTS.md) */
  to: string;
  /** the U Avatar ID of the person who was signed in when it was made: it is sent only while that person is signed in */
  by: string;
  session_id: string | null;
  question: string;
  answer: Record<string, unknown>;
  /** the clock of the device */
  made_at: string;
  /** what the service said when it refused it: it stays here, so that the person sees it */
  refused?: string;
  /** the sentence of the service for a refusal that has no text of its own */
  say?: string;
  /** it lay here because there was no line */
  waited?: boolean;
  /** the service cannot take it yet: how often it said so, and when it is asked again. The pause grows. */
  later?: { n: number; until: number };
  /** the call of its own module that takes it, instead of a round to /box/answers: `answer` is then the body of that call, and `id` its id */
  call?: string;
  /** sealed on this device, and its key is not here (seal.ts): it is counted, not shown and not sent */
  locked?: boolean;
}
export interface Store {
  all(): Promise<Kept[]>;
  put(kept: Kept): Promise<void>;
  drop(ids: string[]): Promise<void>;
}
export interface Taken {
  saved: string[];
  had: string[];
  later: string[];
  refused: { id: string; code: string; say?: string }[];
}
export interface Round {
  device: string;
  mode: Mode;
  practice: "" | "cut" | "slow";
  waiting: number;
  /** what the clock of this device shows now: the service puts the times right with it */
  now: string;
  items: Pick<Kept, "id" | "to" | "by" | "session_id" | "question" | "answer" | "made_at" | "waited">[];
}
export const BATCH = 20;
const MINUTE = 60_000;
/** How long a piece rests that the service cannot take yet: half a minute, then longer and longer, at most an hour. */
export const rests = (n: number) => [0.5, 1, 2, 5, 15, 30, 60][Math.min(n, 7) - 1] * MINUTE;
export const isDue = (k: Kept, now: number) => !k.refused && !((k.later?.until ?? 0) > now);

/** An id that grows with time, like core.uuid7() of the database: the pieces of one device sort by the moment they were made. */
export function uuid7(now = Date.now(), random: Uint8Array = crypto.getRandomValues(new Uint8Array(16))): string {
  const b = Uint8Array.from(random);
  for (let i = 0; i < 6; i++) b[i] = Math.floor(now / 2 ** (8 * (5 - i))) % 256;
  b[6] = (b[6] & 0x0f) | 0x70;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

export interface Outcome {
  state: "saved" | "had" | "later" | "refused";
  code?: string;
  say?: string;
}
export interface How {
  /** the service could not read the round (422): it is tried piece by piece, and the one piece it cannot read is marked refused */
  bad?: (error: unknown) => boolean;
  /** sends one piece to the call of its own module; it throws when there was no line */
  own?: (piece: Kept) => Promise<Outcome>;
  practice?: Round["practice"];
  /** the person pressed "Send now": also what rests */
  all?: boolean;
  /** no new round after this moment, so that no page holds the sending for the others */
  until?: number;
  clock?: () => number;
}

/** Sends what this person kept, round by round, until nothing is left, the line breaks, or only pieces are left that must wait. */
export async function sendAll(store: Store, post: (round: Round) => Promise<Taken>, by: string, device: string, mode: Mode, { bad = () => false, own, practice = "", all = false, until = Infinity, clock = Date.now }: How = {}) {
  let sent = 0, came = 0, size = BATCH; // came: of them the answers that had waited for the line
  const seen = new Set<string>(); // what this run is done with, also when the browser could not delete it
  const mark = async (taken: Taken, batch: Kept[]) => {
    [...taken.saved, ...taken.had, ...taken.later, ...taken.refused.map((r) => r.id)].forEach((id) => seen.add(id));
    await store.drop([...taken.saved, ...taken.had]);
    for (const no of taken.refused) {
      const piece = batch.find((k) => k.id === no.id);
      if (piece) await store.put({ ...piece, refused: no.code, ...(no.say && { say: no.say }) });
    }
    for (const id of taken.later) {
      const piece = batch.find((k) => k.id === id), n = (piece?.later?.n ?? 0) + 1;
      if (piece) await store.put({ ...piece, waited: true, later: { n, until: clock() + rests(n) } });
    }
    sent += taken.saved.length + taken.had.length;
    came += batch.filter((k) => k.waited && k.to !== "line" && (taken.saved.includes(k.id) || taken.had.includes(k.id))).length;
  };
  /** There was no line: these had to wait. */
  const broke = async (batch: Kept[], failed: unknown) => {
    for (const k of batch) if (!k.waited) await store.put({ ...k, waited: true });
    return { sent, came, failed };
  };
  for (let turn = 0; turn < 500 && clock() < until; turn++) {
    const held = (await store.all()).filter((k) => k.by === by && !k.refused && !k.locked);
    const mine = held.filter((k) => !seen.has(k.id) && (all || isDue(k, clock()))).sort((a, b) => (a.id < b.id ? -1 : 1));
    const alone = own && mine.find((k) => k.call);
    const rest = mine.filter((k) => !k.call);
    if (rest.length) {
      const batch = rest.slice(0, size);
      try {
        const items = batch.map(({ id, to, by, session_id, question, answer, made_at, waited }) => ({ id, to, by, session_id, question, answer, made_at, waited }));
        await mark(await post({ device, mode, practice, waiting: held.length - batch.length, now: new Date(clock()).toISOString(), items }), batch);
      } catch (failed) {
        if (!bad(failed)) return broke(batch, failed);
        if (size > 1) size = 1;
        else await mark({ saved: [], had: [], later: [], refused: [{ id: batch[0].id, code: "wrong_input" }] }, batch);
      }
    } else if (alone) {
      try {
        const said = await own!(alone), one = { saved: [], had: [], later: [], refused: [] } as Taken;
        if (said.state === "refused") one.refused.push({ id: alone.id, code: said.code ?? "", say: said.say });
        else one[said.state].push(alone.id);
        await mark(one, [alone]);
      } catch (failed) {
        return broke([alone], failed);
      }
    } else break;
  }
  return { sent, came, failed: undefined as unknown };
}

/** For the tests, and for a browser without IndexedDB (then nothing survives a closed tab, and the page says so). */
export class Memory implements Store {
  rows = new Map<string, Kept>();
  async all() {
    return [...this.rows.values()].map((k) => ({ ...k }));
  }
  async put(kept: Kept) {
    this.rows.set(kept.id, { ...kept });
  }
  async drop(ids: string[]) {
    ids.forEach((id) => this.rows.delete(id));
  }
}

/** Gives up after `ms`: nothing here may hang for ever, neither a call nor the disk of the browser. */
export function within<T>(work: Promise<T>, ms: number): Promise<T> {
  let bell: ReturnType<typeof setTimeout>;
  return Promise.race([work, new Promise<T>((_, no) => void (bell = setTimeout(() => no(new Error(`no answer in ${ms} ms`)), ms)))]).finally(() => clearTimeout(bell));
}

/**
 * A store that never loses a piece while the page is open: when the browser cannot write (its disk is full, a private window, a hanging database), the piece is
 * kept in the memory of this page and sent from there. `lasting` says whether what is kept would survive a closed tab: the page says it when it would not.
 */
export class Safe implements Store {
  spare = new Memory();
  /** false since the browser last failed to write */
  lasting = true;
  private gone = new Set<string>();
  private disk: Store;
  private ms: number;
  constructor(disk: Store, ms = 4000) {
    this.disk = disk;
    this.ms = ms;
  }
  async all() {
    const there = await within(this.disk.all(), this.ms).catch(() => [] as Kept[]);
    const here = await this.spare.all();
    return [...there.filter((k) => !this.gone.has(k.id) && !here.some((h) => h.id === k.id)), ...here];
  }
  async put(kept: Kept) {
    try {
      await within(this.disk.put(kept), this.ms);
      await this.spare.drop([kept.id]);
      this.lasting = true;
    } catch {
      this.lasting = false;
      await this.spare.put(kept);
    }
  }
  async drop(ids: string[]) {
    await this.spare.drop(ids);
    // if the browser cannot delete it: this page forgets it, and after a reload it is sent again and the service says that it has it
    await within(this.disk.drop(ids), this.ms).catch(() => ids.forEach((id) => this.gone.add(id)));
  }
}
