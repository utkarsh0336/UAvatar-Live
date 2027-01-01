import { useState, type FormEvent, type ReactNode } from "react";
import { call, upload, useCall, type Refused } from "../../kit/api";
import { Ask, Badge, Btn, Chips, Face, Fold, Ic, Line, Lines, Note, OneFold, OnOff, Quiet, Say, Sheet, Switch, useCompact } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, Check, FileDrop, Select, TextInput, Wrong, tell } from "../../kit/ui";
import { AvatarFace, FirstPage, LANGUAGES, Sign, openFile, useDo, useFor, useLanguageName, usePlace, useSubject, type Choices, type Detail, type Folder, type Lang, type Mod, type Thing } from "./parts";

export type Win =
  | { is: "new" | "folder" | "link" | "wait" }
  | { is: "upload"; files: File[]; to?: { id: string; name: string } }
  | { is: "file" | "more" | "rename" | "move" | "gone" | "for"; of: Thing };
/** What every window gets: the module, where something new goes, and what happens afterwards. */
export interface Around {
  mod: Mod;
  choices: Choices;
  to: { id: string; name: string };
  inherited: Pick<Folder, "subject" | "grade" | "language">;
  open: (win?: Win) => void;
  changed: () => void;
}

const Form = ({ id, onSubmit, children }: { id: string; onSubmit: () => void; children: ReactNode }) => <form id={id} className="lib-form" onSubmit={(e: FormEvent) => (e.preventDefault(), onSubmit())}>{children}</form>;

function ForWhom({ choices, value, set }: { choices: Choices; value: { subject: string; grade: number | null }; set: (v: { subject: string; grade: number | null }) => void }) {
  const { t } = useTexts(), subject = useSubject(choices);
  return (
    <>
      <Select label={t("library.subject")} value={value.subject} onChange={(e) => set({ ...value, subject: e.target.value })} options={[{ value: "", label: t("library.choose") }, ...choices.subjects.map((s) => ({ value: s.code, label: subject(s.code) }))]} />
      <Select label={t("library.class")} value={value.grade === null ? "" : String(value.grade)} onChange={(e) => set({ ...value, grade: e.target.value ? Number(e.target.value) : null })}
        options={[{ value: "", label: t("library.choose") }, ...choices.grades.map((g) => ({ value: String(g), label: t("library.grade", { grade: g }) }))]} />
    </>
  );
}

// ------------------------------------------------------------------ something new
export function NewWindow({ to, open }: Around) {
  const { t } = useTexts();
  return (
    <Sheet title={t("library.new")} width={480} onClose={() => open()}>
      <Lines label={t("library.new")}>
        <Line lead={<Badge icon="upload" />} name={t("library.upload")} sub={t("library.upload_sub")} onClick={() => open({ is: "upload", files: [] })} />
        <Line lead={<Badge icon="newfolder" />} name={t("library.new_folder")} sub={t("library.in", { name: to.name })} onClick={() => open({ is: "folder" })} />
        <Line lead={<Badge icon="globe" />} name={t("library.new_link")} sub={t("library.new_link_sub")} onClick={() => open({ is: "link" })} />
      </Lines>
    </Sheet>
  );
}

export function FolderWindow({ to, inherited, choices, open, changed }: Around) {
  const { t } = useTexts(), { wrong, run } = useDo(), [name, setName] = useState(""), [what, setWhat] = useState<{ subject: string; grade: number | null }>({ subject: "", grade: null });
  const make = () => run(() => call("POST", "/library/folders", { name, at: to.id, ...what })).then((ok) => ok && (tell(t("library.done.folder", { name: name.trim() })), changed(), open()));
  return (
    <Sheet title={t("library.new_folder")} sub={t("library.in", { name: to.name })} width={480} onClose={() => open()} foot={<><Btn onClick={() => open()}>{t("kit.cancel")}</Btn><Btn kind="primary" onClick={make}>{t("library.make_folder")}</Btn></>}>
      <Form id="lib-folder" onSubmit={make}>
        <TextInput label={t("library.name")} value={name} maxLength={120} onChange={(e) => setName(e.target.value)} data-first />
        {!inherited.subject && <div className="lib-three"><ForWhom choices={choices} value={what} set={setWhat} /></div>}
        <Wrong error={wrong} />
      </Form>
    </Sheet>
  );
}

