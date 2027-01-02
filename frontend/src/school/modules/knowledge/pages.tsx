import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { call, Refused, useCall } from "../../kit/api";
import type { Me, Page } from "../../kit/pages";
import { go, useAddress } from "../../kit/router";
import { subjectName, useTexts } from "../../kit/texts";
import { LANGUAGES } from "../../kit/texts-core";
import { Busy, Button, Card, Check, Dialog, Empty, Icon, Notice, PageHead, Pill, Select, Table, TextInput, Wrong } from "../../kit/ui";
import "./knowledge.css";
import { send } from "./upload";

/** Knowledge admin: what every avatar knows and teaches. Only UAvatar's own admin sees this page; the service refuses everybody else, call by call. */
interface Book {
  id: string;
  uid: string;
  title: string;
  subject: string;
  grade: number | null;
  language: string;
  kind: string;
  file_name: string;
  size: number;
  pages: number;
  pages_read: number;
  first_page: number;
  problems: string[];
  state: "reading" | "read" | "unreadable" | "checked" | "approved" | "withdrawn";
  version: number;
  replaces: string | null;
  school: string | null;
  licence: string;
  allowed_by: string;
  uploaded_at: string;
  approved_at: string | null;
  passages: number;
  sets: string[];
}
interface SetOfBooks {
  id: string;
  uid: string;
  name: string;
  subject: string;
  grade: number;
  language: string;
  version: number;
  made_at: string;
  books: { id: string; title: string; state: string; version: number; pages: number }[];
  avatars: string[];
  avatar_names?: string[];
}
interface Avatar {
  avatar: string;
  name: string;
  maker: string;
  maker_stand_in?: boolean;
  schools: string[];
  languages: string[];
  sets: { id: string; name: string; subject: string; grade: number; language: string; version: number; books: number; pages: number }[];
  books: number;
  pages: number;
}
interface Tried {
  kind: string;
  sure: boolean;
  sentences: string[];
  side_note: string;
  sources: string[];
  passages: { text: string; book: string; page: number; paragraph: number }[];
  sets: number;
}
interface Proposal {
  id: string;
  school: string;
  by_name: string;
  title: string;
  note: string;
  subject: string;
  grade: number | null;
  language: string;
  kind: string;
  file_name: string;
  size: number;
  state: "proposed" | "accepted" | "refused";
  answer: string;
  at: string;
  decided_at: string | null;
  book_id: string | null;
}
interface Overview {
  books: Record<string, number>;
  avatars: number;
  sets: number;
  avatars_with_sets: number;
  pages: number;
  proposals: number;
  practice: boolean;
}

const TABS = ["avatars", "books", "sets", "try", "proposals", "history"] as const;
type Tab = (typeof TABS)[number];
const LANGS = LANGUAGES.map((l) => l.code);
/** "0.4 MB" says nothing about a page of text: below one MB the page counts in KB. */
const size = (bytes: number, t: (key: string, values?: Record<string, string | number>) => string) =>
  bytes < 1048576 ? t("knowledge.upload.size_kb", { kb: Math.max(1, Math.round(bytes / 1024)) }) : t("knowledge.upload.size", { mb: (bytes / 1048576).toFixed(1) });
const STATE_KIND: Record<string, "good" | "warning" | "bad" | "info"> = { reading: "info", read: "info", checked: "info", approved: "good", unreadable: "bad", withdrawn: "warning", proposed: "info", accepted: "good", refused: "warning" };
const tabOf = (address: string): Tab => (new URLSearchParams(address.split("?")[1] ?? "").get("tab") as Tab) || "avatars";

function Admin() {
  const { t } = useTexts();
  const address = useAddress();
  const tab = TABS.includes(tabOf(address)) ? tabOf(address) : "avatars";
  const { data: overview, again } = useCall<Overview>("/knowledge/admin/overview");
  const [asking, setAsking] = useState("");
  const tabs = useRef<HTMLDivElement>(null);
  const open = (next: Tab) => go(`/knowledge?tab=${next}`);
  const keys = (e: KeyboardEvent) => {
    const i = TABS.indexOf(tab), step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (step === undefined) return;
    const flip = document.documentElement.dir === "rtl" ? -1 : 1;
    const next = TABS[(i + step * flip + TABS.length) % TABS.length];
    open(next);
    requestAnimationFrame(() => tabs.current?.querySelector<HTMLButtonElement>(`[data-tab="${next}"]`)?.focus());
  };

  return (
    <>
      <div className="kn-head">
        <span className="uav-eyebrow">{t("knowledge.eyebrow")}</span>
        <PageHead title={t("knowledge.title")} text={t("knowledge.about")} />
        {overview?.practice && <Notice kind="info" title={t("knowledge.practice_title")}>{t("knowledge.practice")}</Notice>}
      </div>
      {overview && (
        <div className="kn-stats" role="list">
          <Stat n={overview.avatars} label={t("knowledge.stat.avatars")} />
          <Stat n={overview.avatars_with_sets} label={t("knowledge.stat.with_sets")} />
          <Stat n={overview.books.approved ?? 0} label={t("knowledge.stat.approved")} />
          <Stat n={overview.pages} label={t("knowledge.stat.pages")} />
          <Stat n={overview.sets} label={t("knowledge.stat.sets")} />
          <Stat n={overview.proposals} label={t("knowledge.stat.proposals")} />
        </div>
      )}
      <div className="kn-tabs" role="tablist" aria-label={t("knowledge.title")} ref={tabs} onKeyDown={keys}>
        {TABS.map((name) => (
          <button key={name} type="button" role="tab" id={`kn-tab-${name}`} data-tab={name} aria-selected={tab === name} aria-controls="kn-panel" tabIndex={tab === name ? 0 : -1} className="kn-tab" onClick={() => open(name)}>
            {t(`knowledge.tab.${name}`)}
            {name === "proposals" && !!overview?.proposals && <span className="kn-count">{overview.proposals}</span>}
          </button>
        ))}
      </div>
      <div id="kn-panel" role="tabpanel" aria-labelledby={`kn-tab-${tab}`} className="kn-panel">
        {tab === "avatars" && <Avatars changed={again} tryWith={(a) => (setAsking(a), open("try"))} />}
        {tab === "books" && <Books changed={again} />}
        {tab === "sets" && <Sets changed={again} />}
        {tab === "try" && <TryIt first={asking} />}
        {tab === "proposals" && <Proposals changed={again} />}
        {tab === "history" && <History />}
      </div>
    </>
  );
}

