import { useCallback, useEffect, useRef, useState, type CSSProperties, type ReactNode, type RefObject } from "react";
import { Brand } from "../../../components/Brand";
import { useCall } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { link } from "../../kit/router";
import { setLanguage, useTexts } from "../../kit/texts";
import { LANGUAGES, type Language } from "../../kit/texts-core";
import { Busy, Button, Icon, keepMath, Notice, Pill, Wrong } from "../../kit/ui";
import { cutOut } from "./Clip";
import { LESSON, useFetched, useLookThere, useMedia, useTeacher, useTeacherName } from "./common";
import "./look.css";

/** GET /home/look: school/modules/home/look.py. */
type Text = Partial<Record<Language, string>>;
type Verdict = "passed" | "sent_back" | "not_judged";
interface Line { at: number; who: string; say: Text }
interface Shown { file: string; kind: "video" | "audio"; poster: string; seconds: number; verdict: Verdict; about: Text; text: Text; lines: Line[]; cut: boolean }
interface Pair { movement: string; name: Text; old: Shown | null; new: Shown | null }
interface Look { made: string; room: boolean; film: Shown | null; recording: Shown | null; clips: Pair[]; notes: Text[] }

const WORDS = { passed: "good", sent_back: "warning", not_judged: "info" } as const;
const useLookFile = (name?: string) => useFetched(name && `/home/look/file?name=${encodeURIComponent(name)}`);
const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Only one thing plays at a time: whatever begins stops the one before. */
let stopTheOther: (() => void) | null = null;
const begins = (stop: () => void) => {
  if (stopTheOther !== stop) stopTheOther?.();
  stopTheOther = stop;
};

/** The private page "His look": the film, the recording with its text, and his movements old and new side by side. No film: the practice lesson of module 1 in its place. */
export function LookPage(_: { me: Me }) {
  const { t } = useTexts();
  const there = useLookThere();
  const { data, error, again } = useCall<Look>(there ? "/home/look" : "");
  const waits = there === undefined || (there && !data && !error);
  return (
    <div className="hl">
      <Top look={data} />
      <div className="hl-hero" id="hl-film">
        <div className="hl-hero__lines" aria-hidden="true" />
        <div className="hl-hero__glow" aria-hidden="true" />
        <div className="hl-wide">
          <div className="hl-hero__head">
            <div>
              <p className="ho-eyebrow">{t("home.look.eyebrow")}</p>
              <h1>{t("home.look.title")}</h1>
            </div>
            <p className="hl-lead">{t(data?.film && data.recording && data.clips.length ? "home.look.lead" : "home.look.lead.short")}</p>
          </div>
          {waits ? <Busy /> : error ? <Wrong error={error} again={again} /> : data?.film ? <Film film={data.film} /> : <PracticeLesson />}
        </div>
      </div>
      {data?.recording && <Talk talk={data.recording} />}
      {!!data?.clips.length && <Movements look={data} />}
      {data && <End look={data} />}
    </div>
  );
}

function Top({ look }: { look?: Look }) {
  const { t, language } = useTexts();
  const to = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: calm() ? "auto" : "smooth" });
  const parts = [["hl-film", look?.film ? "home.look.film" : "home.look.practice"], ...(look?.recording ? [["hl-talk", "home.look.talk"]] : []), ...(look?.clips.length ? [["hl-moves", "home.look.moves"]] : [])];
  return (
    <header className="hl-top">
      <a className="hl-top__logo" href={link("/")}><Brand tone="dark" /></a>
      <AiMade />
      {parts.length > 1 && (
        <nav className="hl-top__parts" aria-label={t("home.look.parts")}>
          {parts.map(([id, name]) => <button key={id} type="button" onClick={() => to(id)}>{t(name)}</button>)}
        </nav>
      )}
      <div className="hl-top__end">
        <select className="ks-language" aria-label={t("kit.language")} value={language} onChange={(e) => setLanguage(e.target.value as Language)}>
          {LANGUAGES.map((l) => <option key={l.code} value={l.code} lang={l.code}>{l.name}</option>)}
        </select>
        <a className="uav-btn uav-btn--secondary ks-btn--small" href={link("/home/show")}>{t("home.look.back")}</a>
      </div>
    </header>
  );
}

