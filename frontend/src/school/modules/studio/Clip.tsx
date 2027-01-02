import { useEffect, useRef, useState } from "react";
import { useTexts } from "../../kit/texts";
import { Icon } from "../../kit/ui";
import { drawCut, eachPicture, here } from "../classroom/cutout";
import { useFile, type From, type Made } from "./api";

/** The side of the cut-out picture: a little more than a tile of the page, so that a laptop draws ten of them at once. */
const SIDE = 360;

/**
 * A movement of module 1 as the class sees it: the avatar stands before the board. The film holds the colours above, on bright green, and the outline below
 * (white is the avatar); here he is cut out with it. It plays only while it can be seen, never by itself when the screen asks for less movement, and it can always be stopped.
 */
export function Clip({ avatar, item, label, from }: { avatar: string; item: Made; label: string; from?: From }) {
  const { t } = useTexts();
  const url = useFile(avatar, item.file, from);
  const film = useRef<HTMLVideoElement>(null), cut = useRef<HTMLCanvasElement>(null);
  const [playing, setPlaying] = useState(false);
  const [drawn, setDrawn] = useState(false);
  const stopped = useRef(matchMedia("(prefers-reduced-motion: reduce)").matches);

  useEffect(() => {
    const v = film.current, c = cut.current;
    if (!url || !v || !c) return;
    const draw = () => {
      if (v.readyState < 2 || !v.videoWidth) return;
      if (v.videoHeight > 1.5 * v.videoWidth) drawCut(v, c, SIDE);
      else c.getContext("2d")?.drawImage(v, 0, 0, SIDE, SIDE); // a film without an outline
      setDrawn(true);
    };
    const gone = here(c), end = eachPicture(v, draw);
    const seen = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) v.pause();
      else if (!stopped.current) void v.play().catch(() => undefined);
    });
    seen.observe(c);
    draw(); // its first picture stands there before anybody has scrolled to it
    return () => {
      seen.disconnect();
      end();
      v.pause();
      if (!v.isConnected) (v.removeAttribute("src"), v.load()); // else the browser keeps the film and its decoder for a while
      gone();
    };
  }, [url]);

  const press = () => {
    const v = film.current;
    if (!v) return;
    stopped.current = !v.paused;
    if (v.paused) void v.play().catch(() => undefined);
    else v.pause();
  };
  return (
    <figure className="sd-clip">
      <div className="sd-clip__room">
        {url && <video ref={film} src={url} muted loop playsInline preload="auto" aria-hidden="true" tabIndex={-1} onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} />}
        <canvas ref={cut} width={SIDE} height={SIDE} role="img" aria-label={label} />
        {drawn && (
          <button type="button" className="sd-clip__do" onClick={press} aria-label={`${t(playing ? "studio.voice.pause" : "studio.voice.play")}: ${label}`}>
            <Icon name={playing ? "pause" : "play"} size={18} />
          </button>
        )}
      </div>
      <figcaption>{label}</figcaption>
    </figure>
  );
}