function Stat({ n, label }: { n: number; label: string }) {
  return (
    <div className="kn-stat" role="listitem">
      <b>{n}</b>
      <span>{label}</span>
    </div>
  );
}

function Avatars({ changed, tryWith }: { changed: () => void; tryWith: (avatar: string) => void }) {
  const { t } = useTexts();
  const { data, error, again } = useCall<Avatar[]>("/knowledge/admin/avatars");
  const { data: sets } = useCall<SetOfBooks[]>("/knowledge/admin/sets");
  const [wrong, setWrong] = useState<Refused>();
  const done = () => (again(), changed(), setWrong(undefined));
  const attach = (avatar: string, set_id: string) => call("POST", `/knowledge/admin/avatars/${avatar}/sets`, { set_id }).then(done, setWrong);
  const takeAway = (avatar: string, set_id: string) => call("DELETE", `/knowledge/admin/avatars/${avatar}/sets/${set_id}`).then(done, setWrong);
  if (error) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  if (!data.length) return <Empty title={t("knowledge.avatars.none")} />;
  return (
    <>
      <Wrong error={wrong} />
      <div className="kn-avatars">
        {data.map((a) => {
          const free = (sets ?? []).filter((s) => !a.sets.some((x) => x.id === s.id));
          return (
            <section key={a.avatar} className="ks-card kn-avatar" aria-labelledby={`kn-a-${a.avatar}`}>
              <div className="kn-avatar__top">
                <span className="kn-avatar__face" aria-hidden="true">{a.name.slice(0, 1)}</span>
                <div>
                  <h2 id={`kn-a-${a.avatar}`}><bdi>{a.name}</bdi> <span className="kn-muted">· {t("knowledge.ai")}</span></h2>
                  <p className="kn-muted">{a.maker_stand_in ? t("knowledge.avatars.maker_stand_in") : t("knowledge.avatars.maker", { maker: a.maker || t("knowledge.avatars.unknown") })}</p>
                  <p className="kn-muted">{a.schools.length ? t("knowledge.avatars.schools", { schools: "\u0001" }).split("\u0001").flatMap((x, i) => (i ? [<bdi key={i}>{a.schools.join(", ")}</bdi>, x] : [x])) /* names keep their own language */ : t("knowledge.avatars.no_school")}</p>
                </div>
              </div>
              {a.sets.length ? (
                <ul className="kn-list" aria-label={t("knowledge.avatars.knows")}>
                  {a.sets.map((s) => (
                    <li key={s.id}>
                      <div>
                        <b dir="auto">{s.name}</b> <Pill>{`v${s.version}`}</Pill>
                        <p className="kn-muted">{t("knowledge.set.line", { subject: subjectName(t, s.subject), grade: s.grade, language: t(`knowledge.lang.${s.language}`) })} · {t("knowledge.books_pages", { books: s.books, pages: s.pages })}</p>
                      </div>
                      <Button kind="ghost" small onClick={() => takeAway(a.avatar, s.id)} aria-label={t("knowledge.avatars.take_away_from", { set: s.name, avatar: a.name })}>{t("knowledge.avatars.take_away")}</Button>
                    </li>
                  ))}
                </ul>
              ) : (
                <Notice kind="warning" title={t("knowledge.avatars.nothing")}>{t("knowledge.avatars.nothing_why")}</Notice>
              )}
              <form className="kn-inline" onSubmit={(e) => (e.preventDefault(), attach(a.avatar, String(new FormData(e.currentTarget).get("set_id"))))}>
                {free.length ? (
                  <>
                    <Select label={t("knowledge.avatars.attach_label")} name="set_id" options={free.map((s) => ({ value: s.id, label: `${s.name} v${s.version} · ${t(`knowledge.lang.${s.language}`)}` }))} />
                    <Button kind="primary" type="submit" icon="plus">{t("knowledge.avatars.attach")}</Button>
                  </>
                ) : (
                  <p className="kn-muted">{sets?.length ? t("knowledge.avatars.all_attached") : t("knowledge.avatars.no_sets")}</p>
                )}
                <Button onClick={() => tryWith(a.avatar)} icon="chat">{t("knowledge.avatars.try")}</Button>
              </form>
            </section>
          );
        })}
      </div>
    </>
  );
}

