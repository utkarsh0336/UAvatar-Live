/** The store of outbox.ts in the browser: IndexedDB, so that what was kept survives a reload, a closed tab and a closed browser. One store for all tabs. */
import { call } from "../../kit/api";
import { OUT } from "../../kit/leave";
import { Memory, Safe, type Kept, type Store } from "./outbox.ts";
import { Keys, Sealed, type Entry, type Place } from "./seal.ts";

const NAME = "uav-school-box", TABLE = "kept";
let opened: Promise<IDBDatabase> | undefined;

function open(): Promise<IDBDatabase> {
  opened ??= new Promise((done, failed) => {
    const asked = indexedDB.open(NAME, 1);
    asked.onupgradeneeded = () => asked.result.createObjectStore(TABLE, { keyPath: "id" });
    asked.onsuccess = () => done(asked.result);
    asked.onerror = () => ((opened = undefined), failed(asked.error)); // the next piece tries it again
  });
  return opened;
}

/** Resolves when the browser has written it: a reload a moment later still finds it. */
async function work<T>(mode: IDBTransactionMode, step: (table: IDBObjectStore) => IDBRequest<T> | void): Promise<T> {
  const db = await open();
  return new Promise((done, failed) => {
    const t = db.transaction(TABLE, mode, { durability: "strict" });
    const asked = step(t.objectStore(TABLE));
    t.oncomplete = () => done(asked ? asked.result : (undefined as T));
    t.onerror = t.onabort = () => failed(t.error);
  });
}

const idb: Store = {
  all: () => work<Kept[]>("readonly", (t) => t.getAll()),
  put: (kept) => work("readwrite", (t) => void t.put(kept)),
  drop: (ids) => work("readwrite", (t) => ids.forEach((id) => t.delete(id))),
};

/** The keys lie in a store of their own, so that the store of the answers is the same as before. A browser opens it and closes it again: it is asked once for each page. */
function key<T>(mode: IDBTransactionMode, step: (table: IDBObjectStore) => IDBRequest): Promise<T> {
  return new Promise((done, failed) => {
    const asked = indexedDB.open("uav-school-seal", 1);
    asked.onupgradeneeded = () => asked.result.createObjectStore("keys");
    asked.onerror = () => failed(asked.error);
    asked.onsuccess = () => {
      try {
        const t = asked.result.transaction("keys", mode, { durability: "strict" }), said = step(t.objectStore("keys"));
        t.oncomplete = () => (asked.result.close(), done(said.result as T));
        t.onerror = t.onabort = () => (asked.result.close(), failed(t.error));
      } catch (e) {
        asked.result.close(); // a full disk may refuse at once, and then nothing above is ever called
        failed(e);
      }
    };
  });
}
const place: Place = {
  get: (uid) => key<Entry | undefined>("readonly", (t) => t.get(uid)),
  set: (uid, entry) => key("readwrite", (t) => t.put(entry, uid)),
  clear: () => key("readwrite", (t) => t.clear()),
};
const mark = () => {
  try {
    return localStorage.getItem(OUT) ?? "";
  } catch {
    return "";
  }
};
export const keys = new Keys(place, mark, () => call("GET", "/box/seal", undefined, { seconds: 8 }));
const sealed = new Sealed(idb, keys);

/** Without IndexedDB, or when it does not write, the pieces live in this page only: `kept.lasting` is then false, and the pages say it. */
const disk = typeof indexedDB !== "undefined";
export const kept = new Safe(disk ? sealed : new Memory());
/** The key of this person is here, or comes now; what lay open is sealed. false: no line yet, or no key for this browser. */
export async function seal(uid: string): Promise<boolean> {
  if (!disk || !(await keys.fetch(uid).catch(() => false))) return false;
  await sealed.sealOpenOnes(uid).catch(() => undefined);
  return true;
}
export const isLasting = () => disk && kept.lasting;
