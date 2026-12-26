import { useEffect, useMemo, useState, type FormEvent } from "react";
import { call, Refused, useCall } from "../../kit/api";
import type { Me, Page } from "../../kit/pages";
import { go, link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, Check, Empty, Notice, PageHead, Pager, Pill, Select, Table, Tabs, TextInput, Wrong, pageCount, pageOf, tell } from "../../kit/ui";
import { Board, type Shown, type Step } from "./Board";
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
const REVIEW_KIND = { waits: "warning", yes: "good", no: "bad" } as const;
const CHECK_NAMES = ["form", "rules", "timeline", "movements", "board", "sums", "check after each step", "short sentences", "facts"];
const LOOK = ["right", "sums", "level", "facts", "questions"] as const;
const isTeacher = (me: Me) => me.roles.includes("teacher");

function StatePill({ state }: { state: State }) {
  const { t } = useTexts();
  return <Pill kind={STATE_KIND[state]}>{t(`lessons.state.${state}`)}</Pill>;
}
function ReviewPill({ reviewed }: { reviewed: Reviewed }) {
  const { t } = useTexts();
  return <Pill kind={REVIEW_KIND[reviewed]}>{t(`lessons.reviewed.${reviewed}`)}</Pill>;
}
const checkName = (name: string) => `lessons.check.${name.replace(/ /g, "_")}`;

