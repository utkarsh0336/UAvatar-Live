import { useEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "../../components/Icon";
import { fileUrl, type Avatar, type Clip, type Event, type Part, type Phase, type Problem, type Result } from "../api";
import { Shot, type OpenPage, type StudioPage } from "../ui";

export interface PageProps {
  avatar: Avatar;
  /** The last sentences of the service, the newest last. */
  news: Event[];
  open: OpenPage;
}
export type At = Exclude<StudioPage["at"], "start">;

export const running = (a: Pick<Avatar, "state">) => a.state === "checking" || a.state === "training";
/** Which work comes next or runs: before my first yes the pictures and voices, after it the training. */
export const phaseOf = (a: Avatar): Phase => a.before ?? (a.yes.first ? "training" : "checking");
/** The six parts are there to be judged. Before that it is about the pictures and voices. */
export const atSecond = (a: Avatar) => a.state === "second_yes" || a.state === "ready";
export const madeIn = (a: Avatar, phase: Phase): Result[] => (phase === "checking" ? [...a.pictures, ...a.voices] : [...a.poses, ...a.movements, ...a.expressions, ...a.others]);
/** Everything that belongs to a part, by its id. */
export const resultsOf = (a: Avatar, part: Part) =>
  part.made.map((item): Result & Partial<Clip> => {
    const [list, id] = item.split("/") as ["poses" | "movements" | "expressions" | "others", string];
    return a[list].find((r) => r.id === id)!;
  });
/** The name in a sentence, also while there is none yet. */
export const called = (a: Pick<Avatar, "name">) => a.name || "your avatar";
export const charged = (a: Avatar) => a.costs.reduce((sum, c) => sum + (c.example ? 0 : c.inr), 0);

export const rupees = (n: number) => `₹${Math.round(n).toLocaleString("en-IN")}`;
export function time(seconds: number) {
  const minutes = Math.max(1, Math.round(seconds / 60)), h = Math.floor(minutes / 60), m = minutes % 60;
  return [h && `${h} h`, (m || !h) && `${m} min`].filter(Boolean).join(" ");
}

export const Face = ({ avatar, alt = "" }: { avatar: { id: string; face: string }; alt?: string }) => <Shot url={fileUrl(avatar.id, avatar.face)} alt={alt} />;

/** Where the button of a problem leads. */
const LEADS: Record<Problem["do"], At | undefined> = { "": undefined, setup: undefined, go_on: "plan", check: "plan", train: "plan", places: "plan", photos: "photos", consent: "photos", approve: "check" };
/** The one button that helps with a problem. It leads to another page, or `here` says what it does on this one. */
export function Help({ problem, at, avatar, open, main = false, here = {} }: Pick<PageProps, "avatar" | "open"> & { problem: Problem | null; at: At; main?: boolean; here?: Partial<Record<Problem["do"], () => void>> }) {
  if (!problem?.do) return null;
  const to = LEADS[problem.do], act = here[problem.do] ?? (to && to !== at ? () => open({ at: to, id: avatar.id }) : undefined);
  return act ? (
    <button type="button" className={`hm-btn hm-btn--large ${main ? "hm-btn--main" : "hm-btn--line"}`} onClick={act}>
      {problem.button || "Show me"}
    </button>
  ) : null;
}

/** Where a result comes from, as long as it is not a real one of the module. */
export const Origin = ({ item }: { item: Result & { by_me?: boolean } }) => (item.by_me ? <span className="st-tag">Yours</span> : item.practice ? <span className="st-tag">Stand-in</span> : null);

const SIZE = 480;
/**
 * One clip on a light wall: its still picture, and after a click the film.
 * In the file the picture stands above its mask. Here both become one again, picture by picture: white in the mask is the teacher, black is the wall.
 */
export function Film({ id, clip, children }: { id: string; clip: Result; children?: ReactNode }) {
  const [on, setOn] = useState(false);
  const canvas = useRef<HTMLCanvasElement>(null);
  const url = fileUrl(id, clip.file);
  useEffect(() => {
    if (!on) return;
    const film = Object.assign(document.createElement("video"), { src: url, muted: true, loop: true, playsInline: true });
    const both = Object.assign(document.createElement("canvas"), { width: SIZE, height: 2 * SIZE }).getContext("2d", { willReadFrequently: true })!;
    let next = 0;
    const draw = () => {
      next = requestAnimationFrame(draw);
      const pen = canvas.current?.getContext("2d");
      if (!pen || film.readyState < 2) return;
      both.drawImage(film, 0, 0, SIZE, 2 * SIZE);
      const colour = both.getImageData(0, 0, SIZE, SIZE), mask = both.getImageData(0, SIZE, SIZE, SIZE).data;
      for (let i = 0; i < mask.length; i += 4) colour.data[i + 3] = mask[i];
      pen.putImageData(colour, 0, 0);
    };
    film.play().then(draw, () => setOn(false)); // a file that does not play: the still picture comes back
    return () => {
      cancelAnimationFrame(next);
      film.removeAttribute("src");
      film.load();
    };
  }, [on, url]);
  return (
    <span className="st-clip">
      {on ? <canvas ref={canvas} width={SIZE} height={SIZE} role="img" aria-label={`${clip.name}, playing`} /> : <Shot url={fileUrl(id, clip.preview || clip.file)} alt={clip.name} />}
      {clip.file.endsWith(".mp4") && (
        <button type="button" className="hm-round" aria-label={`${on ? "Stop" : "Play"}: ${clip.name}`} onClick={() => setOn(!on)}>
          <Icon name={on ? "pause" : "play"} size={14} />
        </button>
      )}
      {children}
    </span>
  );
}
