import { Pace, Watcher, type Look, type Sign } from "./signs";
import type { Ask, Model, Models, Say } from "./worker";

/** The place where pictures are looked at: a worker that gets pictures and gives numbers. `close()` ends it, and everything it held is gone. */
export class Seer {
  private readonly worker = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
  private readonly waiting = new Map<number, { done: (s: Extract<Say, { look: unknown }>) => void; failed: (e: Error) => void }>();
  readonly ready: Promise<void>;
  private id = 0;

  /** `model`: gives one of the networks, from our own server. */
  constructor(names: Model[], model: (name: Model) => Promise<ArrayBuffer>) {
    this.ready = new Promise<void>((done, failed) => {
      this.worker.onerror = (e) => failed(new Error(e.message || "The place where pictures are looked at did not start."));
      this.worker.onmessage = ({ data }: { data: Say }) => {
        if ("ready" in data) return done();
        const one = data.id === undefined ? undefined : this.waiting.get(data.id);
        if (data.id !== undefined) this.waiting.delete(data.id);
        if ("failed" in data) return one ? one.failed(new Error(data.failed)) : failed(new Error(data.failed));
        one?.done(data);
      };
      Promise.all(names.map(model)).then((all) => this.worker.postMessage({ models: Object.fromEntries(names.map((n, i) => [n, all[i]])) as Models } satisfies Ask, all), failed);
    });
    this.ready.catch(() => {}); // whoever asks for a look hears of it
  }

  /** The picture is given away: this page does not have it any more, and the worker closes it. */
  async see(picture: ImageBitmap, what: { search?: boolean; things?: boolean; arms?: boolean } = {}) {
    await this.ready;
    const id = this.id++;
    return new Promise<Extract<Say, { look: unknown }>>((done, failed) => {
      this.waiting.set(id, { done, failed });
      this.worker.postMessage({ picture, id, ...what } satisfies Ask, [picture]);
    });
  }

  close() {
    this.worker.terminate();
  }
}

export interface Settings {
  models: Model[];
  model: (name: Model) => Promise<ArrayBuffer>;
  /** Called after each look with the signs that hold now, and once with an empty list when it ends or the page is hidden. */
  signs: (now: Sign[], look?: Look) => void;
  failed?: (e: Error) => void;
  /** Milliseconds between two looks, and between two looks for things and raised hands. */
  every?: number;
  rest?: number;
}

/**
 * Looks at the own camera picture as long as it is open. It takes the picture that the page shows anyway and opens no camera itself.
 * One look at a time: on a slow device it looks less often and never takes more than about half of one of the processor's cores.
 */
export class Eye {
  private readonly seer: Seer;
  private readonly film = document.createElement("video");
  private watcher = new Watcher();
  private timer = 0;
  private open = true;
  private readonly pace: Pace;

  constructor(stream: MediaStream, private readonly how: Settings) {
    this.pace = new Pace(how.rest);
    this.seer = new Seer(how.models, how.model);
    this.film.muted = this.film.playsInline = true;
    this.film.srcObject = new MediaStream(stream.getVideoTracks()); // never its sound
    void this.film.play().catch(() => undefined);
    this.seer.ready.then(() => this.look(), (e: Error) => (this.close(), how.failed?.(e)));
    document.addEventListener("visibilitychange", this.hidden);
  }

  /** A page that is not seen gets no fresh picture: then nothing is known, which is not the same as "gone". */
  private readonly hidden = () => {
    if (!document.hidden) return;
    this.watcher = new Watcher();
    this.how.signs([]);
  };

  private async look() {
    if (!this.open) return;
    const begin = performance.now(), { every = 170 } = this.how;
    if (!document.hidden && this.film.videoWidth && this.film.readyState >= 2) {
      try {
        const seen = await this.seer.see(await createImageBitmap(this.film), this.pace.next(begin));
        if (!this.open) return;
        const look = { ...seen.look, at: begin };
        this.pace.saw(look);
        if (!document.hidden) this.how.signs(this.watcher.look(look), look);
      } catch (e) {
        if (this.open) (this.close(), this.how.failed?.(e as Error));
        return;
      }
    }
    const took = performance.now() - begin;
    if (this.open) this.timer = window.setTimeout(() => void this.look(), Math.max(every - took, took, 30));
  }

  close() {
    if (!this.open) return;
    this.open = false;
    clearTimeout(this.timer);
    document.removeEventListener("visibilitychange", this.hidden);
    this.film.srcObject = null;
    this.seer.close();
    this.how.signs([]);
  }
}
