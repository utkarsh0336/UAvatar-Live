/** The store of outbox.ts in the browser: IndexedDB, so that what was kept survives a reload, a closed tab and a closed browser. One store for all tabs. */
import { Memory, Safe, type Kept, type Store } from "./outbox.ts";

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

/** Without IndexedDB, or when it does not write, the pieces live in this page only: `kept.lasting` is then false, and the pages say it. */
const disk = typeof indexedDB !== "undefined";
export const kept = new Safe(disk ? idb : new Memory());
export const isLasting = () => disk && kept.lasting;
