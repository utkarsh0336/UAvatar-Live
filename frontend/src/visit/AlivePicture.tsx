import { useEffect, useRef, useState } from "react";
import type { Cues } from "../session/cues";
import { COMES_S, Life, type AliveMap, type Now } from "./alive";
import { createPainter, loadKeys } from "./facePainter";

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
    let frame = 0, gone = false, before = 0, shut = -1e9, was = state.current;
    const life = new Life(), off = cues?.on((cue) => life.take(cue));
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
      const painter = gone ? null : createPainter(el, map, image, keys);
      if (!painter) return;
      const draw = (ms: number) => {
        frame = requestAnimationFrame(draw);
        if (ms - before < 30 || !el.clientWidth) return; // 30 pictures a second are enough, and the battery lasts longer
        before = ms;
        const is = state.current, x = life.step(ms / 1000, is);
        if (is.cut && is.covered && is.speaking && !was.speaking) shut = ms + COMES_MS;
        else if (is.cut && was.covered && !is.covered) shut = ms;
        was = is;
        painter.draw({ ...x, lids: Math.max(x.lids, lids(ms - shut)) });
        setOn(true);
      };
      frame = requestAnimationFrame(draw);
    })().catch(() => {}); // no picture: the page says so elsewhere
    return () => {
      gone = true;
      off?.();
      cancelAnimationFrame(frame);
      el.removeEventListener("webglcontextlost", lost);
      el.removeEventListener("webglcontextrestored", back);
    };
  }, [url, map, cues, again]);

  return <canvas ref={canvas} className="vs-call__alive" data-on={on} aria-hidden="true" />;
}
