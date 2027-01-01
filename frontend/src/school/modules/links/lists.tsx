import { useState, type ReactNode } from "react";
import { upload, useCall, type Refused } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, FileDrop, Notice, PageHead, Pager, pageCount, pageOf, Pill, Progress, Table, tell, Wrong, type Column } from "../../kit/ui";
import { Nav, refused } from "./nav";
import { CHOICE_WORDS, download, MOST_BYTES, type Answers, type Choice, type Fault, type Lists as ListFacts, type Named, type Preview, type Question } from "./parts";

/** Student lists in and out: a preview that says name by name and field by field what would happen, the questions that only the office can answer, then all of it or nothing. */
export function Lists({ me }: { me: Me }) {
  const { t, date, language } = useTexts();
  const facts = useCall<ListFacts>("/links/lists");
  const [wrong, setWrong] = useState<Refused>();
  const [file, setFile] = useState<File>();
  const [share, setShare] = useState<number>();
  const [saving, setSaving] = useState(false);
  const [preview, setPreview] = useState<Preview>();
  const [answers, setAnswers] = useState<Answers>({}); // as they were sent with the preview that is shown
  const [done, setDone] = useState<Preview["counts"]>();
  const busy = share !== undefined;
  const leave = () => (setPreview(undefined), setFile(undefined), setAnswers({}));
  const check = (f: File, said: Answers = {}) => {
    setFile(f), setAnswers(said), setDone(undefined), setWrong(undefined), setShare(0);
    if (!Object.keys(said).length) setPreview(undefined);
    upload("/links/lists/preview", [f], { name: "file", fields: { answers: JSON.stringify(said) }, progress: setShare }).then(
      (p) => (setShare(undefined), setPreview(p as Preview)),
      (e) => (setShare(undefined), setWrong(refused(e))),
    );
  };
  const bring = () => {
    if (!file || !preview) return;
    setShare(0), setSaving(true), setWrong(undefined);
    upload("/links/lists/import", [file], { name: "file", fields: { plan: preview.plan, answers: JSON.stringify(answers) }, progress: setShare })
      .then(
        (a) => (setDone((a as { counts: Preview["counts"] }).counts), leave(), tell(t("kit.saved")), facts.again()),
        (e) => setWrong(refused(e)),
      )
      .finally(() => (setShare(undefined), setSaving(false)));
  };
  const out = (path: string, name: string) => download(path, name).catch((e) => setWrong(refused(e)));
  const f = facts.data;
  const number = (n: number) => new Intl.NumberFormat(language).format(n);

  return (
    <>
      <Nav me={me} at="/links/lists" />
      <PageHead title={t("links.lists.title")} text={t("links.lists.about")} />
      <Wrong error={facts.error} again={facts.again} />
      {!f && !facts.error && <Busy />}
      {f && (
        <div className="lk-facts">
          <Fact label={t("links.lists.students")} value={number(f.students)} />
          <Fact label={t("links.lists.classes")} value={number(f.classes)} />
          <Fact label={t("links.lists.years")} value={number(f.years)} note={f.current_year} />
          <Fact label={t("links.lists.linked")} value={number(f.linked)} note={t("links.lists.linked_note")} />
          <Fact label={t("links.lists.last_import")} value={f.last_import ? date(f.last_import, { dateStyle: "medium", timeZone: f.zone }) : t("links.keys.never")} note={f.last_import ? date(f.last_import, { timeStyle: "short", timeZone: f.zone }) : undefined} words />
        </div>
      )}
      <div className="lk-sides">
        <Card title={t("links.lists.out_title")}>
          <p className="uav-muted">{t("links.lists.out_about")}</p>
          <div className="lk-out">
            <div className="lk-out__one">
              <b>{t("links.lists.oneroster")}</b>
              <span className="uav-muted uav-small">{t("links.lists.oneroster_about")}</span>
              <Button icon="upload" className="lk-turn" onClick={() => out("/links/lists/oneroster.zip", "oneroster.zip")}>{t("links.lists.oneroster_get")}</Button>
            </div>
            <div className="lk-out__one">
              <b>{t("links.lists.excel")}</b>
              <span className="uav-muted uav-small">{t("links.lists.excel_about")}</span>
              <Button icon="upload" className="lk-turn" onClick={() => out(`/links/lists/students.xlsx?language=${language}`, "students.xlsx")}>{t("links.lists.excel_get")}</Button>
            </div>
          </div>
        </Card>
        <Card title={t("links.lists.in_title")}>
          <p className="uav-muted">{t("links.lists.in_about")}</p>
          {/* .csv and .xls are let through to the service: it says how such a list becomes one that can be read */}
          <FileDrop label={t("links.lists.choose")} hint={t("links.lists.choose_hint")} accept={[".zip", ".xlsx", ".csv", ".xls"]} max={1} maxTotal={MOST_BYTES} disabled={busy} onFiles={(files) => files[0] && check(files[0])} />
          {busy && <Progress label={saving ? t("links.lists.saving") : t("links.lists.checking")} value={share && share < 1 ? share : undefined} />}
        </Card>
      </div>
      <Wrong error={wrong} again={wrong && file && ["list_changed", "list_busy", "no_line"].includes(wrong.problem.code) ? () => check(file, answers) : undefined} />
      {done && (
        <Notice kind="good" title={t("links.lists.done")}>
          <p>{t("links.lists.done_counts", { new: number(done.new), changed: number(done.changed), back: number(done.back), moved: number(done.moved) })}</p>
        </Notice>
      )}
      {preview && file && (
        <Card title={t("links.lists.preview_title", { name: file.name })}>
          <p className="uav-muted uav-small">
            {t(preview.kind === "oneroster" ? "links.lists.read_oneroster" : "links.lists.read_excel", { where: preview.where })}
            {preview.source && <> {t("links.lists.source", { name: preview.source })}</>}
          </p>
          <div className="lk-step">
            {preview.faults.length ? <Faults preview={preview} /> : null}
            {preview.questions.length > 0 && <Questions key={preview.plan + preview.open} questions={preview.questions} said={answers} busy={busy} send={(a) => check(file, a)} />}
            {!preview.faults.length && <Plan preview={preview} />}
            <div className="ks-row">
              {!preview.nothing && preview.ready && <Button kind="primary" icon="check" disabled={busy} onClick={bring}>{t("links.lists.bring")}</Button>}
              <Button onClick={leave} disabled={busy}>{t("links.lists.another")}</Button>
            </div>
          </div>
        </Card>
      )}
    </>
  );
}

