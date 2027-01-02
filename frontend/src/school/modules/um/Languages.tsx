import { useEffect, useRef, useState, type FormEvent } from "react";
import { call, standIn, useCall } from "../../kit/api";
import type { IcName } from "../../kit/icons";
import { Offered } from "../../kit/offers";
import { Badge, Btn, Cards, Fold, Ic, Line, Lines, Link, Note, OneFold, Page, Quiet, Say, Sheet, Stage, Tile } from "../../kit/simple";
import { comma, useTexts } from "../../kit/texts";
import { Busy, Select, TextInput, Wrong } from "../../kit/ui";
import { Small, useDo, useNames } from "./bits";

interface Known { code: string; name: string; state: "works" | "first_version"; texts: number }
interface Coming { code: string; name: string; reader: string; reader_email: string; asked_at: string }
interface Use { use: { code: string; schools: string[]; lessons: number }[]; coming: Coming[] }
interface Teacher { name: string; voice: { id: string; name: string; file: string } | null }
/** The same sentence on every board, in the language it is about. */
const BOARD: Record<string, string[]> = { en: ["Both sides", "weigh the same"], he: ["שני הצדדים", "שוקלים אותו דבר"], ar: ["الطرفان", "متساويان في الوزن"] };
const MORE = ["am", "cs", "da", "de", "el", "es", "fi", "fr", "hi", "hu", "it", "ja", "ko", "nl", "nb", "pl", "pt", "ro", "ru", "sv", "tr", "uk", "ur", "zh"];

/** Canvas "UmLangs": each language with the AI teacher at a board in it, how far it is, and its voices. */
export function Languages() {
  const { t } = useTexts(), { tongue } = useNames(), known = useCall<Known[]>("/languages/known"), mine = useCall<Use>("/um/languages"), teacher = useCall<Teacher>("/home/teacher");
  const [open, setOpen] = useState<Known>(), [add, setAdd] = useState(false), [leave, setLeave] = useState<Coming>(), wrong = known.error ?? mine.error;
  if (wrong && !(known.data && mine.data)) return <Wrong error={wrong} again={() => (known.again(), mine.again())} />;
  if (!known.data || !mine.data) return <Busy />;
  const voices = (code: string) => (code === "en" && teacher.data?.voice ? [{ ...teacher.data.voice, of: teacher.data.name }] : []); // his voice is trained in English only (docs/avatar-trainer/MODELS.md)
  const of = (code: string): [IcName, string][] => { const u = mine.data!.use.find((x) => x.code === code); return [["book", t("um.l.lessons_n", { n: u?.lessons ?? 0 })], ["school", t("um.p.schools", { n: u?.schools.length ?? 0 })]]; };
  return (
    <Page title={t("um.langs")} act={<Btn kind="primary" icon="plus" onClick={() => setAdd(true)}>{t("um.l.add")}</Btn>}>
      <Cards n={3} grow>
        {known.data.map((l) => (
          <Tile key={l.code} none>
            <span className="um-pic"><Stage fill pose="explains" lines={[...(BOARD[l.code] ?? [l.name]), { gold: "3x + 5 = 20" }]} size={1.6} x={48} y={13} /></span>
            <div className="um-lang">
              <span className="um-lang__name"><b id={`lang-${l.code}`} lang={l.code} dir="auto">{l.name}</b>{tongue(l.code) !== l.name && <span>{tongue(l.code)}</span>}<Say kind={l.state === "works" ? "good" : "wait"}>{t(`um.l.${l.state}`)}</Say></span>
              {of(l.code).map(([icon, text]) => <span key={icon} className="um-lang__fact"><Ic name={icon} />{text}</span>)}
              <Btn kind="soft" wide icon="sound" id={`voice-${l.code}`} aria-labelledby={`voice-${l.code} lang-${l.code}`} onClick={() => setOpen(l)}>{voices(l.code).length ? t("um.l.voices", { n: voices(l.code).length }) : t("um.l.no_voice")}</Btn>
            </div>
          </Tile>
        ))}
      </Cards>
      {mine.data.coming.map((c) => <Small key={c.code} icon="globe" name={t("um.l.coming", { language: tongue(c.code) })} sub={t("um.l.coming_sub", { reader: c.reader })} onClick={() => setLeave(c)} />)}
      {open && <One language={open} voices={voices(open.code)} use={mine.data.use.find((u) => u.code === open.code)} onClose={() => setOpen(undefined)} />}
      {add && <Add there={[...known.data.map((l) => l.code), ...mine.data.coming.map((c) => c.code)]} onClose={() => setAdd(false)} saved={() => (setAdd(false), mine.again())} />}
      {leave && <Begun language={leave} onClose={() => setLeave(undefined)} gone={() => (setLeave(undefined), mine.again())} />}
    </Page>
  );
}