export function LinkWindow({ to, open, changed }: Around) {
  const { t } = useTexts(), { wrong, run } = useDo(), [url, setUrl] = useState("");
  const keep = () => run(() => call("POST", "/library/links", { url, at: to.id })).then((ok) => ok && (changed(), open()));
  return (
    <Sheet title={t("library.new_link")} sub={t("library.in", { name: to.name })} width={520} onClose={() => open()} foot={<><Btn onClick={() => open()}>{t("kit.cancel")}</Btn><Btn kind="primary" onClick={keep}>{t("library.keep_link")}</Btn></>}>
      <Form id="lib-link" onSubmit={keep}>
        <TextInput label={t("library.address")} value={url} maxLength={500} dir="ltr" inputMode="url" placeholder="openmaths.example/fractions" onChange={(e) => setUrl(e.target.value)} data-first />
        <Quiet>{t("library.link_only")}</Quiet>
        <Wrong error={wrong} />
      </Form>
    </Sheet>
  );
}

/** Who allows the use: only UAvatar is asked, for every document that an AI teacher gets. */
interface Allowed {
  licence: string;
  allowed_by: string;
  sure: boolean;
}
const NOT_YET: Allowed = { licence: "", allowed_by: "", sure: false };
const whole = (a: Allowed) => a.licence.trim().length > 1 && a.allowed_by.trim().length > 1 && a.sure;
function WhoAllows({ value, set }: { value: Allowed; set: (v: Allowed) => void }) {
  const { t } = useTexts();
  return (
    <>
      <TextInput label={t("library.licence")} hint={t("library.licence_hint")} value={value.licence} maxLength={200} onChange={(e) => set({ ...value, licence: e.target.value })} />
      <TextInput label={t("library.allowed_by")} value={value.allowed_by} maxLength={200} onChange={(e) => set({ ...value, allowed_by: e.target.value })} />
      <Check label={t("library.sure")} checked={value.sure} onChange={(e) => set({ ...value, sure: e.target.checked })} />
    </>
  );
}
/** Who says yes before an AI teacher uses it, in the words of the person who asks. */
const useYesBy = ({ yes_by }: Choices) => {
  const { t } = useTexts();
  return t(`library.yes_by.${yes_by.join("_") || "nobody"}`);
};

