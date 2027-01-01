import { useEffect, useRef, useState } from "react";
import { call, Refused, upload, useCall } from "../../kit/api";
import type { Me, Page } from "../../kit/pages";
import { link } from "../../kit/router";
import { setLanguage, useTexts } from "../../kit/texts";
import { LANGUAGES, type Language } from "../../kit/texts-core";
import { BarChart, Busy, bytes, Button, Card, Check, Dialog, Empty, FileDrop, Formula, Icon, keepMath, Notice, PageHead, Pager, Pill, Progress, Select, Table, Tabs, TextInput, tell, Wrong } from "../../kit/ui";
import { Parts } from "./parts";
import { Lessons, Reading } from "./Read";
import { Simple } from "./Simple";
import "./languages.css";

/** Module 7: the languages of the school (PDF section 12). Every part of the kit appears here in real use; /languages/parts shows them all in every state. */
interface Known {
  code: Language;
  name: string;
  dir: "ltr" | "rtl";
  state: "works" | "first_version";
  texts: number;
}
interface Word {
  key: string;
  en: string;
  he: string;
  ar: string;
  note: string;
}
interface Checked {
  name: string;
  size: number;
  kind: string;
  ok: boolean;
  why: "" | "kind" | "size" | "name";
}
type Where = "mine" | "texts" | "words" | "files";

/** Teachers, school administrators and UAvatar's own people: they see how far the texts are and the notes of the glossary. */
const staff = (me: Me) => me.roles.some((r) => r === "teacher" || r === "school_admin" || r === "platform_admin");

/** The name of a language in the language of the page: "אנגלית", "الإنجليزية". */
const named = (code: Language, page: Language) => new Intl.DisplayNames([page], { type: "language" }).of(code) ?? code;

function Languages({ me }: { me: Me }) {
  const { t } = useTexts();
  const first = new URLSearchParams(window.location.hash.split("?")[1]).get("tab") as Where | null;
  const [at, setAt] = useState<Where>(first && ["mine", "texts", "words", "files"].includes(first) ? first : "mine");
  return (
    <>
      <PageHead title={t("languages.title")} text={t("languages.about")}>
        {import.meta.env.DEV && staff(me) && <a className="uav-btn uav-btn--secondary" href={link("/languages/parts")}>{t("languages.all_parts")}</a>}
      </PageHead>
      <Tabs
        label={t("languages.title")}
        at={!staff(me) && at === "texts" ? "mine" : at}
        onAt={setAt}
        tabs={[
          { id: "mine", label: t("languages.tab.mine"), panel: <Mine me={me} /> },
          ...(staff(me) ? [{ id: "texts" as const, label: t("languages.tab.texts"), panel: <Texts /> }] : []),
          { id: "words", label: t("languages.tab.words"), panel: <Words me={me} /> },
          { id: "files", label: t("languages.tab.files"), panel: <Files /> },
        ]}
      />
    </>
  );
}

/** The language of the person: for the pages, for the voice of the avatar, for what is sent to him. */
function Mine({ me }: { me: Me }) {
  const { t, language } = useTexts();
  const inSchool = !me.roles.includes("platform_admin");
  const { data: known, error } = useCall<Known[]>("/languages/known");
  const { data: mine } = useCall<{ language: Language; chosen: boolean }>(inSchool ? "/languages/mine" : "");
  const [picked, setPicked] = useState<Language>();
  const [wrong, setWrong] = useState<Refused>();
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState<string>();
  const [saved, setSaved] = useState(false);
  // The message after saving comes in the new language: after the page has turned to it.
  useEffect(() => {
    if (!said) return;
    tell(t(said));
    setSaid(undefined);
  }, [said, t]);
  const now = picked ?? (mine?.chosen ? mine.language : language); // not chosen yet: what the page shows now
  const save = async () => {
    setBusy(true);
    setWrong(undefined);
    try {
      if (inSchool) await call("PUT", "/languages/mine", { language: now });
      setLanguage(now);
      setSaved(true);
      setSaid(inSchool ? "languages.mine.saved" : "languages.mine.kept");
    } catch (e) {
      setWrong(e as Refused);
    } finally {
      setBusy(false);
    }
  };
  if (!known) return error ? <Wrong error={error} /> : <Busy />;
  return (
    <>
      <Card title={t("languages.mine.title")}>
        <p className="uav-muted">{t(inSchool ? "languages.mine.about" : "languages.mine.platform")}</p>
        <fieldset className="lg-choose">
          <legend className="ks-hidden">{t("languages.mine.title")}</legend>
          {known.map((k) => (
            <label key={k.code} className="lg-language" data-on={k.code === now || undefined}>
              <input type="radio" name="language" value={k.code} checked={k.code === now} onChange={() => setPicked(k.code)} />
              <span className="lg-language__name" lang={k.code} dir={k.dir}>{k.name}</span>
              <span className="lg-language__way">
                <span className={`lg-way${k.dir === "rtl" ? " lg-way--back" : ""}`}><Icon name="arrowRight" size={16} /></span>
                {t(k.dir === "rtl" ? "languages.rtl" : "languages.ltr")}
              </span>
              <Pill kind={k.state === "works" ? "good" : "warning"}>{t(`languages.state.${k.state}`)}</Pill>
            </label>
          ))}
        </fieldset>
        {inSchool && mine && !mine.chosen && !saved && <p className="uav-field__hint">{t("languages.mine.not_yet")}</p>}
        <Wrong error={wrong} />
        <div className="ks-row">
          <Button kind="primary" icon="check" onClick={save} disabled={busy}>{t("kit.save")}</Button>
        </div>
      </Card>
      <Sample />
      <Notice kind="warning" title={t("languages.honest.title")}>
        <p>{t("languages.honest.text")}</p>
      </Notice>
    </>
  );
}

