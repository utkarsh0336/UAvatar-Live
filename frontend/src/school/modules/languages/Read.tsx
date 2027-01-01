import { useState } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import { useAddress } from "../../kit/router";
import { Btn, Chips, Line, Lines, None, Note, Page, Quiet, Say, Sheet, Tile } from "../../kit/simple";
import { subjectName, useTexts } from "../../kit/texts";
import { LANGUAGES, type Language } from "../../kit/texts-core";
import { Busy, Check, tell, TextInput, Wrong } from "../../kit/ui";
import "./languages.css";

export interface InLanguage { language: Language; title: string; own: boolean; read_by: string; read_at: string | null; remark: string; changed: boolean }
interface LessonIn { id: string; title: string; subject: string; grade: number; state: string; languages: InLanguage[] }
interface Sentence { place: string; board: string; original: string; words: string }
interface ToRead { lesson: LessonIn; language: Language; lines: Sentence[] }

export const nameOf = (code: string) => LANGUAGES.find((l) => l.code === code)?.name ?? code;
/** The name of a language in the language of the page. */
export const called = (code: string, page: string) => new Intl.DisplayNames([page], { type: "language" }).of(code) ?? nameOf(code);
const wayOf = (code: string) => LANGUAGES.find((l) => l.code === code)?.dir ?? "ltr";

/** Whether somebody who speaks the language has read the lesson in it. */
export function Mark({ of: x, named }: { of: InLanguage; named?: boolean }) {
  const { t } = useTexts(), name = named && <bdi lang={x.language}>{nameOf(x.language)}</bdi>;
  if (x.changed) return <Say kind="bad">{name} {t("languages.lesson.changed")}</Say>;
  return x.own || x.read_by ? <Say>{name} {!x.own && t("languages.lesson.read")}</Say> : <Say kind="wait">{name} {t("languages.lesson.unread")}</Say>;
}

/** The lessons that exist in more than one language, and who has read them. */
export function Lessons() {
  const { t, language } = useTexts(), { data, error, again } = useCall<LessonIn[]>("/languages/lessons");
  return (
    <Page title={t("languages.lesson.title")} sub={t("languages.lesson.about")} back="/languages">
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && !data.length && <None icon="book" title={t("languages.lesson.none")} />}
      {!!data?.length && (
        <Lines label={t("languages.lesson.title")}>
          {data.map((l) => <Line key={l.id} icon="book" name={<span dir="auto">{l.languages.find((x) => x.language === language)?.title ?? l.title}</span>} sub={`${subjectName(t, l.subject)}, ${t("languages.lesson.grade", { n: l.grade })}`} href={`/languages/lessons/${l.id}`}
            right={<span className="lg-marks">{l.languages.filter((x) => !x.own).map((x) => <Mark key={x.language} of={x} named />)}</span>} />)}
        </Lines>
      )}
    </Page>
  );
}