/** `words`: the value is no plain number, for example a date: smaller, and broken only between words. */
function Fact({ label, value, note, words }: { label: string; value: ReactNode; note?: string; words?: boolean }) {
  return (
    <div className={words ? "lk-fact lk-fact--words" : "lk-fact"}>
      <span className="uav-muted uav-small">{label}</span>
      <b>{value}</b>
      {note && <span className="uav-muted uav-small"><bdi>{note}</bdi></span>}
    </div>
  );
}

const PAGE = 25;
/** Everything of one kind that would happen: all of it, page by page, open at once when it is short. */
function Section<T>({ title, about, rows, columns }: { title: string; about?: string; rows: T[]; columns: Column<{ row: T; n: number }>[] }) {
  const [page, setPage] = useState(1);
  if (!rows.length) return null;
  const numbered = rows.map((row, n) => ({ row, n }));
  return (
    <details className="lk-more" open={rows.length <= 10}>
      <summary>{title}</summary>
      {about && <p className="uav-muted uav-small">{about}</p>}
      <Table title={title} rows={pageOf(numbered, page, PAGE)} rowKey={(x) => String(x.n)} columns={columns} />
      <Pager page={page} pages={pageCount(rows.length, PAGE)} onPage={setPage} label={title} />
    </details>
  );
}

