import { useEffect, useRef, useState } from "react";
import { call, standIn, useCall } from "../../kit/api";
import { Btn, Chips, Face, Fold, Ic, None, OneFold, Page, Quiet, Say, Sheet, Stage, Tile, scene, useCompact } from "../../kit/simple";
import { Offered } from "../../kit/offers";
import { comma, useTexts } from "../../kit/texts";
import { LANGUAGES } from "../../kit/texts-core";
import { Busy, Wrong, tell } from "../../kit/ui";
import { Guard } from "./Guard";
import { useDo } from "./office";

const WAYS = ["short", "steps", "depth"] as const;
type Way = (typeof WAYS)[number];
interface Chosen { grade: number | null; avatar_id: string | null; explains: Way }
interface Manner { grades: number[]; avatars: { id: string; name: string; languages: string[] }[]; chosen: Chosen[] }
interface Teacher { name: string; says: string; voice: { name: string; file: string } | null }

/** Canvas "SmTeacher": which AI teacher a grade has and how much it explains. */
export function Settings() {
  const { t, language } = useTexts(), { data, error, again } = useCall<Manner>("/classroom/manner"), teacher = useCall<Teacher>("/home/teacher");
  const small = useCompact(), [grade, setGrade] = useState("all"), [draft, setDraft] = useState<{ avatar_id: string | null; explains: Way }>(), [ask, setAsk] = useState(false), { busy, wrong, run } = useDo();
  if (error && !data) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  if (!data.avatars.length) return <Page title={t("kit.tab.sm.ai")}><None icon="face" title={t("sm.ai.none")}>{t("sm.ai.none_why")}</None></Page>;
  const own = (g: string) => data.chosen.find((c) => (g === "all" ? c.grade === null : c.grade === Number(g))), usual = own("all");
  const kept = { avatar_id: own(grade)?.avatar_id ?? usual?.avatar_id ?? data.avatars[0].id, explains: own(grade)?.explains ?? usual?.explains ?? "steps" };
  const now = draft ?? kept, avatar = data.avatars.find((a) => a.id === now.avatar_id) ?? data.avatars[0], single = data.chosen.filter((c) => c.grade !== null).map((c) => c.grade as number);
  const languages = new Intl.DisplayNames([language], { type: "language" }), known = teacher.data?.name === avatar.name ? teacher.data : undefined;
  const save = () => run(() => call("PUT", "/classroom/manner", { grade: grade === "all" ? null : Number(grade), ...now })).then((ok) => ok && (tell(t("sm.care.saved")), setDraft(undefined), setAsk(false), again()));
  const change = (d: Partial<typeof now>) => setDraft({ ...now, ...d });
  const lines = { short: ["3 bags = 15 kg", { gold: "1 bag = 5 kg" }], steps: ["3 bags = 15 kg", "15 : 3 = 5", { gold: "1 bag = 5 kg" }], depth: ["3 · x = 15", "x = 15 : 3", { gold: "x = 5 kg" }] }[now.explains];
  return (
    <Page title={t("kit.tab.sm.ai")} act={<Btn kind="primary" icon="check" busy={busy && !ask} disabled={!draft} onClick={() => (grade === "all" && single.length ? setAsk(true) : save())}>{t("sm.care.save")}</Btn>}>
      <Wrong error={wrong} />
      <div className="sm-care-two">
        <div className="sf-col">
          <div className="sm-care-stage"><Stage lines={lines} size={1.25} /></div>
          <Speaks example={t(`sm.ai.say.${now.explains}`)} teacher={known} />
        </div>
        <Tile>
          <b className="sf-big">{t("sm.ai.for")}</b>
          <Chips label={t("sm.ai.for")} value={grade} set={(g) => (setGrade(g), setDraft(undefined))} options={[{ value: "all", label: t(small ? "sm.audit.g.all" : "sm.ai.all_grades") }, ...data.grades.map((g) => ({ value: String(g), label: g }))]} />
          <b className="sf-big">{t("kit.ai_teacher")}</b>
          <div className="sm-care-pair">
            {data.avatars.map((a) => (
              <Tile key={a.id} className="sm-care-who" on={a.id === avatar.id} onClick={() => change({ avatar_id: a.id })}>
                <Face name={a.name} size={44} picture={a.name === teacher.data?.name ? scene("face") : undefined} />
                <span className="sf-line__t"><b><bdi>{a.name}</bdi></b><small>{t("sm.ai.ready")}</small></span>
                {a.id === avatar.id && <Ic name="check" weight={2.4} />}
              </Tile>
            ))}
          </div>
          <OneFold>
            <ul className="sf-lines sf-lines--grow">
              <li><Fold icon="steps" label={t("sm.ai.explains")} value={t(`sm.ai.way.${now.explains}`)}><Chips label={t("sm.ai.explains")} value={now.explains} set={(explains) => change({ explains })} options={WAYS.map((w) => ({ value: w, label: t(`sm.ai.way.${w}`) }))} /></Fold></li>
              <li><Fold icon="sound" label={t("sm.ai.voice")} value={known?.voice?.name ?? t("sm.ai.own_voice")}><Quiet>{t("sm.ai.voice_one")}</Quiet></Fold></li>
              <li><Fold icon="speed" label={t("sm.ai.speed")} value={t("sm.ai.speed_own")}><Quiet>{t("sm.ai.speed_how")}</Quiet></Fold></li>
              <li><Fold icon="globe" label={t("sm.ai.language")} value={avatar.languages.map((l) => languages.of(l)).join(comma())}>{LANGUAGES.map((l) => l.code).filter((l) => !avatar.languages.includes(l)).map((l) => <Say key={l} kind="off">{`${languages.of(l)}: ${t("sm.care.not_yet")}`}</Say>)}</Fold></li>
              <li><Guard key={avatar.id} id={avatar.id} name={avatar.name} grades={data.grades} /></li>
              <li><Offered name="languages.LessonsRead" /></li>
              <li><Offered key={grade} name="learning.Minutes" grade={grade} /></li>
              <li><Offered name="reports.Evening" /></li>
            </ul>
          </OneFold>
        </Tile>
      </div>
      {ask && (
        <Sheet title={t("sm.ai.all_ask")} onClose={() => setAsk(false)} busy={busy} foot={<><Btn onClick={() => setAsk(false)}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} onClick={save}>{t("sm.ai.all_yes")}</Btn></>}>
          <Quiet>{t("sm.ai.all_what", { grades: single.join(comma()) })}</Quiet>
        </Sheet>
      )}
    </Page>
  );
}

