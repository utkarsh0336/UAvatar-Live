/**
 * The page "#teacher" (only with VITE_TRAINER=1): an avatar of the module teaches its sample lesson at the smart board.
 * "#teacher/<avatar>" chooses the avatar. A movement with a real clip plays it. Where one is missing he waits or writes in another real clip, else still pictures stand in, and
 * the page says how many there are. "#teacher/<avatar>/clips" plays also the drawn clips of practice mode.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import type { Avatar, Lesson } from "../studio/api";
import { counted, lay, pageAt, penAt, strokeAt, type Cue } from "./board/board.ts";
import { layNote, type Note } from "./board/note.ts";
import { Asking } from "./player/asking.ts";
import { Calling } from "./player/calling.ts";
import { talkTexts } from "./talk-texts.ts";
import { keepMath } from "../school/kit/parts.ts";
import { Clip, classroom, drawBoard, Still, type Seen } from "./player/layers.ts";
import { Live, type At } from "./player/live.ts";
import { CloseUp, closeAt, moodAt, type Speaks } from "./player/closeup.ts";
import { LiveFace, type Spoken } from "./player/face.ts";
import { groups, Place } from "./player/place.ts";
import { BACK_IN, Loudness, SILENT_IN, SOFT_IN, SOFTER } from "./player/room.ts";
import { headOf, OnBody } from "./player/onbody.ts";
import { Behind, Change, choose, chosen, OnHisBody, prepareFilms, restBetween, SAME, sentenceOf, through, type Choice, type Sentence, type Speaking, type SpeakingFilm } from "./player/speaking.ts";
import { fit, mayMove, prepare, saidAll, sceneAt, shows, standIn, stepBack, type Geometry, type Scene, type View } from "./player/scene.ts";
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
  geometry: Geometry & { films?: Speaking };
  folder: string;
  /** What of it is only practice, for the label. */
  practice: { still: boolean; voice: boolean };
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
    const practice = { still: avatar.poses.some((p) => p.practice), voice: !!lesson.practice };
    return { avatar, lesson: text, geometry, folder, practice };
  }
  return wanted ? `The avatar “${wanted}” has no finished sample lesson yet.` : "No avatar has a finished sample lesson yet. Train one first, in practice mode if you like.";
}

/** The words of a sentence, for the caption. */
function words(lesson: Lesson, cue: Cue | null) {
  const step = cue && lesson.steps.find((s) => s.id === cue.step);
  return step ? step.say || step.parts.map((p) => p.say).join(" ") : "";
}

/** What the page shows of a question. */
const asked = ({ active, mic, now, say, heard, caption, written, problem, note, clear }: Asking) => ({ active, mic, now, say, heard, caption, written, problem, note, clear });

