import { useSyncExternalStore } from "react";
import { call, Refused, standIn } from "../../kit/api";
import type { Eye } from "../../../seeing/eye";
import { telling, word, type Word } from "./attention";
import { model } from "./counter";

/**
 * The camera of the student's own device in a class. It opens only after the student's click and after every yes of the service, it has no sound, and its picture stays in this page:
 * src/seeing looks at it in a worker that has no way out, with two networks that cannot read an expression. One word goes out (attention.ts). One camera for the whole page.
 */
export interface Own {
  step: "off" | "opening" | "on";
  session: string;
  word: Word;
  stream?: MediaStream;
  /** Why it went off by itself. */
  ended?: Refused;
}
let now: Own = { step: "off", session: "", word: "unknown" };
const heard = new Set<() => void>();
/** So long what was seen is still true. A busy computer looks less often, and then nobody knows, which is said too. */
const OLD = 10_000;
const set = (to: Partial<Own>) => ((now = { ...now, ...to }), heard.forEach((h) => h()));
export const useOwn = () => useSyncExternalStore((h) => (heard.add(h), () => heard.delete(h)), () => now);

let stop: ((why?: unknown) => void) | undefined;
export const switchOff = () => stop?.();

/** Also while the page is being closed. */
const goodbye = (session: string) =>
  void fetch(`/school-api/camera/attention/${session}`, {
    method: "POST",
    keepalive: true,
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(standIn.get() && { "X-Stand-In": standIn.get() }) },
    body: JSON.stringify({ word: "stop" }),
  }).catch(() => undefined);

export function switchOn(session: string) {
  if (stop) return;
  let stream: MediaStream | undefined, eye: Eye | undefined, clock: Worker | undefined, second = 0, asked = false, looked = 0;
  const tells = telling({
    now: () => performance.now(),
    say: (what) => call("POST", `/camera/attention/${session}`, { word: what }),
    over: (why) => {
      stop = undefined;
      clock?.terminate();
      clearInterval(second);
      removeEventListener("pagehide", close);
      eye?.close();
      stream?.getTracks().forEach((track) => track.stop()); // first the camera, then the words
      if (asked) goodbye(session);
      set({ step: "off", stream: undefined, word: "unknown", ended: why === undefined ? undefined : why instanceof Refused ? why : new Refused(400, { say: "The camera is off.", do: "", code: String(why) }) });
    },
  });
  const close = () => tells.finish();
  stop = tells.finish;
  addEventListener("pagehide", close);
  set({ step: "opening", session, word: "unknown", ended: undefined });
  const gone = () => stop !== tells.finish;
  const sees = (what: Word) => {
    tells.is(what);
    if (now.step === "on" && what !== now.word) set({ word: what });
  };
  const tick = () => {
    if (performance.now() - looked > OLD) sees("unknown");
    tells.tick();
  };
  void (async () => {
    await call("POST", `/camera/attention/${session}`, { word: "unknown" }); // every yes, before the browser asks for the camera
    asked = true;
    if (gone()) return goodbye(session);
    clock = new Worker(new URL("./clock.ts", import.meta.url), { type: "module" }); // behind another page the timers of this one come once in a minute, and a no must be heard there too
    clock.onmessage = tick;
    second = window.setInterval(tick, 1000); // in case the clock itself does not start
    const { Eye } = await import("../../../seeing/eye");
    if (gone()) return;
    const opened = await navigator.mediaDevices.getUserMedia({ audio: false, video: { width: { ideal: 640 }, height: { ideal: 360 }, facingMode: "user" } }).catch(() => undefined);
    if (gone()) return opened?.getTracks().forEach((track) => track.stop());
    if (!opened) return tells.finish("camera_closed");
    stream = opened;
    opened.getVideoTracks()[0]?.addEventListener("ended", () => tells.finish("camera_gone"));
    /** One picture that could not be read is no reason to switch off what the student switched on: it begins anew, twice at most. */
    const look = (again: number) => {
      eye = new Eye(opened, {
        models: ["faces", "things"],
        model: (name) => model(name === "faces" ? "heads" : "people"),
        every: 500, // twice a second is enough for "looks away for half a minute"
        rest: 2000,
        signs: (signs) => {
          looked = performance.now();
          sees(word(signs));
        },
        failed: (e) => !gone() && (again && !(e instanceof Refused && e.status >= 400) ? look(again - 1) : tells.finish("camera_loading")), // a network that is not there is not there the second time either
      });
    };
    set({ step: "on", stream: opened });
    look(2);
  })().catch((e) => tells.finish(e instanceof Refused ? e : "camera_silent"));
}
