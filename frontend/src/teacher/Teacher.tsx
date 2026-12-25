/**
 * The page "#teacher" (only with VITE_TRAINER=1): an avatar of the module teaches its sample lesson at the smart board.
 * "#teacher/<avatar>" chooses the avatar, "#teacher/<avatar>/clips" plays the movements as clips instead of still pictures.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import type { Avatar, Lesson } from "../studio/api";
import { counted, lay, pageAt, penAt, strokeAt, type Cue } from "./board/board.ts";
import { Clip, classroom, drawBoard, Still, type Seen, type Teacher as Picture } from "./player/layers.ts";
import { Live } from "./player/live.ts";
import { prepare, sceneAt, stepBack, type Geometry, type Scene, type View } from "./player/scene.ts";
import "./teacher.css";

const BASE = "/trainer";
const file = (avatar: string, path: string) => `${BASE}/avatars/${avatar}/files/${path}`;
const get = async <T,>(path: string): Promise<T> => {
  const r = await fetch(`${BASE}${path}`);
  if (!r.ok) throw new Error(`${r.status}`);
  return r.json();
};

interface Loaded {
  avatar: Avatar;
  lesson: Lesson;
  /** The stage and the poses (timeline.json); the cues come from the live session. */
  geometry: Geometry;
  folder: string;
  practice: boolean;
}

/** The first avatar with a finished sample lesson, or the one that the address names. */
async function load(wanted: string): Promise<Loaded | string> {
  const all = await get<{ id: string }[]>("/avatars").catch(() => null);
  if (!all) return "The service on this PC does not answer. Start it with: python -m trainer start";
  for (const { id } of wanted ? all.filter((a) => a.id === wanted) : all) {
    const avatar = await get<Avatar>(`/avatars/${id}`).catch(() => null);
    const lesson = avatar?.others.find((r) => r.id === "lesson" && r.state === "done" && r.file);
    if (!avatar || !lesson) continue;
    const folder = lesson.file.replace(/[^/]+$/, "");
    const [text, geometry] = await Promise.all([get<Lesson>(`/avatars/${id}/files/${lesson.file}`), get<Geometry>(`/avatars/${id}/files/${folder}timeline.json`)]);
    return { avatar, lesson: text, geometry, folder, practice: !!lesson.practice || avatar.poses.some((p) => p.practice) };
  }
  return wanted ? `The avatar “${wanted}” has no finished sample lesson yet.` : "No avatar has a finished sample lesson yet. Train one first, in practice mode if you like.";
}

/** The words of a sentence, for the caption. */
function words(lesson: Lesson, cue: Cue | null) {
  const step = cue && lesson.steps.find((s) => s.id === cue.step);
  return step ? step.say || step.parts.map((p) => p.say).join(" ") : "";
}