const KINDS = [".pdf", ".docx", ".pptx", ".epub", ".imscc", ".zip", ".txt", ".png", ".jpg", ".jpeg", ".webp"];
interface Way {
  file: File;
  about: string;
  share: number;
  wrong?: Refused;
  done?: boolean;
}
export function UploadWindow({ win, ...a }: Around & { win: Extract<Win, { is: "upload" }> }) {
  const { t, language } = useTexts(), { mod, choices, inherited } = a, to = win.to ?? a.to, yes = useYesBy(choices), langName = useLanguageName();
  const start = (files: File[]): Way[] => files.map((file) => ({ file, about: "", share: 0 }));
  const [ways, setWays] = useState<Way[]>(start(win.files)), [busy, setBusy] = useState(false);
  const [what, setWhat] = useState({ subject: win.to ? "" : inherited.subject, grade: win.to ? null : inherited.grade }), [lang, setLang] = useState<string>((!win.to && inherited.language) || language);
  const [avatar, setAvatar] = useState(choices.avatars[0]?.avatar ?? ""), [give, setGive] = useState(mod !== "um" && choices.avatars.length > 0), [allowed, setAllowed] = useState(NOT_YET);
  const put = (i: number, w: Partial<Way>) => setWays((all) => all.map((x, n) => (n === i ? { ...x, ...w } : x)));
  const missing = give && (!what.subject && !win.to || what.grade === null && !win.to) ? "library.miss.class" : give && mod === "um" && !whole(allowed) ? "library.miss.licence" : "";
  const name = choices.avatars.find((x) => x.avatar === avatar)?.name ?? "";
  const send = async () => {
    setBusy(true);
    let good = 0, bad = 0;
    for (const [i, w] of ways.entries()) {
      if (w.done) continue;
      try {
        const made = await upload<Detail>("/library/files", [w.file], { name: "file", progress: (share) => put(i, { share, wrong: undefined }), fields: { at: to.id, subject: what.subject, language: lang, about: w.about, ...(what.grade !== null && { grade: String(what.grade) }) } });
        put(i, { share: 1, done: true });
        good += 1;
        if (give && (w.about.trim() || !w.file.type.startsWith("image/"))) await call("POST", `/library/items/${made.id}/avatars`, { avatar, ...(mod === "um" && allowed) });
      } catch (e) {
        bad += 1;
        put(i, { wrong: e as Refused });
      }
    }
    setBusy(false);
    a.changed();
    if (good) tell(t("library.done.upload", { n: good, name: to.name }));
    if (!bad) a.open();
  };
  return (
    <Sheet title={t("library.upload")} sub={t("library.in", { name: to.name })} busy={busy} onClose={() => a.open()}
      foot={<>{ways.length > 0 && missing && <Quiet>{t(missing)}</Quiet>}<Btn onClick={() => a.open()} disabled={busy}>{ways.some((w) => w.wrong) ? t("kit.close") : t("kit.cancel")}</Btn>{ways.some((w) => !w.done) && <Btn kind="primary" onClick={() => void send()} disabled={busy || !!missing}>{t("library.put_in", { name: to.name })}</Btn>}</>}>
      {!ways.length ? <FileDrop label={t("library.files_label")} hint={t("library.files_hint", { size: choices.most_mb })} accept={KINDS} max={20} maxBytes={choices.most_mb * 1024 * 1024} onFiles={(f) => setWays(start(f))} /> : (
        <>
          <ul className="lib-ups" aria-label={t("library.files_label")}>
            {ways.map((w, i) => {
              const ending = /\.(\w+)$/.exec(w.file.name)?.[1].toLowerCase() ?? "", picture = w.file.type.startsWith("image/");
              return (
                <li key={w.file.name + i}>
                  <Sign size={44} of={{ kind: "file", subject: "", name: w.file.name, format: picture ? "picture" : ({ pdf: "pdf", docx: "word", pptx: "powerpoint" }[ending] ?? "text") }} />
                  <span><b dir="auto">{w.file.name}</b>{(busy || w.done) && <span className="lib-ups__bar" aria-hidden="true"><span style={{ width: `${Math.round(w.share * 100)}%` }} /></span>}</span>
                  <span className="lib-ups__n" role="status">{w.done ? t("library.there") : w.share ? new Intl.NumberFormat(language, { style: "percent" }).format(w.share) : ""}</span>
                  {picture && !w.done && <TextInput label={t("library.about")} hint={t("library.about_hint")} optional value={w.about} maxLength={1000} onChange={(e) => put(i, { about: e.target.value })} />}
                  {w.wrong && <Wrong error={w.wrong} />}
                </li>
              );
            })}
          </ul>
          <div className="lib-three">
            {!win.to && <ForWhom choices={choices} value={what} set={setWhat} />}
            <Select label={t("library.language")} value={lang} onChange={(e) => setLang(e.target.value)} options={LANGUAGES.map((l) => ({ value: l, label: langName(l) }))} />
          </div>
          {name && <Lines><OnOff icon="sparkle" name={t("library.teaches", { name })} sub={yes} on={give} set={setGive} disabled={busy} /></Lines>}
          {give && choices.avatars.length > 1 && <Chips label={t("library.which_teacher")} value={avatar} set={setAvatar} options={choices.avatars.slice(0, 8).map((x) => ({ value: x.avatar, label: x.name }))} />}
          {give && mod === "um" && <WhoAllows value={allowed} set={setAllowed} />}
          {mod === "te" && !give && <Quiet>{t("library.office_sees")}</Quiet>}
        </>
      )}
    </Sheet>
  );
}