const nameOf = (p: { given?: string; family?: string; name?: string }) => p.name ?? `${p.given ?? ""} ${p.family ?? ""}`.trim();
const Name = ({ p }: { p: Partial<Named> & { name?: string } }) => (
  <span className="lk-two">
    <b><bdi>{nameOf(p)}</bdi></b>
    {p.uid && <span className="uav-muted uav-small"><bdi dir="ltr">{p.uid}</bdi></span>}
  </span>
);
const Auto = ({ children }: { children: ReactNode }) => <span dir="auto">{children || "—"}</span>;

/** "8A → 8B": the arrow follows the direction of writing. */
function Change({ before, after }: { before: string; after: string }) {
  const { t } = useTexts();
  return (
    <span className="lk-change">
      <span className="ks-hidden">{t("links.lists.before")}: </span><span dir="auto" className="lk-change__was">{before || t("links.lists.nothing_there")}</span>
      <span aria-hidden="true" className="lk-change__arrow">→</span>
      <span className="ks-hidden">{t("links.lists.after")}: </span><b dir="auto">{after || t("links.lists.nothing_there")}</b>
    </span>
  );
}

export function Faults({ preview, comes }: { preview: Preview; comes?: boolean }) {
  const { t } = useTexts();
  const [page, setPage] = useState(1);
  return (
    <>
      <Notice kind="bad" title={t("links.lists.faults", { n: preview.faults.length + preview.more_faults })}>
        <p>{t(comes ? "links.source.faults" : "links.lists.faults_about")}</p>
      </Notice>
      <Table
        title={t("links.lists.faults_title")}
        rows={pageOf(preview.faults.map((f, n) => ({ ...f, n })), page, PAGE)}
        rowKey={(x) => String(x.n)}
        columns={[
          { title: t("links.lists.where"), cell: (x) => <Auto>{x.where}</Auto> },
          { title: t("links.lists.row"), cell: (x) => x.row || "—", number: true },
          { title: t("links.lists.column"), cell: (x) => <Auto>{x.column}</Auto> },
          { title: t("links.lists.what"), cell: (x) => <FaultText fault={x} /> },
        ]}
      />
      <Pager page={page} pages={pageCount(preview.faults.length, PAGE)} onPage={setPage} />
    </>
  );
}

function FaultText({ fault }: { fault: Fault }) {
  const { t } = useTexts();
  const own = `links.fault.${fault.code}`, said = t(own, { value: fault.value, where: fault.where, column: fault.column, row: fault.row });
  return said === own ? <span dir="ltr">{fault.say}</span> : <span>{said}</span>; // our sentence runs as the page does, also when it begins with "Excel"
}

