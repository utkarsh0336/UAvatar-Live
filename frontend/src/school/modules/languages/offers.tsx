import { useEffect, useState } from "react";
import { call, standIn, upload, useCall, type Refused } from "../../kit/api";
import type { IcName } from "../../kit/icons";
import { Btn, Chips, Line, Lines, Note, Quiet, Say } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import type { Language } from "../../kit/texts-core";
import { Busy, tell, Wrong } from "../../kit/ui";
import { called, Mark, nameOf, type InLanguage } from "./Read";

/** In which language the AI teacher gives a lesson, for a page that plans one. Nothing is shown for a lesson in one language. `languages` comes with GET /classroom/lessons/:id. */
export function LessonLanguage({ languages, value, set }: { languages: InLanguage[]; value: string; set: (language: Language) => void }) {
  const { t } = useTexts(), can = languages.filter((x) => !x.changed), chosen = can.find((x) => x.language === value);
  if (can.length < 2) return null;
  return (
    <div className="sf-col">
      <b>{t("languages.lesson.which")}</b>
      <Chips<Language> label={t("languages.lesson.which")} value={value as Language} options={can.map((x) => ({ value: x.language, label: <span lang={x.language}>{nameOf(x.language)}</span> }))} set={set} />
      {chosen && !chosen.own && !chosen.read_by && <Note kind="warn" icon="info" title={t("languages.lesson.unread_long")} />}
    </div>
  );
}

/** The same for a lesson that is planned already: the language can be changed until it begins. Afterwards it only says which one it is. */
export function ForClass({ session, lesson, language, planned, changed }: { session: string; lesson: string | null; language: string; planned: boolean; changed: () => void }) {
  const { t, language: page } = useTexts(), plan = useCall<{ languages: InLanguage[] }>(planned && lesson ? `/classroom/lessons/${lesson}` : ""), [wrong, setWrong] = useState<Refused>(), [now, setNow] = useState(language);
  useEffect(() => setNow(language), [language]);
  const set = (to: Language) => (setNow(to), setWrong(undefined), void call("PUT", `/classroom/sessions/${session}/language`, { language: to }).then(() => (tell(t("languages.lesson.chosen", { language: called(to, page) }), "good"), changed()), (e) => (setNow(language), setWrong(e as Refused))));
  if (!planned) return <Quiet>{t("languages.lesson.stays", { language: called(language, page) })}</Quiet>;
  return <><Wrong error={wrong} />{plan.data && <LessonLanguage languages={plan.data.languages} value={now} set={set} />}</>;
}

interface Read { texts: number; changed: number; wrong: { key: string; what: string; text: string }[] }
interface Part { state: "ready" | "unread" | "practice" | "missing"; there: number; of: number; read: number; needs: { name: string; gb: number; licence: string; yes: boolean } | null; off: boolean }
interface OfLanguage { code: string; name: string; pages: Part; lessons: Part; ear: Part; voice: Part }
const SIGN = { ready: "good", unread: "wait", practice: "wait", missing: "bad" } as const;

/** What is there for one language and what is missing, in four lines: texts, lessons, ear, voice (GET /languages/state). */
export function State({ code }: { code: string }) {
  const { t, language } = useTexts(), { data, error, again } = useCall<OfLanguage[]>("/languages/state"), mine = data?.find((x) => x.code === code);
  if (error) return <Wrong error={error} again={again} />;
  if (!mine) return data ? null : <Busy />;
  const n = new Intl.NumberFormat(language), rows: [IcName, "pages" | "lessons" | "ear" | "voice", Part][] = [["text", "pages", mine.pages], ["book", "lessons", mine.lessons], ["mic", "ear", mine.ear], ["sound", "voice", mine.voice]];
  const more = (p: Part) => p.off ? t("languages.state.off") : p.needs ? t(p.needs.yes ? "languages.state.load" : "languages.state.needs", { name: `\u2066${p.needs.name}\u2069`, gb: n.format(p.needs.gb), licence: p.needs.licence }) : p.of ? t("languages.state.there", { n: p.there, of: p.of }) : undefined;
  return <Lines label={t("languages.state.title")}>{rows.map(([icon, what, p]) => <Line key={what} icon={icon} name={t(`languages.state.${what}`)} sub={more(p)} right={<Say kind={SIGN[p.state]}>{t(`languages.state.is.${p.state}`)}</Say>} />)}</Lines>;
}

/** For the School Master: how many lessons in another language wait for a reader, and the way to them. Nothing when there are none. */
export function LessonsRead() {
  const { t } = useTexts(), { data } = useCall<{ languages: InLanguage[] }[]>("/languages/lessons"), waits = (data ?? []).flatMap((l) => l.languages).filter((x) => !x.own && !x.read_by);
  if (!data?.length) return null;
  return <Line icon="globe" name={t("languages.lesson.title")} sub={waits.length ? t("languages.lesson.wait", { n: waits.length }) : t("languages.lesson.all_read")} href="/languages/lessons" />;
}

/** One language of a lesson with its mark, for a list of another page. */
export const LanguageMark = ({ of }: { of: InLanguage }) => <Mark of={of} named />;

/** The file for a translator, and what came back (UMaster). */
export function ForTranslator({ code }: { code: string }) {
  const { t } = useTexts(), [found, setFound] = useState<Read>(), [wrong, setWrong] = useState<Refused>();
  const get = async () => {
    const answer = await fetch(`/school-api/languages/texts/${code}.xlsx`, { credentials: "same-origin", headers: standIn.get() ? { "X-Stand-In": standIn.get() } : {} });
    if (!answer.ok) return;
    const url = URL.createObjectURL(await answer.blob());
    Object.assign(document.createElement("a"), { href: url, download: `uavatar-texts-${code}.xlsx` }).click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  };
  const check = (file?: File) => file && upload<Read>(`/languages/texts/${code}/check`, [file], { name: "file" }).then((x) => (setFound(x), setWrong(undefined)), setWrong);
  return (
    <div className="sf-col">
      <div className="sf-row sf-row--wrap">
        <Btn icon="download" onClick={() => void get()}>{t("languages.file.get")}</Btn>
        <label className="uav-btn uav-btn--secondary"><input type="file" className="ks-hidden" accept=".xlsx" onChange={(e) => void check(e.target.files?.[0])} />{t("languages.file.check")}</label>
      </div>
      <Wrong error={wrong} />
      {found && <Note kind={found.wrong.length ? "warn" : "good"} title={found.wrong.length ? t("languages.file.wrong", { n: found.wrong.length }) : t("languages.file.good", { n: found.changed })}>
        {found.wrong.slice(0, 5).map((w, i) => <p key={i}><bdi dir="ltr">{w.key}</bdi>: {t(`languages.file.what.${w.what}`)}</p>)}
      </Note>}
    </div>
  );
}