// ------------------------------------------------------------------ one file
export function FileWindow({ of, ...a }: Around & { of: Thing }) {
  const { t, date } = useTexts(), small = useCompact(), langName = useLanguageName(), forWhom = useFor(a.choices), subject = useSubject(a.choices), { wrong, run } = useDo();
  const { data, error, again } = useCall<Detail>(`/library/items/${of.id}`), [all, setAll] = useState(false), [allow, setAllow] = useState<{ avatar: string; name: string }>(), [stop, setStop] = useState<{ avatar: string; name: string }>();
  const done = (ok: boolean) => ok && (again(), a.changed());
  const save = (what: Partial<Pick<Detail, "subject" | "grade" | "language" | "about">>) => run(() => call("PATCH", `/library/items/${of.id}`, what)).then(done);
  const teach = (x: { avatar: string; name: string }, more: Partial<Allowed> = {}) => run(() => call("POST", `/library/items/${of.id}/avatars`, { avatar: x.avatar, ...more })).then((ok) => (done(ok), ok));
  const take = (x: { avatar: string }) => run(() => call("DELETE", `/library/items/${of.id}/avatars/${x.avatar}`)).then(done);
  if (!data) return <Sheet title={of.name} width={760} onClose={() => a.open()}>{error ? <Wrong error={error} again={again} /> : <Busy />}</Sheet>;
  if (allow) return <AllowWindow name={allow.name} file={data} onClose={() => setAllow(undefined)} wrong={wrong} yes={(how) => teach(allow, how).then((ok) => ok && setAllow(undefined))} />;
  const x = data, link = x.kind === "link", may = x.mine && !x.binned_at, office = a.mod === "sm" && x.whose !== "uavatar", used = x.given.filter((g) => g.state !== "no" && g.state !== "off");
  const rows = [...x.given, ...a.choices.avatars.filter((c) => !x.given.some((g) => g.avatar === c.avatar)).map((c) => ({ ...c, state: "", reason: "", answer: "" }))];
  const flip = (g: { avatar: string; name: string }, on: boolean) => void (on ? (a.mod === "um" ? setAllow(g) : teach(g)) : a.mod === "um" ? take(g) : setStop(g));
  const sent = x.given.find((g) => g.state === "no");
  return (
    <Sheet title={x.name} sub={[x.by_name, x.made_at && date(x.made_at, { day: "numeric", month: "short" })].filter(Boolean).join(", ")} lead={small || link ? <Sign of={x} size={46} /> : undefined} width={link ? 560 : 760} onClose={() => a.open()}
      foot={<>{may && <><Btn kind="ghost" icon="pen" onClick={() => a.open({ is: "rename", of: x })}>{t("library.rename")}</Btn><Btn kind="ghost" icon="move" onClick={() => a.open({ is: "move", of: x })}>{t("library.move")}</Btn><Btn kind="ghost" icon="bin" onClick={() => a.open({ is: "gone", of: x })}>{t("library.place.bin")}</Btn></>}<span className="lib-space" />{!small && <Btn kind="primary" onClick={() => a.open()}>{t("kit.close")}</Btn>}</>}>
      <div className={link ? undefined : "lib-halves"}>
        {!small && !link && <FirstPage of={x} path={`/library/items/${x.id}/file`}><Opens of={x} path={`/library/items/${x.id}/file`} run={run} /></FirstPage>}
        <div>
          <Wrong error={wrong} />
          {!x.shared && may && <Note icon="eye" title={t("library.no_school_sees")} act={<Btn kind="primary" small onClick={() => run(() => call("PATCH", `/library/items/${x.id}`, { at: "top" })).then((ok) => (done(ok), ok && tell(t("library.done.shared"))))}>{t("library.share")}</Btn>} />}
          {sent && <Note kind="bad" title={t("library.is.no")}>{[sent.reason && t(`library.why.${sent.reason}`), sent.answer].filter(Boolean).join(" ")}</Note>}
          {link ? <Note kind="info" title={t("library.link_only")} act={<a className="uav-btn uav-btn--secondary ks-btn--small" href={x.url} target="_blank" rel="noopener noreferrer"><Ic name="out" size={18} />{t("library.open")}</a>}><bdi dir="ltr">{x.url}</bdi></Note> : (
            <OneFold>
              <Lines label={t("library.this_file")}>
                {x.reading === "unreadable" && x.format !== "picture" && <Line icon="alert" name={t("library.no_words")} />}
                {rows.slice(0, all ? 40 : 2).map((g) => (
                  <Line key={g.avatar} lead={<AvatarFace of={g} />} name={t("library.teaches", { name: g.name })} sub={g.state && g.state !== "no" && g.state !== "off" ? t(`library.state.${g.state}`) : t("kit.ai_teacher")}
                    right={may || (office && g.state) ? <Switch label={t("library.teaches", { name: g.name })} on={used.some((u) => u.avatar === g.avatar)} set={(on) => flip(g, on)} disabled={!may && !used.some((u) => u.avatar === g.avatar)} /> : <Say kind={g.state === "on" ? "acc" : "off"}>{t(g.state === "on" ? "library.yes" : "library.not")}</Say>} />
                ))}
                {!all && rows.length > 2 && <Line icon="plus" name={t("library.more_teachers", { n: rows.length - 2 })} onClick={() => setAll(true)} />}
                <Fold icon="users" label={t("library.for")} value={forWhom(x)}>
                  {may && (used.length ? <Quiet>{t("library.switch_off_first")}</Quiet> : (
                    <>
                      <Chips label={t("library.subject")} value={x.subject} set={(v) => void save({ subject: v })} options={a.choices.subjects.map((s) => ({ value: s.code, label: subject(s.code) }))} />
                      <Chips label={t("library.class")} value={String(x.grade ?? "")} set={(v) => void save({ grade: Number(v) })} options={a.choices.grades.map((g) => ({ value: String(g), label: t("library.grade", { grade: g }) }))} />
                    </>
                  ))}
                </Fold>
                <Fold icon="globe" label={t("library.language")} value={x.language ? langName(x.language) : t("library.not_said")}>
                  {may && !used.length && <Chips label={t("library.language")} value={x.language as Lang} set={(v) => void save({ language: v })} options={LANGUAGES.map((l) => ({ value: l as Lang, label: langName(l) }))} />}
                </Fold>
                {x.format === "picture" ? <About of={x} may={may && !used.length} save={(about) => save({ about })} /> : <Inside of={x} />}
              </Lines>
            </OneFold>
          )}
          {small && !link && <Opens of={x} path={`/library/items/${x.id}/file`} run={run} />}
        </div>
      </div>
      {stop && <Ask title={t("library.stop", { name: stop.name })} yes={t("library.stop_yes")} onClose={() => setStop(undefined)} onYes={() => take(stop).then(() => setStop(undefined))}>{t("library.stop_text")}</Ask>}
    </Sheet>
  );
}
const Opens = ({ of, path, run }: { of: { name: string; format: string }; path: string; run: (what: () => Promise<unknown>) => Promise<boolean> }) => {
  const { t } = useTexts();
  return <Btn small icon={of.format === "word" || of.format === "powerpoint" ? "download" : "out"} onClick={() => run(() => openFile(path, of))}>{t(of.format === "word" || of.format === "powerpoint" ? "library.save" : "library.open")}</Btn>;
};
/** The first words of each page, and which pages have none. */
function Inside({ of }: { of: Pick<Detail, "pages" | "outline" | "empty_pages"> }) {
  const { t, language } = useTexts(), [all, setAll] = useState(false);
  const list = new Intl.ListFormat(language).format(of.empty_pages.slice(0, 10).map(String));
  return (
    <>
      <Fold icon="book" label={t("library.inside")} value={t("library.pages", { n: of.pages })}>
        {of.outline.length > 0 && (
          <>
            <ul className="lib-inside" aria-label={t("library.inside")}>{of.outline.slice(0, all ? 60 : 8).map((o) => <li key={o.page}><span dir="auto">{o.text}</span><span>{t("library.page", { page: o.page })}</span></li>)}</ul>
            {!all && of.outline.length > 8 && <Btn small kind="ghost" onClick={() => setAll(true)}>{t("library.all")}</Btn>}
          </>
        )}
      </Fold>
      {of.empty_pages.length > 0 && of.outline.length > 0 && <Note kind="warn" icon="q" title={t("library.not_all")}>{t("library.empty_pages", { pages: list })}</Note>}
    </>
  );
}
function About({ of, may, save }: { of: Detail; may: boolean; save: (about: string) => void }) {
  const { t } = useTexts(), [words, setWords] = useState(of.about);
  return (
    <Fold icon="image" label={t("library.about")} value={of.about || t("library.about_none")}>
      {may && <><TextInput label={t("library.about")} hint={t("library.about_hint")} value={words} maxLength={1000} onChange={(e) => setWords(e.target.value)} /><Btn small kind="soft" onClick={() => save(words)}>{t("kit.save")}</Btn></>}
    </Fold>
  );
}
function AllowWindow({ name, file, yes, wrong, onClose }: { name: string; file: Detail | Thing; yes: (how: Allowed) => Promise<unknown>; wrong?: Refused; onClose: () => void }) {
  const { t } = useTexts(), was = "licence" in file ? file : undefined, [how, setHow] = useState<Allowed>({ licence: was?.licence ?? "", allowed_by: was?.allowed_by ?? "", sure: false });
  return (
    <Sheet title={t("library.may_use", { name })} sub={file.name} width={520} onClose={onClose} foot={<>{!whole(how) && <Quiet>{t("library.miss.licence")}</Quiet>}<Btn onClick={onClose}>{t("kit.back")}</Btn><Btn kind="primary" icon="check" disabled={!whole(how)} onClick={() => yes(how)}>{t("library.yes_may", { name })}</Btn></>}>
      <Wrong error={wrong} />
      <div className="lib-form"><WhoAllows value={how} set={setHow} /></div>
    </Sheet>
  );
}