/** Who is who, where the list does not say it for certain. Nothing is decided here without the office, and nothing is saved while a question is open. */
export function Questions({ questions, said, busy, send }: { questions: Question[]; said: Answers; busy: boolean; send: (answers: Answers) => void }) {
  const { t, language } = useTexts();
  const [page, setPage] = useState(1);
  const [now, setNow] = useState<Answers>(() => Object.fromEntries(questions.filter((q) => q.answer).map((q) => [q.key, q.answer])));
  const open = questions.filter((q) => !now[q.key]).length, changed = questions.some((q) => (now[q.key] ?? "") !== q.answer);
  const all = (answer: (q: Question) => string) => setNow((a) => ({ ...a, ...Object.fromEntries(questions.filter((q) => !a[q.key] && answer(q)).map((q) => [q.key, answer(q)])) }));
  const waits = questions.filter((q) => !now[q.key] && q.other); // about one row each: they may be answered together
  const oneChoice = waits.filter((q) => q.choices.length === 1).length;
  return (
    <section className="lk-questions" aria-label={t("links.ask.title")}>
      <Notice kind={open ? "warning" : "info"} title={open ? t("links.ask.open", { n: open }) : t("links.ask.none_open")}>
        <p>{t("links.ask.about")}</p>
      </Notice>
      {waits.length > 1 && (
        <div className="ks-row">
          {oneChoice > 0 && <Button small onClick={() => all((q) => (q.other && q.choices.length === 1 ? q.choices[0].id : ""))}>{t("links.ask.all_same", { n: oneChoice })}</Button>}
          <Button small onClick={() => all((q) => (q.other ? "new" : ""))}>{t("links.ask.all_new", { n: waits.length })}</Button>
        </div>
      )}
      {pageOf(questions, page, 10).map((q) => (
        <fieldset key={q.key} className="lk-question">
          {q.of === "list" ? <legend>{t("links.ask.whole_list")}</legend> : q.of === "school" ? <legend>{t("links.ask.its_school")}</legend> : (
            <legend><span dir="auto">{nameOf(q)}</span>{" "}<span className="uav-muted uav-small">{t("links.ask.row", { n: q.row })}</span></legend>
          )}
          {q.of !== "list" && <About x={q} named={q.of === "school"} />}
          <p>{t(`links.ask.why_${q.why}`, { holder: q.holder ?? "" })}</p>
          {!!q.n && <p className="uav-muted uav-small">{t(q.why === "no_classes" ? "links.ask.students_seen" : "links.ask.rows_seen", { n: new Intl.NumberFormat(language).format(q.n) })}</p>}
          {q.choices.map((c) => (
            <Pick key={c.id} q={q} id={c.id} now={now} set={setNow}>
              <b>{t(CHOICE_WORDS.includes(c.id) ? `links.ask.pick_${c.id}` : c.row ? "links.ask.same_row" : q.of === "class" ? "links.ask.same_class" : q.other ? "links.ask.same" : "links.ask.this_one", { n: c.row ?? 0 })}</b>
              <About x={c} named />
              {c.aside?.map((x) => <span key={x} className="uav-muted uav-small">{t(`links.ask.aside_${x}`)}</span>)}
            </Pick>
          ))}
          {q.other && <Pick q={q} id="new" now={now} set={setNow}><b>{t(q.of === "class" ? "links.ask.other_class" : "links.ask.somebody_else")}</b></Pick>}
        </fieldset>
      ))}
      <Pager page={page} pages={pageCount(questions.length, 10)} onPage={setPage} label={t("links.ask.title")} />
      {changed && (
        <div className="ks-row">
          <Button kind="primary" disabled={busy} onClick={() => send({ ...said, ...now })}>{t("links.ask.go_on")}</Button>
        </div>
      )}
    </section>
  );
}

function Pick({ q, id, now, set, children }: { q: Question; id: string; now: Answers; set: (f: (a: Answers) => Answers) => void; children: ReactNode }) {
  return (
    <label className="ks-check lk-pick">
      <input type="radio" name={`lk-${q.key}`} checked={now[q.key] === id} onChange={() => set((a) => ({ ...a, [q.key]: id }))} />
      <span className="lk-two">{children}</span>
    </label>
  );
}

const OURS = /^[A-Z]-[0-9A-Z]{4}-[0-9A-Z]{4}$/; // an ID of U Avatar, not one of the other program
/** What is known of a row or of a student of the school, in one line. */
function About({ x, named }: { x: Partial<Choice>; named?: boolean }) {
  const { t } = useTexts();
  const parts = [named && nameOf(x), x.classes?.length && x.classes.join(", "), x.email, x.uid, x.sid && x.sid !== x.uid && (OURS.test(x.sid) ? x.sid : t("links.ask.outside_id", { id: x.sid }))].filter(Boolean) as string[];
  if (!parts.length) return null;
  return (
    <span className="lk-about uav-small">
      {parts.map((p) => <bdi key={p}>{p}</bdi>)}
      {x.left && <Pill kind="warning">{t("links.ask.left")}</Pill>}
    </span>
  );
}

