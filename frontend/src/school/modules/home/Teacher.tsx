import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Busy, Card, Notice, Pill, Wrong } from "../../kit/ui";
import { useMedia, useSoft, useTeacher, type MediaFile, type TeacherInfo } from "./common";

const PICTURES = ["head_front", "head_speaking", "board_explaining", "board_writing", "board_pointing", "body_front"];
const CLIPS = ["talk_open", "point_2", "write2_1", "to_board_1", "listen_3", "ask_1"];
const chosen = (all: MediaFile[], ids: string[]) => ids.map((id) => all.find((f) => f.id === id)).filter((f): f is MediaFile => !!f);

/** On the start page: the AI teacher of the school, always with his real face from module 1, never a drawing, and always called an AI. */
export function TeacherCard({ who }: { who: string }) {
  const { t } = useTexts();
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
    <a className="ho-portrait" href={link("/home/teacher")} aria-label={t("home.teacher.meet_label", { name: data?.name ?? "" })}>
      {face ? <img src={face} alt="" /> : <span className="ho-portrait__wait" aria-hidden="true" />}
      <span className="ho-portrait__chip"><span className="ho-dot" aria-hidden="true" />{t("home.teacher.ai")}</span>
      <span className="ho-portrait__text">
        <b>{data?.name ?? ""}</b>
        <span>{t(who === "platform" ? "home.teacher.example" : "home.teacher.yours")}</span>
        <span className="ho-portrait__go">{t("home.teacher.meet")}</span>
      </span>
    </a>
  );
}

/** The page of the AI teacher: his pictures, his movements and his voice, as module 1 has made them, through the school's service. */
export function TeacherPage() {
  const { t } = useTexts();
  const { data, error, again } = useTeacher();
  if (error) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  return (
    <div className="ho">
      <section className="ho-hero ho-hero--teacher" aria-labelledby="ho-teacher">
        <div className="ho-hero__lines" aria-hidden="true" />
        <div className="ho-hero__glow" aria-hidden="true" />
        <div className="ho-hero__text">
          <p className="ho-eyebrow">{t("home.teacher.eyebrow")}</p>
          <h1 id="ho-teacher" className="ho-display">{data.name}</h1>
          <p className="ho-lead">{t("home.teacher.lead", { name: data.name })}</p>
          <p className="ho-print">
            <Pill kind={data.source === "service" ? "good" : data.source === "folder" ? "warning" : "bad"}>{t(`home.teacher.source.${data.source}`)}</Pill>
          </p>
        </div>
        <div className="ho-hero__side">
          <Board teacher={data} />
        </div>
      </section>
      {data.source === "none" ? (
        <Notice kind="warning" title={t("home.teacher.away")}>
          <p>{t("home.teacher.away_do")}</p>
        </Notice>
      ) : (
        <>
          {data.voice && <Voice voice={data.voice} says={data.says} />}
          <Card title={t("home.teacher.moves")}>
            <p className="ho-quiet">{t("home.teacher.moves_about")}</p>
            <div className="ho-media">
              {chosen(data.clips, CLIPS).map((c) => <Clip key={c.id} clip={c} />)}
            </div>
          </Card>
          <Card title={t("home.teacher.pictures")}>
            <div className="ho-media ho-media--pictures">
              {chosen(data.pictures, PICTURES).map((p) => <Picture key={p.id} picture={p} name={data.name} />)}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}

function Board({ teacher }: { teacher: TeacherInfo }) {
  const { t } = useTexts();
  const board = teacher.pictures.find((p) => p.id === "board_explaining") ?? teacher.pictures[0];
  const url = useMedia(teacher.source !== "none" ? board?.file : undefined);
  return (
    <figure className="ho-board">
      {url ? <img src={url} alt={t("home.teacher.board_alt", { name: teacher.name })} /> : <span className="ho-board__wait" aria-hidden="true" />}
      <span className="ho-portrait__chip"><span className="ho-dot" aria-hidden="true" />{t("home.teacher.ai")}</span>
    </figure>
  );
}

function Voice({ voice, says }: { voice: MediaFile; says: string }) {
  const { t } = useTexts();
  const url = useMedia(voice.file);
  return (
    <section className="ho-voice" aria-labelledby="ho-voice">
      <div>
        <h2 id="ho-voice">{t("home.teacher.voice")}</h2>
        {says && <p className="ho-quote" lang="en" dir="ltr">“{says}”</p>}
        <p className="ho-quiet">{t("home.teacher.voice_about")}</p>
      </div>
      {url ? <audio controls preload="none" src={url} aria-label={t("home.teacher.voice")} /> : <Busy />}
    </section>
  );
}

function Clip({ clip }: { clip: MediaFile }) {
  const soft = useSoft();
  const url = useMedia(clip.file), still = useMedia(clip.preview || undefined);
  const name = soft(`home.clip.${clip.id}`, clip.name);
  return (
    <figure className="ho-clip">
      {url ? <video src={url} poster={still || undefined} muted loop playsInline controls preload="metadata" aria-label={name} /> : <span className="ho-board__wait" aria-hidden="true" />}
      <figcaption>{name}</figcaption>
    </figure>
  );
}

function Picture({ picture, name }: { picture: MediaFile; name: string }) {
  const { t } = useTexts();
  const soft = useSoft();
  const url = useMedia(picture.file);
  const what = soft(`home.picture.${picture.id}`, picture.name);
  return (
    <figure className="ho-clip">
      {url ? <img src={url} alt={t("home.teacher.picture_alt", { name, what })} loading="lazy" /> : <span className="ho-board__wait" aria-hidden="true" />}
      <figcaption>{what}</figcaption>
    </figure>
  );
}