export function TeacherPage() {
  const [address] = useState(() => window.location.hash.replace(/^#teacher\/?/, "").split("/"));
  const [loaded, setLoaded] = useState<Loaded | string | null>(null);
  useEffect(() => {
    void load(address[0] ?? "").then(setLoaded);
  }, [address]);
  if (!loaded) return <main className="tc-page" dir={talkTexts().dir} lang={talkTexts().lang}><p className="tc-note">{talkTexts().t("loading")}</p></main>;
  if (typeof loaded === "string") return <main className="tc-page"><p className="tc-note">{loaded}</p></main>;
  return <Player {...loaded} clips={address[1] === "clips"} />;
}

/** So many clips are ready at once. */
const CLIPS = 16;
/** The frame of a clip on the stage (poses.json, clip_frame.covers). */
const CLIP_FRAME: [number, number, number, number] = [0, -40, 960, 960];
/** The length of a clip that begins and ends in the same pose, and the place where this browser remembers the setting of the live face. */
const ONE_CLIP = 81 / 16, SPEAKS = "uavatar-trainer-speaks";
/** A film runs so long before the camera goes over to it, in seconds. */
const RUNS_IN = 0.3;
/** With "speak in the close-up" the side note on the board is shown for so many milliseconds; after that it stands below the picture. */
const NOTE_READ = 6000;

function Player({ avatar, lesson, geometry: base, practice, clips, folder }: Loaded & { clips: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null), frame = useRef<HTMLDivElement>(null);
  const clock = useRef({ t: 0, from: 0, since: 0, playing: false, waiting: false, stands: false });
  const place = useRef(new Place()); // where speech and board go on after a question (player/place.ts)
  const begins = useRef(new Map<string, number[]>()); // of each sentence that was cut: where its groups of words begin
  // The plan comes from the live session of the service, a few seconds ahead; the clock is here.
  const line = useRef<Live | null>(null);
  const [version, setVersion] = useState(0);
  // A question: the buttons of this drawing of the page stop the clock and let it go on.
  const buttons = useRef({ stop: (): At => ({ step: "", part: 0, stroke: 0 }), goOn: (_how: "here" | "again" | "next" = "here") => {} });
  const [asking] = useState(() => new Asking(() => line.current, () => buttons.current.stop(), (how) => buttons.current.goOn(how)));
  // The talk as on a call: the microphone stays open, the service hears when a student begins and has finished; he is silent here at once.
  const [calling] = useState(() => new Calling(() => line.current, asking, () => !!asking.voice || clock.current.playing, () => clock.current.playing || !!asking.voice, () => setVersion((v) => v + 1)));
  const talk = useMemo(() => talkTexts(), []);
  // The live face, on the body or in the close-up.
  const [face] = useState(() => new LiveFace());
  const [onBody] = useState(() => new OnBody());
  const [closeUp] = useState(() => new CloseUp());
  const [speaks, setSpeaks] = useState<Speaks>(() => (localStorage.getItem(SPEAKS) === "close" ? "close" : "body"));
  const noted = useRef<{ text: string; since: number; note: Note | null }>({ text: "", since: 0, note: null });
  const [question, setQuestion] = useState("");
  // A call as on a video call: his face, his captions, the status and the buttons in view together. The frame is made to fit above the bar (teacher.css);
  // when its foot is still under the bar, the page moves so that the frame stands at the top of the window.
  useEffect(() => {
    if (!calling.open || !frame.current) return;
    const box = frame.current.getBoundingClientRect(), bar = document.querySelector(".tc-call")?.getBoundingClientRect();
    if (bar && box.bottom > bar.top - 4 && box.top > 8) {
      window.scrollBy({ top: box.top - 8, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    }
  }, [calling.open]);
  useEffect(() => {
    const where = `${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.host}${BASE}/avatars/${avatar.id}/live`;
    const live = (line.current = new Live(where, lesson.id, () => setVersion((v) => v + 1)));
    live.asking = asking;
    live.face = face;
    live.calling = calling;
    const ready = setInterval(() => live.send({ type: "ready", until: clock.current.t }), 500);
    return () => {
      clearInterval(ready);
      calling.stop();
      asking.finish(false);
      live.close();
    };
  }, [avatar.id, lesson.id, asking, face, calling]);
  const cues = useMemo(() => line.current?.cues ?? [], [version]); // eslint-disable-line react-hooks/exhaustive-deps
  const clipsOf = useRef(new Map<string, Clip>());
  const moodNow = useRef(""); // the clip of the mood that plays in the close-up
  const [known, setKnown] = useState(0); // clips that are loaded: from then on it is known where his hand is in them
  // The real clip that a movement plays: its own, or one that stands in for it.
  const real = useMemo(() => avatar.movements.filter(shows).map((m) => m.id), [avatar.movements]);
  const plays = useMemo(() => new Map(avatar.movements.map((m) => [m.id, real.includes(m.id) ? m.id : standIn(m.id, real, base.ways)])), [avatar.movements, real, base.ways]);
  const geometry = useMemo<Geometry>(() => {
    const [left, top, side] = CLIP_FRAME, clipOf = (id: string) => clipsOf.current.get(plays.get(id) ?? "");
    const tips = (id: string, seconds: number): [number, number] | null | undefined => {
      const clip = clipOf(id), tip = clip?.showing() ? clip.tipAt(seconds) : null;
      return !plays.get(id) ? undefined : tip ? [left + tip[0] * side, top + tip[1] * side] : null;
    };
    const film = (id: string) => {
      const track = clipOf(id)?.track;
      return track && { rate: track.rate, pictures: track.tip.length, skip: track.skip };
    };
    return { ...base, cues, tips, film };
  }, [base, cues, known, plays]); // eslint-disable-line react-hooks/exhaustive-deps
  const board = useMemo(() => lay(lesson, cues, base.stage), [lesson, cues, base.stage]);
  const [shown, setShown] = useState({ t: 0, playing: false, say: "", view: "board" as View, page: 0, pages: 1, face: "", ask: asked(asking) });
  const [view, setView] = useState<"auto" | View>("auto");
  const [lookAt, setLookAt] = useState<number | null>(null); // an older page that I look at
  const moments = useMemo(() => prepare(geometry, board), [geometry, board]);
  const room = useMemo(() => classroom(base.stage), [base]);
  const poses = useMemo(() => Object.fromEntries(Object.entries(base.poses).filter(([, p]) => p.file).map(([id, p]) => [id, new Still(file(avatar.id, p.file))])), [base, avatar.id]);
  // The sounds lie beside the lesson, one for each step. Only the next ones load: thirty sounds that load at once hold every connection, and then no clip can jump.
  const sounds = useMemo(() => new Map(lesson.steps.filter((s) => s.audio).map((s) => [s.id, Object.assign(new Audio(), { preload: "none", src: file(avatar.id, folder + s.audio) })])), [lesson, avatar.id, folder]);
  const voice = useRef<HTMLAudioElement | null>(null);
  // Somebody may be speaking into the lesson (player/hearing.ts): its voice softer at once, silent as soon as it is a voice; then voice and pen stand still until it is clear what it was.
  const loud = useMemo(() => {
    let volume = 1;
    return new Loudness({ get volume() { return volume; }, set volume(x) { volume = x; for (const s of sounds.values()) s.volume = x; } });
  }, [sounds]);
  calling.lesson = {
    soft: () => loud.to(SOFTER, SOFT_IN),
    stands: () => loud.to(0, SILENT_IN, () => (clock.current.stands = clock.current.playing)),
    goesOn: () => {
      if (clock.current.stands) Object.assign(clock.current, { stands: false, from: clock.current.t, since: performance.now() });
      loud.to(1, BACK_IN);
    },
  };
  /** Where the groups of words of this sentence begin: found in its sound, while the student's question is answered. */
  const findGroups = (step: string) => {
    if (begins.current.has(step)) return;
    begins.current.set(step, lesson.steps.find((s) => s.id === step)?.parts.map((p) => p.at) ?? []);
    const src = sounds.get(step)?.src;
    if (src) void fetch(src).then((r) => r.arrayBuffer()).then((b) => new OfflineAudioContext(1, 1, 16000).decodeAudioData(b))
      .then((s) => begins.current.set(step, groups(s.getChannelData(0), s.sampleRate))).catch(() => undefined); // then the parts of its step have to do
  };
  // His speaking films (player/speaking.ts). Without them everything below that has to do with them does nothing.
  const spokenFilms = useMemo(() => chosen(base.films, clips), [base.films, clips]);
  // The plan of the session where it is there already, behind it the timeline of the lesson: so the camera is chosen from the beginning.
  const films = useMemo(() => {
    const until = cues.length ? line.current?.until ?? 0 : 0;
    return prepareFilms(spokenFilms, [...cues, ...base.cues.filter((c) => c.at >= until)], base.ways, base.length);
  }, [spokenFilms, cues, base]);
  const filmClips = useRef(new Map<string, Clip>()), waits = useRef<SpeakingFilm | null>(null); // the silent film that runs now
  const [change] = useState(() => new Change()), [behind] = useState(() => new Behind());
  const saying = useRef<{ voice: string; is: Sentence | null }>({ voice: "", is: null }); // the sentence of an answer that sounds, and which one of the films it is
  const waiting = useRef(false); // he waited in the last picture of the page
  const exact = useRef(false); // for the test and for drawing a film of the lesson: while the lesson stands still, the very picture of this second
  const filmClip = (f: SpeakingFilm) => {
    const all = filmClips.current;
    if (!all.has(f.id)) {
      const at = file(avatar.id, folder + f.file);
      const s = films.stretches.find((x) => x.film === f); // it waits where it is needed first, or a moment before that, to run already when it is seen
      all.set(f.id, new Clip(at, at.replace(/[^/]+$/, "clip.json"), s ? Math.max(0, s.starts - Math.min(RUNS_IN, s.from)) : f.sentences[0]?.at ?? 0));
    }
    return all.get(f.id)!;
  };
  /** A film of head and chest, on the rest of his body: as the one camera sees him. Without any film of his whole body it stays what it is. */
  const whole = useRef(new Map<string, { film: Clip; who: OnHisBody }>()), rest = useRef<Clip | null>(null);
  const onHisBody = (f: SpeakingFilm) => {
    const film = filmClip(f), of = f.near && spokenFilms.find((x) => !x.near), all = whole.current;
    if (!of) return film;
    rest.current ??= new Clip(file(avatar.id, folder + of.file));
    if (all.get(f.id)?.film !== film) all.set(f.id, { film, who: new OnHisBody(film, rest.current, of.place) });
    return all.get(f.id)!.who;
  };
  asking.rest = (before, next) => {
    const a = sentenceOf(spokenFilms, before), b = a && sentenceOf(spokenFilms, next, a.id);
    return b ? restBetween(spokenFilms, a.id, b.id) : 0;
  };

  /** A clip by its name. The one that was needed last stands at the end; the first ones go: a browser plays only so many videos on one page. */
  const clipOf = (id: string, make: () => Clip) => {
    const all = clipsOf.current, c = all.get(id) ?? make();
    all.delete(id);
    all.set(id, c);
    for (const [old, x] of all) {
      if (all.size <= CLIPS) break;
      x.dispose();
      all.delete(old);
    }
    return c;
  };
  /** A finished clip knows where his head and the tip are (clip.json beside it); one of practice mode does not. */
  const made = (m: { file: string; practice: boolean }, begin = 0) => new Clip(file(avatar.id, m.file), m.practice ? "" : file(avatar.id, m.file).replace(/[^/]+$/, "clip.json"), begin);
  /** The clip of a movement, if it has one: made ready a little before it is needed. `begin`: it waits at a later place, where he goes on after a piece was left out. */
  const clipFor = (movement: string, begin = 0) => {
    const played = plays.get(movement) ?? movement, m = avatar.movements.find((m) => m.id === played && m.file);
    if (!m || (m.practice ? !clips : !shows(m))) return null;
    return clipOf(begin ? `${played} from ${begin}` : played, () => {
      const c = made(m, begin);
      if (!m.practice) void c.ready.then(() => setKnown((n) => n + 1));
      return c;
    });
  };

  const calm = lesson.mood === "serious" ? "serious" : "neutral";
  /**
   * His mood in the close-up as a clip. The calm one runs on and on: also while the lesson stands still, and while he speaks without a live face.
   * In practice mode the still picture stands in, unless clips were asked for.
   */
  const moodClip = (t: number, speaks: boolean) => {
    const now = performance.now() / 1000, his = asking.attentive ?? asking.mood, asks = his && { id: his.id, seconds: now - his.since / 1000 };
    const mood = (asking.attentive && asks) || ((!speaks || (asking.active && asking.mood?.small)) && (asking.active ? asks : clock.current.playing && moodAt(geometry.cues, t, calm))) || { id: calm, seconds: 0 };
    const of = (id: string) => avatar.expressions.find((e) => e.id === id && e.file && (clips || !e.practice));
    const one = (mood.seconds < ONE_CLIP && of(mood.id)) || of(calm);
    moodNow.current = one ? `mood ${one.id}` : "";
    if (!one) return { id: mood.id, clip: null };
    const c = clipOf(moodNow.current, () => made(one)), seconds = one.id === calm ? now % ONE_CLIP : mood.seconds;
    if (!c.showing()) return { id: mood.id, clip: null };
    c.play(seconds, 1);
    return { id: mood.id, clip: { who: c, seconds, head: c.head } };
  };

  /** Which sentence sounds now, and how far it is: from the sound itself, because the lips follow it. */
  const spokenAt = (t: number): Spoken | null => {
    if (asking.stands || clock.current.stands) return null; // his mouth is closed while he listens whether somebody speaks
    if (asking.active) return asking.voice && !asking.mic ? { id: asking.voice.id, seconds: asking.voice.seconds() } : null;
    if (!clock.current.playing || clock.current.waiting) return null;
    const cue = geometry.cues.filter((c) => c.what === "say" && c.at <= t).pop(), sound = cue && sounds.get(cue.step);
    if (!cue) return null;
    return { id: cue.step, seconds: sound && !sound.paused && !sound.ended ? sound.currentTime : t - cue.at };
  };

  /** What is seen of him at this moment: the clip of the movement, or still pictures, of which one turns into the next in the middle of a movement. */
  const seenAt = (scene: Scene, playing: boolean): Seen[] => {
    const m = scene.movement, clip = m && !scene.soft ? clipFor(m.id) : null, frame = (pose: string) => geometry.poses[pose]?.frame ?? [0, -40, 960, 960];
    // His hand makes the strokes, around the tip that this picture has. `main`: the tip for which the scene has worked out the way of the hand.
    const arm = (tip: [number, number] | null | undefined, main = tip) =>
      tip && main && Math.hypot(...scene.arm) > 0.2
        ? { at: [tip[0] + scene.offset[0], tip[1] + scene.offset[1]] as [number, number], by: [scene.arm[0] + main[0] - tip[0], scene.arm[1] + main[1] - tip[1]] as [number, number] }
        : undefined;
    if (asking.active) {
      // In the answer he faces the class. While a student speaks he stays as he stood; with clips he makes the movement that the rules chose.
      if (asking.view && poses.ready) return [{ who: poses.ready, seconds: 0, share: 1, frame: frame("ready") }];
      const r = asking.react, c = r && clipFor(r.id), since = r ? (performance.now() - r.since) / 1000 : 0;
      if (c?.showing() && since < 81 / 16) {
        c.play(since, 1);
        return [{ who: c, seconds: since, share: 1, frame: CLIP_FRAME }];
      }
    }
    if (m && clip?.showing()) {
      const parts = m.pieces.map((p) => ({ ...p, who: p.from ? clipFor(m.id, p.from)! : clip })), tip = (into: number) => geometry.tips!(m.id, into) ?? geometry.poses[m.to]?.tip;
      // While the later part is not loaded yet, the clip itself goes there.
      const seen = (parts.every((p) => p.who.showing()) ? parts : [{ who: clip, into: m.into, share: 1 }]).map(({ who, into, share }): Seen => {
        if (playing) who.play(into, m.speed);
        else who.pause();
        return { who, seconds: into, share, frame: CLIP_FRAME, arm: arm(tip(into), tip(m.into)) };
      });
      if (seen.length === 1) return seen;
      clip.over.parts = seen;
      return [{ who: clip.over, seconds: m.into, share: 1, frame: CLIP_FRAME }];
    }
    const { from, to, k } = scene.shown, seen: Seen[] = [];
    const first = k >= 1 || from === to ? to : from, main = geometry.poses[k >= 0.5 ? to : from]?.tip; // both pictures hold the stylus at the same place
    if (poses[first]) seen.push({ who: poses[first], seconds: 0, share: 1, frame: frame(first), arm: arm(geometry.poses[first].tip, main) });
    if (poses[to] && k > 0 && k < 1 && to !== from) seen.push({ who: poses[to], seconds: 0, share: k, frame: frame(to), arm: arm(geometry.poses[to].tip, main) });
    return seen;
  };

  /** What sounds now, by the names of the films: a sentence of the lesson, or a ready answer by its words. */
  const inFilms = (spoken: Spoken | null): Spoken | null => {
    if (!spoken || !asking.active) return spoken;
    if (saying.current.voice !== spoken.id) saying.current = { voice: spoken.id, is: sentenceOf(spokenFilms, asking.voice?.text ?? "", saying.current.is?.id) };
    const { is } = saying.current;
    return is && Math.abs(is.seconds - (asking.voice?.lasts ?? 0)) < SAME ? { id: is.id, seconds: spoken.seconds } : null; // the same sound that he was filmed with
  };

  /** Each film is fetched whole, a little before it is needed. */
  const loadFilms = (t: number) => {
    const near = new Set(films.stretches.filter((s) => s.from < t + 8 && s.until > t).map((s) => s.film));
    for (const f of spokenFilms) if (f.what !== "speak" || near.has(f) || ((t > 1 || asking.active) && !films.stretches.some((s) => s.film === f))) filmClip(f);
    // It runs already when the camera goes over to it: a video that begins to play needs a moment.
    const next = clock.current.playing && films.stretches.find((s) => s.from > t && s.from - t < RUNS_IN);
    if (next && next.starts > next.from - t) filmClip(next.film).follow(next.starts - (next.from - t));
  };
  /** What is not seen stands still: a film of waiting where it is, the one of this moment too, every other at its beginning. */
  const restFilms = (seen: SpeakingFilm | null, now: SpeakingFilm | null) => {
    const next = films.stretches.find((s) => s.from > clock.current.t && s.from - clock.current.t < RUNS_IN)?.film;
    for (const f of spokenFilms) {
      const clip = filmClips.current.get(f.id);
      if (!clip || f === seen || (f === next && clock.current.playing)) continue;
      if (f === now || (f.what !== "speak" && clip.state().at < f.seconds - 0.4)) clip.pause();
      else clip.rest();
    }
  };
  /** The clip in which he waits, for the near camera where no silent film is there. */
  const calmClip = () => {
    if (!spokenFilms.length) return null;
    const id = [asking.react?.id, "listen_1", "wait_1"].find((x) => x && base.ways[x]?.[0] === "ready" && base.ways[x][1] === "ready" && plays.get(x));
    return id ? clipFor(id) : null;
  };

  /** Him in his film. Until that has found its place, and where no film is there: waiting. */
  const filmed = (choice: Choice, playing: boolean): { seen: Seen; key: string; film: SpeakingFilm | null } | null => {
    const now = performance.now() / 1000, still = exact.current && !playing;
    const seen = (f: SpeakingFilm, seconds: number) => ({ film: f, seen: { who: choice.camera === "near" ? filmClip(f) : onHisBody(f), seconds, share: 1, frame: f.place }, key: `film ${f.id}` });
    if (choice.film && choice.second !== null) {
      const clip = filmClip(choice.film);
      if (still) clip.pause();
      else if (clip.showing()) clip.follow(choice.second);
      if (clip.showing() && (still || clip.near(choice.second))) return seen(choice.film, choice.second);
    }
    // One silent film runs as long as he waits. At its end the other one comes, so nobody sees him jump back to its beginning.
    const silent = spokenFilms.filter((f) => f.what !== "speak" && filmClip(f).showing()), ends = (f: SpeakingFilm) => filmClip(f).state().at > f.seconds - 0.4;
    const last = waits.current && silent.includes(waits.current) && !ends(waits.current) ? waits.current : null;
    const f = (waiting.current && last) || [choice.second === null ? choice.film : null, ...silent].find((x) => x && silent.includes(x) && !ends(x)) || silent[0];
    if (f) {
      waits.current = f;
      if (still) filmClip(f).pause();
      return seen(f, still ? clock.current.t % Math.max(1, f.seconds - 1) : ends(f) ? (filmClip(f).rest(), 0) : filmClip(f).goOn());
    }
    const clip = calmClip();
    if (clip?.showing()) {
      const seconds = (still ? clock.current.t : now) % ONE_CLIP;
      if (still) clip.pause();
      else clip.play(seconds, 1);
      return { film: null, seen: { who: clip, seconds, share: 1, frame: CLIP_FRAME }, key: "film clip" };
    }
    return poses.ready ? { film: null, seen: { who: poses.ready, seconds: 0, share: 1, frame: geometry.poses.ready?.frame ?? CLIP_FRAME }, key: "film pose" } : null;
  };

  /** For the test: only he, as he is drawn at this second. The lesson stands still there, and each clip has found its picture. */
  const alone = async (t: number, place?: [number, number]) => {
    go(t, false);
    const scene = sceneAt(geometry, board, moments, t), seen = seenAt(scene, false), [W, H] = geometry.stage.size, [x, y] = place ?? scene.offset;
    const only = Object.assign(document.createElement("canvas"), { width: W, height: H }), ctx = only.getContext("2d", { willReadFrequently: true })!;
    const draw = () => {
      ctx.clearRect(0, 0, W, H);
      for (const [i, { who, seconds, share, frame, arm }] of seen.entries()) {
        ctx.globalAlpha = i ? share : 1;
        who.draw(ctx, seconds, frame[0] + x, frame[1] + y, frame[2], frame[3], place ? undefined : arm);
      }
    };
    draw(); // a paused clip begins to look for its picture
    for (let i = 0; i < 250 && !seen.every(({ who, seconds }) => who.settled?.(seconds) ?? true); i++) {
      await new Promise((r) => setTimeout(r, 20));
      draw();
    }
    draw();
    return { scene, seen, ctx };
  };

  /** For the test: how much of each line of the page he covers at this second (0 to 1), from his opaque pixels. */
  const covered = async (t: number) => {
    const { ctx } = await alone(t), W = geometry.stage.size[0], page = board.pages[pageAt(board, t)];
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
        if (c.stands) Object.assign(c, { from: c.t, since: performance.now() }); // somebody may be speaking: voice and pen stand still
        c.t = Math.min(geometry.length, c.from + (performance.now() - c.since) / 1000);
        // Further than the plan reaches: he waits there until the next plan comes.
        c.waiting = c.t > planned && planned < geometry.length - 0.01;
        if (c.waiting) Object.assign(c, { t: planned, from: planned, since: performance.now() });
      }
      let t = c.t;
      const written = exact.current ? t : place.current.shows(t); // after a question the board is further than his voice, until he has said the cut words again
      const scene = sceneAt(geometry, board, moments, written);
      if (written > t) scene.say = geometry.cues.find((x) => x.what === "say" && x.at <= t && t < x.at + x.seconds) ?? null;
      // The voice: the sentence of this second plays from the right place; the clock follows it.
      const sound = scene.say ? sounds.get(scene.say.step) ?? null : null, playing = voice.current;
      if (playing && playing !== sound) playing.pause();
      if (sound && c.playing && !c.waiting && !c.stands) {
        const inside = t - scene.say!.at, over = saidAll(inside, sound);
        if (!over && (sound.paused || playing !== sound)) {
          if (inside > 0.12 || sound.currentTime > 0) sound.currentTime = inside; // at its beginning it stands already: to look for the place would only make it late
          void sound.play().catch(() => undefined);
        } else if (!over && Math.abs(sound.currentTime - inside) > 0.12) {
          c.from = scene.say!.at + sound.currentTime;
          c.since = performance.now();
          t = c.t = c.from;
        }
      } else sound?.pause();
      voice.current = sound;
      if (c.playing) line.current?.drawn(strokeAt(board, written));
      if (c.playing && t >= geometry.length) c.playing = false;
      // Load the next movement and the next sentences early.
      for (const m of geometry.cues) if (m.what === "movement" && m.at + m.seconds > t && m.at < t + 3) {
        const { leave, later } = fit(m.seconds, m.speed ?? 1, geometry.film?.(m.id));
        clipFor(m.id);
        if (later) clipFor(m.id, leave + later);
      }
      const m = scene.movement, keep = [...(m?.pieces ?? []).map((p) => clipFor(m!.id, p.from)), asking.react && clipFor(asking.react.id), clipsOf.current.get(moodNow.current), calmClip()];
      for (const clip of clipsOf.current.values()) if (!keep.includes(clip)) clip.rest();
      for (const cue of geometry.cues) {
        const s = cue.what === "say" && cue.at + cue.seconds > t && cue.at < t + 5 ? sounds.get(cue.step) : null;
        if (s && s.preload !== "auto") s.preload = "auto";
      }
      const page = lookAt ?? pageAt(board, written), noteRead = noted.current.text === asking.note && performance.now() - noted.current.since > NOTE_READ;
      // With the setting "body" he is seen as half body before the board all the time; the large face comes only with its button, or with the setting "close".
      const inClose = asking.active ? asking.view !== "board" || noteRead : closeAt(geometry.cues, t, planned), own = speaks === "close" && inClose ? "close" : "board";
      // His small reactions. With the body only where he stands: no movement begins over his hand at the board.
      asking.reacts((movement) => mayMove(movement, scene, base.ways));
      const spoken = spokenAt(t), live = face.see(spoken), mood = moodClip(t, !!spoken && !live);
      const stage = geometry.stage.size;
      if (spokenFilms.length) loadFilms(t);
      const known = inFilms(spoken), choice = choose(films, {
        t, playing: exact.current || (c.playing && !c.waiting), spoken: known, talks: !!spoken && !known, asks: asking.active, button: lookAt !== null ? "board" : view, own,
      });
      const second = exact.current ? t : performance.now() / 1000;
      const him = choice && filmed(choice, c.playing);
      waiting.current = !!him && choice!.second === null;
      const inFilm = !!him?.film && choice!.second !== null;
      const want = him || choice ? (choice!.camera === "near" ? "close" : "board") : view !== "auto" ? view : own;
      if (spokenFilms.length) restFilms(him?.film ?? null, films.stretches.find((s) => s.from <= t && t <= s.until)?.film ?? null);
      if (choice && noted.current.text !== asking.note) noted.current = { text: asking.note, since: performance.now(), note: layNote(asking.note, board.pages[page], written, geometry.stage) };
      if (choice?.camera === "near" && him) {
        const [W] = stage, camera = choice.film?.camera ?? spokenFilms[0].camera, since = Math.min(choice.since, t), then = lookAt ?? pageAt(board, since);
        behind.draw(ctx, camera, 3, `${then} ${counted(board, since)}`, (on) => drawBoard(on, room, geometry.stage, board, then, since, [], [0, 0]));
        const one = { ...him.seen, frame: through(camera, W, him.seen.frame), who: inFilm ? him.seen.who : onBody.put(him.seen.who, headOf(him.seen.who, geometry.poses.ready?.head), live) };
        change.draw(ctx, [one], him.key, "near", true, second);
      } else if (want === "close" && poses.face) {
        change.forget();
        closeUp.draw(ctx, [stage[0], stage[1]], { who: poses.face, seconds: 0, head: geometry.poses.face?.head ?? null }, mood.clip, live);
      } else {
        if (noted.current.text !== asking.note) noted.current = { text: asking.note, since: performance.now(), note: layNote(asking.note, board.pages[page], written, geometry.stage) };
        const { note, since } = noted.current;
        const inPose = (who: unknown) => geometry.poses[Object.keys(poses).find((id) => poses[id] === who) ?? ""]?.head;
        let seen = (him ? [him.seen] : seenAt(scene, c.playing && !c.stands && written === t)).map((x) => ({ ...x, who: inFilm ? x.who : onBody.put(x.who, headOf(x.who, inPose(x.who)), live) }));
        let offset: [number, number] = him || (asking.active && asking.view) ? [0, 0] : scene.offset;
        { // he goes over softly from his film into the clip of a movement and back, and from one writing pose into the next: the camera stands still, so nothing of him may jump
          const [x, y] = offset, all = seen.map((s) => ({ ...s, frame: [s.frame[0] + x, s.frame[1] + y, s.frame[2], s.frame[3]] as Seen["frame"] })), key = him?.key ?? (all[0] && Object.values(poses).includes(all[0].who as Still) ? "still" : `move ${scene.movement?.id ?? scene.pose}`);
          offset = [0, 0];
          seen = [{ who: { ready: Promise.resolve(), draw: (on) => change.draw(on, all, key, "board", !!him || scene.soft, second, him ? null : scene.tip) }, seconds: 0, share: 1, frame: [0, 0, stage[0], stage[1]] }];
        }
        drawBoard(ctx, room, geometry.stage, board, page, written, seen, offset, note && { note, seconds: (performance.now() - since) / 1000 });
      }
      (window as unknown as { __teacher: unknown }).__teacher = { ...scene, view: want, asks: asking.active, mood: mood.id, camera: choice?.camera ?? "", film: him && { key: him.key, wanted: him.seen.seconds, shows: him.film ? filmClip(him.film).state().at : null }, face: live && !inFilm && { expression: live.expression, share: live.share, head: live.head }, page, pages: board.pages.length, strokes: board.pages[page].strokes.filter((s) => s.start <= written).length };
      setShown((s) => {
        const next = { t: Math.round(t * 10) / 10, playing: c.playing, say: words(lesson, scene.say), view: want, page, pages: pageAt(board, written) + 1, face: face.label, ask: asked(asking) };
        return JSON.stringify(s) === JSON.stringify(next) ? s : next;
      });
      frameId = requestAnimationFrame(tick);
    };
    frameId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frameId);
  }, [geometry, board, moments, room, poses, sounds, lesson, view, lookAt, asking, speaks, face, onBody, closeUp, films, spokenFilms, change, behind]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => () => face.dispose(), [face]);
  useEffect(() => () => {
    for (const all of [clipsOf.current, filmClips.current]) {
      all.forEach((c) => c.dispose());
      all.clear();
    }
    rest.current?.dispose();
    rest.current = null;
    for (const s of sounds.values()) s.pause();
  }, [sounds]);

  /** Stop happens here at once: the voice and the pen stop in this frame. The server hears of it after that. */
  const go = (t: number, playing = clock.current.playing, keep = false) => {
    const was = clock.current.playing;
    if (!keep && t !== clock.current.t) place.current.forget();
    Object.assign(clock.current, { t, from: t, since: performance.now(), playing, waiting: false, stands: false });
    const w = place.current.shows(t); // the pen may be further than his voice
    for (const s of sounds.values()) s.pause(); // also when it goes on: the sound of this sentence would pull the clock back to where it was
    setLookAt(null);
    if (was && !playing) line.current?.send({ type: "pause", at: strokeAt(board, w) ?? { step: sceneAt(geometry, board, moments, w).step, part: 0, stroke: 0 } });
    if (!was && playing) line.current?.send({ type: "go_on" });
  };
  const saidAt = (t: number) => geometry.cues.find((c) => c.what === "say" && c.at <= t + 0.01 && t < c.at + c.seconds) ?? null;
  buttons.current = {
    stop: () => {
      const { t } = clock.current, w = place.current.shows(t);
      go(t, false);
      if (asking.parts.has("stop")) {
        place.current.stops(t);
        const now = saidAt(t);
        if (now) findGroups(now.step);
        loud.to(1, 0); // it stands still now, so nobody hears it
      }
      return strokeAt(board, w) ?? { step: sceneAt(geometry, board, moments, w).step, part: 0, stroke: 0 };
    },
    goOn: (how = "here") => {
      // After a turn of the call: where it stopped, at the beginning of the sentence that was cut, or with the next sentence (he lets the thought go).
      let { t } = clock.current;
      if (asking.parts.has("stop") && how !== "next") { // from the exact place: the cut words again, the board as it stands
        const now = saidAt(t), from = place.current.goesOn(t, how, now, (now && begins.current.get(now.step)) ?? []);
        if (place.current.shows(from) > 0) go(from, true, true);
        return;
      }
      const says = geometry.cues.filter((c) => c.what === "say").sort((a, b) => a.at - b.at), now = says.filter((c) => c.at <= t + 0.01).pop();
      if (how === "again" && now && t < now.at + now.seconds) t = now.at;
      if (how === "next") t = says.find((c) => c.at > t + 0.01)?.at ?? t;
      if (t > 0 && t < geometry.length) go(t, true);
    },
  };
  const toggle = () => (clock.current.playing ? go(clock.current.t, false) : go(clock.current.t >= geometry.length ? 0 : clock.current.t, true));
  const minutes = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
  // The test drives the clock through this, the same way as the buttons do.
  (window as unknown as { __lesson: unknown }).__lesson = {
    go, length: geometry.length, cues: geometry.cues, poses: geometry.poses, stage: geometry.stage, covered,
    live: () => { const l = line.current!; return { open: l.open, until: l.until, lost: l.lost, back: l.back, stroke: l.stroke, problem: l.problem, waiting: clock.current.waiting }; },
    cut: () => line.current?.cut(),
    asking, face, mood: () => clipsOf.current.get(moodNow.current)?.state() ?? null,
    /** For the test: a sentence typed into the call, as if the student had said it. */
    sayInCall: (text: string) => line.current?.send({ type: "call", what: "typed", text }),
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
    films, /** For the test and for a film of the lesson: while it stands still, the page shows the very picture of this second. */
    exactly: (on: boolean) => { exact.current = on; change.forget(); },
    /** What is in his films at this second has been found and cut out. */
    found: (t: number) => {
      const choice = choose(films, { t, playing: true, spoken: null, talks: false, asks: false, button: view, own: "board" }), film = choice?.film, { movement: m, soft } = sceneAt(geometry, board, moments, t);
      if (film) return onHisBody(film).settled(choice.second ?? t % Math.max(1, film.seconds - 1));
      return choice || soft ? true : (m?.pieces ?? []).every((p) => { const c = clipFor(m!.id, p.from); return !c || c.settled(p.into); });
    },
    filmsReady: () => Promise.all(spokenFilms.map((f) => onHisBody(f).ready)),
    drawn: (t: number) => seenAt(sceneAt(geometry, board, moments, t), false).filter((x) => x.share > 0).length,
    /** The clips of this second are loaded, and the page knows what is in them. */
    loaded: async (t: number) => {
      const m = geometry.cues.find((c) => c.what === "movement" && c.at <= t && t < c.at + c.seconds), clip = m && clipFor(m.id);
      await clip?.ready;
      for (let i = 0; i < 50 && clip && !clip.showing(); i++) await new Promise((r) => setTimeout(r, 40));
      const { leave, later } = fit(m?.seconds ?? 0, m?.speed ?? 1, m && geometry.film?.(m.id)), on = later ? clipFor(m!.id, leave + later) : null;
      await on?.ready;
      for (let i = 0; i < 50 && on && !on.showing(); i++) await new Promise((r) => setTimeout(r, 40));
      return { clip: !!clip?.showing(), plays: (m && plays.get(m.id)) ?? null, left: later };
    },
    /** How much of the stage he covers at this second: a clip cut out by its mask covers a part, never all. `tip`: how far the white of the stylus is from the pen, in the picture. */
    opaque: async (t: number) => {
      const m = sceneAt(geometry, board, moments, t).movement;
      for (const p of m?.pieces ?? []) await clipFor(m!.id, p.from)?.ready; // on a slow PC its clip still loads, and the still picture stands in
      const { scene, seen, ctx } = await alone(t), [W, H] = geometry.stage.size, d = ctx.getImageData(0, 0, W, H).data, pen = penAt(board, t)?.at ?? null;
      let n = 0, tip: number | null = null;
      for (let i = 3; i < d.length; i += 4) if (d[i] > 128) n++;
      if (pen) for (let y = Math.max(0, Math.floor(pen[1]) - 60); y < Math.min(H, pen[1] + 60); y++) for (let x = Math.max(0, Math.floor(pen[0]) - 60); x < Math.min(W, pen[0] + 60); x++) {
        const i = 4 * (y * W + x), low = Math.min(d[i], d[i + 1], d[i + 2]), high = Math.max(d[i], d[i + 1], d[i + 2]);
        if (d[i + 3] > 128 && low > 165 && high - low < 45) tip = Math.min(tip ?? Infinity, Math.hypot(x + 0.5 - pen[0], y + 0.5 - pen[1]));
      }
      const clip = seen.find((x) => !(x.who instanceof Still));
      return { clip: !!clip, share: n / (W * H), tip, state: clip?.who instanceof Clip ? { ...clip.who.state(), want: clip.seconds, offset: scene.offset } : null };
    },
    /** He in front of a light wall, a sixth as large: so the checks of the clips compare two pictures (trainer/checks/joins.py). With `place` he stands there and does not walk. */
    small: async (t: number, place?: [number, number]) => {
      const { ctx } = await alone(t, place), [w, h] = geometry.stage.size.map((x) => x / 6), few = Object.assign(document.createElement("canvas"), { width: w, height: h }).getContext("2d", { willReadFrequently: true })!;
      Object.assign(few, { fillStyle: "rgb(225, 225, 225)", imageSmoothingQuality: "high" });
      few.fillRect(0, 0, w, h);
      few.drawImage(ctx.canvas, 0, 0, w, h);
      return [...few.getImageData(0, 0, w, h).data].filter((_, i) => i % 4 < 3);
    },
    /** The empty room, without him and without ink. */
    room,
    counted: (t: number) => counted(board, t),
    all: board.pages.reduce((n, p) => n + p.strokes.length, 0), scene: (t: number) => ({ ...sceneAt(geometry, board, moments, t), pen: penAt(board, t) }),
    groups: board.groups.map((g) => ({ step: g.step, start: g.start, end: g.end })), lines: board.pages.map((p) => p.lines.map((l) => ({ line: l.line, step: l.step, text: l.text }))),
    ready: () => Promise.all(Object.values(poses).map((p) => p.ready)),
  };

  return (
    <main className={`tc-page${calling.open || calling.starting ? " tc-talking" : ""}${line.current?.offer.length ? " tc-sign-stays" : ""}`} dir={talk.dir} lang={talk.lang}>
      <header className="tc-head">
        <h1>{lesson.title}</h1>
        <p className="tc-who">
          <span><bdi>{avatar.name}</bdi>{talk.lang === "ar" ? "، " : ", "}{avatar.person === "ai" ? talk.t("ai") : talk.t("avatar")}</span>
          {(practice.still || practice.voice) && (
            <span className="tc-label">
              {talk.t("practice")} {[practice.still && talk.t("practiceStill"), practice.voice && talk.t("practiceVoice")].filter(Boolean).join(talk.lang === "en" ? " and " : ` ${talk.t("and")}`)}
            </span>
          )}
          {shown.face && <span className="tc-label">{shown.face === "Practice face" ? talk.t("faceOnly") : <><bdi>{shown.face}</bdi>: only the mouth moves, with the loudness of the voice</>}</span>}
          {real.length > 0 && real.length < avatar.movements.length && (
            <span className="tc-label">{talk.t("movements", { n: real.length, all: avatar.movements.length })}</span>
          )}
        </p>
      </header>
      <div className="tc-frame" ref={frame} style={{ ["--tc-ratio" as string]: geometry.stage.size[0] / geometry.stage.size[1] }}>
        {/* on the picture itself, so that it is in view the whole time, also in a call when the page has moved the title away, and in full screen */}
        <span className="tc-ai-tag">{talk.t(avatar.person === "ai" ? "aiTag" : "avatarTag")}</span>
        <canvas ref={canvas} width={geometry.stage.size[0]} height={geometry.stage.size[1]} aria-label={talk.t("teaches", { name: avatar.name })} role="img" />
        {/* each caption in the direction of its own language (his English stays left to right on a Hebrew page), maths whole and left to right */}
        <p className="tc-caption" dir="auto" aria-live="polite">{keepMath((shown.ask.active ? shown.ask.caption : shown.say) ?? "")}</p>
      </div>
      <div className="tc-controls" role="group" aria-label={talk.t("lessonGroup")}>
        <button type="button" onClick={() => {
          asking.finish(false); // the student does not want to hear the rest of the answer
          toggle();
        }}>{shown.playing ? talk.t("pause") : shown.t > 0 && shown.t < geometry.length ? talk.t("goOn") : talk.t("play")}</button>
        <button type="button" onClick={() => {
          asking.finish(false);
          line.current?.send({ type: "back" });
          go(stepBack(geometry, clock.current.t));
        }}>{talk.t("back")}</button>
        <span className="tc-time">{minutes(shown.t)} / {minutes(geometry.length)}</span>
        <span className="tc-views" role="group" aria-label={talk.t("view")}>
          {(["auto", "close", "board"] as const).map((v) => (
            <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)}>
              {talk.t(v)}
            </button>
          ))}
        </span>
        {shown.pages > 1 && (
          <span className="tc-views" role="group" aria-label={talk.t("pages")}>
            {Array.from({ length: shown.pages }, (_, i) => (
              <button key={i} type="button" aria-pressed={shown.page === i} onClick={() => setLookAt(i === pageAt(board, clock.current.t) ? null : i)}>
                {talk.t("page", { n: i + 1 })}
              </button>
            ))}
          </span>
        )}
        <button type="button" onClick={() => void frame.current?.requestFullscreen?.()}>{talk.t("full")}</button>
      </div>
      <fieldset className="tc-speaks">
        <legend>{talk.t("whileSpeaks")}</legend>
        {(["body", "close"] as const).map((v) => (
          <label key={v}>
            <input type="radio" name="tc-speaks" value={v} checked={speaks === v} onChange={() => {
              localStorage.setItem(SPEAKS, v);
              setSpeaks(v);
              setView("auto");
            }} />
            {talk.t(v === "body" ? "body" : "closeBoard")}
          </label>
        ))}
      </fieldset>
      <section className={`tc-call${calling.open || calling.starting ? " in-call" : ""}`} aria-label={talk.t("group")}>
        <button type="button" className="tc-talk" aria-pressed={calling.open} aria-busy={calling.starting} disabled={calling.starting}
          onClick={() => void (calling.open ? calling.stop() : calling.start())}>
          <span className={`tc-mic${calling.open ? " on" : ""}${calling.now === "listening" ? " hears" : ""}`} aria-hidden="true"
            style={{ boxShadow: calling.open ? `0 0 0 ${2 + Math.round(calling.level * 8)}px rgba(51, 194, 122, 0.35)` : undefined }}>
            <svg viewBox="0 0 24 24" width="18" height="18" focusable="false"><path fill="currentColor" d="M12 15a3.5 3.5 0 0 0 3.5-3.5v-6a3.5 3.5 0 0 0-7 0v6A3.5 3.5 0 0 0 12 15Zm6-3.5a1 1 0 1 0-2 0 4 4 0 0 1-8 0 1 1 0 1 0-2 0 6 6 0 0 0 5 5.9V20H8.5a1 1 0 1 0 0 2h7a1 1 0 1 0 0-2H13v-2.6a6 6 0 0 0 5-5.9Z" /></svg>
          </span>
          {calling.open ? talk.t("end") : calling.starting ? talk.t("opening") : calling.problem === "line" ? talk.t("again") : talk.t("talk")}
        </button>
        <div className="tc-call-text">
          <p className="tc-status" role="status" aria-live="polite">
            {calling.problem ? talk.t(calling.problem)
              : calling.starting ? talk.t("opening")
              : calling.open && calling.now ? talk.t(calling.now === "open" ? "open" : calling.now === "heard" ? "heardYou" : calling.now)
              : calling.now === "ended" ? talk.t("ended") : ""}
          </p>
          {!calling.open && !calling.problem && <p className="tc-call-about">{talk.t("about")}</p>}
          {calling.open && (calling.voice || calling.door) && (
            <p className="tc-label tc-source">
              {[calling.voice && calling.voice !== "own" ? talk.t("practice") : "",
                [calling.voice && talk.t(`voice_${calling.voice}`), calling.door && talk.t(`door_${calling.door}`)].filter(Boolean).join(talk.lang === "ar" ? "؛ " : "; ")].filter(Boolean).join(" ")}
            </p>
          )}
          {calling.open && shown.ask.written && <p className="tc-heard">{talk.t("written")}</p>}
          {calling.open && calling.heard && <p className="tc-heard">{talk.t("heard")} “<bdi>{calling.heard}</bdi>”</p>}
        </div>
      </section>
      <section className="tc-ask" aria-label={talk.t("askGroup")}>
        <form onSubmit={(e) => {
          e.preventDefault();
          if (!question.trim()) return;
          if (!calling.typed(question)) asking.typed(question);
          setQuestion("");
        }}>
          <button type="button" className="tc-hold" aria-pressed={!!shown.ask.mic}
            onPointerDown={(e) => {
              if (e.button) return;
              e.currentTarget.setPointerCapture(e.pointerId);
              void asking.press();
            }}
            onPointerUp={() => asking.release()} onPointerCancel={() => asking.release()} onBlur={() => asking.release()} onContextMenu={(e) => e.preventDefault()}
            onKeyDown={(e) => {
              if (e.key !== " " && e.key !== "Enter") return;
              e.preventDefault(); // else a click follows
              if (!e.repeat) void asking.press();
            }}
            onKeyUp={(e) => (e.key === " " || e.key === "Enter") && asking.release()}
            onClick={(e) => {
              if (!e.detail) void (asking.mic ? asking.release() : asking.press()); // a click without a pointer: a screen reader, once to begin and once to end
            }}>
            {talk.t(({ "": "hold", opens: "holdOpens", open: "holdOpen" } as const)[shown.ask.mic])}
          </button>
          <label htmlFor="tc-question">{talk.t("orType")}</label>
          <input id="tc-question" value={question} maxLength={500} autoComplete="off" onChange={(e) => setQuestion(e.target.value)} />
          <button type="submit">{talk.t("ask")}</button>
        </form>
        {!calling.open && !calling.ending && ( // in a talk the card of the talk says what he does: one status; after it nothing says that he answers
          <p className="tc-status" role="status">
            {shown.ask.problem ? (talk.known(shown.ask.problem) ?? <bdi>{shown.ask.problem}</bdi>)
              : shown.ask.active ? <>{talk.t(({ thinking: "askThinking", listening: "askListening", answering: "askAnswering" } as const)[shown.ask.now as "thinking"] ?? "askListening")} {shown.ask.say && <bdi>{shown.ask.say}</bdi>}</> : ""}
          </p>
        )}
        {!calling.open && !calling.ending && shown.ask.active && shown.ask.heard && (
          <p className="tc-heard">{talk.t("yourQuestion")} “<bdi>{shown.ask.heard}</bdi>”{shown.ask.note && <> {talk.t("sideNote")} <b><bdi>{shown.ask.note}</bdi></b></>}</p>
        )}
        {shown.ask.clear && (
          <div className="tc-clear" role="group" aria-label={talk.t("clearQ")}>
            <button type="button" onClick={() => asking.answerClear(true)}>{talk.t("clearYes")}</button>
            <button type="button" onClick={() => asking.answerClear(false)}>{talk.t("clearNo")}</button>
          </div>
        )}
      </section>
    </main>
  );
}