function Upload({ replaces, done }: { replaces?: Book; done: (book: Book) => void }) {
  const { t } = useTexts();
  const [file, setFile] = useState<File>();
  const [share, setShare] = useState<number>();
  const [wrong, setWrong] = useState<Refused>();
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const picture = !!file?.type.startsWith("image/");
  const choose = (f?: File) => f && (setFile(f), setWrong(undefined));
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!file) return;
    const form = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    setShare(0);
    send<Book>("/knowledge/admin/books", { title: form.title, subject: form.subject, grade: form.grade, language: form.language, words: form.words, first_page: form.first_page, name: file.name, replaces: replaces?.id }, file, setShare).then(
      (book) => (setShare(undefined), setFile(undefined), done(book)),
      (no: Refused) => (setShare(undefined), setWrong(no)),
    );
  };
  return (
    <form className="ks-form kn-upload" onSubmit={submit}>
      <div
        className={`kn-drop ${over ? "kn-drop--over" : ""}`}
        onDragOver={(e) => (e.preventDefault(), setOver(true))}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => (e.preventDefault(), setOver(false), choose(e.dataTransfer.files[0]))}
      >
        <Icon name="upload" size={28} />
        <b>{file ? file.name : t("knowledge.upload.drop")}</b>
        <span className="kn-muted">{file ? size(file.size, t) : t("knowledge.upload.kinds")}</span>
        <input ref={input} type="file" className="ks-hidden" accept=".pdf,.docx,.pptx,.epub,.imscc,.zip,.txt,.png,.jpg,.jpeg,.webp,.gif" onChange={(e) => choose(e.target.files?.[0])} aria-label={t("knowledge.upload.choose")} />
        <Button small onClick={() => input.current?.click()}>{file ? t("knowledge.upload.another") : t("knowledge.upload.choose")}</Button>
      </div>
      {file && (
        <>
          <TextInput label={t("knowledge.book.title")} name="title" defaultValue={replaces?.title ?? file.name.replace(/\.[^.]+$/, "")} maxLength={200} key={file.name} />
          <div className="kn-three">
            <TextInput label={t("knowledge.book.subject")} name="subject" defaultValue={replaces?.subject || "maths"} maxLength={40} hint={t("knowledge.book.subject_hint")} />
            <TextInput label={t("knowledge.book.grade")} name="grade" type="number" min={0} max={13} defaultValue={replaces?.grade ?? 8} optional />
            <Select label={t("knowledge.book.language")} name="language" defaultValue={replaces?.language ?? "en"} options={LANGS.map((l) => ({ value: l, label: t(`knowledge.lang.${l}`) }))} />
          </div>
          {!picture && <TextInput label={t("knowledge.upload.first_page")} name="first_page" type="number" min={1} max={9999} defaultValue={replaces?.first_page ?? 1} optional hint={t("knowledge.upload.first_page_hint")} />}
          {picture && (
            <div className="uav-field">
              <label className="uav-field__label" htmlFor="kn-words">{t("knowledge.upload.words")}</label>
              <textarea id="kn-words" name="words" className="uav-input kn-area" dir="auto" required minLength={10} maxLength={3000} aria-describedby="kn-words-hint" />
              <p id="kn-words-hint" className="uav-field__hint">{t("knowledge.upload.words_hint")}</p>
            </div>
          )}
        </>
      )}
      {share !== undefined && <Bar share={share} label={share < 1 ? t("knowledge.upload.sending", { n: Math.round(share * 100) }) : t("knowledge.upload.sent")} />}
      <Wrong error={wrong} />
      {file && share === undefined && (
        <div className="ks-row">
          <Button kind="primary" type="submit" icon="upload">{replaces ? t("knowledge.upload.send_version", { n: replaces.version + 1 }) : t("knowledge.upload.send")}</Button>
        </div>
      )}
    </form>
  );
}

function Bar({ share, label }: { share: number; label: string }) {
  return (
    <div className="kn-bar">
      <div role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(share * 100)} aria-label={label} className="kn-bar__track">
        <div className="kn-bar__fill" style={{ inlineSize: `${Math.max(2, Math.round(share * 100))}%` }} />
      </div>
      <span className="kn-muted" aria-live="polite">{label}</span>
    </div>
  );
}

