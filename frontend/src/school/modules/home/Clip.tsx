import { useEffect, useRef, useState } from "react";
import { useTexts } from "../../kit/texts";
import { Icon } from "../../kit/ui";
import { useMedia, type MediaFile } from "./common";

const still = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

/** One picture of a clip whose file holds the colours above and the outline below, cut out and drawn on the canvas. False: there is no picture yet. */
export function cutOut(v: HTMLVideoElement, c: HTMLCanvasElement | null) {
  if (!c || !v.videoWidth) return false;
  const side = v.videoWidth, half = v.videoHeight / 2;
  if (c.width !== side || c.height !== half) Object.assign(c, { width: side, height: half });
  const x = c.getContext("2d", { willReadFrequently: true });
  if (!x) return false;
  x.drawImage(v, 0, half, side, half, 0, 0, side, half);
  const mask = x.getImageData(0, 0, side, half).data;
  x.drawImage(v, 0, 0, side, half, 0, 0, side, half);
  const colour = x.getImageData(0, 0, side, half);
  for (let i = 3; i < colour.data.length; i += 4) colour.data[i] = mask[i - 3];
  x.putImageData(colour, 0, 0);
  return true;
}

/**
 * A clip of module 1 as he stands in the room: its file holds the colours above and the outline below, so it is cut out here, as module 1's own player does
 * without WebGL. Before it plays, the cut-out still picture of module 1 is shown. It never plays by itself when the screen asks for less movement, and it can always be stopped.
 */
export function CutClip({ clip, name, auto = false, big = false }: { clip: MediaFile; name: string; auto?: boolean; big?: boolean }) {
  const { t } = useTexts();
  const [playing, setPlaying] = useState(auto && !still());
  const [drawn, setDrawn] = useState(false);
  const picture = useMedia(clip.preview || undefined);
  const url = useMedia(playing || drawn ? clip.file : undefined);
  const canvas = useRef<HTMLCanvasElement>(null);
  const video = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    if (!url) return;
    const v = document.createElement("video");
    Object.assign(v, { muted: true, loop: true, playsInline: true, preload: "auto" });
    v.src = url;
    video.current = v;
    let id = 0, over = false;
    const draw = () => void (cutOut(v, canvas.current) && setDrawn(true));
    const loop = () => {
      if (over) return;
      if (!v.paused) draw();
      id = requestAnimationFrame(loop);
    };
    v.addEventListener("loadeddata", draw);
    v.addEventListener("seeked", draw);
    id = requestAnimationFrame(loop);
    return () => {
      over = true;
      cancelAnimationFrame(id);
      v.pause();
      v.removeAttribute("src");
      v.load();
      video.current = null;
    };
  }, [url]);

  useEffect(() => {
    const v = video.current;
    if (!v) return;
    if (playing) void v.play().catch(() => setPlaying(false));
    else v.pause();
  }, [playing, url]);

  return (
    <figure className={big ? "ho-cut ho-cut--big" : "ho-cut"}>
      <div className="ho-cut__stage">
        {picture && !drawn && <img src={picture} alt="" />}
        <canvas ref={canvas} hidden={!drawn} role="img" aria-label={name} />
        <button type="button" className="ho-cut__do" onClick={() => setPlaying(!playing)} aria-pressed={playing}
          aria-label={t(playing ? "home.clip.pause" : "home.clip.play", { name })}>
          <Icon name={playing ? "pause" : "play"} />
        </button>
      </div>
      <figcaption>{name}</figcaption>
    </figure>
  );
}
