import { Refused, standIn } from "../../kit/api";
import type { Counted } from "./counting";
import type { Ask, Say } from "./worker";

/** One of the small networks, from our own service: never from the internet. */
export async function model(name: "people" | "arms" | "heads"): Promise<ArrayBuffer> {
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
  private heads?: Promise<void>;

  constructor() {
    this.ready = new Promise<void>((done, failed) => {
      const wrong = (say: string) => new Refused(500, { say, do: "", code: "camera_counting" });
      this.worker.onerror = (e) => failed(wrong(e.message || "The counting did not start."));
      this.worker.onmessage = ({ data }: { data: Say }) => {
        if ("ready" in data) return done();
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
  async count(picture: ImageBitmap, front = false): Promise<Counted> {
    await this.ready;
    // the network for the heads comes only when the service says that they may be counted; until it is there, and without it, people and hands are counted as ever
    if (front) this.heads ??= model("heads").then((heads) => this.send({ heads }, [heads]), () => undefined);
    const id = this.next++;
    return new Promise((done, failed) => {
      this.waiting.set(id, { done, failed });
      this.send({ picture, id, front }, [picture]);
    });
  }

  close() {
    this.worker.terminate();
  }
}