function Books({ changed }: { changed: () => void }) {
  const { t, date } = useTexts();
  const { data, error, again } = useCall<Book[]>("/knowledge/admin/books");
  const [open, setOpen] = useState<{ book: Book; what: "check" | "approve" | "version" | "withdraw" }>();
  const [adding, setAdding] = useState(false);
  const [wrong, setWrong] = useState<Refused>();
  const reading = data?.some((b) => b.state === "reading");
  useEffect(() => {
    if (!reading) return;
    const timer = setInterval(again, 1000);
    return () => clearInterval(timer);
  }, [reading, again]);
  const done = () => (again(), changed(), setOpen(undefined), setWrong(undefined));
  const withdraw = (b: Book) => call("POST", `/knowledge/admin/books/${b.id}/withdraw`).then(done, setWrong);

  return (
    <>
      <div className="ks-row kn-bar-row">
        <Button kind="primary" icon="upload" onClick={() => setAdding(true)}>{t("knowledge.upload.title")}</Button>
      </div>
      <Wrong error={wrong ?? error} again={again} />
      {!data && !error && <Busy />}
      {data && (
        <Card title={t("knowledge.books.count", { n: data.length })}>
          {data.length ? (
            <Table
              title={t("knowledge.tab.books")}
              rows={data}
              rowKey={(b) => b.id}
              columns={[
                {
                  title: t("knowledge.book.title"),
                  cell: (b) => (
                    <span className="kn-cell">
                      <b dir="auto">{b.title}</b>
                      <span className="kn-muted">
                        {t(`knowledge.kind.${b.kind}`)} · v{b.version}
                        {b.school ? ` · ${t("knowledge.book.only_school", { school: b.school })}` : ""}
                      </span>
                    </span>
                  ),
                },
                { title: t("knowledge.book.set_for"), cell: (b) => <span className="kn-muted">{[subjectName(t, b.subject), b.grade !== null ? t("knowledge.grade", { n: b.grade }) : "", t(`knowledge.lang.${b.language}`)].filter(Boolean).join(" · ")}</span> },
                { title: t("knowledge.book.pages"), number: true, cell: (b) => (b.state === "reading" ? `${b.pages_read} / ${b.pages || "…"}` : b.pages) },
                {
                  title: t("knowledge.book.state"),
                  cell: (b) => (
                    <span className="kn-cell">
                      <Pill kind={STATE_KIND[b.state]}>{t(`knowledge.state.${b.state}`)}</Pill>
                      {b.state === "reading" && <Bar share={b.pages ? b.pages_read / b.pages : 0.05} label={t("knowledge.book.reading", { n: b.pages_read, of: b.pages || 0 })} />}
                      {b.problems.map((p) => <span key={p} className="kn-problem" dir="auto">{p}</span>)}
                    </span>
                  ),
                },
                { title: t("knowledge.book.sets"), cell: (b) => (b.sets.length ? b.sets.join(", ") : <span className="kn-muted">{t("knowledge.book.no_set")}</span>) },
                { title: t("knowledge.book.uploaded"), cell: (b) => date(b.uploaded_at) },
                {
                  title: t("knowledge.do"),
                  cell: (b) => (
                    <span className="kn-actions">
                      {b.state === "read" && <Button small kind="primary" onClick={() => setOpen({ book: b, what: "check" })}>{t("knowledge.book.check")}</Button>}
                      {b.state === "checked" && <Button small kind="primary" onClick={() => setOpen({ book: b, what: "approve" })}>{t("knowledge.book.approve")}</Button>}
                      {(b.state === "approved" || b.state === "checked") && <Button small onClick={() => setOpen({ book: b, what: "check" })}>{t("knowledge.book.look")}</Button>}
                      {b.state === "approved" && <Button small onClick={() => setOpen({ book: b, what: "version" })}>{t("knowledge.book.new_version")}</Button>}
                      {b.state !== "withdrawn" && <Button small kind="ghost" onClick={() => setOpen({ book: b, what: "withdraw" })}>{t("knowledge.book.withdraw")}</Button>}
                    </span>
                  ),
                },
              ]}
            />
          ) : (
            <Empty title={t("knowledge.books.none")}>{t("knowledge.books.none_do")}</Empty>
          )}
        </Card>
      )}
      <Dialog open={adding} title={t("knowledge.upload.title")} onClose={() => setAdding(false)}>
        <p className="kn-muted">{t("knowledge.upload.about")}</p>
        <Upload done={() => (setAdding(false), done())} />
      </Dialog>
      <Dialog open={!!open} title={open ? t(`knowledge.book.${open.what === "check" && open.book.state !== "read" ? "pages" : open.what}_title`, { title: open.book.title }) : ""} onClose={() => setOpen(undefined)}>
        {open?.what === "check" && <Pages book={open.book} done={done} />}
        {open?.what === "withdraw" && (
          <>
            <p>{t("knowledge.book.withdraw_sure", { title: open.book.title })}</p>
            <div className="ks-row">
              <Button kind="danger" onClick={() => withdraw(open.book)}>{t("knowledge.book.withdraw")}</Button>
              <Button onClick={() => setOpen(undefined)}>{t("kit.cancel")}</Button>
            </div>
          </>
        )}
        {open?.what === "approve" && <Approve book={open.book} done={done} />}
        {open?.what === "version" && (
          <>
            <p className="kn-muted">{t("knowledge.book.version_about")}</p>
            <Upload replaces={open.book} done={done} />
          </>
        )}
      </Dialog>
    </>
  );
}

function Pages({ book, done }: { book: Book; done: () => void }) {
  const { t } = useTexts();
  const first = book.first_page, last = book.first_page + Math.max(book.pages, 1) - 1;
  const [page, setPage] = useState(first);
  const { data, error } = useCall<{ with_text: number[]; paragraphs: string[] }>(`/knowledge/admin/books/${book.id}/pages?page=${page}`);
  const [wrong, setWrong] = useState<Refused>();
  return (
    <div className="kn-pages">
      <p className="kn-muted">{t("knowledge.check.about", { pages: book.pages, with_text: data?.with_text.length ?? 0 })}</p>
      {book.kind === "picture" && <img className="kn-picture" src={`/school-api/knowledge/admin/books/${book.id}/file`} alt={t("knowledge.check.picture", { title: book.title })} />}
      <div className="ks-row kn-pager">
        <Button small onClick={() => setPage(Math.max(first, page - 1))} disabled={page <= first}>{t("knowledge.check.before")}</Button>
        <span aria-live="polite">{t("knowledge.check.page", { n: page, first, of: last })}</span>
        <Button small onClick={() => setPage(Math.min(last, page + 1))} disabled={page >= last}>{t("knowledge.check.next")}</Button>
      </div>
      <Wrong error={error ?? wrong} />
      {!data && !error && <Busy />}
      {data && (data.paragraphs.length ? <div className="kn-page" dir="auto">{data.paragraphs.map((p, i) => <p key={i}>{p}</p>)}</div> : <Empty title={t("knowledge.check.empty")} />)}
      {book.state === "read" && (
        <div className="ks-row">
          <Button kind="primary" icon="check" onClick={() => call("POST", `/knowledge/admin/books/${book.id}/check`).then(done, setWrong)}>{t("knowledge.check.ok")}</Button>
        </div>
      )}
    </div>
  );
}

