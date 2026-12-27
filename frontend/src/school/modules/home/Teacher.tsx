import { useEffect, useRef, useState } from "react";
import type { Me } from "../../kit/pages";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, Notice, Pill, Wrong } from "../../kit/ui";
import { CutClip } from "./Clip";
import { useMedia, useSoft, useTeacher, useTeacherName, type MediaFile, type TeacherInfo } from "./common";

const PICTURES = ["head_front", "head_speaking", "board_explaining", "board_writing", "board_pointing", "body_front"];
/** The kinds of movement on his page: the clip of module 1 if it passed and the owner took it, otherwise his still picture of the same kind. */
const KINDS = [
  { clip: "talk_open", still: "head_speaking" },
  { clip: "point_2", still: "board_pointing" },
  { clip: "write2_1", still: "board_writing" },
  { clip: "to_board_1", still: "board_explaining" },
  { clip: "listen_3", still: "head_front" },
  { clip: "ask_1", still: "head_speaking" },
];
const chosen = (all: MediaFile[], ids: string[]) => ids.map((id) => all.find((f) => f.id === id)).filter((f): f is MediaFile => !!f);
const isAdmin = (me?: Me) => !!me?.roles.includes("platform_admin");

/** On the start page: the AI teacher of the school, always with his real face from module 1, never a drawing, and always called an AI. */
export function TeacherCard({ who }: { who: string }) {
  const { t } = useTexts();
  const named = useTeacherName();
  const { data, error } = useTeacher();
  const face = useMedia(data?.source !== "none" ? data?.face : undefined);
  if (error || data?.source === "none") {
    return (
      <div className="ho-portrait ho-portrait--away">
        <p>{t("home.teacher.away")}</p>
      </div>
    );
  }
  return (
    <a className="ho-portrait" href={link("/home/teacher")}>
      {face ? <img src={face} alt="" /> : <span className="ho-portrait__wait" aria-hidden="true" />}
      <span className="ho-portrait__chip"><span className="ho-dot" aria-hidden="true" />{t("home.teacher.ai")}</span>
      <span className="ho-portrait__text">
        <b>{named(data)}</b>
        <span className="ks-more">{t(who === "platform" ? "home.teacher.example" : "home.teacher.yours")}</span>
        <span className="ho-portrait__go">{t("home.teacher.meet")}</span>
      </span>
    </a>
  );
}

