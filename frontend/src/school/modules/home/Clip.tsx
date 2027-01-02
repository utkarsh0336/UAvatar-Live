import { useEffect, useRef, useState } from "react";
import { useTexts } from "../../kit/texts";
import { Icon } from "../../kit/ui";
import { drawCut, eachPicture, here } from "../classroom/cutout";
import { useMedia, type MediaFile } from "./common";

const still = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * A clip of module 1 as he stands in the room: its file holds the colours above and the outline below, so it is cut out here, as in the class. Before it plays, the cut-out still picture of module 1 is shown. It never plays by itself when the screen asks for less movement, and it can always be stopped.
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
    const v = document.createElement("video"), c = canvas.current, gone = here(c);
    Object.assign(v, { muted: true, loop: true, playsInline: true, preload: "auto" });
    v.src = url;
    video.current = v;
    const end = eachPicture(v, () => void (drawCut(v, c) && setDrawn(true)));
    return () => {
      end();
      v.pause();
      v.removeAttribute("src");
      v.load();
      gone();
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