function Approve({ book, done }: { book: Book; done: () => void }) {
  const { t } = useTexts();
  const [tick, setTick] = useState<"" | "fill" | "tick">("");
  const [wrong, setWrong] = useState<Refused>();
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    if (String(f.get("licence") ?? "").trim().length < 2 || String(f.get("allowed_by") ?? "").trim().length < 2) return setTick("fill");
    if (f.get("sure") !== "on") return setTick("tick");
    call("POST", `/knowledge/admin/books/${book.id}/approve`, { licence: f.get("licence"), allowed_by: f.get("allowed_by"), sure: true }).then(done, setWrong);
  };
  return (
    <form className="ks-form" onSubmit={submit} noValidate>
      <p className="kn-muted">{book.replaces ? t("knowledge.approve.version") : t("knowledge.approve.about")}</p>
      <TextInput label={t("knowledge.approve.licence")} name="licence" maxLength={200} hint={t("knowledge.approve.licence_hint")} />
      <TextInput label={t("knowledge.approve.allowed_by")} name="allowed_by" maxLength={200} hint={t("knowledge.approve.allowed_by_hint")} />
      <Check name="sure" label={t("knowledge.approve.sure")} onChange={() => setTick("")} />
      {tick && <Notice kind="bad" title={t(`knowledge.approve.${tick}`)} />}
      <Wrong error={wrong} />
      <div className="ks-row">
        <Button kind="primary" type="submit" icon="check">{t("knowledge.book.approve")}</Button>
      </div>
    </form>
  );
}

function Sets({ changed }: { changed: () => void }) {
  const { t } = useTexts();
  const { data, error, again } = useCall<SetOfBooks[]>("/knowledge/admin/sets");
  const { data: books } = useCall<Book[]>("/knowledge/admin/books");
  const [adding, setAdding] = useState(false);
  const [wrong, setWrong] = useState<Refused>();
  const done = () => (again(), changed(), setWrong(undefined));
  const usable = (books ?? []).filter((b) => b.state === "approved" || b.state === "checked");
  const make = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    call("POST", "/knowledge/admin/sets", { ...f, grade: Number(f.grade), version: Number(f.version || 1) }).then(() => (setAdding(false), done()), setWrong);
  };
  return (
    <>
      <div className="ks-row kn-bar-row">
        <Button kind="primary" icon="plus" onClick={() => setAdding(true)}>{t("knowledge.sets.new")}</Button>
      </div>
      <Wrong error={error ?? (adding ? undefined : wrong)} again={again} />
      {!data && !error && <Busy />}
      {data && !data.length && <Empty title={t("knowledge.sets.none")}>{t("knowledge.sets.none_do")}</Empty>}
      <div className="kn-avatars">
        {data?.map((s) => {
          const free = usable.filter((b) => !s.books.some((x) => x.id === b.id));
          return (
            <section key={s.id} className="ks-card" aria-labelledby={`kn-s-${s.id}`}>
              <div className="kn-set__top">
                <h2 id={`kn-s-${s.id}`}><bdi>{s.name}</bdi> <Pill>{`v${s.version}`}</Pill></h2>
                <Button small onClick={() => call("POST", `/knowledge/admin/sets/${s.id}/version`).then(done, setWrong)}>{t("knowledge.sets.next_version")}</Button>
              </div>
              <p className="kn-muted">{t("knowledge.set.line", { subject: subjectName(t, s.subject), grade: s.grade, language: t(`knowledge.lang.${s.language}`) })}</p>
              <p className="kn-muted">{s.avatars.length ? t("knowledge.sets.known_by", { avatars: (s.avatar_names?.length ? s.avatar_names : s.avatars).join(", ") }) : t("knowledge.sets.known_by_none")}</p>
              {s.books.length ? (
                <ul className="kn-list" aria-label={t("knowledge.tab.books")}>
                  {s.books.map((b) => (
                    <li key={b.id}>
                      <div>
                        <b dir="auto">{b.title}</b> <Pill kind={STATE_KIND[b.state]}>{t(`knowledge.state.${b.state}`)}</Pill>
                        <p className="kn-muted">{t("knowledge.book.version_pages", { v: b.version, pages: b.pages })}</p>
                      </div>
                      <Button kind="ghost" small onClick={() => call("DELETE", `/knowledge/admin/sets/${s.id}/books/${b.id}`).then(done, setWrong)} aria-label={t("knowledge.sets.remove_book", { title: b.title })}>{t("knowledge.sets.remove")}</Button>
                    </li>
                  ))}
                </ul>
              ) : (
                <Notice kind="warning" title={t("knowledge.sets.empty")} />
              )}
              {free.length > 0 && (
                <form className="kn-inline" onSubmit={(e) => (e.preventDefault(), call("POST", `/knowledge/admin/sets/${s.id}/books`, { book_id: new FormData(e.currentTarget).get("book_id") }).then(done, setWrong))}>
                  <Select label={t("knowledge.sets.add_label")} name="book_id" options={free.map((b) => ({ value: b.id, label: `${b.title} v${b.version} · ${t(`knowledge.state.${b.state}`)}` }))} />
                  <Button type="submit" icon="plus">{t("knowledge.sets.add")}</Button>
                </form>
              )}
            </section>
          );
        })}
      </div>
      <Dialog open={adding} title={t("knowledge.sets.new")} onClose={() => setAdding(false)}>
        <form className="ks-form" onSubmit={make}>
          <TextInput label={t("knowledge.sets.name")} name="name" maxLength={120} hint={t("knowledge.sets.name_hint")} data-first />
          <div className="kn-three">
            <TextInput label={t("knowledge.book.subject")} name="subject" defaultValue="maths" maxLength={40} />
            <TextInput label={t("knowledge.book.grade")} name="grade" type="number" min={0} max={13} defaultValue={8} />
            <TextInput label={t("knowledge.sets.version")} name="version" type="number" min={1} max={999} defaultValue={1} />
          </div>
          <Select label={t("knowledge.book.language")} name="language" options={LANGS.map((l) => ({ value: l, label: t(`knowledge.lang.${l}`) }))} />
          <Wrong error={wrong} />
          <div className="ks-row">
            <Button kind="primary" type="submit">{t("knowledge.sets.make")}</Button>
            <Button onClick={() => setAdding(false)}>{t("kit.cancel")}</Button>
          </div>
        </form>
      </Dialog>
    </>
  );
}