/** The page of the AI teacher: his pictures, his movements and his voice, as module 1 has made them, through the school's service. */
export function TeacherPage({ me }: { me?: Me }) {
  const { t } = useTexts();
  const named = useTeacherName();
  const { data, error, again } = useTeacher();
  if (error) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const name = named(data);
  return (
    <div className="ho">
      <section className="ho-hero ho-hero--teacher" aria-labelledby="ho-teacher">
        <div className="ho-hero__lines" aria-hidden="true" />
        <div className="ho-hero__glow" aria-hidden="true" />
        <div className="ho-hero__text">
          <p className="ho-eyebrow">{t("home.teacher.eyebrow")}</p>
          <h1 id="ho-teacher" className="ho-display">{name}</h1>
          <p className="ho-lead">{t("home.teacher.lead", { name })}</p>
          {isAdmin(me) && data.source !== "service" && (
            <p className="ho-print">
              <Pill kind={data.source === "folder" ? "warning" : "bad"}>{t(`home.teacher.source.${data.source}`)}</Pill>
            </p>
          )}
        </div>
        {data.source !== "none" && (
          <div className="ho-hero__side">
            <Board teacher={data} name={name} />
          </div>
        )}
      </section>
      {data.source === "none" ? (
        <Notice kind="info" title={t("home.teacher.away")}>{isAdmin(me) && <p>{t("home.teacher.away_do")}</p>}</Notice>
      ) : (
        <>
          {data.voice && <Voice voice={data.voice} says={data.says} />}
          <Card title={t("home.teacher.moves")}>
            <p className="ho-quiet">{t("home.teacher.moves_about")}</p>
            <div className="ho-media">
              {KINDS.map((kind) => (
                <Movement key={kind.clip} kind={kind} teacher={data} name={name} />
              ))}
            </div>
          </Card>
          <Card title={t("home.teacher.pictures")}>
            <div className="ho-media ho-media--pictures">
              {chosen(data.pictures, PICTURES).map((p) => <Picture key={p.id} picture={p} name={name} />)}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}

function Board({ teacher, name }: { teacher: TeacherInfo; name: string }) {
  const { t } = useTexts();
  const board = teacher.pictures.find((p) => p.id === "board_explaining") ?? teacher.pictures[0];
  const url = useMedia(board?.file);
  return (
    <figure className="ho-board">
      {url ? <img src={url} alt={t("home.teacher.board_alt", { name })} /> : <span className="ho-board__wait" aria-hidden="true" />}
      <span className="ho-portrait__chip"><span className="ho-dot" aria-hidden="true" />{t("home.teacher.ai")}</span>
    </figure>
  );
}

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;

/** His voice in a player of the kit's look: a button with a word, the time, and a slider that the keyboard and a screen reader can use. */
function Voice({ voice, says }: { voice: MediaFile; says: string }) {
  const { t } = useTexts();
  const url = useMedia(voice.file);
  const sound = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [at, setAt] = useState(0);
  const [long, setLong] = useState(voice.seconds || 0);
  useEffect(() => {
    const a = sound.current;
    if (!a) return;
    const time = () => setAt(a.currentTime), known = () => Number.isFinite(a.duration) && setLong(a.duration), over = () => setPlaying(false);
    a.addEventListener("timeupdate", time);
    a.addEventListener("loadedmetadata", known);
    a.addEventListener("ended", over);
    a.addEventListener("pause", over);
    return () => {
      a.removeEventListener("timeupdate", time);
      a.removeEventListener("loadedmetadata", known);
      a.removeEventListener("ended", over);
      a.removeEventListener("pause", over);
    };
  }, [url]);
  const toggle = () => {
    const a = sound.current;
    if (!a) return;
    if (playing) a.pause();
    else void a.play().then(() => setPlaying(true)).catch(() => setPlaying(false));
  };
  return (
    <section className="ho-voice" aria-labelledby="ho-voice">
      <div>
        <h2 id="ho-voice">{t("home.teacher.voice")}</h2>
        {says && (
          <p className="ho-quote">
            <span className="ho-quote__lang">{t("home.teacher.says_in_english")}</span>{" "}
            <span lang="en" dir="ltr">“{says}”</span>
          </p>
        )}
        <p className="ho-quiet">{t("home.teacher.voice_about")}</p>
      </div>
      <div className="ho-player">
        {url && <audio ref={sound} src={url} preload="metadata" />}
        <Button icon={playing ? "pause" : "play"} onClick={toggle} disabled={!url}>
          {t(playing ? "home.teacher.pause" : "home.teacher.play")}
        </Button>
        <input type="range" dir="ltr" className="ho-player__line" min={0} max={long || 0} step={0.1} value={Math.min(at, long || 0)} disabled={!url || !long}
          aria-label={t("home.teacher.position")} aria-valuetext={`${clock(at)} / ${clock(long)}`}
          onChange={(e) => { if (sound.current) sound.current.currentTime = Number(e.target.value); setAt(Number(e.target.value)); }} />
        <span className="ho-player__time" dir="ltr">{clock(at)} / {clock(long)}</span>
      </div>
    </section>
  );
}

function Movement({ kind, teacher, name }: { kind: (typeof KINDS)[number]; teacher: TeacherInfo; name: string }) {
  const { t } = useTexts();
  const soft = useSoft();
  const clip = teacher.clips.find((c) => c.id === kind.clip);
  const what = soft(`home.clip.${kind.clip}`, clip?.name ?? kind.clip);
  if (clip) return <CutClip clip={clip} name={what} />;
  const still = teacher.pictures.find((p) => p.id === kind.still);
  return still ? <Picture picture={still} name={name} caption={what} note={t("home.teacher.made_again")} /> : null;
}

function Picture({ picture, name, caption, note }: { picture: MediaFile; name: string; caption?: string; note?: string }) {
  const { t } = useTexts();
  const soft = useSoft();
  const url = useMedia(picture.file);
  const what = caption ?? soft(`home.picture.${picture.id}`, picture.name);
  return (
    <figure className="ho-clip">
      <span className="ho-clip__frame">
        {url ? <img src={url} alt={t("home.teacher.picture_alt", { name, what })} /> : <span className="ho-board__wait" aria-hidden="true" />}
      </span>
      <figcaption>
        {what}
        {note && <small>{note}</small>}
      </figcaption>
    </figure>
  );
}