/** Teachers, parents and who would go: only in the lists that come by themselves (crew.py). */
export function People({ preview: p }: { preview: Preview }) {
  const { t, language } = useTexts();
  const n = (rows?: unknown[]) => ({ n: new Intl.NumberFormat(language).format(rows?.length ?? 0) });
  const name = { title: t("links.lists.name"), cell: ({ row }: { row: Partial<Named> }) => <Name p={row} /> }, kind = { title: t("links.people.kind"), cell: ({ row }: { row: { kind: string } }) => t(`links.people.${row.kind}`) };
  const on = (yes: boolean) => <Pill kind={yes ? "good" : "warning"}>{t(yes ? "links.people.comes" : "links.people.goes")}</Pill>;
  return (
    <>
      {!!p.unclear?.length && <Notice kind="warning" title={t("links.people.unclear", n(p.unclear))}><ul className="lk-names">{p.unclear.slice(0, 50).map((u, i) => <li key={i}><bdi>{u.name}</bdi> ({t(`links.people.${u.kind}`)}): {t(`links.people.why.${u.why}`)}</li>)}</ul></Notice>}
      <Section title={t("links.people.gone", n(p.gone))} rows={p.gone ?? []} columns={[name, kind]} />
      <Section title={t("links.people.new", n(p.adults))} rows={p.adults ?? []} columns={[name, kind, { title: t("links.lists.email"), cell: ({ row }) => <Auto>{row.email}</Auto> }]} />
      <Section title={t("links.people.changed", n(p.adults_changed))} rows={p.adults_changed ?? []} columns={[name, kind, { title: t("links.lists.change"), cell: ({ row }) => <span className="lk-fields">{row.fields.map((f) => <span key={f.field}><span className="uav-muted uav-small">{t(`links.lists.field_${f.field}`)}</span> <Change before={f.before} after={f.after} /></span>)}</span> }]} />
      <Section title={t("links.people.children", n(p.children))} rows={p.children ?? []} columns={[{ title: t("links.people.guardian"), cell: ({ row }) => <Auto>{row.parent}</Auto> }, { title: t("links.people.student"), cell: ({ row }) => <Auto>{row.child}</Auto> }, { title: t("links.lists.change"), cell: ({ row }) => on(row.on) }]} />
      <Section title={t("links.people.teaching", n(p.teaching))} rows={p.teaching ?? []} columns={[{ title: t("links.people.staff"), cell: ({ row }) => <Auto>{row.teacher}</Auto> }, { title: t("links.lists.class"), cell: ({ row }) => <Auto>{row.class_name}</Auto> }, { title: t("links.people.subject"), cell: ({ row }) => <Auto>{row.subject_name}</Auto> }, { title: t("links.lists.change"), cell: ({ row }) => on(row.on) }]} />
    </>
  );
}