function TryIt({ first }: { first: string }) {
  const { t, language } = useTexts();
  const { data: avatars } = useCall<Avatar[]>("/knowledge/admin/avatars");
  const [answer, setAnswer] = useState<Tried>();
  const [busy, setBusy] = useState(false);
  const [who, setWho] = useState(first);
  const [lang, setLang] = useState("en");
  const chosen = avatars?.find((a) => a.avatar === who) ?? avatars?.[0];
  const books = [...new Set(chosen?.sets.map((s) => s.language) ?? [])];
  // a question is asked in the language of the avatar's books, unless the admin chooses another one
  useEffect(() => setLang(books.length === 1 ? books[0] : LANGS.includes(language) ? language : "en"), [chosen?.avatar, books.join(), language]);
  const [wrong, setWrong] = useState<Refused>();
  const ask = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget));
    setBusy(true);
    call<Tried>("POST", "/knowledge/admin/try", f).then(
      (a) => (setAnswer(a), setWrong(undefined), setBusy(false)),
      (no: Refused) => (setWrong(no), setBusy(false)),
    );
  };
  if (!avatars) return <Busy />;
  if (!avatars.length) return <Empty title={t("knowledge.avatars.none")} />;
  return (
    <div className="kn-try">
      <Card title={t("knowledge.try.title")}>
        <p className="kn-muted">{t("knowledge.try.about")}</p>
        <form className="ks-form" onSubmit={ask}>
          <div className="kn-three kn-two">
            <Select label={t("knowledge.try.avatar")} name="avatar" value={chosen?.avatar ?? ""} onChange={(e) => setWho(e.target.value)} options={avatars.map((a) => ({ value: a.avatar, label: `${a.name} · ${t("knowledge.try.sets", { n: a.sets.length })}` }))} />
            <Select label={t("knowledge.try.language")} name="language" value={lang} onChange={(e) => setLang(e.target.value)} hint={books.length ? t("knowledge.try.books_in", { languages: books.map((l) => t(`knowledge.lang.${l}`)).join(", ") }) : undefined} options={LANGS.map((l) => ({ value: l, label: t(`knowledge.lang.${l}`) }))} />
          </div>
          <div className="uav-field">
            <label className="uav-field__label" htmlFor="kn-question">{t("knowledge.try.question")}</label>
            <textarea id="kn-question" name="question" className="uav-input kn-area" dir="auto" required maxLength={500} placeholder={t("knowledge.try.example")} />
          </div>
          <Wrong error={wrong} />
          <div className="ks-row">
            <Button kind="primary" type="submit" icon="chat" disabled={busy}>{busy ? t("kit.loading") : t("knowledge.try.ask")}</Button>
          </div>
        </form>
      </Card>
      {answer && (
        <section className="ks-card kn-answer" aria-live="polite" aria-labelledby="kn-answer">
          <div className="kn-set__top">
            <h2 id="kn-answer">{t("knowledge.try.says")}</h2>
            {answer.sources[0] !== "SymPy" && <Pill kind={answer.sure ? "good" : "warning"}>{answer.sure ? t("knowledge.try.sure") : t(`knowledge.try.kind.${answer.kind.replaceAll(" ", "_")}`)}</Pill>}
          </div>
          {answer.sentences.length ? (
            <blockquote className="kn-quote" dir="auto">{answer.sentences.map((s, i) => <p key={i}>{s}</p>)}</blockquote>
          ) : (
            <p className="kn-muted">{t("knowledge.try.silent")}</p>
          )}
          {answer.side_note && <p className="kn-board" dir="ltr">{answer.side_note}</p>}
          {answer.sources.length > 0 && (
            <div className="kn-sources">
              <b>{t("knowledge.try.from")}</b>
              <ul>
                {answer.sources[0] === "SymPy" ? (
                  <li>{t("knowledge.try.sympy")}</li>
                ) : (
                  [...new Map(answer.passages.map((p) => [`${p.book}|${p.page}`, p])).values()].map((p) => (
                    <li key={`${p.book}|${p.page}`}>
                      <bdi>{p.book}</bdi>{t("knowledge.try.comma")}{t("knowledge.try.page_n", { page: p.page })}
                    </li>
                  ))
                )}
              </ul>
            </div>
          )}
          {!answer.sure && answer.sets > 0 && answer.kind === "about the lesson" && <Notice title={t("knowledge.try.to_teacher")} />}
          {answer.passages.length > 0 && (
            <details className="kn-details">
              <summary>{t("knowledge.try.passages", { n: answer.passages.length })}</summary>
              <ul className="kn-list">
                {answer.passages.map((p, i) => (
                  <li key={i} className="kn-passage">
                    <div>
                      <b dir="auto">{t("knowledge.try.place", { book: p.book, page: p.page, paragraph: p.paragraph })}</b>
                      <p dir="auto">{p.text}</p>
                    </div>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </section>
      )}
    </div>
  );
}

function Proposals({ changed }: { changed: () => void }) {
  const { t, date } = useTexts();
  const { data, error, again } = useCall<Proposal[]>("/knowledge/admin/proposals");
  const [refusing, setRefusing] = useState<Proposal>();
  const [wrong, setWrong] = useState<Refused>();
  const done = () => (again(), changed(), setRefusing(undefined), setWrong(undefined));
  if (error) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  return (
    <>
      <Notice title={t("knowledge.proposals.about")} />
      <Wrong error={wrong} />
      <Card title={t("knowledge.proposals.count", { n: data.length })}>
        <Table
          title={t("knowledge.tab.proposals")}
          rows={data}
          rowKey={(p) => p.id}
          columns={[
            { title: t("knowledge.book.title"), cell: (p) => <span className="kn-cell"><b dir="auto">{p.title}</b>{p.note && <span className="kn-muted" dir="auto">{p.note}</span>}</span> },
            { title: t("knowledge.proposals.from"), cell: (p) => <span className="kn-cell"><span>{p.by_name}</span><span className="kn-muted">{p.school}</span></span> },
            { title: t("knowledge.book.kind"), cell: (p) => t(`knowledge.kind.${p.kind}`) },
            { title: t("knowledge.proposals.at"), cell: (p) => date(p.at) },
            { title: t("knowledge.book.state"), cell: (p) => <span className="kn-cell"><Pill kind={STATE_KIND[p.state]}>{t(`knowledge.state.${p.state}`)}</Pill>{p.answer && <span className="kn-muted" dir="auto">{p.answer}</span>}</span> },
            {
              title: t("knowledge.do"),
              cell: (p) =>
                p.state === "proposed" && (
                  <span className="kn-actions">
                    <Button small kind="primary" onClick={() => call("POST", `/knowledge/admin/proposals/${p.id}/accept`).then(() => (done(), go("/knowledge?tab=books")), setWrong)}>{t("knowledge.proposals.accept")}</Button>
                    <Button small kind="ghost" onClick={() => setRefusing(p)}>{t("knowledge.proposals.refuse")}</Button>
                  </span>
                ),
            },
          ]}
        />
      </Card>
      <Dialog open={!!refusing} title={t("knowledge.proposals.refuse_title")} onClose={() => setRefusing(undefined)}>
        <form className="ks-form" onSubmit={(e) => (e.preventDefault(), call("POST", `/knowledge/admin/proposals/${refusing!.id}/refuse`, { answer: new FormData(e.currentTarget).get("answer") }).then(done, setWrong))}>
          <TextInput label={t("knowledge.proposals.why")} name="answer" minLength={2} maxLength={500} hint={t("knowledge.proposals.why_hint")} data-first />
          <Wrong error={wrong} />
          <div className="ks-row">
            <Button kind="danger" type="submit">{t("knowledge.proposals.refuse")}</Button>
            <Button onClick={() => setRefusing(undefined)}>{t("kit.cancel")}</Button>
          </div>
        </form>
      </Dialog>
    </>
  );
}

function History() {
  const { t, date } = useTexts();
  const { data, error, again } = useCall<{ n: number; at: string; what: string; target: string; detail: Record<string, string | number> }[]>("/knowledge/admin/history");
  if (error) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  return (
    <Card title={t("knowledge.history.title")}>
      <p className="kn-muted">{t("knowledge.history.about")}</p>
      <Table
        title={t("knowledge.history.title")}
        rows={data}
        rowKey={(l) => String(l.n)}
        columns={[
          { title: t("knowledge.history.when"), cell: (l) => date(l.at, { dateStyle: "medium", timeStyle: "short" }) },
          { title: t("knowledge.history.what"), cell: (l) => t(`knowledge.did.${l.what.replace("knowledge.", "")}`) },
          { title: t("knowledge.history.about_what"), cell: (l) => <span dir="auto">{[l.detail.title, l.detail.name, l.detail.set, l.detail.book, l.what.endsWith("attached") || l.what.endsWith("taken_away") ? l.target : ""].filter(Boolean).join(" · ")}{l.detail.version ? ` v${l.detail.version}` : ""}</span> },
          { title: t("knowledge.history.who"), cell: (l) => String(l.detail.by ?? "") },
        ]}
      />
    </Card>
  );
}

/** A teacher hands in own material as a proposal, and sees which sets the avatar of the school knows. Deciding is the knowledge admin's alone. */
function Material({ me }: { me: Me }) {
  const { t, date, language } = useTexts();
  const teacher = me.roles.includes("teacher");
  const { data: mine, again } = useCall<Proposal[]>(teacher ? "/knowledge/proposals" : "");
  const { data: known, error } = useCall<{ name: string; avatar: string; sets: { name: string; version: number; subject: string; grade: number; language: string; books: string[] | null }[] }[]>("/knowledge/known");
  const [file, setFile] = useState<File>();
  const [share, setShare] = useState<number>();
  const [wrong, setWrong] = useState<Refused>();
  const [sent, setSent] = useState(false);
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!file) return;
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    setShare(0);
    send("/knowledge/proposals", { ...f, name: file.name }, file, setShare).then(
      () => (setShare(undefined), setFile(undefined), setSent(true), (e.target as HTMLFormElement).reset(), again()),
      (no: Refused) => (setShare(undefined), setWrong(no)),
    );
  };
  return (
    <>
      <PageHead title={t("knowledge.material.title")} text={t("knowledge.material.about")} />
      <Card title={t("knowledge.material.known")}>
        <Wrong error={error} />
        {!known && !error && <Busy />}
        {known && !known.length && <Empty />}
        {known?.map((a) => (
          <div key={a.avatar} className="kn-known">
            <b><bdi>{a.name}</bdi> <span className="kn-muted">· {t("knowledge.ai")}</span></b>
            {a.sets.length ? (
              <ul className="kn-list">
                {a.sets.map((s) => (
                  <li key={`${s.name}${s.version}`}>
                    <div>
                      <b dir="auto">{s.name}</b> <Pill>{`v${s.version}`}</Pill>
                      <p className="kn-muted">{t("knowledge.set.line", { subject: subjectName(t, s.subject), grade: s.grade, language: t(`knowledge.lang.${s.language}`) })}</p>
                      <p className="kn-muted" dir="auto">{(s.books ?? []).join(", ")}</p>
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <Notice kind="warning" title={t("knowledge.avatars.nothing")} />
            )}
          </div>
        ))}
      </Card>
      {teacher && (
        <Card title={t("knowledge.material.propose")}>
          <p className="kn-muted">{t("knowledge.material.propose_about")}</p>
          {sent && <Notice kind="good" title={t("knowledge.material.sent")} />}
          <form className="ks-form kn-upload" onSubmit={submit}>
            <label className="kn-drop" onDragOver={(e) => e.preventDefault()} onDrop={(e) => (e.preventDefault(), setFile(e.dataTransfer.files[0]), setSent(false))}>
              <Icon name="upload" size={28} />
              <b>{file ? file.name : t("knowledge.upload.drop")}</b>
              <span className="kn-muted">{t("knowledge.upload.kinds")}</span>
              <span className="kn-choose">{t("knowledge.upload.choose")}</span>
              <input type="file" className="ks-hidden" accept=".pdf,.docx,.pptx,.epub,.imscc,.zip,.txt,.png,.jpg,.jpeg,.webp,.gif" onChange={(e) => (setFile(e.target.files?.[0]), setSent(false))} />
            </label>
            <TextInput label={t("knowledge.book.title")} name="title" maxLength={200} />
            <div className="kn-three">
              <TextInput label={t("knowledge.book.subject")} name="subject" defaultValue="maths" maxLength={40} />
              <TextInput label={t("knowledge.book.grade")} name="grade" type="number" min={0} max={13} defaultValue={8} optional />
              <Select label={t("knowledge.book.language")} name="language" defaultValue={LANGS.includes(language) ? language : "en"} options={LANGS.map((l) => ({ value: l, label: t(`knowledge.lang.${l}`) }))} />
            </div>
            <TextInput label={t("knowledge.material.note")} name="note" maxLength={1000} optional hint={t("knowledge.material.note_hint")} />
            {share !== undefined && <Bar share={share} label={t("knowledge.upload.sending", { n: Math.round(share * 100) })} />}
            <Wrong error={wrong} />
            <div className="ks-row">
              <Button kind="primary" type="submit" icon="upload" disabled={!file || share !== undefined}>{t("knowledge.material.send")}</Button>
            </div>
          </form>
        </Card>
      )}
      {teacher && mine && (
        <Card title={t("knowledge.material.mine", { n: mine.length })}>
          <Table
            title={t("knowledge.material.mine", { n: mine.length })}
            rows={mine}
            rowKey={(p) => p.id}
            columns={[
              { title: t("knowledge.book.title"), cell: (p) => <b dir="auto">{p.title}</b> },
              { title: t("knowledge.proposals.at"), cell: (p) => date(p.at) },
              { title: t("knowledge.book.state"), cell: (p) => <span className="kn-cell"><Pill kind={STATE_KIND[p.state]}>{t(`knowledge.state.${p.state}`)}</Pill>{p.answer && <span className="kn-muted" dir="auto">{p.answer}</span>}</span> },
            ]}
          />
        </Card>
      )}
    </>
  );
}

export const pages: Page[] = [
  { path: "/knowledge", title: "knowledge.title", roles: ["platform_admin"], menu: { order: 40, icon: "shield" }, view: Admin },
  { path: "/knowledge/material", title: "knowledge.material.title", roles: ["teacher", "school_admin"], menu: { order: 41, icon: "upload" }, view: Material },
];
