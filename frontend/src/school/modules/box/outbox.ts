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
  refused: { id: string; code: string }[];
}
export interface Round {
  device: string;
  mode: Mode;
  waiting: number;
  items: Omit<Kept, "refused">[];
}
export const BATCH = 20;

/** An id that grows with time, like core.uuid7() of the database: the pieces of one device sort by the moment they were made. */
export function uuid7(now = Date.now(), random: Uint8Array = crypto.getRandomValues(new Uint8Array(16))): string {
  const b = Uint8Array.from(random);
  for (let i = 0; i < 6; i++) b[i] = Math.floor(now / 2 ** (8 * (5 - i))) % 256;
  b[6] = (b[6] & 0x0f) | 0x70;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

/**
 * Sends what this person kept, round by round, until nothing is left, the line breaks, or only pieces are left that must wait.
 * `bad(error)`: the service could not read the round (422): it is tried piece by piece, and the one piece it cannot read is marked refused.
 */
export async function sendAll(store: Store, post: (round: Round) => Promise<Taken>, by: string, device: string, mode: Mode, bad: (error: unknown) => boolean = () => false) {
  let sent = 0, size = BATCH;
  const waits = new Set<string>();
  for (let turn = 0; turn < 500; turn++) {
    const mine = (await store.all()).filter((k) => k.by === by && !k.refused && !waits.has(k.id)).sort((a, b) => (a.id < b.id ? -1 : 1));
    if (!mine.length) return { sent, failed: undefined as unknown };
    const batch = mine.slice(0, size);
    let taken: Taken;
    try {
      taken = await post({ device, mode, waiting: mine.length - batch.length + waits.size, items: batch.map(({ refused: _, ...item }) => item) });
    } catch (failed) {
      if (!bad(failed)) return { sent, failed };
      if (size > 1) size = 1;
      else await store.put({ ...batch[0], refused: "wrong_input" });
      continue;
    }
    await store.drop([...taken.saved, ...taken.had]);
    for (const no of taken.refused) {
      const piece = batch.find((k) => k.id === no.id);
      if (piece) await store.put({ ...piece, refused: no.code });
    }
    taken.later.forEach((id) => waits.add(id));
    sent += taken.saved.length + taken.had.length;
  }
  return { sent, failed: undefined as unknown };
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
