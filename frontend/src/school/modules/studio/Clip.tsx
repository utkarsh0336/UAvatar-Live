import { useEffect, useRef, useState } from "react";
import { useTexts } from "../../kit/texts";
import { Icon } from "../../kit/ui";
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
    const v = film.current, c = cut.current, x = c?.getContext("2d", { willReadFrequently: true });
    if (!url || !v || !c || !x) return;
    let id = 0, shown = -1;
    const draw = () => {
      if (v.readyState < 2 || !v.videoWidth || v.currentTime === shown) return;
      shown = v.currentTime;
      const two = v.videoHeight > 1.5 * v.videoWidth, high = two ? v.videoHeight / 2 : v.videoHeight;
      if (!two) x.drawImage(v, 0, 0, SIDE, SIDE);
      else {
        x.drawImage(v, 0, high, v.videoWidth, high, 0, 0, SIDE, SIDE);
        const outline = x.getImageData(0, 0, SIDE, SIDE).data;
        x.drawImage(v, 0, 0, v.videoWidth, high, 0, 0, SIDE, SIDE);
        const colour = x.getImageData(0, 0, SIDE, SIDE);
        for (let i = 3; i < colour.data.length; i += 4) colour.data[i] = outline[i - 3];
        x.putImageData(colour, 0, 0);
      }
      setDrawn(true);
    };
    const loop = () => (draw(), (id = requestAnimationFrame(loop)));
    const seen = new IntersectionObserver(([e]) => {
      cancelAnimationFrame(id);
      if (!e.isIntersecting) return v.pause();
      loop();
      if (!stopped.current) void v.play().catch(() => undefined);
    });
    seen.observe(c);
    v.addEventListener("loadeddata", draw); // its first picture stands there before anybody has scrolled to it
    draw();
    return () => (seen.disconnect(), v.removeEventListener("loadeddata", draw), cancelAnimationFrame(id), v.pause());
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
