/**
 * His picture as one film for all screens, when the line is LiveKit (school/modules/online/line.py and picture.py). A film carries no words, and every browser shows his lips by its own
 * sound; so each picture has a number, in a strip of light and dark fields under it, and the words come beside it under the same number. Here both are put together again, and the page
 * gets a picture as it gets one over the own line: `take(words, jpeg)`.
 *
 * The program library of LiveKit for the browser is not installed (docs/school/papers/ONLINE.md). When it is missing, when the server is away, or when no picture comes for a few seconds,
 * `carries` is false and the page goes on with the own line. WRITTEN AND TRIED WITH STAND-INS ONLY: no film has ever come through a real LiveKit to this page.
 */
export const FIELDS = 20, STRIP = 32, TEACHER = "ai-teacher";
/** Seconds without a picture on this line: then the own one takes over. */
export const SILENT = 4;
const KEEP = 500; // words that wait for their picture

/** The number of a picture from the light of its fields, or null when one was lost. The same as `number` in picture.py. */
export function numberOf(light: boolean[]): number | null {
  const bits = light.slice(2, 18);
  if (light.length !== FIELDS || !light[0] || light[1] || light[19] || (bits.filter(Boolean).length % 2 === 1) !== light[18]) return null;
  return bits.reduce((n, on) => n * 2 + (on ? 1 : 0), 0);
}

/** The light in the middle of each field of the strip. `points`: the rows of the strip, four bytes for a point, as a canvas gives them. */
export function fieldsOf(points: ArrayLike<number>, width: number, rows: number): boolean[] {
  const y = Math.floor(rows / 2);
  return Array.from({ length: FIELDS }, (_, f) => points[(y * width + Math.floor(((f + 0.5) * width) / FIELDS)) * 4] > 127);
}

export type Words = Record<string, unknown> & { n: number };
export interface Seat {
  line: "own" | "livekit";
  url: string;
  token: string;
  seconds: number;
  speaks: boolean;
  /** The other line is set but away: ask again after so many seconds. */
  again: number;
}
interface Person {
  identity: string;
}
interface Track {
  kind: string;
  attach(): HTMLMediaElement;
  detach(): HTMLMediaElement[];
}
/** What this page needs of the library `livekit-client`. From memory of its public documents; the names of the events are their values. */
export interface Room {
  on(what: "trackSubscribed" | "trackUnsubscribed", does: (track: Track, publication: unknown, who: Person) => void): unknown;
  on(what: "dataReceived", does: (data: Uint8Array, who?: Person, kind?: unknown, topic?: string) => void): unknown;
  on(what: "disconnected", does: () => void): unknown;
  connect(url: string, token: string): Promise<void>;
  disconnect(): Promise<void> | void;
  localParticipant: { setMicrophoneEnabled(on: boolean): Promise<unknown> };
}
export interface Needs {
  room(): Promise<Room>;
  /** Watches a film and gives every picture of it as it comes: the number, and the picture without its strip. Returns how to stop. */
  watch(film: HTMLMediaElement, on: (n: number | null, jpeg: () => Promise<ArrayBuffer | null>) => void): () => void;
  take(words: Record<string, unknown>, jpeg: ArrayBuffer): void;
  clock(): number;
}

export class Film {
  private words = new Map<number, Words>();
  private room: Room | null = null;
  private stop = () => {};
  private last = -SILENT;
  private sounds: HTMLMediaElement[] = [];
  /** Called when LiveKit sent this page out or its line broke. */
  onGone = () => {};

  private needs: Needs;
  constructor(needs: Needs) {
    this.needs = needs;
  }

  /** Pictures come on this line now. */
  get carries() {
    return this.needs.clock() - this.last < SILENT;
  }

  async join(seat: Seat): Promise<boolean> {
    try {
      const room = (this.room = await this.needs.room());
      room.on("dataReceived", (data, who, _, topic) => {
        // only what the one brings who may bring it: a student has no right to send words, and if one ever had, they would be thrown away here
        if (who?.identity === TEACHER && topic === "picture") this.keep(data);
      });
      room.on("trackSubscribed", (track, _, who) => {
        if (track.kind === "video" && who.identity === TEACHER) (this.stop(), (this.stop = this.needs.watch(track.attach(), (n, jpeg) => void this.came(n, jpeg))));
        else if (track.kind === "audio" && who.identity !== TEACHER) this.sounds.push(track.attach()); // a student whom the teacher lets speak
      });
      room.on("trackUnsubscribed", (track) => void (this.sounds = this.sounds.filter((s) => !track.detach().includes(s))));
      room.on("disconnected", () => (this.end(), this.onGone()));
      await room.connect(seat.url, seat.token);
      return true;
    } catch {
      this.leave();
      return false;
    }
  }

  /** Only after the student has pressed the button himself, and only while the teacher lets him. */
  async microphone(on: boolean): Promise<boolean> {
    try {
      await this.room?.localParticipant.setMicrophoneEnabled(on);
      return !!this.room;
    } catch {
      return false;
    }
  }

  private keep(data: Uint8Array) {
    try {
      const w = JSON.parse(new TextDecoder().decode(data)) as Words;
      if (typeof w.n !== "number") return;
      this.words.set(w.n, w);
      if (this.words.size > KEEP) this.words.delete(this.words.keys().next().value!);
    } catch {
      /* half a message is none */
    }
  }

  private async came(n: number | null, jpeg: () => Promise<ArrayBuffer | null>) {
    const w = n === null ? undefined : this.words.get(n);
    if (!w) return;
    this.words.delete(n!); // a film shows a picture twice when nothing new comes
    const picture = await jpeg();
    if (!picture) return;
    this.last = this.needs.clock();
    const { n: _, ...words } = w;
    this.needs.take(words, picture);
  }

  private end() {
    this.stop();
    this.stop = () => {};
    this.sounds.forEach((s) => s.remove());
    this.sounds = [];
    this.words.clear();
    this.last = -SILENT;
    void this.room?.localParticipant.setMicrophoneEnabled(false).catch(() => undefined);
    this.room = null;
  }

  leave() {
    const room = this.room;
    this.end();
    void room?.disconnect();
  }
}
