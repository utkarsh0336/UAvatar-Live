import { useEffect, useRef, useState } from "react";
import type { Cues } from "../session/cues";
import { COMES_S, Life, Pace, type AliveMap, type Now } from "./alive";
import { createPainter, loadKeys, type Painter } from "./facePainter";

/** His eyelids when the live face comes or goes: closed at the moment of the change, so that nobody sees that the head is a little elsewhere. `ms` since they begin to close. */
const lids = (ms: number) => (ms < 0 || ms > 290 ? 0 : ms < 80 ? ms / 80 : ms < 130 ? 1 : (290 - ms) / 160);
const COMES_MS = COMES_S * 1000; // from the first sound to that: the first pictures of an answer are not shown (MIXED_FRAMES), and the sound needs a moment to the ear

/** Lies over the still portrait and moves it. Where it cannot run (no WebGL 2, another picture, less motion wished), the portrait below stays as it is. */
export function AlivePicture({ url, map, now, cues, onAlive }: { url: string; map: AliveMap; now: Now; cues?: Cues; onAlive?: (on: boolean) => void }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const state = useRef(now);
  state.current = now;
  const [on, setOn] = useState(false);
  useEffect(() => void onAlive?.(on), [on]); // eslint-disable-line react-hooks/exhaustive-deps -- void: React takes what an effect returns for its clean-up
  const [again, setAgain] = useState(0); // the graphics card was taken away and is back

  useEffect(() => {
    const el = canvas.current!;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let frame = 0, gone = false, painter: Painter | null = null, before = 0, shut = -1e9, was = state.current;
    const life = new Life(), pace = new Pace(), off = cues?.on((cue) => {
      life.take(cue);
      if (cue.type === "stopped" || (cue.type === "onset" && cues.listens)) before = 0; // seen with the next picture of the screen
    });
    if (cues?.reacts) life.take({ type: "reacts" });
    if (cues?.listens) life.take({ type: "listens" });
    const lost = (e: Event) => {
      e.preventDefault(); // else it never comes back
      cancelAnimationFrame(frame);
      setOn(false);
    };
    const back = () => setAgain((n) => n + 1);
    el.addEventListener("webglcontextlost", lost);
    el.addEventListener("webglcontextrestored", back);
    void (async () => {
      const image = new Image();
      image.src = url;
      const [keys] = await Promise.all([map.keys ? loadKeys(map.keys) : null, image.decode()]);
      if (gone) return;
      const drawer = (painter = createPainter(el, map, image, keys));
      if (!drawer) return;
      const draw = (ms: number) => {
        frame = requestAnimationFrame(draw);
        pace.screen(ms);
        if (ms - before < pace.every(state.current.covered && state.current.speaking) || !el.clientWidth) return;
        before = ms;
        const is = state.current, x = life.step(ms / 1000, is);
        if (is.cut && is.covered && is.speaking && !was.speaking) shut = ms + COMES_MS;
        else if (is.cut && was.covered && !is.covered) shut = ms;
        was = is;
        const drawn = pace.fine > 0 && drawer.draw({ ...x, lids: Math.max(x.lids, lids(ms - shut)) }, pace.fine);
        if (!drawn) cancelAnimationFrame(frame); // no room on the graphics card, or it is far too slow: the photo below is seen
        setOn(drawn);
        if (!drawn || !cues?.listens) return;
        cues.under?.(el);
        for (const what of life.shown()) is.covered || cues.seen?.(what);
        if (!is.covered) cues.drew?.();
      };
      frame = requestAnimationFrame(draw);
    })().catch(() => {}); // no picture: the page says so elsewhere
    return () => {
      gone = true;
      off?.();
      cancelAnimationFrame(frame);
      el.removeEventListener("webglcontextlost", lost);
      el.removeEventListener("webglcontextrestored", back);
      setTimeout(() => el.isConnected || painter?.free()); // the call is over: a browser keeps only a few of them, and some phones only one or two
    };
  }, [url, map, cues, again]);

  return <canvas ref={canvas} className="vs-call__alive" data-on={on} aria-hidden="true" />;
}