// ------------------------------------------------------------------ what can be done with it
export function MoreWindow({ of, ...a }: Around & { of: Thing }) {
  const { t } = useTexts(), forWhom = useFor(a.choices), folder = of.kind === "folder", { wrong, run } = useDo(), [give, setGive] = useState<{ avatar: string; name: string }>(), [ask, setAsk] = useState(false), yes = useYesBy(a.choices);
  const teach = (how: Partial<Allowed> = {}) => give && run(() => call<{ asked: number; left_out: number }>("POST", `/library/items/${of.id}/avatars`, { avatar: give.avatar, ...how }).then((r) => tell(`${t("library.done.given", { n: r.asked })} ${r.left_out ? t("library.done.left_out", { n: r.left_out }) : ""}`)))
    .then((ok) => ok && (a.changed(), a.open()));
  if (of.binned_at) return (
    <Sheet title={of.name} sub={t("library.bin_days", { n: a.choices.bin_days })} lead={<Sign of={of} size={44} />} width={460} onClose={() => a.open()}>
      <Wrong error={wrong} />
      <Lines label={t("library.what_to_do")}>
        <Line icon="undo" name={t("library.put_back")} sub={t("library.put_back_sub")} onClick={() => void run(() => call("POST", `/library/items/${of.id}/back`)).then((ok) => ok && (tell(t("library.done.back", { name: of.name })), a.changed(), a.open()))} />
        <Line icon="bin" name={t("library.for_good")} onClick={() => setAsk(true)} />
      </Lines>
      {ask && <Ask title={t("library.for_good_ask", { name: of.name })} yes={t("library.for_good")} onClose={() => setAsk(false)} onYes={() => run(() => call("DELETE", `/library/items/${of.id}?for_good=true`)).then((ok) => (setAsk(false), ok && (a.changed(), a.open())))}>{t("library.for_good_text")}</Ask>}
    </Sheet>
  );
  if (give && a.mod === "um") return <AllowWindow name={give.name} file={of} wrong={wrong} onClose={() => setGive(undefined)} yes={async (how) => teach(how)} />;
  return (
    <Sheet title={of.name} sub={folder ? t("library.files", { n: of.files }) : forWhom(of)} lead={<Sign of={of} size={44} />} width={460} onClose={() => a.open()}
      foot={give && <><Btn onClick={() => setGive(undefined)}>{t("kit.back")}</Btn><Btn kind="primary" onClick={async () => teach()}>{t("library.ask_yes")}</Btn></>}>
      <Wrong error={wrong} />
      {give ? <Note icon="sparkle" title={t("library.give_folder", { n: of.files, name: give.name })}>{yes}</Note> : (
        <Lines label={t("library.what_to_do")}>
          <Line icon="pen" name={t("library.rename")} onClick={() => a.open({ is: "rename", of })} />
          <Line icon="move" name={t("library.move_long")} onClick={() => a.open({ is: "move", of })} />
          {folder && <Line icon="users" name={t("library.for_long")} sub={forWhom(of)} onClick={() => a.open({ is: "for", of })} />}
          {folder && of.files > 0 && a.choices.avatars.slice(0, 1).map((x) => <Line key={x.avatar} lead={<AvatarFace of={x} size={26} />} name={t("library.teaches_all", { name: x.name })} onClick={() => setGive(x)} />)}
          {!of.shared && <Line icon="eye" name={t("library.share")} onClick={() => void run(() => call("PATCH", `/library/items/${of.id}`, { at: "top" })).then((ok) => ok && (tell(t("library.done.shared")), a.changed(), a.open()))} />}
          <Line icon="bin" name={t("library.to_bin")} sub={t("library.bin_days", { n: a.choices.bin_days })} onClick={() => a.open({ is: "gone", of })} />
        </Lines>
      )}
    </Sheet>
  );
}