/** The sample of its voice. The service asks who it is, and an <audio> cannot say it, so the page fetches the file itself. */
function useSound(file?: string) {
  const [url, setUrl] = useState<string>();
  useEffect(() => {
    if (!file) return setUrl(undefined);
    let here = true, made = "";
    fetch(`/school-api/home/teacher/file?path=${encodeURIComponent(file)}`, { credentials: "same-origin", headers: standIn.get() ? { "X-Stand-In": standIn.get() } : {} })
      .then((r) => (r.ok ? r.blob() : undefined), () => undefined)
      .then((b) => here && b && setUrl((made = URL.createObjectURL(b))));
    return () => ((here = false), URL.revokeObjectURL(made));
  }, [file]);
  return url;
}

/** What it would say, and its voice: while the voice plays, the words that are really heard stand here. */
function Speaks({ example, teacher }: { example: string; teacher?: Teacher }) {
  const { t } = useTexts(), url = useSound(teacher?.voice?.file), sound = useRef<HTMLAudioElement>(null), [on, setOn] = useState(false);
  useEffect(() => void (sound.current?.pause(), setOn(false)), [url]);
  const play = () => (on ? sound.current?.pause() : (sound.current!.currentTime = 0, void sound.current?.play()));
  return (
    <Tile className="sm-care-says">
      {url && <><Btn kind="primary" className="sm-care-play" icon={on ? "pause" : "play"} label={t(on ? "sm.ai.stop" : "sm.ai.listen")} onClick={play} /><audio ref={sound} src={url} onPlay={() => setOn(true)} onPause={() => setOn(false)} onEnded={() => setOn(false)} /></>}
      <p dir="auto">{on ? teacher?.says : example}</p>
    </Tile>
  );
}