/** How a line of a lesson looks: the words from the direction of the language, the mathematics always from left to right. */
function Sample() {
  const { t } = useTexts();
  return (
    <Card title={t("languages.sample.title")}>
      <p className="lg-sample">
        {t("languages.sample.solve")} <Formula>2x + 3 = 11</Formula>
      </p>
      <p className="lg-sample">
        {t("languages.sample.so")} <Formula>2x = 8</Formula> {t("languages.sample.and")} <Formula>x = 4</Formula>.
      </p>
      <p className="lg-sample">{keepMath(t("languages.sample.caption"))}</p>
      <p className="uav-field__hint">{t("languages.sample.why")}</p>
    </Card>
  );
}

/** How far the texts of the pages are, module by module: read by the service from the files of the pages. */
function Texts() {
  const { t, language } = useTexts();
  const { data, error, again } = useCall<{ module: string; en: number; he: number; ar: number }[]>("/languages/texts");
  if (!data) return error ? <Wrong error={error} again={again} /> : <Busy />;
  /** The title of the module, or that of its start page (home has only pages). */
  const name = (module: string) => (module === "kit" ? t("languages.texts.kit") : t([`${module}.title`, `${module}.start.title`].find((key) => t(key) !== key) ?? module));
  const sum = (code: Language) => data.reduce((all, m) => all + m[code], 0);
  return (
    <>
      <Card title={t("languages.texts.done")}>
        <Progress label={t("languages.texts.in", { language: named("en", language) })} value={1} hint={t("languages.texts.n", { n: sum("en") })} />
        <Progress label={t("languages.texts.in", { language: named("he", language) })} value={sum("he")} max={sum("en")} hint={t("languages.texts.n", { n: sum("he") })} />
        <Progress label={t("languages.texts.in", { language: named("ar", language) })} value={sum("ar")} max={sum("en")} hint={t("languages.texts.n", { n: sum("ar") })} />
      </Card>
      <Card>
        <BarChart title={t("languages.texts.chart")} label={t("languages.texts.module")} value={t("languages.texts.count")} rows={[...data].sort((a, b) => b.en - a.en).map((m) => ({ label: name(m.module), value: m.en }))} />
      </Card>
    </>
  );
}

/** The glossary: one word for each thing, a long list to search and to turn over. */
function Words({ me }: { me: Me }) {
  const { t, date, language } = useTexts();
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState("12");
  const [notes, setNotes] = useState(false); // the notes are for teachers, in English
  const [open, setOpen] = useState<Word>();
  const { data, error, again } = useCall<{ total: number; page: number; size: number; rows: Word[] }>(`/languages/words?${new URLSearchParams({ q, page: String(page), size })}`);
  const pages = data ? Math.max(1, Math.ceil(data.total / data.size)) : 1;
  return (
    <>
      <div className="lg-filters">
        <TextInput label={t("kit.search")} type="search" optional value={q} onChange={(e) => (setQ(e.target.value), setPage(1))} hint={t("languages.words.search_hint")} />
        <Select label={t("languages.words.size")} value={size} onChange={(e) => (setSize(e.target.value), setPage(1))} options={["12", "24", "48"].map((n) => ({ value: n, label: n }))} />
        {staff(me) && <Check label={t("languages.words.notes")} checked={notes} onChange={(e) => setNotes(e.target.checked)} />}
      </div>
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && !data.total && (
        <Empty title={t("languages.words.none")}>
          <Button small onClick={() => setQ("")}>{t("languages.words.all")}</Button>
        </Empty>
      )}
      {data && data.total > 0 && (
        <Card title={t("kit.entries", { n: data.total })}>
          <Table
            title={t("languages.tab.words")}
            rows={data.rows}
            rowKey={(w) => w.key}
            columns={[
              {
                title: named("en", language),
                cell: (w) => (
                  <span className="lg-en">
                    <bdi lang="en">{w.en}</bdi>
                    {notes && staff(me) && w.note && <small className="uav-muted" lang="en"><bdi>{w.note}</bdi></small>}
                  </span>
                ),
              },
              { title: named("he", language), cell: (w) => <bdi lang="he">{w.he}</bdi> },
              { title: named("ar", language), cell: (w) => <bdi lang="ar">{w.ar}</bdi> },
              { title: t("languages.words.do"), cell: (w: Word) => <Button kind="ghost" small onClick={() => setOpen(w)} aria-label={t("languages.words.show", { word: w[language] ?? w.en })}>{t("languages.words.look")}</Button> },
            ]}
          />
          <Pager page={page} pages={pages} onPage={setPage} />
        </Card>
      )}
      <p className="uav-field__hint">{t("languages.words.source", { date: date("2026-12-27") })}</p>
      <Dialog open={!!open} title={open?.[language] ?? ""} onClose={() => setOpen(undefined)}>
        {open && (
          <div className="lg-word">
            <dl>
              {LANGUAGES.map((l) => l.code).map((code) => (
                <div key={code}>
                  <dt>{named(code, language)}</dt>
                  <dd lang={code}>
                    <bdi>{open[code]}</bdi>
                  </dd>
                </div>
              ))}
            </dl>
            {open.note && staff(me) && (
              <p className="uav-muted" lang="en">
                <bdi>{open.note}</bdi>
              </p>
            )}
            <Button data-first onClick={() => setOpen(undefined)}>{t("kit.close")}</Button>
          </div>
        )}
      </Dialog>
    </>
  );
}