export function RenameWindow({ of, open, changed }: Around & { of: Thing }) {
  const { t } = useTexts(), { wrong, run } = useDo(), [name, setName] = useState(of.name);
  const save = () => run(() => call("PATCH", `/library/items/${of.id}`, { name })).then((ok) => ok && (changed(), open()));
  return (
    <Sheet title={t("library.rename")} width={480} onClose={() => open()} foot={<><Btn onClick={() => open()}>{t("kit.cancel")}</Btn><Btn kind="primary" onClick={save}>{t("kit.save")}</Btn></>}>
      <Form id="lib-rename" onSubmit={save}><TextInput label={t("library.name")} value={name} maxLength={120} onChange={(e) => setName(e.target.value)} data-first /><Wrong error={wrong} /></Form>
    </Sheet>
  );
}

/** For which subject and class level a folder is: everything inside takes it, and the folder its colour. */
export function ForWindow({ of, choices, open, changed }: Around & { of: Thing }) {
  const { t } = useTexts(), { wrong, run } = useDo(), [what, setWhat] = useState({ subject: of.subject, grade: of.grade });
  const save = () => run(() => call("PATCH", `/library/items/${of.id}`, what)).then((ok) => ok && (changed(), open()));
  return (
    <Sheet title={t("library.for_long")} sub={of.name} width={480} onClose={() => open()} foot={<><Btn onClick={() => open()}>{t("kit.cancel")}</Btn><Btn kind="primary" onClick={save}>{t("kit.save")}</Btn></>}>
      <div className="lib-three"><ForWhom choices={choices} value={what} set={setWhat} /></div>
      <Wrong error={wrong} />
    </Sheet>
  );
}