export function Plan({ preview }: { preview: Preview }) {
  const { t, date, language } = useTexts();
  const c = preview.counts;
  const n = (value: number) => ({ n: new Intl.NumberFormat(language).format(value) });
  const pill = (key: keyof typeof c, kind: "good" | "warning", always = false) => (c[key] || always ? <Pill kind={c[key] ? kind : "info"}>{t(`links.lists.count_${key}`, n(c[key]))}</Pill> : null);
  const grade = (g: number) => (g === 0 ? t("links.lists.kindergarten") : String(g));
  const name = { title: t("links.lists.name"), cell: ({ row }: { row: Named }) => <Name p={row} /> };
  const day = (iso: string) => date(iso, { dateStyle: "medium", timeZone: "UTC" }); // a day has no hour: it is the same on every clock
  const links = [...preview.year_links, ...preview.class_links];
  return (
    <>
      <div className="lk-counts">
        {pill("new", "good", true)}
        {pill("changed", "warning", true)}
        {pill("moved", "warning", true)}
        {pill("back", "warning")}
        <Pill>{t("links.lists.count_same", n(c.same))}</Pill>
        {pill("linked", "good")}
        {pill("classes", "good")}
        {pill("class_changes", "warning")}
        {pill("years", "good")}
      </div>
      <Section title={t("links.lists.list_new", n(c.new))} rows={preview.new} columns={[
        name,
        { title: t("links.lists.class"), cell: ({ row }) => <Auto>{row.classes.join(", ")}</Auto> },
        { title: t("links.lists.email"), cell: ({ row }) => <Auto>{row.email}</Auto> },
        { title: t("links.lists.id"), cell: ({ row }) => <Auto>{row.sid}</Auto> },
      ]} />
      <Section title={t("links.lists.list_changed", n(c.changed))} rows={preview.changed} columns={[
        name,
        { title: t("links.lists.change"), cell: ({ row }) => (
          <span className="lk-fields">
            {row.fields.map((f) => <span key={f.field}><span className="uav-muted uav-small">{t(`links.lists.field_${f.field}`)}</span> <Change before={f.before} after={f.after} /></span>)}
          </span>
        ) },
      ]} />
      <Section title={t("links.lists.list_moved", n(c.moved))} rows={preview.moved} columns={[
        name,
        { title: t("links.lists.class"), cell: ({ row }) => <Change before={row.leaves.join(", ") || t("links.lists.stays")} after={row.joins.join(", ") || t("links.lists.no_other")} /> },
      ]} />
      <Section title={t("links.lists.list_back", n(c.back))} rows={preview.back} columns={[name]} />
      <Section title={t("links.lists.list_linked", n(c.linked))} about={t("links.lists.linked_about")} rows={preview.linked} columns={[
        name,
        { title: t("links.lists.id"), cell: ({ row }) => (row.was ? <Change before={row.was} after={row.sid} /> : <Auto>{row.sid}</Auto>) },
      ]} />
      <Section title={t("links.lists.count_classes", n(c.classes))} rows={preview.classes} columns={[
        { title: t("links.lists.class"), cell: ({ row }) => <b dir="auto">{row.name}</b> },
        { title: t("links.lists.grade"), cell: ({ row }) => grade(row.grade) },
        { title: t("links.lists.year"), cell: ({ row }) => <Auto>{row.year_name}</Auto> },
      ]} />
      <Section title={t("links.lists.count_class_changes", n(c.class_changes))} rows={preview.class_changes} columns={[
        { title: t("links.lists.class"), cell: ({ row }) => <Change before={row.before.name} after={row.name} /> },
        { title: t("links.lists.grade"), cell: ({ row }) => (row.before.grade === row.grade ? grade(row.grade) : <Change before={grade(row.before.grade)} after={grade(row.grade)} />) },
      ]} />
      <Section title={t("links.lists.count_years", n(c.years))} rows={preview.years} columns={[
        { title: t("links.lists.year"), cell: ({ row }) => <b dir="auto">{row.name}</b> },
        { title: t("links.lists.from_to"), cell: ({ row }) => `${day(row.starts)} – ${day(row.ends)}` },
      ]} />
      <Section title={t("links.lists.list_links", n(links.length))} about={t("links.lists.links_about")} rows={links} columns={[
        { title: t("links.lists.name"), cell: ({ row }) => <b dir="auto">{row.name}</b> },
        { title: t("links.lists.id"), cell: ({ row }) => <Auto>{row.sid}</Auto> },
      ]} />
      {preview.school_link && <p className="uav-small">{t("links.lists.school_link", { id: preview.school_link })}</p>}
      <Section title={t("links.lists.not_in_file", n(c.not_in_file))} rows={preview.absent} columns={[name]} />
      {!!c.others && <p className="uav-muted uav-small">{t("links.lists.others", n(c.others))}</p>}
      {preview.notes.map((x) => (
        <details key={x.code} className="lk-more lk-note" open={x.values.length <= 5}>
          <summary>{t(`links.note.${x.code}`, n(x.n))}</summary>
          <ul className="lk-names">{x.values.map((v, i) => <li key={i}><bdi>{v}</bdi></li>)}</ul>
        </details>
      ))}
      {preview.nothing ? <Notice kind="good" title={t("links.lists.nothing")} /> : preview.ready ? <Notice title={t("links.lists.all_or_nothing")} /> : <Notice kind="warning" title={t("links.lists.first_questions")} />}
    </>
  );
}
