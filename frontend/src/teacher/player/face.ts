/**
 * The live face in the browser (PLAN.md, sections 9 and 10). The service sends pictures a few seconds ahead, each with its sentence and its time in it. The sound
 * leads: the picture of this moment is shown, one that comes too late is dropped, and when none has come for a second the clip of his mood takes over.
 */
import type { components } from "../../studio/contract";

type Schemas = components["schemas"];
export type Head = Schemas["Head"];
type FacePicture = Schemas["FacePicture"];

/** So long after the last picture that fits the clip of his mood takes over. */
export const LOST = 1;
/** A picture that is further behind the sound than this is never put on the screen, also when no newer one is there. In seconds. */
export const OLD = 0.1;
/** What is drawn now is on the screen one or two pictures of the page later: so much ahead it is chosen, in seconds. */
const EARLY = 0.04;
/** So far ahead pictures are unpacked: unpacked ones are large. */
const UNPACK = 0.5;
/** The first ones of a sentence at once: when it begins there is no time for it, and on a busy PC his mouth would stand still at its first word. */
const FIRST = 0.2;
/** The face comes and goes in so many seconds. */
const COMES = 0.12, GOES = 0.3;
const KEEP = 8; // sentences: those that come next, and one that a question broke off

interface Item {
  at: number;
  jpeg: Blob | null;
  picture: ImageBitmap | null;
  expression: string;
  head: Head | null;
}
export interface Seen {
  picture: ImageBitmap;
  expression: string;
  head: Head | null;
  /** How strongly it is seen, 0 to 1. */
  share: number;
}

/** What is spoken at this moment: which sentence, and the second in it, from the sound itself. */
export interface Spoken {
  id: string;
  seconds: number;
}

/** The last picture that is due, if it is not too old. `items` are sorted by their time. */
export function due<T extends { at: number }>(items: T[], seconds: number): T | null {
  let found: T | null = null;
  for (const i of items) {
    if (i.at > seconds) break;
    found = i;
  }
  return found && seconds - found.at < LOST ? found : null;
}

export class LiveFace {
  /** "Practice face", or "" for the real one. */
  label = "";
  /** For the test: how many came, were shown, came too late; how often only one was there that was too old; how far the picture was behind the sound at most, in seconds. */
  counts = { came: 0, shown: 0, late: 0, old: 0, behind: 0 };
  private sentences = new Map<string, Item[]>();
  private now: Item | null = null;
  /** The moment (of the clock of the page) for which the picture on the screen was made. */
  private fits = -LOST;
  private share = 0;
  private last = 0;
  private playing = "";
  private second = 0; // of the sentence: up to here its pictures are due

  take(m: FacePicture, jpeg: ArrayBuffer) {
    this.label = m.label;
    this.counts.came++;
    if (this.playing === m.sound && m.at + 1 / 25 < this.second) return void this.counts.late++;
    let items = this.sentences.get(m.sound);
    if (!items) {
      this.sentences.set(m.sound, (items = []));
      if (this.sentences.size > KEEP) this.forget([...this.sentences.keys()].find((id) => id !== this.playing)!);
    }
    const item: Item = { at: m.at, jpeg: new Blob([jpeg], { type: "image/jpeg" }), picture: null, expression: m.expression, head: m.head ?? null };
    if (m.at < FIRST) this.unpack(item);
    const at = items.findIndex((i) => i.at >= m.at);
    if (at < 0) items.push(item);
    else {
      const same = items[at].at === m.at;
      if (same) this.drop(items[at]);
      items.splice(at, same ? 1 : 0, item);
    }
  }

  /** The face at this moment. `spoken` null: he does not speak. */
  see(spoken: Spoken | null, clock = performance.now() / 1000): Seen | null {
    const passed = Math.min(0.1, Math.max(0, clock - this.last));
    this.last = clock;
    if (spoken) {
      // A sentence that was heard to its end is not needed any more. One that a question broke off stays: the lesson goes on in the middle of it.
      const before = this.playing;
      if (before && before !== spoken.id && (this.sentences.get(before)?.at(-1)?.at ?? 0) < this.second + 0.5) this.forget(before);
      const second = spoken.seconds + EARLY;
      this.playing = spoken.id;
      this.second = second;
      const items = this.sentences.get(spoken.id) ?? [];
      for (const i of items) if (i.jpeg && i.at < second + UNPACK && i.at > second - 0.06) this.unpack(i);
      // The picture of this moment, never an older one in its place: while it is still being unpacked, the one on the screen stays.
      const item = due(items, second);
      if (item?.picture && item !== this.now && spoken.seconds - item.at > OLD) this.counts.old++;
      else if (item?.picture) {
        const old = this.now;
        this.now = item;
        this.fits = clock - (second - item.at);
        if (old !== item) {
          this.counts.shown++;
          this.counts.behind = Math.max(this.counts.behind, spoken.seconds - item.at);
          if (old && !this.held(old)) old.picture?.close();
        }
      }
      while (items.length > 1 && items[0].at < second - LOST - 0.2) this.drop(items.shift()!);
    }
    const stays = !!spoken && clock - this.fits < LOST;
    this.share = Math.max(0, Math.min(1, this.share + (stays ? passed / COMES : -passed / GOES)));
    if (!this.now?.picture || this.share <= 0) return null;
    return { picture: this.now.picture, expression: this.now.expression, head: this.now.head, share: this.share };
  }

  /** There are pictures of this sentence. */
  has(sound: string) {
    return !!this.sentences.get(sound)?.length;
  }

  private held(item: Item) {
    for (const items of this.sentences.values()) if (items.includes(item)) return true;
    return false;
  }

  private unpack(i: Item) {
    const jpeg = i.jpeg!;
    i.jpeg = null;
    void createImageBitmap(jpeg).then((p) => (i.picture = p)).catch(() => undefined);
  }
  private drop(i: Item) {
    if (i !== this.now) i.picture?.close();
  }
  private forget(id: string) {
    this.sentences.get(id)?.forEach((i) => this.drop(i));
    this.sentences.delete(id);
  }
  dispose() {
    for (const id of [...this.sentences.keys()]) this.forget(id);
    this.now?.picture?.close();
    this.now = null;
  }
}
