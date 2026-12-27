import { Refused, standIn } from "../../kit/api";
import type { Counted } from "./counting";
import type { Ask, Say } from "./worker";

/** One of the two networks, from our own service: never from the internet. */
async function model(name: "people" | "arms"): Promise<ArrayBuffer> {
  const answer = await fetch(`/school-api/camera/models/${name}`, { credentials: "same-origin", headers: standIn.get() ? { "X-Stand-In": standIn.get() } : {} }).catch(() => {
    throw new Refused(0, { say: "There is no connection.", do: "", code: "no_line" });
  });
  if (!answer.ok) throw new Refused(answer.status, await answer.json().catch(() => ({ say: "", do: "", code: "mistake" })));
  return answer.arrayBuffer();
}

/** The counting place of this page: a worker that gets pictures and gives numbers. `close()` ends it, and everything it held is gone. */
export class Counter {
  private readonly worker = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
  private readonly waiting = new Map<number, { done: (c: Counted) => void; failed: (e: Error) => void }>();
  private readonly ready: Promise<void>;
  private next = 0;
  private waited = () => {};

  constructor() {
    this.ready = new Promise<void>((done, failed) => {
      const wrong = (say: string) => new Refused(500, { say, do: "", code: "camera_counting" });
      this.worker.onerror = (e) => failed(wrong(e.message || "The counting did not start."));
      this.worker.onmessage = ({ data }: { data: Say }) => {
        if ("ready" in data) return done();
        if ("waited" in data) return this.waited();
        const one = data.id === undefined ? undefined : this.waiting.get(data.id);
        if ("failed" in data) return one ? one.failed(wrong(data.failed)) : failed(wrong(data.failed));
        this.waiting.delete(data.id);
        one?.done(data.counted);
      };
      Promise.all([model("people"), model("arms")]).then(([people, arms]) => this.send({ models: { people, arms } }, [people, arms]), failed);
    });
    this.ready.catch(() => {}); // whoever counts hears of it
  }

  private send(ask: Ask, give: Transferable[] = []) {
    this.worker.postMessage(ask, give);
  }

  opened = () => this.ready;

  /** The picture is given away: this page does not have it any more, and the counting place closes it after counting. */
  async count(picture: ImageBitmap): Promise<Counted> {
    await this.ready;
    const id = this.next++;
    return new Promise((done, failed) => {
      this.waiting.set(id, { done, failed });
      this.send({ picture, id }, [picture]);
    });
  }

  /** Waits, also when another page is in front of this one. */
  wait(ms: number): Promise<void> {
    return new Promise((done) => {
      this.waited = done;
      this.send({ wait: ms });
    });
  }

  close() {
    this.worker.terminate();
  }
}