interface Spot {
  id: string;
  parent: string | null;
  name: string;
  subject: string;
}
export function MoveWindow({ of, open, changed }: Around & { of: Thing }) {
  const { t } = useTexts(), place = usePlace(), { data, error } = useCall<Spot[]>("/library/tree"), { wrong, run } = useDo(), [to, setTo] = useState("");
  const rows: (Spot & { deep: number })[] = [];
  const down = (parent: string | null, deep: number) => data?.filter((s) => s.parent === parent && s.id !== of.id).forEach((s) => (rows.push({ ...s, deep }), down(s.id, deep + 1)));
  down(null, 0);
  const move = () => run(() => call("PATCH", `/library/items/${of.id}`, { at: to })).then((ok) => ok && (tell(t("library.done.moved", { name: of.name })), changed(), open()));
  return (
    <Sheet title={t("library.move_to")} sub={of.name} width={480} onClose={() => open()} foot={<><Btn onClick={() => open()}>{t("kit.cancel")}</Btn><Btn kind="primary" onClick={move} disabled={!to}>{t("library.move_here")}</Btn></>}>
      <Wrong error={wrong ?? error} />
      {!data ? <Busy /> : (
        <ul className="lib-tree" aria-label={t("library.folders")}>
          {rows.map((s) => <li key={s.id}><button type="button" aria-pressed={s.id === to} style={{ "--deep": s.deep } as never} onClick={() => setTo(s.id)}><Sign of={{ kind: "folder", subject: s.subject, format: "", name: s.name }} size={18} /><span dir="auto">{place(s)}</span>{s.id === to && <Ic name="check" size={22} weight={2.6} />}</button></li>)}
        </ul>
      )}
    </Sheet>
  );
}

export function GoneWindow({ of, choices, open, changed }: Around & { of: Thing }) {
  const { t } = useTexts(), { wrong, run } = useDo(), folder = of.kind === "folder", taught = of.given.some((g) => g.state !== "no" && g.state !== "off");
  return (
    <Sheet title={t("library.bin_ask", { name: of.name })} width={480} onClose={() => open()}
      foot={<><Btn onClick={() => open()} data-first>{t("kit.cancel")}</Btn><Btn kind="primary" onClick={() => run(() => call("DELETE", `/library/items/${of.id}`)).then((ok) => ok && (tell(t("library.done.binned", { name: of.name })), changed(), open()))}>{t("library.to_bin")}</Btn></>}>
      <Wrong error={wrong} />
      <Quiet>{t("library.bin_days", { n: choices.bin_days })} {(folder || taught) && t("library.bin_stops")}</Quiet>
    </Sheet>
  );
}