/** It stands at the top of the page and is part of every frame, also when the frame fills the screen. */
const AiMade = ({ frame }: { frame?: boolean }) => {
  const { t } = useTexts();
  return <span className={frame ? "hl-chip" : "hl-ai"}><Icon name="sparkle" size={15} />{t("home.look.ai")}</span>;
};

/** A text of look.json in the language of the page. One that is missing is said in English, and marked as English. */
function useSaid() {
  const { language } = useTexts();
  return (text: Text) => {
    const own = text[language] ? language : text.en ? "en" : (Object.keys(text)[0] as Language | undefined);
    return { say: own ? keepMath(text[own]!) : "", ...(own && own !== language && { lang: own, dir: own === "en" ? "ltr" : "rtl" }) };
  };
}
function Said({ text, as: As = "p", className }: { text: Text; as?: "p" | "span" | "h3" | "li"; className?: string }) {
  const { say, ...marks } = useSaid()(text);
  return say ? <As className={className} {...marks}>{say}</As> : null;
}

/** What three judges said: a word, one honest sentence of ours, and theirs. */
function Judged({ shown, sentence }: { shown: Shown; sentence?: string }) {
  const { t } = useTexts();
  return (
    <div className="hl-judged">
      <Pill kind={WORDS[shown.verdict]}>{t(`home.look.word.${shown.verdict}`)}</Pill>
      <div>
        {sentence && <p className="hl-judged__say">{sentence}</p>}
        <Said text={shown.about} />
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- one film or recording with its buttons
function usePlayer(shown: Shown) {
  const media = useRef<HTMLVideoElement & HTMLAudioElement>(null);
  const url = useLookFile(shown.file);
  const [playing, setPlaying] = useState(false), [at, setAt] = useState(0), [long, setLong] = useState(shown.seconds), [quiet, setQuiet] = useState(false), [begun, setBegun] = useState(false);
  const stop = useCallback(() => media.current?.pause(), []);
  useEffect(() => stop, [stop]);
  const play = () => void media.current?.play().catch(() => setPlaying(false));
  const to = (seconds: number) => {
    if (media.current) media.current.currentTime = seconds;
    setAt(seconds);
  };
  const line = begun ? shown.lines.filter((l) => l.at <= at + 0.05).length - 1 : -1; // the service sorts them
  return {
    media, url, playing, at, long, quiet, begun, line, to,
    toggle: () => (playing ? stop() : play()),
    from: (seconds: number) => (to(seconds), setBegun(true), play()),
    sound: () => setQuiet(!quiet),
    tag: {
      ref: media as RefObject<never>, src: url || undefined, muted: quiet, preload: "auto",
      onPlay: () => (begins(stop), setPlaying(true), setBegun(true)),
      onPause: () => setPlaying(false),
      onEnded: () => setPlaying(false),
      onTimeUpdate: () => setAt(media.current?.currentTime ?? 0),
      onLoadedMetadata: () => Number.isFinite(media.current?.duration) && setLong(media.current!.duration),
    },
  };
}
type Player = ReturnType<typeof usePlayer>;

function Controls({ player, name, children }: { player: Player; name: string; children?: ReactNode }) {
  const { t } = useTexts();
  const { url, playing, at, long } = player;
  return (
    <div className="hl-bar" role="group" aria-label={name}>
      <button type="button" className="hl-bar__play" onClick={player.toggle} disabled={!url}>
        <Icon name={playing ? "pause" : "play"} size={20} />
        {t(playing ? "home.teacher.pause" : "home.teacher.play")}
      </button>
      <input type="range" dir="ltr" min={0} max={long || 0} step={0.1} value={Math.min(at, long || 0)} disabled={!url || !long} style={{ "--done": `${long ? (100 * at) / long : 0}%` } as CSSProperties}
        aria-label={t("home.teacher.position")} aria-valuetext={`${clock(at)} / ${clock(long)}`} onChange={(e) => player.to(Number(e.target.value))} />
      <span className="hl-bar__time" dir="ltr">{clock(at)} / {clock(long)}</span>
      <div className="hl-bar__more">
        <Small icon="again" name={t("home.look.from_start")} onClick={() => player.from(0)} disabled={!url} />
        <Small icon="voice" name={t("home.look.sound")} onClick={player.sound} on={!player.quiet} />
        {children}
      </div>
      {url === "" && <p className="hl-bar__wrong" role="alert">{t("home.look.missing")}</p>}
    </div>
  );
}

function Small({ icon, name, onClick, on, disabled }: { icon: "again" | "voice" | "captions" | "fullscreen" | "fullscreenExit"; name: string; onClick: () => void; on?: boolean; disabled?: boolean }) {
  return (
    <button type="button" className={`hl-small ${on === false ? "hl-small--off" : ""}`} aria-label={name} title={name} aria-pressed={on} onClick={onClick} disabled={disabled}>
      <Icon name={icon} size={20} />
    </button>
  );
}

/** The frame fills the screen as a whole, so that "AI-made" and the buttons stay with the picture. */
function Frame({ shown, player, name, captions }: { shown: Shown; player: Player; name: string; captions?: boolean }) {
  const { t } = useTexts();
  const say = useSaid();
  const frame = useRef<HTMLElement>(null);
  const poster = useLookFile(shown.poster);
  const [full, setFull] = useState(false), [ratio, setRatio] = useState(16 / 9), [words, setWords] = useState(true);
  useEffect(() => {
    const changed = () => setFull(document.fullscreenElement === frame.current);
    document.addEventListener("fullscreenchange", changed);
    return () => document.removeEventListener("fullscreenchange", changed);
  }, []);
  const line = captions && words && player.line >= 0 ? say(shown.lines[player.line].say) : null;
  const { onLoadedMetadata, ...tag } = player.tag;
  return (
    <figure className="hl-frame" ref={frame} style={{ "--ratio": ratio } as CSSProperties} aria-label={name}>
      <div className="hl-frame__picture">
        <video {...tag} poster={poster || undefined} playsInline onClick={player.toggle} aria-label={name}
          onLoadedMetadata={(e) => (onLoadedMetadata(), e.currentTarget.videoHeight && setRatio(e.currentTarget.videoWidth / e.currentTarget.videoHeight))} />
        <AiMade frame />
        {line && <p className="hl-frame__words" lang={line.lang} dir={line.dir}><span>{line.say}</span></p>}
      </div>
      <Controls player={player} name={name}>
        {captions && !!shown.lines.length && <Small icon="captions" name={t("home.look.captions")} on={words} onClick={() => setWords(!words)} />}
        {document.fullscreenEnabled && (
          <Small icon={full ? "fullscreenExit" : "fullscreen"} name={t(full ? "home.look.small" : "home.look.full")} onClick={() => void (full ? document.exitFullscreen() : frame.current?.requestFullscreen())} />
        )}
      </Controls>
    </figure>
  );
}

function Film({ film }: { film: Shown }) {
  const { t } = useTexts();
  const player = usePlayer(film);
  return (
    <section aria-labelledby="hl-film-name" className="hl-filmpart">
      <h2 id="hl-film-name" className="ks-hidden">{t("home.look.film")}</h2>
      <Frame shown={film} player={player} name={t("home.look.film")} captions />
      <Judged shown={film} sentence={t(`home.look.film.${film.verdict}`)} />
    </section>
  );
}

/** In the place of the film until it is there: the practice lesson of module 1, the same link as on the page of all modules. */
function PracticeLesson() {
  const { t } = useTexts();
  const { data } = useTeacher();
  const board = useMedia(data && data.source !== "none" ? data.pictures.find((p) => p.id === "board_explaining")?.file : undefined);
  return (
    <section aria-labelledby="hl-lesson" className="hl-filmpart">
      <figure className="hl-frame hl-frame--lesson">
        <div className="hl-frame__picture">
          {board && <img src={board} alt="" />}
          <AiMade frame />
          <span className="hl-chip hl-chip--practice">{t("home.look.practice")}</span>
        </div>
        <figcaption className="hl-lesson">
          <div>
            <h2 id="hl-lesson">{t("home.look.lesson.title")}</h2>
            <p>{t("home.look.lesson.text")}</p>
          </div>
          {LESSON ? (
            <a className="uav-btn uav-btn--primary" href={LESSON}>{t("home.look.lesson.open")} <span className="ks-flip"><Icon name="arrowRight" size={18} /></span></a>
          ) : (
            <p className="hl-lesson__away">{t("home.look.lesson.away")}</p>
          )}
        </figcaption>
      </figure>
    </section>
  );
}

// ---------------------------------------------------------------- the recording with its text beside it
function Talk({ talk }: { talk: Shown }) {
  const { t } = useTexts();
  const player = usePlayer(talk), name = t("home.look.talk.title");
  const { data: teacher } = useTeacher();
  const named = useTeacherName()(teacher) || t("home.teacher.ai");
  const face = useMedia(teacher && teacher.source !== "none" ? teacher.face : undefined);
  const speaks = player.playing && talk.lines[player.line]?.who === "teacher";
  return (
    <section className="hl-talk" id="hl-talk" aria-labelledby="hl-talk-name">
      <div className="hl-wide hl-talk__two">
        <div className="hl-talk__left">
          <p className="ho-eyebrow ho-eyebrow--light">{t("home.look.talk")}</p>
          <h2 id="hl-talk-name">{name}</h2>
          <Said text={talk.text} className="hl-lead" />
          {talk.kind === "video" ? (
            <Frame shown={talk} player={player} name={name} />
          ) : (
            <div className="hl-sound">
              <audio {...player.tag} />
              <div className="hl-sound__who">
                {face && <img className={speaks ? "hl-sound__speaks" : ""} src={face} alt="" />}
                <div>
                  <b>{named}</b>
                  <AiMade frame />
                </div>
              </div>
              <Controls player={player} name={name} />
            </div>
          )}
          <Judged shown={talk} sentence={t(`home.look.talk.${talk.verdict}`)} />
        </div>
        {!!talk.lines.length && <Lines lines={talk.lines} player={player} teacher={named} />}
      </div>
    </section>
  );
}

function Lines({ lines, player, teacher }: { lines: Line[]; player: Player; teacher: string }) {
  const { t } = useTexts();
  const list = useRef<HTMLOListElement>(null);
  useEffect(() => { // the line that sounds comes into view inside its own list; the page itself stays where it is
    const box = list.current, line = box?.children[player.line] as HTMLElement | undefined;
    if (box && line) box.scrollTo({ top: line.offsetTop - (box.clientHeight - line.offsetHeight) / 2, behavior: calm() ? "auto" : "smooth" });
  }, [player.line]);
  const who = (name: string) => (name === "teacher" ? teacher : name === "student" ? t("home.look.student") : name);
  return (
    <div className="hl-said">
      <div className="hl-said__head">
        <h3 id="hl-said">{t("home.look.lines")}</h3>
        <p>{t("home.look.lines_about")}</p>
      </div>
      <ol ref={list} aria-labelledby="hl-said">
        {lines.map((line, i) => (
          <li key={i}>
            <button type="button" aria-current={i === player.line ? "true" : undefined} onClick={() => player.from(line.at)} disabled={!player.url} data-who={line.who}>
              <span className="hl-said__who">{who(line.who)}</span>
              <Said text={line.say} as="span" className="hl-said__say" />
              <span className="hl-said__at" dir="ltr">{clock(line.at)}</span>
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
}

// ---------------------------------------------------------------- his movements, old and new
function Movements({ look }: { look: Look }) {
  const { t } = useTexts();
  const room = useFetched(look.room ? "/home/look/room" : undefined);
  const made = look.clips.flatMap((pair) => (pair.new ? [pair.new.verdict] : []));
  return (
    <section className="hl-moves" id="hl-moves" aria-labelledby="hl-moves-name">
      <div className="hl-wide">
        <div className="hl-moves__head">
          <p className="ho-eyebrow">{t("home.look.moves.eyebrow")}</p>
          <h2 id="hl-moves-name">{t("home.look.moves")}</h2>
          <p className="hl-lead">{t("home.look.moves.lead")}</p>
          {!!made.length && (
            <dl className="hl-count" aria-label={t("home.look.moves.count")}>
              {(Object.keys(WORDS) as Verdict[]).map((word) => (
                <div key={word}>
                  <dt>{t(`home.look.word.${word}`)}</dt>
                  <dd>{t("home.number", { n: made.filter((v) => v === word).length })}</dd>
                </div>
              ))}
            </dl>
          )}
        </div>
        <ol className="hl-pairs">
          {look.clips.map((pair) => <li key={pair.movement}><PairView pair={pair} room={room} /></li>)}
        </ol>
      </div>
    </section>
  );
}

/** Is there enough of it to play to the end? Also over when it cannot be shown, or after ten seconds. */
const ready = (v: HTMLVideoElement) =>
  new Promise<void>((done) => {
    if (v.readyState >= 4) return done();
    const over = () => (clearTimeout(wait), v.removeEventListener("canplaythrough", over), v.removeEventListener("error", over), done());
    const wait = setTimeout(over, 10_000);
    v.addEventListener("canplaythrough", over);
    v.addEventListener("error", over);
  });

/** One movement, old and new. One button plays both from the same moment; when the longer one is over, both begin again together. */
function PairView({ pair, room }: { pair: Pair; room?: string }) {
  const { t } = useTexts();
  const name = useSaid()(pair.name);
  const films = useRef<Partial<Record<"old" | "new", HTMLVideoElement | null>>>({}), wants = useRef(false);
  const [wanted, setWanted] = useState(false), [playing, setPlaying] = useState(false), [ratios, setRatios] = useState<number[]>([]);
  const all = () => Object.values(films.current).filter((v) => !!v), usable = () => all().filter((v) => v.readyState >= 2);
  const stop = useCallback(() => {
    wants.current = false;
    setPlaying(false);
    for (const v of Object.values(films.current)) v?.pause();
  }, []);
  useEffect(() => stop, [stop]);
  const go = async () => {
    const live = usable().filter((v) => !v.ended), both = live.length ? live : usable(), at = live.length ? Math.min(...live.map((v) => v.currentTime)) : 0;
    for (const v of both) if (v.ended || Math.abs(v.currentTime - at) > 0.02) v.currentTime = at;
    await Promise.all(both.map((v) => v.play())).catch(stop);
  };
  const start = async () => {
    begins(stop);
    wants.current = true;
    setWanted(true);
    await new Promise((r) => setTimeout(r)); // the films get their address now
    await Promise.all(all().map(ready));
    if (!wants.current || !usable().length) return stop();
    setPlaying(true);
    await go();
  };
  const ended = () => void (wants.current && usable().every((v) => v.ended) && go());
  const two = !!pair.old && !!pair.new, word = t(two ? (playing ? "home.look.stop_both" : "home.look.play_both") : playing ? "home.look.stop" : "home.teacher.play");
  const side = (which: "old" | "new") => (
    <Side which={which} shown={pair[which]} room={room} wanted={wanted} ended={ended} film={(v) => void (films.current[which] = v)} wide={(r) => setRatios((all) => [...all, r])} />
  );
  return (
    <article className="hl-pair" aria-label={name.say || pair.movement} style={{ "--ratio": Math.max(1, ...ratios) } as CSSProperties}>
      <header>
        {name.say ? <Said text={pair.name} as="h3" /> : <h3>{pair.movement.replace(/_/g, " ")}</h3>}
        <Button kind="primary" icon={playing ? "pause" : "play"} onClick={playing ? stop : start} aria-label={`${word}: ${name.say || pair.movement}`}>{word}</Button>
      </header>
      <div className="hl-pair__two">
        {side("old")}
        {side("new")}
      </div>
    </article>
  );
}

interface SideProps { which: "old" | "new"; shown: Shown | null; room?: string; wanted: boolean; ended: () => void; film: (v: HTMLVideoElement | null) => void; wide: (ratio: number) => void }
function Side({ which, shown, room, wanted, ended, film, wide }: SideProps) {
  const { t } = useTexts();
  const poster = useLookFile(shown?.poster), url = useLookFile(shown && (wanted || !shown.poster) ? shown.file : undefined);
  const video = useRef<HTMLVideoElement>(null), canvas = useRef<HTMLCanvasElement>(null);
  const [drawn, setDrawn] = useState(false), [broken, setBroken] = useState(false);
  const gone = !shown || broken || url === "";
  useEffect(() => film(gone ? null : video.current), [gone]);
  useEffect(() => { // a clip of module 1 is cut out, each picture once
    const v = video.current;
    if (!v || !url || !shown?.cut) return;
    let over = false, id = 0;
    const draw = () => void (!over && cutOut(v, canvas.current) && setDrawn(true));
    const next = () => {
      if (over) return;
      draw();
      id = v.requestVideoFrameCallback(next);
    };
    v.addEventListener("loadeddata", draw);
    v.addEventListener("seeked", draw);
    id = v.requestVideoFrameCallback(next);
    return () => {
      over = true;
      v.cancelVideoFrameCallback(id);
      v.removeEventListener("loadeddata", draw);
      v.removeEventListener("seeked", draw);
    };
  }, [url]);
  return (
    <figure className={`hl-side hl-side--${which}`}>
      <div className={`hl-side__stage ${gone ? "hl-side__stage--gone" : ""}`}>
        {gone ? (
          <p>{t("home.look.missing")}</p>
        ) : (
          <>
            {shown.cut && room && <img className="hl-side__room" src={room} alt="" />}
            {shown.cut && poster && !drawn && <img src={poster} alt="" />}
            {shown.cut && <canvas ref={canvas} hidden={!drawn} />}
            <video ref={video} src={url || undefined} poster={(!shown.cut && poster) || undefined} hidden={shown.cut} muted playsInline preload="auto" onEnded={ended} onError={() => url && setBroken(true)}
              onLoadedMetadata={(e) => !shown.cut && e.currentTarget.videoHeight && wide(e.currentTarget.videoWidth / e.currentTarget.videoHeight)} />
            {!shown.cut && poster && <img className="hl-side__measure" src={poster} alt="" onLoad={(e) => wide(e.currentTarget.naturalWidth / e.currentTarget.naturalHeight)} />}
            <AiMade frame />
          </>
        )}
        <span className="hl-side__which">{t(`home.look.${which}`)}</span>
      </div>
      {!gone && <figcaption><Judged shown={shown} /></figcaption>}
    </figure>
  );
}

function End({ look }: { look: Look }) {
  const { t, date } = useTexts();
  const made = /^\d{4}-\d\d-\d\d/.test(look.made) ? date(look.made.slice(0, 10), { dateStyle: "long", timeZone: "UTC" }) : "";
  return (
    <footer className="hl-end">
      <div className="hl-wide">
        {!!look.notes.length && (
          <Notice title={t("home.look.notes")}>
            <ul>{look.notes.map((note, i) => <Said key={i} text={note} as="li" />)}</ul>
          </Notice>
        )}
        <p>{made && `${t("home.look.made", { date: made })} `}{t("home.look.private")}</p>
      </div>
    </footer>
  );
}