/** One lesson, sentence by sentence beside the original, for the person who reads it. */
export function Reading({ params }: { params: Record<string, string> }) {
  const { t, language: page } = useTexts(), wanted = new URLSearchParams(useAddress().split("?")[1]).get("in");
  const others = LANGUAGES.filter((l) => l.code !== "en").map((l) => l.code), [language, setLanguage] = useState<Language>(others.find((c) => c === wanted) ?? others.find((c) => c === page) ?? others[0]);
  const { data, error, again } = useCall<ToRead>(`/languages/lessons/${params.id}/${language}`);
  const [open, setOpen] = useState<"" | "right" | "wrong">(""), [line, setLine] = useState<Sentence>();
  const mine = data?.language === language ? data : undefined, mark = mine?.lesson.languages.find((x) => x.language === language);
  const has = mine?.lesson.languages.filter((x) => !x.own).map((x) => x.language) ?? [language];
  return (
    <Page title={mark?.title ?? t("languages.lesson.title")} sub={mine?.lesson.title} back="/languages/lessons" act={mine && <>
      <Btn onClick={() => setOpen("wrong")}>{t("languages.lesson.not_right")}</Btn>
      <Btn kind="primary" icon="check" onClick={() => setOpen("right")}>{t("languages.lesson.is_right")}</Btn>
    </>}>
      {has.length > 1 && <Chips<Language> label={t("languages.lesson.which")} value={language} options={has.map((c) => ({ value: c, label: <span lang={c}>{nameOf(c)}</span> }))} set={setLanguage} />}
      <Wrong error={error} again={again} />
      {!mine && !error && <Busy />}
      {mark && (mark.read_by && !mark.changed ? <Note kind="good" icon="ok" title={t("languages.lesson.read_by", { name: mark.read_by })}>{mark.remark}</Note>
        : <Note kind="warn" icon="info" title={t(mark.changed ? "languages.lesson.changed_long" : "languages.lesson.unread_long")}>{mark.remark}</Note>)}
      {mine && (
        <Tile>
          <ol className="lg-lines">
            {mine.lines.map((x) => (
              <li key={x.place}>
                <div>
                  {x.board && <bdi className="ks-formula" dir="ltr">{x.board}</bdi>}
                  <p><bdi lang={language} dir={wayOf(language)}>{x.words}</bdi></p>
                  <p className="sf-quiet"><bdi lang="en" dir="ltr">{x.original}</bdi></p>
                </div>
                <Btn kind="ghost" small icon="pen" label={t("languages.lesson.better")} onClick={() => setLine(x)} />
              </li>
            ))}
          </ol>
        </Tile>
      )}
      {open && mine && <Said right={open === "right"} id={params.id} language={language} onClose={() => setOpen("")} done={() => (setOpen(""), again())} />}
      {line && <Better line={line} id={params.id} language={language} onClose={() => setLine(undefined)} done={() => (setLine(undefined), again())} />}
    </Page>
  );
}

function Said({ right, id, language, onClose, done }: { right: boolean; id: string; language: Language; onClose: () => void; done: () => void }) {
  const { t, language: page } = useTexts(), [speaks, setSpeaks] = useState(false), [remark, setRemark] = useState(""), [wrong, setWrong] = useState<Refused>(), [busy, setBusy] = useState(false);
  const send = () => (setBusy(true), call("POST", `/languages/lessons/${id}/${language}/read`, { right, mother_tongue: true, remark }).then(() => (tell(t("languages.lesson.thanks"), "good"), done()), setWrong).finally(() => setBusy(false)));
  return (
    <Sheet title={t(right ? "languages.lesson.is_right" : "languages.lesson.not_right")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" icon="check" busy={busy} disabled={!speaks || (!right && !remark.trim())} onClick={() => void send()}>{t("languages.lesson.save")}</Btn></>}>
      <Wrong error={wrong} />
      <Check label={t("languages.lesson.i_speak", { language: called(language, page) })} checked={speaks} onChange={(e) => setSpeaks(e.target.checked)} data-first />
      <TextInput label={t("languages.lesson.remark")} optional={right} maxLength={1000} value={remark} onChange={(e) => setRemark(e.target.value)} />
    </Sheet>
  );
}

function Better({ line, id, language, onClose, done }: { line: Sentence; id: string; language: Language; onClose: () => void; done: () => void }) {
  const { t, language: page } = useTexts(), [words, setWords] = useState(line.words), [wrong, setWrong] = useState<Refused>(), [busy, setBusy] = useState(false);
  const send = () => (setBusy(true), call("PUT", `/languages/lessons/${id}/${language}`, { place: line.place, words }).then(() => (tell(t("languages.lesson.saved"), "good"), done()), setWrong).finally(() => setBusy(false)));
  return (
    <Sheet title={t("languages.lesson.better")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" icon="check" busy={busy} disabled={!words.trim() || words.trim() === line.words} onClick={() => void send()}>{t("languages.lesson.save")}</Btn></>}>
      <Wrong error={wrong} />
      {line.board && <bdi className="ks-formula" dir="ltr">{line.board}</bdi>}
      <p lang="en" dir="auto">{line.original}</p>
      <TextInput label={called(language, page)} lang={language} dir={wayOf(language)} maxLength={400} value={words} onChange={(e) => setWords(e.target.value)} data-first />
      <Quiet>{t("languages.lesson.again")}</Quiet>
    </Sheet>
  );
}

