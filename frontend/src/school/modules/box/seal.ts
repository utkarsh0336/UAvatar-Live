/**
 * What waits in this browser is sealed (AES-256-GCM): the question, the answer and the class. Who made it, when and for which module stays open, because the line has to count and
 * send it. Pure, so that node --test can try it; kept.ts puts it between the pages and IndexedDB.
 *
 * The key is the person's own. The service gives it after the sign-in (GET /box/seal), always the same one; the browser holds it so that no page can read it out (not extractable),
 * and it goes at the sign-out, and when somebody else signs in. So a reload without a line opens everything; after a sign-out nobody can read on this device what still waits; and when the person signs in again,
 * here, the key comes again and the answers are sent. No answer is lost for it: without a key (the service is too old, the address is not secure) a piece is kept open, as before.
 *
 * What it does not do: while the person is signed in, the key lies in the browser's own files. Against a stolen device that is on, only its own lock and an encrypted drive help.
 */
import { within, type Kept, type Store } from "./outbox.ts";

export interface Entry {
  /** the sign-out that was the last one when the key came (kit/leave.ts, OUT): after a later one it is nobody's */
  mark: string;
  /** the first one seals, each opens: the service may have changed its own key in between */
  keys: CryptoKey[];
  /** of each key a name that says nothing of it, and when the service was asked last */
  names?: string[];
  at?: number;
}
const DAY = 86_400_000;
const nameOf = async (raw: BufferSource) => btoa(String.fromCharCode(...new Uint8Array(await crypto.subtle.digest("SHA-256", raw)).slice(0, 9)));
/** Where the keys lie: IndexedDB can hold a key that nobody can read out. */
export interface Place {
  get(uid: string): Promise<Entry | undefined>;
  set(uid: string, entry: Entry): Promise<void>;
  clear(): Promise<void>;
}
type Inside = Pick<Kept, "question" | "answer" | "session_id" | "say" | "call">;
/** What lies on the disk. `by` begins with a mark, so that a page of an older version, still open in another tab, takes it for somebody else's and does not send it half. */
type Row = Kept & { sealed?: { iv: Uint8Array<ArrayBuffer>; data: ArrayBuffer } };
const THEIRS = "sealed:";
const about = (k: { id: string; to: string }, by: string) => new TextEncoder().encode(JSON.stringify([k.id, k.to, by]));

export class Keys {
  private here = new Map<string, Entry>();
  private place: Place;
  private mark: () => string;
  private ask: () => Promise<{ uid: string; keys: string[] }>;
  constructor(place: Place, mark: () => string, ask: () => Promise<{ uid: string; keys: string[] }>) {
    this.place = place;
    this.mark = mark;
    this.ask = ask;
  }
  /** The keys of this person, when they are here and no sign-out came after them. */
  async get(uid: string): Promise<CryptoKey[]> {
    let one = this.here.get(uid);
    if (one && one.mark !== this.mark()) one = void this.here.clear(); // this tab slept through a sign-out: on the disk may lie the key of whoever came after
    one ??= await within(this.place.get(uid), 2000).catch(() => undefined); // a browser that does not answer: then there is no key here
    if (!one) return [];
    if (one.mark !== this.mark()) return await this.clear(), [];
    this.here.set(uid, one);
    return one.keys;
  }
  /** Asks the service for them, once a day (it may have changed its own key): true when they are here. Without a line and without a key it throws, and is asked again later. */
  async fetch(uid: string): Promise<boolean> {
    const had = (await this.get(uid)).length ? this.here.get(uid) : undefined;
    if (!had) return this.asks(uid);
    return Date.now() - (had.at ?? 0) < DAY || this.asks(uid, had).then(() => true, () => true);
  }
  private async asks(uid: string, had?: Entry): Promise<boolean> {
    if (!globalThis.crypto?.subtle) return false; // an address without https
    const mark = this.mark(), said = await this.ask();
    if (said.uid !== uid || !said.keys.length || mark !== this.mark()) return false; // somebody else has signed in meanwhile, or signed out
    const raw = said.keys.map((k) => Uint8Array.from(atob(k), (c) => c.charCodeAt(0))), names = await Promise.all(raw.map(nameOf));
    const keys = await Promise.all(raw.map((k) => crypto.subtle.importKey("raw", k, "AES-GCM", false, ["encrypt", "decrypt"])));
    had?.keys.forEach((key, i) => names.includes(had.names?.[i] ?? "") || (keys.push(key), names.push(had.names?.[i] ?? ""))); // what the service has dropped still opens here, until the sign-out
    const entry = { mark, keys, names, at: Date.now() };
    await this.clear(); // one browser, one person: who was here before and only closed the page, or whose time ran out, leaves no key either
    this.here.set(uid, entry);
    // a browser that does not keep it: this page seals nothing that only this page could open
    await this.place.set(uid, entry).catch(() => void this.here.delete(uid));
    return this.here.has(uid);
  }
  async clear() {
    this.here.clear();
    await this.place.clear().catch(() => undefined);
  }
}

export class Sealed implements Store {
  private disk: Store;
  private keys: Pick<Keys, "get">;
  constructor(disk: Store, keys: Pick<Keys, "get">) {
    this.disk = disk;
    this.keys = keys;
  }
  async all() {
    return Promise.all(((await this.disk.all()) as Row[]).map((row) => this.open(row)));
  }
  async put(kept: Kept) {
    if (kept.locked) return; // what this page cannot read it never writes over
    const [key] = await this.keys.get(kept.by);
    if (!key) return this.disk.put(kept);
    const { question, answer, session_id, say, call, ...rest } = kept, iv = crypto.getRandomValues(new Uint8Array(12)), inside: Inside = { question, answer, session_id, say, call };
    const data = await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: about(kept, kept.by) }, key, new TextEncoder().encode(JSON.stringify(inside)));
    await this.disk.put({ ...rest, by: THEIRS + kept.by, question: "", answer: {}, session_id: null, sealed: { iv, data } } as Row);
  }
  drop(ids: string[]) {
    return this.disk.drop(ids);
  }
  /** What was kept before the key came is sealed now, and what an older key has sealed is sealed anew. A piece that another page has sent in this moment comes again once, and the service says that it has it. */
  async sealOpenOnes(uid: string) {
    const [first] = await this.keys.get(uid);
    for (const row of (await this.disk.all()) as Row[]) {
      if (row.sealed ? row.by === THEIRS + uid && first && !(await this.inside(row, uid, first)) : row.by === uid) await this.put(await this.open(row));
    }
  }
  private inside({ sealed, ...row }: Row, by: string, key: CryptoKey): Promise<Inside | undefined> {
    const open = crypto.subtle.decrypt({ name: "AES-GCM", iv: sealed!.iv, additionalData: about(row, by) }, key, sealed!.data);
    return open.then((data) => JSON.parse(new TextDecoder().decode(data)) as Inside, () => undefined); // another key, or it was changed by somebody
  }
  private async open({ sealed, ...row }: Row): Promise<Kept> {
    if (!sealed) return row;
    const by = row.by.slice(THEIRS.length), keys = await this.keys.get(by);
    for (const key of keys) {
      const inside = await this.inside({ ...row, sealed }, by, key);
      if (inside) return { ...row, by, ...inside };
    }
    // no key: it waits for its person. A key that does not open it: nobody can read it any more, and the person is told so instead of waiting for ever.
    return { ...row, by, locked: true, ...(keys.length && { refused: row.refused ?? "wrong_input" }) };
  }
}