export function TeacherPage() {
  const [address] = useState(() => window.location.hash.replace(/^#teacher\/?/, "").split("/"));
  const [loaded, setLoaded] = useState<Loaded | string | null>(null);
  useEffect(() => {
    void load(address[0] ?? "").then(setLoaded);
  }, [address]);
  if (!loaded) return <main className="tc-page"><p className="tc-note">The lesson is loading.</p></main>;
  if (typeof loaded === "string") return <main className="tc-page"><p className="tc-note">{loaded}</p></main>;
  return <Player {...loaded} clips={address[1] === "clips"} />;
}

/** The frame of a clip on the stage (poses.json, clip_frame.covers). */
const CLIP_FRAME: [number, number, number, number] = [0, -40, 960, 960];

function Player({ avatar, lesson, geometry: base, practice, clips, folder }: Loaded & { clips: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null), frame = useRef<HTMLDivElement>(null);
  const clock = useRef({ t: 0, from: 0, since: 0, playing: false, waiting: false });
  // The plan comes from the live session of the service, a few seconds ahead; the clock is here.
  const line = useRef<Live | null>(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const where = `${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.host}${BASE}/avatars/${avatar.id}/live`;
    const live = (line.current = new Live(where, lesson.id, () => setVersion((v) => v + 1)));
    const ready = setInterval(() => live.send({ type: "ready", until: clock.current.t }), 500);
    return () => {
      clearInterval(ready);
      live.close();
    };
  }, [avatar.id, lesson.id]);
  const cues = useMemo(() => line.current?.cues ?? [], [version]); // eslint-disable-line react-hooks/exhaustive-deps
  const geometry = useMemo(() => ({ ...base, cues }), [base, cues]);
  const board = useMemo(() => lay(lesson, cues, base.stage), [lesson, cues, base.stage]);
  const [shown, setShown] = useState({ t: 0, playing: false, say: "", view: "board" as View, page: 0, pages: 1 });
  const [view, setView] = useState<"auto" | View>("auto");
  const [lookAt, setLookAt] = useState<number | null>(null); // an older page that I look at
  const moments = useMemo(() => prepare(geometry, board), [geometry, board]);
  const room = useMemo(() => classroom(geometry.stage), [geometry]);
  const poses = useMemo(() => Object.fromEntries(Object.entries(geometry.poses).filter(([, p]) => p.file).map(([id, p]) => [id, new Still(file(avatar.id, p.file))])), [geometry, avatar.id]);
  const clipsOf = useRef(new Map<string, Picture>());
  // The sounds lie beside the lesson, one for each step. Only the next ones load: thirty sounds that load at once hold every connection, and then no clip can jump.
  const sounds = useMemo(() => new Map(lesson.steps.filter((s) => s.audio).map((s) => [s.id, Object.assign(new Audio(), { preload: "none", src: file(avatar.id, folder + s.audio) })])), [lesson, avatar.id, folder]);
  const voice = useRef<HTMLAudioElement | null>(null);

  /** The clip of a movement: made ready a little before it is needed. */
  const clipFor = (id: string) => {
    const made = avatar.movements.find((m) => m.id === id && m.file);
    if (!clips || !made) return null;
    let c = clipsOf.current.get(id);
    if (!c) clipsOf.current.set(id, (c = new Clip(file(avatar.id, made.file))));
    return c;
  };

  /** What is seen of him at this moment: the clip of the movement, or still pictures, of which one turns into the next in the middle of a movement. */
  const seenAt = (scene: Scene, playing: boolean): Seen[] => {
    const m = scene.movement, clip = m && clipFor(m.id), frame = (pose: string) => geometry.poses[pose]?.frame ?? [0, -40, 960, 960];
    if (m && clip && clip.showing?.()) {
      const seconds = m.part * m.seconds * (geometry.cues.find((x) => x.id === m.id && x.what === "movement")?.speed ?? 1);
      if (playing) clip.play?.(seconds, 1);
      else clip.pause?.();
      return [{ who: clip, seconds, share: 1, frame: CLIP_FRAME }];
    }
    const { from, to, k } = scene.shown, seen: Seen[] = [];
    const first = k >= 1 || from === to ? to : from;
    if (poses[first]) seen.push({ who: poses[first], seconds: 0, share: 1, frame: frame(first) });
    if (poses[to] && k > 0 && k < 1 && to !== from) seen.push({ who: poses[to], seconds: 0, share: k, frame: frame(to) });
    return seen;
  };

  /** For the test: how much of each line of the page he covers at this second (0 to 1), from his opaque pixels. */
  const covered = (t: number) => {
    const scene = sceneAt(geometry, board, moments, t), [W, H] = geometry.stage.size;
    const only = Object.assign(document.createElement("canvas"), { width: W, height: H }), ctx = only.getContext("2d", { willReadFrequently: true })!;
    for (const { who, seconds, frame } of seenAt(scene, false)) who.draw(ctx, seconds, frame[0] + scene.offset[0], frame[1] + scene.offset[1], frame[2], frame[3]);
    const page = board.pages[pageAt(board, t)];
    return page.lines.map((l) => {
      const ink = l.boxes.filter((b) => b.right - b.left > 1 && b.right <= W);
      let hidden = 0;
      for (const b of ink) {
        const d = ctx.getImageData(Math.round(b.left), Math.round(b.top), Math.max(1, Math.round(b.right - b.left)), Math.max(1, Math.round(b.bottom - b.top))).data;
        let opaque = 0;
        for (let i = 3; i < d.length; i += 4) if (d[i] > 128) opaque++;
        if (opaque > d.length / 4 / 3) hidden++; // a third of a sign behind him: it cannot be read
      }
      return { line: l.line, step: l.step, text: l.text, hidden: ink.length ? hidden / ink.length : 0 };
    });
  };

  useEffect(() => {
    const ctx = canvas.current!.getContext("2d")!;
    let frameId = 0;
    const tick = () => {
      const c = clock.current, planned = line.current?.until ?? 0;
      if (c.playing) {
        c.t = Math.min(geometry.length, c.from + (performance.now() - c.since) / 1000);
        // Further than the plan reaches: he waits there until the next plan comes.
        c.waiting = c.t > planned && planned < geometry.length - 0.01;
        if (c.waiting) Object.assign(c, { t: planned, from: planned, since: performance.now() });
      }
      let t = c.t;
      const scene = sceneAt(geometry, board, moments, t);
      // The voice: the sentence of this second plays from the right place; the clock follows it.
      const sound = scene.say ? sounds.get(scene.say.step) ?? null : null, playing = voice.current;
      if (playing && playing !== sound) playing.pause();
      if (sound && c.playing && !c.waiting) {
        const inside = t - scene.say!.at;
        if (sound.paused || playing !== sound) {
          sound.currentTime = inside;
          void sound.play().catch(() => undefined);
        } else if (Math.abs(sound.currentTime - inside) > 0.12) {
          c.from = scene.say!.at + sound.currentTime;
          c.since = performance.now();
          t = c.t = c.from;
        }
      } else sound?.pause();
      voice.current = sound;
      if (c.playing) line.current?.drawn(strokeAt(board, t));
      if (c.playing && t >= geometry.length) c.playing = false;
      // Load the next movement and the next sentences early.
      for (const m of geometry.cues) if (m.what === "movement" && m.at > t && m.at < t + 3) clipFor(m.id);
      for (const cue of geometry.cues) {
        const s = cue.what === "say" && cue.at + cue.seconds > t && cue.at < t + 5 ? sounds.get(cue.step) : null;
        if (s && s.preload !== "auto") s.preload = "auto";
      }
      const page = lookAt ?? pageAt(board, t), want = view === "auto" ? scene.view : view;
      const stage = geometry.stage.size;
      if (want === "close" && poses.face) {
        // The close-up fills the picture: its photo is cut to the width of the stage, the face a little above the middle.
        const [x, , w, h] = geometry.poses.face.frame, scale = stage[0] / w;
        ctx.fillStyle = "#d9d8d3";
        ctx.fillRect(0, 0, stage[0], stage[1]);
        poses.face.draw(ctx, 0, x * scale, (stage[1] - h * scale) * 0.35, w * scale, h * scale);
      } else {
        drawBoard(ctx, room, geometry.stage, board, page, t, seenAt(scene, c.playing), scene.offset);
      }
      (window as unknown as { __teacher: unknown }).__teacher = { ...scene, page, pages: board.pages.length, strokes: board.pages[page].strokes.filter((s) => s.start <= t).length };
      setShown((s) => {
        const next = { t: Math.round(t * 10) / 10, playing: c.playing, say: words(lesson, scene.say), view: want, page, pages: pageAt(board, t) + 1 };
        return JSON.stringify(s) === JSON.stringify(next) ? s : next;
      });
      frameId = requestAnimationFrame(tick);
    };
    frameId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frameId);
  }, [geometry, board, moments, room, poses, sounds, lesson, view, lookAt]);

  useEffect(() => () => {
    clipsOf.current.forEach((c) => c.dispose?.());
    for (const s of sounds.values()) s.pause();
  }, [sounds]);

  /** Stop happens here at once: the voice and the pen stop in this frame. The server hears of it after that. */
  const go = (t: number, playing = clock.current.playing) => {
    const was = clock.current.playing;
    Object.assign(clock.current, { t, from: t, since: performance.now(), playing, waiting: false });
    if (!playing) for (const s of sounds.values()) s.pause();
    setLookAt(null);
    if (was && !playing) line.current?.send({ type: "pause", at: strokeAt(board, t) ?? { step: sceneAt(geometry, board, moments, t).step, part: 0, stroke: 0 } });
    if (!was && playing) line.current?.send({ type: "go_on" });
  };
  const toggle = () => (clock.current.playing ? go(clock.current.t, false) : go(clock.current.t >= geometry.length ? 0 : clock.current.t, true));
  const minutes = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
  // The test drives the clock through this, the same way as the buttons do.
  (window as unknown as { __lesson: unknown }).__lesson = {
    go, length: geometry.length, cues: geometry.cues, poses: geometry.poses, stage: geometry.stage, covered,
    live: () => { const l = line.current!; return { open: l.open, until: l.until, lost: l.lost, back: l.back, stroke: l.stroke, problem: l.problem, waiting: clock.current.waiting }; },
    cut: () => line.current?.cut(),
    /** For the test: the whole plan from the session, as the browser would get it while the lesson runs. */
    learn: async () => {
      const l = line.current!;
      for (let i = 0; i < 200 && !l.open; i++) await new Promise((r) => setTimeout(r, 50));
      for (let t = 0; l.until < geometry.length - 0.01 && t < geometry.length + 12; t += 6) {
        const before = l.until;
        l.send({ type: "ready", until: t });
        for (let i = 0; i < 100 && l.until === before && t + 3 > before; i++) await new Promise((r) => setTimeout(r, 20));
      }
    },
    drawn: (t: number) => seenAt(sceneAt(geometry, board, moments, t), false).filter((x) => x.share > 0).length,
    /** How much of the stage he covers at this second, and how much of that is fully opaque: a clip cut out by its mask covers a part, never all. */
    opaque: async (t: number) => {
      const scene = sceneAt(geometry, board, moments, t), m = scene.movement && clipFor(scene.movement.id);
      if (m) await m.ready;
      for (let i = 0; i < 20 && m && !m.showing?.(); i++) await new Promise((r) => setTimeout(r, 100));
      seenAt(scene, false); // a paused clip seeks to its picture
      await new Promise((r) => setTimeout(r, 400));
      const seen = seenAt(scene, false);
      const [W, H] = geometry.stage.size, only = Object.assign(document.createElement("canvas"), { width: W, height: H }), ctx = only.getContext("2d", { willReadFrequently: true })!;
      for (let i = 0; i < 2; i++) {
        // The first drawing of a paused clip starts its seek; the second shows the picture it found.
        ctx.clearRect(0, 0, W, H);
        for (const { who, seconds, frame } of seen) who.draw(ctx, seconds, frame[0], frame[1], frame[2], frame[3]);
        for (let k = 0; !i && k < 50 && !seen.every((x) => !(x.who instanceof Clip) || x.who.settled(x.seconds)); k++) {
          await new Promise((r) => setTimeout(r, 100));
          for (const { who, seconds } of seen) who.draw(ctx, seconds, 0, 0, 1, 1);
        }
      }
      const d = ctx.getImageData(0, 0, W, H).data;
      let n = 0;
      for (let i = 3; i < d.length; i += 4) if (d[i] > 128) n++;
      const clip = seen.find((x) => x.who instanceof Clip);
      return { clip: !!clip, share: n / (W * H), state: clip ? { ...(clip.who as Clip).state(), want: clip.seconds, frame: clip.frame } : null };
    }, counted: (t: number) => counted(board, t),
    all: board.pages.reduce((n, p) => n + p.strokes.length, 0), scene: (t: number) => ({ ...sceneAt(geometry, board, moments, t), pen: penAt(board, t) }),
    groups: board.groups.map((g) => ({ step: g.step, start: g.start, end: g.end })), lines: board.pages.map((p) => p.lines.map((l) => ({ line: l.line, step: l.step, text: l.text }))),
    ready: () => Promise.all(Object.values(poses).map((p) => p.ready)),
  };

  return (
    <main className="tc-page">
      <header className="tc-head">
        <h1>{lesson.title}</h1>
        <p className="tc-who">
          {avatar.name}, {avatar.person === "ai" ? "an AI teacher, not a real person" : "an avatar"}
          {practice && <span className="tc-label">Practice: still pictures and a stand-in voice</span>}
        </p>
      </header>
      <div className="tc-frame" ref={frame}>
        <canvas ref={canvas} width={geometry.stage.size[0]} height={geometry.stage.size[1]} aria-label={`${avatar.name} teaches at the smart board`} role="img" />
        <p className="tc-caption" aria-live="polite">{shown.say}</p>
      </div>
      <div className="tc-controls" role="group" aria-label="The lesson">
        <button type="button" onClick={toggle}>{shown.playing ? "Pause" : shown.t > 0 && shown.t < geometry.length ? "Go on" : "Play"}</button>
        <button type="button" onClick={() => {
          line.current?.send({ type: "back" });
          go(stepBack(geometry, clock.current.t));
        }}>One step back</button>
        <span className="tc-time">{minutes(shown.t)} / {minutes(geometry.length)}</span>
        <span className="tc-views" role="group" aria-label="View">
          {(["auto", "close", "board"] as const).map((v) => (
            <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)}>
              {{ auto: "As the lesson says", close: "Close-up", board: "Board" }[v]}
            </button>
          ))}
        </span>
        {shown.pages > 1 && (
          <span className="tc-views" role="group" aria-label="Pages of the board">
            {Array.from({ length: shown.pages }, (_, i) => (
              <button key={i} type="button" aria-pressed={shown.page === i} onClick={() => setLookAt(i === pageAt(board, clock.current.t) ? null : i)}>
                Page {i + 1}
              </button>
            ))}
          </span>
        )}
        <button type="button" onClick={() => void frame.current?.requestFullscreen?.()}>Full screen</button>
      </div>
    </main>
  );
}