// --- the list ---
function Lessons({ me }: { me: Me }) {
  const { t, date } = useTexts();
  const { data, error, again } = useCall<Row[]>("/lessons");
  const [page, setPage] = useState(1);
  const waiting = (data ?? []).filter((r) => r.practice && r.reviewed === "waits").length;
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
              { title: t("lessons.col.lesson"), cell: (r) => <a href={link(`/lessons/${r.id}`)} className="ls-link" dir="auto">{r.title}</a> },
              { title: t("lessons.col.source"), cell: (r) => <span className="ls-muted" dir="auto">{r.book} · {t("lessons.pages", { pages: r.pages })}</span> },
              { title: t("lessons.col.state"), cell: (r) => <StatePill state={r.state} /> },
              { title: t("lessons.col.checks"), cell: (r) => <Pill kind={r.passed ? "good" : "bad"}>{r.passed ? t("lessons.checks.all") : t("lessons.checks.not_all")}</Pill> },
              { title: t("lessons.col.reviewed"), cell: (r) => (r.practice ? <ReviewPill reviewed={r.reviewed} /> : <span className="ls-muted">—</span>) },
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
  const { data: chapters } = useCall<Chapter[]>(theBook ? `/lessons/chapters?book_id=${encodeURIComponent(theBook.id)}` : "");
  const theChapter = chapters?.find((c) => c.number === chapter);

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
            <Select label={t("lessons.new.avatar")} value={chosen?.id ?? ""} onChange={(e) => (setAvatar(e.target.value), setSet(""), setBookId(""), setChapter(""))}
              options={sources.map((s) => ({ value: s.id, label: s.name }))} />
            {chosen && !chosen.sets.length && (
              <Notice kind="info" title={t("lessons.new.no_set", { name: chosen.name })}>
                <p>{t("lessons.new.no_set_text")}</p>
              </Notice>
            )}
            {chosen && chosen.sets.length > 0 && (
              <>
                <Select label={t("lessons.new.set")} hint={t("lessons.new.set_hint")} value={theSet?.id ?? ""} onChange={(e) => (setSet(e.target.value), setBookId(""), setChapter(""))}
                  options={chosen.sets.map((s) => ({ value: s.id, label: `${s.name} · ${t("lessons.grade", { n: s.grade })}` }))} />
                {theSet && !theSet.books.length && <Notice kind="info" title={t("lessons.new.no_book")} />}
                {theBook && (
                  <>
                    <Select label={t("lessons.new.book")} value={theBook.id} onChange={(e) => (setBookId(e.target.value), setChapter(""))}
                      options={theSet!.books.map((b) => ({ value: b.id, label: b.title }))} />
                    {chapters && chapters.length > 0 ? (
                      <Select label={t("lessons.new.chapter")} value={chapter} onChange={(e) => setChapter(e.target.value)} required
                        options={[{ value: "", label: t("lessons.new.choose") }, ...chapters.map((c) => ({ value: c.number, label: `${c.number} ${c.title} (${t("lessons.pages", { pages: `${c.first_printed}–${c.last_printed}` })})` }))]} />
                    ) : (
                      <div className="ls-pages">
                        <TextInput label={t("lessons.new.first")} type="number" inputMode="numeric" min={1} max={theBook.pages || undefined} value={first} onChange={(e) => setFirst(e.target.value)} required />
                        <TextInput label={t("lessons.new.last")} type="number" inputMode="numeric" min={1} max={theBook.pages || undefined} value={last} onChange={(e) => setLast(e.target.value)} required
                          hint={t("lessons.new.pages_hint", { n: theBook.pages })} />
                      </div>
                    )}
                    <Wrong error={wrong} />
                    <div className="ks-row">
                      <Button kind="primary" type="submit" icon="sparkle" disabled={busy || (chapters !== undefined && chapters.length > 0 && !theChapter)}>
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
              {c?.say && <p className="ls-muted" dir="ltr" lang="en">{c.say}</p>}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

const EDITABLE = new Set(["lesson.start", "lesson.end", "ask.class", "board.write", "board.point", "board.circle", "board.underline"]);
const event = (e: string) => (e.startsWith("speak") ? "speak" : e);

function Steps({ lesson, mine, onSaved }: { lesson: Detail; mine: boolean; onSaved: () => void }) {
  const { t } = useTexts();
  const [title, setTitle] = useState(lesson.title);
  const [steps, setSteps] = useState<Step[]>(lesson.body.steps);
  const [busy, setBusy] = useState(false);
  const [wrong, setWrong] = useState<Refused>();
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
                  <TextInput label={t("lessons.edit.say")} value={p.say} readOnly={!mine} dir="ltr" lang="en" maxLength={300}
                    onChange={(e) => put(i, { parts: s.parts!.map((q, k) => (k === j ? { ...q, say: e.target.value } : q)) })} />
                </div>
              ))
            ) : s.event === "board.new_page" ? (
              <p className="ls-muted">{t("lessons.edit.new_page")}</p>
            ) : (
              <>
                {(s.event === "board.point" || s.event === "board.circle") && (
                  <TextInput label={t("lessons.edit.target")} value={s.target ?? ""} readOnly={!mine} dir="ltr" maxLength={80} onChange={(e) => put(i, { target: e.target.value })} />
                )}
                <TextInput label={t("lessons.edit.say")} value={s.say ?? ""} readOnly={!mine} dir="ltr" lang="en" maxLength={300} onChange={(e) => put(i, { say: e.target.value })} />
                {s.event === "ask.class" && (
                  <TextInput label={t("lessons.edit.wait")} type="number" min={2} max={30} value={String(s.wait ?? 4)} readOnly={!mine} onChange={(e) => put(i, { wait: Number(e.target.value) })} />
                )}
              </>
            )}
            {!EDITABLE.has(s.event) && !s.event.startsWith("speak") && s.event !== "board.new_page" && <p className="ls-muted">{s.event}</p>}
          </li>
        ))}
      </ol>
      {mine && (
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
      <p dir="ltr" lang="en">{lesson.source}</p>
      {lesson.licence && (
        <p>
          {t("lessons.licence", { licence: lesson.licence })} · <a href={lesson.book_url} target="_blank" rel="noreferrer noopener" className="ls-link">{t("lessons.book_link")}</a>
        </p>
      )}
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
  const blocked = lesson.state === "draft" ? t("lessons.approve.not_checked") : lesson.reviewed === "no" ? t("lessons.approve.said_no") : "";
  return (
    <>
      <PageHead title={lesson.title} text={`${lesson.avatar} · ${lesson.set_name} · ${t("lessons.grade", { n: lesson.grade })}`}>
        <Button kind="ghost" onClick={() => go("/lessons")}>{t("lessons.back")}</Button>
        <Button icon="play" onClick={() => go(`/lessons/${lesson.id}/board`)}>{t("lessons.board.open")}</Button>
        {mine && lesson.state !== "approved" && (
          <Button kind="primary" icon="check" disabled={busy || !!blocked} onClick={() => act("approve")}>{t("lessons.approve")}</Button>
        )}
        {mine && lesson.state === "approved" && <Button kind="danger" disabled={busy} onClick={() => act("withdraw")}>{t("lessons.withdraw")}</Button>}
      </PageHead>
      <div className="ls-status">
        <StatePill state={lesson.state} />
        {lesson.practice && <ReviewPill reviewed={lesson.reviewed} />}
        <span className="ls-muted">{t("lessons.version", { n: lesson.version })}</span>
        <span className="ls-muted">{t("lessons.minutes", { n: lesson.body.sound_minutes })}</span>
        {lesson.approved_by && lesson.approved_at && <span className="ls-muted">{t("lessons.approved_by", { name: lesson.approved_by, date: date(lesson.approved_at) })}</span>}
      </div>
      <Wrong error={wrong} />
      {blocked && mine && <Notice kind="warning" title={blocked} />}
      {lesson.practice && (
        <Notice kind="info" title={t("lessons.practice.one")}>
          <p>{lesson.maker}</p>
        </Notice>
      )}
      <Card title={t("lessons.goals")}>
        <ul className="ls-goals" dir="ltr" lang="en">{lesson.goals.map((g) => <li key={g}>{g}</li>)}</ul>
      </Card>
      <Tabs
        label={lesson.title}
        tabs={[
          { id: "steps", label: t("lessons.tab.steps"), panel: <Steps lesson={lesson} mine={mine} onSaved={again} /> },
          { id: "checks", label: t("lessons.tab.checks"), panel: <Checks checks={lesson.checks} /> },
          { id: "source", label: t("lessons.tab.source"), panel: <Facts lesson={lesson} /> },
          {
            id: "history",
            label: t("lessons.tab.history"),
            panel: (
              <ol className="ls-history">
                {(lesson.versions ?? []).map((v) => (
                  <li key={v.n}>
                    <b>{t("lessons.version", { n: v.n })}</b> · {date(v.at, { dateStyle: "medium", timeStyle: "short" })} · {v.who ?? t("lessons.by_program")} · <span dir="ltr" lang="en">{v.why}</span>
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
  const { data, error, again } = useCall<Shown & { state: State }>(`/lessons/${params.id}/board`);
  return (
    <>
      <PageHead title={data ? data.lesson.title : t("lessons.board.title")} text={t("lessons.board.about")}>
        <Button kind="ghost" onClick={() => go(`/lessons/${params.id}`)}>{t("lessons.back_to_lesson")}</Button>
      </PageHead>
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && data.state !== "approved" && <Notice kind="info" title={t("lessons.board.not_approved")} />}
      {data && <Board shown={data} />}
    </>
  );
}

// --- the page for the maths teacher ---
function Review({ me }: { me: Me }) {
  const { t, date } = useTexts();
  const { data, error, again } = useCall<Detail[]>("/lessons/review");
  const [page, setPage] = useState(1);
  const [looked, setLooked] = useState<string[]>([]);
  const [remark, setRemark] = useState("");
  const [busy, setBusy] = useState(false);
  const [wrong, setWrong] = useState<Refused>();
  const lesson = data?.[page - 1];
  useEffect(() => (setLooked([]), setRemark(""), setWrong(undefined)), [page]);
  const say = async (verdict: "yes" | "no") => {
    if (!lesson) return;
    setBusy(true);
    setWrong(undefined);
    try {
      await call("POST", `/lessons/${lesson.id}/review`, { verdict, remark, looked });
      tell(t("lessons.review.thanks"));
      again();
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
        <Button kind="ghost" onClick={() => go("/lessons")}>{t("lessons.back")}</Button>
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
              <ReviewPill reviewed={lesson.reviewed} />
            </div>
            <p className="ls-muted" dir="ltr" lang="en">{lesson.source}</p>
            {lesson.licence && <p>{t("lessons.licence", { licence: lesson.licence })} · <a href={lesson.book_url} target="_blank" rel="noreferrer noopener" className="ls-link">{t("lessons.book_link")}</a></p>}
            <h3>{t("lessons.goals")}</h3>
            <ul className="ls-goals" dir="ltr" lang="en">{lesson.goals.map((g) => <li key={g}>{g}</li>)}</ul>
            <h3>{t("lessons.review.lesson")}</h3>
            <ol className="ls-read" dir="ltr" lang="en">
              {lesson.body.steps.filter((s) => s.say || s.parts?.length).map((s) => (
                <li key={s.id}>
                  {s.parts?.length ? <code className="ls-board-text">{s.parts.map((p) => p.write).join(" ")}</code> : s.say}
                  {s.event === "ask.class" && <span className="ls-muted"> ({t("lessons.review.question")})</span>}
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
  { path: "/lessons/:id", title: "lessons.one", roles: ["teacher", "school_admin"], view: Lesson },
  { path: "/lessons/:id/board", title: "lessons.board.title", roles: ["teacher", "school_admin"], view: OnTheBoard },
];