/** Choosing files, with the progress of sending and the answer of the service. The service reads what they really are and keeps nothing. */
/** The same numbers as school/modules/languages/api.py: MAX_BYTES and ALL_MB (1 MB = 1024 × 1024 bytes, as everywhere in the school). */
const EACH = 25 * 1024 * 1024, TOGETHER = 30 * 1024 * 1024;

function Files() {
  const { t, language } = useTexts();
  const [sent, setSent] = useState<number>();
  const [done, setDone] = useState<Checked[]>();
  const [wrong, setWrong] = useState<Refused>();
  const stop = useRef<AbortController>(undefined);
  const send = async (files: File[]) => {
    setWrong(undefined);
    setDone(undefined);
    setSent(0);
    stop.current = new AbortController();
    try {
      const answer = await upload<Checked[]>("/languages/files", files, { progress: setSent, signal: stop.current.signal });
      setDone(answer);
      const good = answer.filter((f) => f.ok).length;
      tell(good === answer.length ? t("languages.files.checked", { n: answer.length }) : t("languages.files.unfit", { n: answer.length - good }), good === answer.length ? "good" : "bad");
    } catch (e) {
      if ((e as Refused).problem?.code === "stopped") tell(t("languages.files.stopped"));
      else setWrong(e as Refused);
    } finally {
      setSent(undefined);
    }
  };
  const size = (n: number) => bytes(n, language);
  return (
    <>
      <Card title={t("languages.files.title")}>
        <p className="uav-muted">{t("languages.files.about")}</p>
        <FileDrop label={t("languages.files.label")} hint={t("languages.files.hint", { size: size(EACH), total: size(TOGETHER) })} accept={[".pdf", ".docx", ".pptx", "image/png", "image/jpeg", "image/webp"]} max={10} maxBytes={EACH} maxTotal={TOGETHER} onFiles={send} disabled={sent !== undefined} />
        {sent !== undefined && (
          <div className="lg-sending">
            <Progress label={t("languages.files.sending")} value={sent} />
            <Button onClick={() => stop.current?.abort()}>{t("languages.files.stop")}</Button>
          </div>
        )}
        <Wrong error={wrong} />
      </Card>
      {done && (
        <Card title={t("languages.files.answer")}>
          <Table
            title={t("languages.files.answer")}
            rows={done}
            rowKey={(f) => f.name + f.size}
            columns={[
              { title: t("languages.files.name"), cell: (f) => <bdi>{f.name}</bdi> },
              { title: t("languages.files.kind"), cell: (f) => t(`languages.kind.${f.kind}`) },
              { title: t("languages.files.size"), cell: (f) => size(f.size), number: true },
              { title: t("languages.files.state"), cell: (f) => <Pill kind={f.ok ? "good" : "bad"}>{t(`languages.why.${f.why || "ok"}`)}</Pill> },
            ]}
          />
        </Card>
      )}
    </>
  );
}

const everyone: Page["roles"] = ["student", "teacher", "school_admin", "guardian", "platform_admin"];
const STAFF: Page["roles"] = ["teacher", "school_admin", "platform_admin"]; // the same people as staff() above
export const pages: Page[] = [
  { path: "/languages", title: "languages.title", roles: everyone, menu: { order: 70, icon: "chat", rare: true }, view: Languages },
  { path: "/languages/lessons", title: "languages.lesson.title", roles: ["teacher", "school_admin"], view: Lessons },
  { path: "/languages/lessons/:id", title: "languages.lesson.title", roles: ["teacher", "school_admin"], view: Reading },
  ...(import.meta.env.DEV ? [{ path: "/languages/parts", title: "languages.parts.title", roles: STAFF, view: Parts }, { path: "/languages/simple", title: "languages.simple.title", roles: STAFF, view: Simple }] : []),
];