function One({ language: l, voices, use, onClose }: { language: Known; voices: { id: string; name: string; file: string; of: string }[]; use?: Use["use"][number]; onClose: () => void }) {
  const { t, language } = useTexts(), n = new Intl.NumberFormat(language);
  return (
    <Sheet title={l.name} sub={t(`um.l.${l.state}`)} lead={<Badge icon="globe" size={52} />} onClose={onClose} foot={<Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>}>
      {l.state === "first_version" && <Note kind="warn" title={t("um.l.unread")} />}
      <Lines label={t("um.l.voice")}>
        {voices.map((v) => <Line key={v.id} icon="sound" name={t("um.l.voice_of", { name: v.of })} sub={t("um.l.ai_voice")} right={<Listen file={v.file} />} />)}
        {!voices.length && <Line icon="sound" name={t("um.l.no_voice")} sub={t("um.l.no_voice_sub")} />}
      </Lines>
      <Offered name="languages.State" code={l.code} />
      <OneFold>
        <Lines>
          <Fold icon="book" label={t("um.l.lessons")} value={n.format(use?.lessons ?? 0)} />
          <Fold icon="school" label={t("um.l.schools")} value={use?.schools.length ? use.schools.join(comma()) : t("um.l.no_school")} />
          <Fold icon="text" label={t("um.l.texts")} value={n.format(l.texts)}><Link href="/languages">{t("um.l.words")}</Link><Offered name="languages.ForTranslator" code={l.code} /></Fold>
        </Lines>
      </OneFold>
    </Sheet>
  );
}
/** Plays a sound of the AI teacher from the private folder of this PC. */
function Listen({ file }: { file: string }) {
  const { t } = useTexts(), sound = useRef<HTMLAudioElement>(null), [plays, setPlays] = useState(false), { busy, run } = useDo();
  useEffect(() => () => { sound.current?.pause(); if (sound.current) URL.revokeObjectURL(sound.current.src); }, []);
  const press = () => {
    if (plays) return sound.current?.pause();
    void run(async () => {
      if (!sound.current) {
        const answer = await fetch(`/school-api/home/teacher/file?path=${encodeURIComponent(file)}`, { credentials: "same-origin", headers: standIn.get() ? { "X-Stand-In": standIn.get() } : {} });
        if (!answer.ok) return;
        sound.current = Object.assign(new Audio(URL.createObjectURL(await answer.blob())), { onplay: () => setPlays(true), onpause: () => setPlays(false), onended: () => setPlays(false) });
      }
      sound.current.currentTime = 0;
      await sound.current.play();
    });
  };
  return <Btn kind="soft" small icon={plays ? "stop" : "play"} busy={busy} onClick={press}>{t(plays ? "um.l.stop" : "um.l.listen")}</Btn>;
}

function Add({ there, onClose, saved }: { there: string[]; onClose: () => void; saved: () => void }) {
  const { t } = useTexts(), { tongue } = useNames(), { busy, no, run } = useDo(), [code, setCode] = useState(""), [reader, setReader] = useState(""), [email, setEmail] = useState("");
  const save = (e: FormEvent) => (e.preventDefault(), void run(() => call("POST", "/um/languages", { code, name: tongue(code), reader, reader_email: email }), t("um.l.begun", { language: tongue(code) })).then((ok) => ok && saved()));
  return (
    <Sheet title={t("um.l.add")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" type="submit" form="um-lang" busy={busy} disabled={!code}>{t("um.l.note")}</Btn></>}>
      {no && <Wrong error={no} />}
      <form id="um-lang" className="um-form" onSubmit={save}>
        <Select label={t("um.l.which")} value={code} data-first onChange={(e) => setCode(e.target.value)} options={[{ value: "", label: t("um.f.choose") }, ...MORE.filter((c) => !there.includes(c)).map((c) => ({ value: c, label: tongue(c) })).sort((a, b) => a.label.localeCompare(b.label))]} />
        <TextInput label={t("um.l.reader")} value={reader} maxLength={80} autoComplete="off" hint={t("um.l.reader_hint")} onChange={(e) => setReader(e.target.value)} />
        <TextInput label={t("um.f.email")} type="email" value={email} maxLength={120} autoComplete="off" onChange={(e) => setEmail(e.target.value)} />
      </form>
      <Note icon="info" kind="info" title={t("um.l.how")} />
    </Sheet>
  );
}
function Begun({ language: c, onClose, gone }: { language: Coming; onClose: () => void; gone: () => void }) {
  const { t, date } = useTexts(), { tongue } = useNames(), { busy, no, run } = useDo();
  return (
    <Sheet title={t("um.l.coming", { language: tongue(c.code) })} lead={<Badge icon="globe" size={52} />} onClose={onClose} busy={busy}
      foot={<><Btn kind="warn" busy={busy} onClick={() => void run(() => call("DELETE", `/um/languages/${c.code}`), t("um.l.left")).then((ok) => ok && gone())}>{t("um.l.leave")}</Btn><Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn></>}>
      {no && <Wrong error={no} />}
      <Lines><Line icon="users" name={c.reader} sub={c.reader_email} right={<Btn kind="soft" small icon="pen" href={`mailto:${c.reader_email}`}>{t("um.s.write")}</Btn>} /><Line icon="clock" name={t("um.l.since", { day: date(c.asked_at, { day: "numeric", month: "long" }) })} /></Lines>
      <Quiet>{t("um.l.how")}</Quiet>
    </Sheet>
  );
}