// ------------------------------------------------------------------ the yes, one document at a time
interface Waits extends Pick<Detail, "name" | "format" | "subject" | "grade" | "language" | "pages" | "begins" | "outline" | "empty_pages" | "about"> {
  id: string;
  school: string;
  avatar: string;
  avatar_name: string;
  asked_name: string;
  asked_at: string;
  office_name: string;
}
const WHY = ["name", "copy", "class", "wrong"] as const;
export function WaitWindow(a: Around) {
  const { t, date } = useTexts(), small = useCompact(), { data, error, again } = useCall<Waits[]>("/library/waiting"), { wrong, run } = useDo(), forWhom = useFor(a.choices), langName = useLanguageName(), um = a.mod === "um";
  const [at, setAt] = useState(0), [no, setNo] = useState(false), [why, setWhy] = useState<(typeof WHY)[number]>(), [words, setWords] = useState(""), [how, setHow] = useState(NOT_YET);
  if (!data) return <Sheet title={t("library.wait_title")} width={760} onClose={() => a.open()}>{error ? <Wrong error={error} again={again} /> : <Busy />}</Sheet>;
  const w = data[at] ?? data[0], fresh = () => (setNo(false), setWhy(undefined), setWords(""), setHow(NOT_YET));
  if (!w) return <Sheet title={t("library.all_done")} width={480} onClose={() => a.open()} foot={<Btn kind="primary" onClick={() => a.open()}>{t("kit.close")}</Btn>}><Note kind="good" title={t("library.nothing_waits")} /></Sheet>;
  const say = (body: object) => run(() => call("POST", `/library/waiting/${w.id}`, body)).then((ok) => ok && (fresh(), again(), a.changed()));
  if (no) return (
    <Sheet title={t("library.why_not")} sub={w.name} onClose={() => setNo(false)} foot={<>{!why && <Quiet>{t("library.why_first")}</Quiet>}<Btn onClick={() => setNo(false)}>{t("kit.back")}</Btn>{why && <Btn kind="primary" onClick={() => say({ yes: false, reason: why, words })}>{t("library.send_back")}</Btn>}</>}>
      <Wrong error={wrong} />
      <Chips label={t("library.why_not")} value={why} set={setWhy} options={WHY.map((k) => ({ value: k, label: t(`library.why.${k}`) }))} />
      <TextInput label={t("library.few_words")} optional value={words} maxLength={400} onChange={(e) => setWords(e.target.value)} />
    </Sheet>
  );
  const path = `/library/waiting/${w.id}/file`;
  return (
    <Sheet title={w.name} sub={data.length > 1 ? t("library.wait_n", { n: data.length }) : t("library.wait_last")} width={760} onClose={() => a.open()}
      foot={<>{data.length > 1 && <Btn kind="ghost" onClick={() => (fresh(), setAt((at + 1) % data.length))}>{t("library.later")}</Btn>}<span className="lib-space" />{um && !whole(how) && <Quiet>{t("library.miss.licence")}</Quiet>}<Btn onClick={() => setNo(true)}>{t("library.no")}</Btn><Btn kind="primary" icon="check" disabled={um && !whole(how)} onClick={() => say({ yes: true, ...(um && how) })}>{t("library.yes_may", { name: w.avatar_name })}</Btn></>}>
      <Wrong error={wrong} />
      <div className="lib-halves">
        {!small && <FirstPage of={w} path={path}><Opens of={w} path={path} run={run} /></FirstPage>}
        <div>
          <OneFold>
            <Lines label={t("library.this_file")}>
              <Line lead={<Face name={w.asked_name} size={40} />} name={t("library.from", { name: w.asked_name })} sub={[w.school, date(w.asked_at, { day: "numeric", month: "long" })].filter(Boolean).join(", ")} />
              {w.office_name && w.office_name !== w.asked_name && <Line icon="ok" name={t("library.office_yes", { name: w.office_name })} />}
              <Line icon="users" name={forWhom(w)} sub={langName(w.language || "en")} />
              {small && <Fold icon="eye" label={t("library.first_page")} value={t("library.look_at_it")}><FirstPage of={w} path={path}><Opens of={w} path={path} run={run} /></FirstPage></Fold>}
              <Inside of={w} />
            </Lines>
          </OneFold>
          {um ? <WhoAllows value={how} set={setHow} /> : <Quiet>{t("library.then_uavatar")}</Quiet>}
        </div>
      </div>
    </Sheet>
  );
}
