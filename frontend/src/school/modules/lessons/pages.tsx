import { useEffect, useId, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { call, Refused, useCall } from "../../kit/api";
import type { Me, Page } from "../../kit/pages";
import { go, link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, Check, Empty, Notice, PageHead, Pager, Pill, Select, Table, Tabs, TextInput, Wrong, ltr, pageCount, pageOf, tell } from "../../kit/ui";
import { Board, type Shown, type Step } from "./Board";
import { ShowForm, Small } from "./Show";
import "./lessons.css";

/**
 * Lessons (module 21, task 4.4 of module 4): a lesson from a chapter of a set that UAvatar's knowledge admin attached to the avatar.
 * The teacher reads it, changes it, sees it on the board and approves it; without approval no class starts with it (the database says so too).
 * A teacher chooses among the attached sets; he never attaches or removes knowledge.
 */
type State = "draft" | "checked" | "approved" | "withdrawn";
type Reviewed = "waits" | "yes" | "no";
interface Row {
  id: string;
  title: string;
  state: State;
  grade: number;
  language: string;
  topic: string;
  avatar: string;
  set_name: string;
  book: string;
  pages: string;
  maker: string;
  practice: boolean;
  reviewed: Reviewed;
  passed: boolean;
  unknown: number;
  book_here: boolean;
  maker_kind: "written" | "practice" | "model";
  words_ok: boolean;
  changed_at: string;
}
interface Checked {
  name: string;
  ok: boolean | null;
  say: string;
}
interface Fact {
  n: number;
  page: number;
  quote: string;
  steps: string[];
}
interface Detail extends Row {
  body: { title: string; steps: Step[]; sound_minutes: number };
  goals: string[];
  facts: Fact[];
  checks: Checked[];
  source: string;
  version: number;
  approved_by: string | null;
  approved_at: string | null;
  made_by: string;
  licence: string;
  book_url: string;
  book_name: string;
  section: string;
  avatar_id: string;
  /** What each picture and drawing shows, in words. */
  shown?: Record<string, string>;
  versions?: { n: number; at: string; why: string; who: string | null }[];
  review?: { verdict: "yes" | "no"; remark: string; looked: string[]; at: string; who: string } | null;
}
interface Source {
  id: string;
  name: string;
  sets: { id: string; name: string; subject: string; grade: number; language: string; books: { id: string; title: string; pages: number }[] }[];
}
interface Chapter {
  number: string;
  title: string;
  first: number;
  last: number;
  first_printed: number;
  last_printed: number;
}

const STATE_KIND = { draft: "warning", checked: "info", approved: "good", withdrawn: "bad" } as const;
const REVIEW_KIND = { waits: "warning", not_read: "info", yes: "good", no: "bad" } as const;
const CHECK_NAMES = ["form", "rules", "timeline", "movements", "board", "sums", "check after each step", "short sentences", "facts", "words"];
const LOOK = ["right", "sums", "level", "facts", "questions"] as const;
const isTeacher = (me: Me) => me.roles.includes("teacher");

function StatePill({ state }: { state: State }) {
  const { t } = useTexts();
  return <Pill kind={STATE_KIND[state]}>{t(`lessons.state.${state}`)}</Pill>;
}
/** What the maths teacher said. "waits" only where the lesson really waits for him: sentences that are not in the book, or one of the ten that an AI wrote.
 * All others need only the approval; he can read them all the same, so until then they are "not read". */
type Read = Pick<Row, "reviewed" | "words_ok" | "maker_kind" | "state">;
const review = (r: Read) => (r.reviewed !== "waits" ? r.reviewed : r.state !== "approved" && (!r.words_ok || r.maker_kind === "written") ? "waits" : "not_read");
function ReviewPill({ lesson }: { lesson: Read }) {
  const { t } = useTexts();
  return <Pill kind={REVIEW_KIND[review(lesson)]}>{t(`lessons.reviewed.${review(lesson)}`)}</Pill>;
}
const checkName = (name: string) => `lessons.check.${name.replace(/ /g, "_")}`;
const WHY = new Set(["made", "changed", "practice"]);

/** The language of the lesson, named in the language of the page: the lesson is in the language of its book. */
function useLanguageName() {
  const { language } = useTexts();
  return (code: string) => {
    try {
      return new Intl.DisplayNames([language], { type: "language" }).of(code) ?? code;
    } catch {
      return code;
    }
  };
}

/** The licence of the book in the page's language; "NC" means: not for business use. Empty: module 4 does not pass it on yet. */
function Licence({ lesson }: { lesson: { licence: string; book_url?: string } }) {
  const { t } = useTexts();
  if (!lesson.licence) return <span className="ls-muted">{t("lessons.licence.unknown")}</span>;
  return (
    <span>
      {t("lessons.licence", { licence: "" })}<span dir="ltr" lang="en">{lesson.licence}</span>
      {/\bNC\b/.test(lesson.licence) && <> · <b>{t("lessons.licence.nc")}</b></>}
      {lesson.book_url && <> · <a href={lesson.book_url} target="_blank" rel="noreferrer noopener" className="ls-link">{t("lessons.book_link")}</a></>}
    </span>
  );
}

/** Where the lesson comes from, in the page's language; the name of the book stays as the book writes it. */
function From({ lesson }: { lesson: Pick<Detail, "book_name" | "section" | "pages" | "book"> }) {
  const { t } = useTexts();
  return (
    <span>
      {t("lessons.from")} <cite dir="ltr" lang="en">{lesson.book_name || lesson.book}</cite> · <span className="ls-nowrap">{t("lessons.pages", { pages: ltr(lesson.pages) })}</span>
    </span>
  );
}

function ChecksPill({ r }: { r: Row }) {
  const { t } = useTexts();
  if (!r.passed) return <Pill kind="bad">{t("lessons.checks.not_all")}</Pill>;
  if (!r.words_ok) return <Pill kind="warning">{t("lessons.checks.of", { n: CHECK_NAMES.length - 1, all: CHECK_NAMES.length })}</Pill>; // the maths teacher's column says why
  return <Pill kind={r.unknown ? "warning" : "good"}>{r.unknown ? t("lessons.checks.read", { n: r.unknown }) : t("lessons.checks.all")}</Pill>;
}

// --- the list ---
function Lessons({ me }: { me: Me }) {
  const { t, date } = useTexts();
  const { data, error, again } = useCall<Row[]>("/lessons");
  const [page, setPage] = useState(1);
  const waiting = (data ?? []).filter((r) => r.practice && r.topic && r.reviewed === "waits").length; // the ten of the free book; a lesson of the practice maker says so on its own page
  return (
    <>
      <PageHead title={t("lessons.title")} text={t("lessons.about")}>
        {isTeacher(me) && <Button kind="primary" icon="plus" onClick={() => go("/lessons/new")}>{t("lessons.new")}</Button>}
        <Button icon="check" onClick={() => go("/lessons/review")}>{t("lessons.review.title")}</Button>
      </PageHead>
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {waiting > 0 && (
        <Notice kind="warning" title={t("lessons.practice.title")}>
          <p>{t("lessons.practice.text", { n: waiting })}</p>
        </Notice>
      )}
      {data && !data.length && <Empty title={t("lessons.none")}>{t("lessons.none_text")}</Empty>}
      {data && data.length > 0 && (
        <>
          <Table
            title={t("lessons.title")}
            rowKey={(r) => r.id}
            rows={pageOf(data, page, 10)}
            columns={[
              { title: t("lessons.col.lesson"), cell: (r) => <a href={link(`/lessons/${r.id}`)} className="ls-link" dir="auto" lang={r.language}>{r.title}</a> },
              { title: t("lessons.col.source"), cell: (r) => <span className="ls-muted"><span dir="ltr" lang="en">{r.book}</span> · <span className="ls-nowrap">{t("lessons.pages", { pages: ltr(r.pages) })}</span></span> },
              { title: t("lessons.col.state"), cell: (r) => (r.book_here ? <StatePill state={r.state} /> : <Pill kind="bad">{t("lessons.book_gone")}</Pill>) },
              { title: t("lessons.col.checks"), cell: (r) => <ChecksPill r={r} /> },
              { title: t("lessons.col.reviewed"), cell: (r) => <ReviewPill lesson={r} /> },
              { title: t("lessons.col.changed"), cell: (r) => date(r.changed_at) },
            ]}
          />
          <Pager page={page} pages={pageCount(data.length, 10)} onPage={setPage} />
        </>
      )}
    </>
  );
}

// --- a new lesson from a chapter ---
/** A choice as a list of round buttons: every name is read in full, also on a phone (a select cuts long names of books). */
function Radios<T>({ legend, hint, name, items, id, value, label, onChange }: {
  legend: string; hint?: string; name: string; items: T[]; id: (x: T) => string; value: string; label: (x: T) => ReactNode; onChange: (id: string) => void;
}) {
  return (
    <fieldset className="ls-radios">
      <legend>{legend}</legend>
      {hint && <p className="ls-muted">{hint}</p>}
      {items.map((x) => <Check key={id(x)} type="radio" name={name} label={label(x)} checked={id(x) === value} onChange={() => onChange(id(x))} />)}
    </fieldset>
  );
}
const span = (c: Chapter) => `${c.first}-${c.last}`;

function New({ me }: { me: Me }) {
  const { t } = useTexts();
  const { data: sources, error } = useCall<Source[]>("/lessons/sources");
  const [avatar, setAvatar] = useState("");
  const [set, setSet] = useState("");
  const [bookId, setBookId] = useState("");
  const [chapter, setChapter] = useState("");
  const [first, setFirst] = useState("1");
  const [last, setLast] = useState("1");
  const [busy, setBusy] = useState(false);
  const [wrong, setWrong] = useState<Refused>();
  const chosen = sources?.find((s) => s.id === avatar) ?? sources?.find((s) => s.sets.length) ?? sources?.[0];
  const theSet = chosen?.sets.find((s) => s.id === set) ?? chosen?.sets[0];
  const theBook = theSet?.books.find((b) => b.id === bookId) ?? theSet?.books[0];
  const { data: chapters } = useCall<Chapter[]>(theBook && chosen ? `/lessons/chapters?book_id=${encodeURIComponent(theBook.id)}&avatar_id=${encodeURIComponent(chosen.id)}` : "");
  const theChapter = chapters?.find((c) => span(c) === chapter) ?? (chapters?.length === 1 ? chapters[0] : undefined); // a book with one chapter leaves no choice

  if (!isTeacher(me)) return <Notice kind="info" title={t("lessons.new.only_teacher")} />;
  const make = async (e: FormEvent) => {
    e.preventDefault();
    if (!chosen || !theSet || !theBook) return;
    setBusy(true);
    setWrong(undefined);
    try {
      const pages = theChapter ? [theChapter.first, theChapter.last] : [Number(first), Number(last)];
      const made = await call<Detail>("POST", "/lessons", { avatar_id: chosen.id, set_id: theSet.id, book_id: theBook.id, first_page: pages[0], last_page: pages[1], title: "" });
      tell(t("lessons.new.made"));
      go(`/lessons/${made.id}`);
    } catch (x) {
      setWrong(x as Refused);
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <PageHead title={t("lessons.new.title")} text={t("lessons.new.about")}>
        <Button kind="ghost" onClick={() => go("/lessons")}>{t("lessons.back")}</Button>
      </PageHead>
      <Wrong error={error} />
      {!sources && !error && <Busy />}
      {sources && (
        <Card>
          <form className="ks-form" onSubmit={make}>
            <Select label={t("lessons.new.avatar")} hint={t("lessons.new.avatar_hint")} value={chosen?.id ?? ""} onChange={(e) => (setAvatar(e.target.value), setSet(""), setBookId(""), setChapter(""))}
              options={sources.map((s) => ({ value: s.id, label: s.name }))} />
            {chosen && !chosen.sets.length && (
              <Notice kind="info" title={t("lessons.new.no_set", { name: chosen.name })}>
                <p>{t("lessons.new.no_set_text")}</p>
              </Notice>
            )}
            {chosen && chosen.sets.length > 0 && (
              <>
                <Radios legend={t("lessons.new.set")} hint={t("lessons.new.set_hint")} name="ls-set" items={chosen.sets} id={(x) => x.id} value={theSet?.id ?? ""}
                  label={(x) => <><span dir="auto" lang={x.language}>{x.name}</span> · {t("lessons.grade", { n: x.grade })}</>} onChange={(id) => (setSet(id), setBookId(""), setChapter(""))} />
                {theSet && !theSet.books.length && <Notice kind="info" title={t("lessons.new.no_book")} />}
                {theBook && (
                  <>
                    <Radios legend={t("lessons.new.book")} name="ls-book" items={theSet!.books} id={(x) => x.id} value={theBook.id}
                      label={(x) => <span dir="auto" lang={theSet!.language}>{x.title}</span>} onChange={(id) => (setBookId(id), setChapter(""))} />
                    {!chapters && <Busy />}
                    {chapters && chapters.length > 0 && (
                      <Radios legend={t("lessons.new.chapter")} hint={t("lessons.new.chapter_hint")} name="ls-chapter" items={chapters} id={span} value={theChapter ? span(theChapter) : ""}
                        label={(c) => <><span dir="auto" lang={theSet!.language}>{[c.number, c.title].filter(Boolean).join(" ")}</span> · <span className="ls-nowrap">{t("lessons.pages", { pages: ltr(`${c.first_printed}–${c.last_printed}`) })}</span></>}
                        onChange={setChapter} />
                    )}
                    {chapters && !chapters.length && (
                      <div className="ls-pages">
                        <TextInput label={t("lessons.new.first")} type="number" inputMode="numeric" min={1} value={first} onChange={(e) => setFirst(e.target.value)} required />
                        <TextInput label={t("lessons.new.last")} type="number" inputMode="numeric" min={1} value={last} onChange={(e) => setLast(e.target.value)} required
                          hint={t("lessons.new.pages_hint")} />
                      </div>
                    )}
                    <Wrong error={wrong} />
                    <div className="ks-row">
                      <Button kind="primary" type="submit" icon="sparkle" disabled={busy || !chapters || (chapters.length > 0 && !theChapter)}>
                        {busy ? t("lessons.new.making") : t("lessons.new.make")}
                      </Button>
                    </div>
                    <p className="ls-muted">{t("lessons.new.maker")}</p>
                  </>
                )}
              </>
            )}
          </form>
        </Card>
      )}
    </>
  );
}

// --- one lesson: read, change, approve ---
function Checks({ checks }: { checks: Checked[] }) {
  const { t } = useTexts();
  return (
    <ul className="ls-checks">
      {CHECK_NAMES.map((name) => {
        const c = checks.find((x) => x.name === name);
        const ok = c?.ok;
        return (
          <li key={name}>
            <Pill kind={ok === true ? "good" : ok === false ? "bad" : "warning"}>{ok === true ? t("lessons.check.ok") : ok === false ? t("lessons.check.wrong") : t("lessons.check.unknown")}</Pill>
            <div>
              <b>{t(checkName(name))}</b>
              {ok === null && <p className="ls-muted">{t(name === "facts" ? "lessons.check.unknown_facts" : "lessons.check.unknown_why")}</p>}
              {ok === false && c?.say && (
                <p className="ls-muted">{t("lessons.check.details")} <span dir="ltr" lang="en">{c.say}</span></p>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

/** What he says: a field of several lines, so that a long sentence is read in full also on a phone. */
function Say({ value, readOnly, onChange }: { value: string; readOnly: boolean; onChange: (v: string) => void }) {
  const { t } = useTexts();
  const id = useId();
  return (
    <div className="uav-field">
      <label className="uav-field__label" htmlFor={id}>{t("lessons.edit.say")}</label>
      <textarea id={id} className="uav-input ls-area ls-area--say" dir="ltr" lang="en" maxLength={300} rows={2} value={value} readOnly={readOnly} required
        onChange={(e) => onChange(e.target.value)} />
    </div>
  );
}

const EDITABLE = new Set(["lesson.start", "lesson.end", "ask.class", "board.show", "board.write", "board.point", "board.circle", "board.underline"]);
const event = (e: string) => (e.startsWith("speak") ? "speak" : e);

/** A picture stands between two pages of the board: before which step it can be put. */
const placesIn = (steps: Step[], label: (n: number) => string) => steps.filter((s) => s.event === "board.new_page" || s.event === "lesson.end").map((s, i) => ({ value: s.id, label: label(i + 1) }));

function Steps({ lesson, mine, onSaved }: { lesson: Detail; mine: boolean; onSaved: () => void }) {
  const { t } = useTexts();
  const [title, setTitle] = useState(lesson.title);
  const [steps, setSteps] = useState<Step[]>(lesson.body.steps);
  const [busy, setBusy] = useState(false);
  const [wrong, setWrong] = useState<Refused>(), [showing, setShowing] = useState<Step | "new">();
  useEffect(() => (setSteps(lesson.body.steps), setTitle(lesson.title)), [lesson]);
  const changed = title !== lesson.title || JSON.stringify(steps) !== JSON.stringify(lesson.body.steps);
  const put = (i: number, s: Partial<Step>) => setSteps((all) => all.map((x, n) => (n === i ? { ...x, ...s } : x)));
  const facts = useMemo(() => new Map(lesson.facts.flatMap((f) => f.steps.map((s) => [s, f] as const))), [lesson]);
  const save = async () => {
    setBusy(true);
    setWrong(undefined);
    try {
      await call<Detail>("PUT", `/lessons/${lesson.id}`, { title, steps });
      onSaved();
      tell(t("lessons.saved"));
    } catch (x) {
      setWrong(x as Refused);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="ls-steps">
      {mine && <TextInput label={t("lessons.edit.title")} value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} dir="auto" />}
      {mine && <div className="ks-row"><Button icon="plus" onClick={() => setShowing("new")}>{t("lessons.show.new")}</Button></div>}
      {showing && (
        <ShowForm avatar={lesson.avatar_id} step={showing === "new" ? undefined : showing} places={placesIn(steps, (n) => t("lessons.show.after", { n }))} onClose={() => setShowing(undefined)}
          done={(made, before) => {
            if (showing === "new") setSteps((all) => { const at = Math.max(1, all.findIndex((s) => s.id === before)); return [...all.slice(0, at), { id: `new-${Date.now()}`, event: "board.show", ...made }, ...all.slice(at)]; });
            else setSteps((all) => all.map((s) => (s.id === showing.id ? { ...s, ...made } : s)));
            setShowing(undefined);
          }} />
      )}
      <ol className="ls-step-list">
        {steps.map((s, i) => (
          <li key={s.id} className="ls-step">
            <div className="ls-step__head">
              <Pill kind="info">{t(`lessons.event.${event(s.event).replace(".", "_")}`)}</Pill>
              {facts.get(s.id) && <span className="ls-muted">{t("lessons.fact_of", { n: facts.get(s.id)!.n, page: facts.get(s.id)!.page })}</span>}
              {mine && s.event !== "lesson.start" && s.event !== "lesson.end" && (
                <Button small kind="ghost" icon="close" onClick={() => setSteps((all) => all.filter((_, n) => n !== i))} aria-label={t("lessons.edit.remove", { n: i + 1 })}>
                  {t("lessons.edit.remove_short")}
                </Button>
              )}
            </div>
            {s.event === "board.write" ? (
              (s.parts ?? []).map((p, j) => (
                <div key={j} className="ls-part">
                  <TextInput label={t("lessons.edit.write")} value={p.write} readOnly={!mine} dir="ltr" maxLength={80}
                    onChange={(e) => put(i, { parts: s.parts!.map((q, k) => (k === j ? { ...q, write: e.target.value } : q)) })} />
                  <Say value={p.say} readOnly={!mine} onChange={(v) => put(i, { parts: s.parts!.map((q, k) => (k === j ? { ...q, say: v } : q)) })} />
                </div>
              ))
            ) : s.event === "board.show" ? (
              <>
                <Small target={s.target ?? ""} words={lesson.shown?.[s.id]} />
                {s.say && <p dir="auto">{s.say}</p>}
                {mine && <Button small onClick={() => setShowing(s)}>{t("lessons.show.change")}</Button>}
              </>
            ) : s.event === "board.new_page" ? (
              <p className="ls-muted">{t("lessons.edit.new_page")}</p>
            ) : (
              <>
                {(s.event === "board.point" || s.event === "board.circle") && (
                  <TextInput label={t("lessons.edit.target")} value={s.target ?? ""} readOnly={!mine} dir="ltr" maxLength={80} onChange={(e) => put(i, { target: e.target.value })} />
                )}
                <Say value={s.say ?? ""} readOnly={!mine} onChange={(v) => put(i, { say: v })} />
                {s.event === "ask.class" && (
                  <TextInput label={t("lessons.edit.wait")} type="number" min={2} max={30} value={String(s.wait ?? 4)} readOnly={!mine} onChange={(e) => put(i, { wait: Number(e.target.value) })} />
                )}
              </>
            )}
            {!EDITABLE.has(s.event) && !s.event.startsWith("speak") && s.event !== "board.new_page" && <p className="ls-muted">{s.event}</p>}
          </li>
        ))}
      </ol>
      {mine && changed && (
        <div className="ls-save">
          <Wrong error={wrong} />
          <p className="ls-muted">{t("lessons.edit.again")}</p>
          <div className="ks-row">
            <Button kind="primary" icon="check" disabled={!changed || busy} onClick={save}>{busy ? t("lessons.saving") : t("lessons.save")}</Button>
            <Button kind="ghost" disabled={!changed || busy} onClick={() => (setSteps(lesson.body.steps), setTitle(lesson.title))}>{t("lessons.edit.undo")}</Button>
          </div>
        </div>
      )}
    </div>
  );
}

function Facts({ lesson }: { lesson: Detail }) {
  const { t } = useTexts();
  return (
    <div className="ls-facts">
      <p><From lesson={lesson} /></p>
      <p><Licence lesson={lesson} /></p>
      {lesson.source && <p className="ls-muted">{t("lessons.attribution")} <span dir="ltr" lang="en">{lesson.source}</span></p>}
      {!lesson.facts.length && <Empty title={t("lessons.facts.none")} />}
      <ol className="ls-fact-list">
        {lesson.facts.map((f) => (
          <li key={f.n}>
            <blockquote dir="ltr" lang="en">“{f.quote}”</blockquote>
            <span className="ls-muted">{t("lessons.facts.page", { page: f.page })}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

function Lesson({ params, me }: { params: Record<string, string>; me: Me }) {
  const { t, date } = useTexts();
  const languageName = useLanguageName();
  const { data, error, again } = useCall<Detail>(`/lessons/${params.id}`);
  const [lesson, setLesson] = useState<Detail>();
  const [busy, setBusy] = useState(false);
  const [wrong, setWrong] = useState<Refused>();
  useEffect(() => setLesson(data), [data]);
  const mine = isTeacher(me);
  const act = async (what: "approve" | "withdraw") => {
    setBusy(true);
    setWrong(undefined);
    try {
      await call<Detail>("POST", `/lessons/${params.id}/${what}`);
      tell(t(what === "approve" ? "lessons.approved" : "lessons.withdrawn"));
      again();
    } catch (x) {
      setWrong(x as Refused);
    } finally {
      setBusy(false);
    }
  };
  if (error) return <Wrong error={error} again={again} />;
  if (!lesson) return <Busy />;
  const blocked = !lesson.book_here ? t("lessons.approve.book_gone") : lesson.reviewed === "no" ? t("lessons.approve.said_no")
    : lesson.checks.some((c) => c.ok === false && c.name !== "words") ? t("lessons.approve.not_checked") : !lesson.words_ok ? t("lessons.approve.needs_maths_teacher") : "";
  return (
    <>
      <PageHead title={lesson.title} text={`${lesson.avatar} · ${lesson.set_name} · ${t("lessons.grade", { n: lesson.grade })}`}>
        <Button kind="ghost" onClick={() => go("/lessons")}>{t("lessons.back")}</Button>
        <Button icon="play" onClick={() => go(`/lessons/${lesson.id}/board`)}>{t("lessons.board.open")}</Button>
        {mine && lesson.state !== "approved" && lesson.book_here && (
          <Button kind="primary" icon="check" disabled={busy || !!blocked} onClick={() => act("approve")}>{t("lessons.approve")}</Button>
        )}
        {mine && lesson.state === "approved" && <Button kind="danger" disabled={busy} onClick={() => act("withdraw")}>{t("lessons.withdraw")}</Button>}
      </PageHead>
      <div className="ls-status">
        {lesson.book_here ? <StatePill state={lesson.state} /> : <Pill kind="bad">{t("lessons.book_gone")}</Pill>}
        {review(lesson) !== "not_read" && <ReviewPill lesson={lesson} />}
        <Pill kind="info">{t("lessons.in_language", { language: languageName(lesson.language) })}</Pill>
        <span className="ls-muted">{t("lessons.version", { n: lesson.version })}</span>
        <span className="ls-muted">{t("lessons.minutes", { n: lesson.body.sound_minutes })}</span>
        {lesson.approved_by && lesson.approved_at && <span className="ls-muted">{t("lessons.approved_by", { name: lesson.approved_by, date: date(lesson.approved_at) })}</span>}
      </div>
      {lesson.state === "approved" && lesson.book_here && review(lesson) === "not_read" && <p className="ls-muted">{t("lessons.approved.not_read")}</p>}
      <p className="ls-source"><From lesson={lesson} /> · <Licence lesson={lesson} /></p>
      <Wrong error={wrong} />
      {blocked && mine && (
        <Notice kind="warning" title={blocked}>
          {blocked === t("lessons.approve.needs_maths_teacher") && <Button icon="check" onClick={() => go(`/lessons/review/${lesson.id}`)}>{t("lessons.review.title")}</Button>}
        </Notice>
      )}
      <Notice kind="info" title={t(`lessons.maker.${lesson.maker_kind}`)}>
        <p>{t(`lessons.maker.${lesson.maker_kind}_text`)}</p>
      </Notice>
      <Card title={t("lessons.goals")}>
        <ul className="ls-goals" dir="ltr" lang={lesson.language}>{lesson.goals.map((g) => <li key={g}>{g}</li>)}</ul>
      </Card>
      <Tabs
        label={lesson.title}
        tabs={[
          { id: "steps", label: t("lessons.tab.steps"), panel: <Steps lesson={lesson} mine={mine && lesson.book_here} onSaved={again} /> },
          { id: "checks", label: t("lessons.tab.checks"), panel: <Checks checks={lesson.checks} /> },
          { id: "source", label: t("lessons.tab.source"), panel: <Facts lesson={lesson} /> },
          {
            id: "history",
            label: t("lessons.tab.history"),
            panel: (
              <ol className="ls-history">
                {(lesson.versions ?? []).map((v) => (
                  <li key={v.n}>
                    <b>{t("lessons.version", { n: v.n })}</b> · {date(v.at, { dateStyle: "medium", timeStyle: "short" })} · {v.who ?? t("lessons.by_program")} · {WHY.has(v.why) ? t(`lessons.why.${v.why}`) : <span dir="ltr" lang="en">{v.why}</span>}
                  </li>
                ))}
              </ol>
            ),
          },
        ]}
      />
    </>
  );
}

// --- on the board ---
function OnTheBoard({ params }: { params: Record<string, string> }) {
  const { t } = useTexts();
  const { data, error, again } = useCall<Shown & { state: State; book_here: boolean; book_name: string; section: string; pages: string; licence: string; book_url: string }>(`/lessons/${params.id}/board`);
  return (
    <>
      <PageHead title={data ? data.lesson.title : t("lessons.board.title")} text={t("lessons.board.about")}>
        <Button kind="ghost" onClick={() => go(`/lessons/${params.id}`)}>{t("lessons.back_to_lesson")}</Button>
      </PageHead>
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && <p className="ls-source"><From lesson={{ ...data, book: data.book_name }} /> · <Licence lesson={data} /></p>}
      {data && !data.book_here && <Notice kind="bad" title={t("lessons.book_gone_text")} />}
      {data && data.book_here && data.state !== "approved" && <Notice kind="info" title={t("lessons.board.not_approved")} />}
      {data && <Board shown={data} />}
    </>
  );
}

// --- the page for the maths teacher ---
function Review({ params, me }: { params: Record<string, string>; me: Me }) {
  const { t, date } = useTexts();
  const languageName = useLanguageName();
  const { data, error, again } = useCall<Detail[]>("/lessons/review");
  const [page, setPage] = useState(1);
  const [looked, setLooked] = useState<string[]>([]);
  const [remark, setRemark] = useState("");
  const [busy, setBusy] = useState(false);
  const [wrong, setWrong] = useState<Refused>();
  const lesson = data?.[page - 1];
  useEffect(() => (setLooked([]), setRemark(""), setWrong(undefined)), [page]);
  const asked = data?.findIndex((d) => d.id === params.id) ?? -1; // somebody came from this lesson
  useEffect(() => { if (asked >= 0) setPage(asked + 1); }, [asked]);
  const say = async (verdict: "yes" | "no") => {
    if (!lesson) return;
    setBusy(true);
    setWrong(undefined);
    try {
      await call("POST", `/lessons/${lesson.id}/review`, { verdict, remark, looked });
      tell(t("lessons.review.thanks"));
      window.scrollTo(0, 0); // the buttons stand at the end of a long page, and the next one begins at its top
      if (lesson.id === params.id) go(`/lessons/${params.id}`); // back to the teacher's lesson, where "Approve" waits
      else again();
    } catch (x) {
      setWrong(x as Refused);
    } finally {
      setBusy(false);
    }
  };
  const done = (data ?? []).filter((d) => d.reviewed !== "waits").length;
  return (
    <>
      <PageHead title={t("lessons.review.title")} text={t("lessons.review.about")}>
        {params.id ? <Button kind="ghost" onClick={() => go(`/lessons/${params.id}`)}>{t("lessons.back_to_lesson")}</Button> : <Button kind="ghost" onClick={() => go("/lessons")}>{t("lessons.back")}</Button>}
      </PageHead>
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && !data.length && <Empty title={t("lessons.review.none")} />}
      {data && lesson && (
        <>
          <Card title={t("lessons.review.what")}>
            <ol className="ls-look">{LOOK.map((k) => <li key={k}>{t(`lessons.look.${k}`)}</li>)}</ol>
            <p className="ls-muted">{t("lessons.review.done", { done, all: data.length })}</p>
          </Card>
          <Pager page={page} pages={data.length} onPage={setPage} label={t("lessons.review.pager")} />
          <section className="ks-card ls-review" aria-labelledby="ls-review-title">
            <div className="ls-review__head">
              <h2 id="ls-review-title" dir="auto">{lesson.title}</h2>
              <ReviewPill lesson={lesson} />
            </div>
            <h3>{t("lessons.goals")}</h3>
            <ul className="ls-goals" dir="ltr" lang={lesson.language}>{lesson.goals.map((g) => <li key={g}>{g}</li>)}</ul>
            <h3>{t("lessons.review.lesson")}</h3>
            <p className="ls-muted">{t("lessons.review.in_language", { language: languageName(lesson.language) })}</p>
            <ol className="ls-read">
              {lesson.body.steps.filter((s) => s.say || s.parts?.length).map((s) => (
                <li key={s.id} className="ls-said">
                  <span>{s.parts?.length ? t("lessons.review.writes") : s.event === "ask.class" ? t("lessons.review.asks") : t("lessons.review.says")}</span>
                  {s.parts?.length ? <code className="ls-board-text" dir="ltr">{s.parts.map((p) => p.write).join(" ")}</code> : <span dir="ltr" lang={lesson.language}>{s.say}</span>}
                  {s.event === "board.show" && <Small target={s.target ?? ""} words={lesson.shown?.[s.id]} />}
                </li>
              ))}
            </ol>
            <h3>{t("lessons.tab.source")}</h3>
            <Facts lesson={lesson} />
            <h3>{t("lessons.tab.checks")}</h3>
            <Checks checks={lesson.checks} />
            {lesson.review && (
              <Notice kind={lesson.review.verdict === "yes" ? "good" : "bad"} title={t(`lessons.review.said_${lesson.review.verdict}`, { name: lesson.review.who, date: date(lesson.review.at) })}>
                {lesson.review.remark && <p dir="auto">{lesson.review.remark}</p>}
              </Notice>
            )}
            <fieldset className="ls-verdict">
              <legend>{t("lessons.review.looked")}</legend>
              {LOOK.map((k) => (
                <Check key={k} label={t(`lessons.look.${k}`)} checked={looked.includes(k)} onChange={(e) => setLooked((l) => (e.target.checked ? [...l, k] : l.filter((x) => x !== k)))} />
              ))}
              <div className="uav-field">
                <label className="uav-field__label" htmlFor="ls-remark">{t("lessons.review.remark")}</label>
                <textarea id="ls-remark" className="uav-input ls-area" dir="auto" maxLength={2000} value={remark} onChange={(e) => setRemark(e.target.value)} />
              </div>
              <Wrong error={wrong} />
              {!isTeacher(me) && <p className="ls-muted">{t("lessons.review.only_teacher")}</p>}
              <div className="ks-row">
                <Button kind="primary" icon="check" disabled={busy || !isTeacher(me)} onClick={() => say("yes")}>{t("lessons.review.yes")}</Button>
                <Button kind="danger" disabled={busy || !isTeacher(me) || !remark.trim()} onClick={() => say("no")}>{t("lessons.review.no")}</Button>
                <Button kind="ghost" onClick={() => go(`/lessons/${lesson.id}/board`)}>{t("lessons.board.open")}</Button>
              </div>
              <p className="ls-muted">{t("lessons.review.no_needs")}</p>
            </fieldset>
          </section>
          <Pager page={page} pages={data.length} onPage={setPage} label={t("lessons.review.pager")} />
        </>
      )}
    </>
  );
}

export const pages: Page[] = [
  { path: "/lessons", title: "lessons.title", roles: ["teacher", "school_admin"], menu: { order: 210, icon: "sparkle" }, view: Lessons },
  { path: "/lessons/new", title: "lessons.new.title", roles: ["teacher"], view: New },
  { path: "/lessons/review", title: "lessons.review.title", roles: ["teacher", "school_admin"], menu: { order: 211, icon: "check" }, view: Review },
  { path: "/lessons/review/:id", title: "lessons.review.title", roles: ["teacher"], view: Review },
  { path: "/lessons/:id", title: "lessons.one", roles: ["teacher", "school_admin"], view: Lesson },
  { path: "/lessons/:id/board", title: "lessons.board.title", roles: ["teacher", "school_admin"], view: OnTheBoard },
];
