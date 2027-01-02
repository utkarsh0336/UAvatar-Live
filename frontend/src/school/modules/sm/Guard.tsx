import { useEffect, useRef, useState } from "react";
import { call, useCall } from "../../kit/api";
import { Btn, Fold, Many, Note, Quiet, Sheet } from "../../kit/simple";
import { comma, useTexts } from "../../kit/texts";
import { LANGUAGES } from "../../kit/texts-core";
import { TextInput, Wrong, tell } from "../../kit/ui";
import { useDo, type Subject } from "./office";

interface Limits { subjects: string[]; grades: number[]; languages: string[]; not_topics: string[] }
interface Tried { ok: boolean; say: string; why: string }

/** What this AI teacher may teach in this school (module 3, 3.8): subjects, grades, languages and topics that are not for it. Nothing chosen: no limit. */
export function Guard({ id, name, grades }: { id: string; name: string; grades: number[] }) {
  const { t, language } = useTexts(), path = `/masters/avatars/${id}/guard`, { data, again } = useCall<Limits>(path), subjects = useCall<Subject[]>("/masters/subjects");
  const [draft, setDraft] = useState<Limits & { topics: string }>(), [text, setText] = useState(""), [tried, setTried] = useState<Tried>(), { busy, wrong, run } = useDo();
  const said = useRef<HTMLDivElement>(null);
  useEffect(() => setTried(undefined), [text, draft]);
  useEffect(() => void (tried && said.current?.scrollIntoView({ block: "center" })), [tried]); // the window is higher than the screen: what it would say is seen at once
  if (!data) return null;
  const languages = new Intl.DisplayNames([language], { type: "language" }), limited = [data.subjects, data.grades, data.languages, data.not_topics].filter((l) => l.length).length;
  const shut = () => (setDraft(undefined), setText(""));
  const save = () => run(() => call("PUT", path, { subjects: draft!.subjects, grades: draft!.grades, languages: draft!.languages, not_topics: draft!.topics.split(/[,،\n]/).map((w) => w.trim()).filter((w) => w.length > 1) }))
    .then((ok) => ok && (tell(t("sm.care.saved")), shut(), again()));
  const attempt = () => run(async () => setTried(await call<Tried>("POST", `${path}/try`, { text: text.trim(), language })));
  return (
    <Fold icon="shield" label={t("sm.guard.title")} value={limited ? t("sm.guard.limited") : t("sm.guard.all")}>
      <Quiet>{t("sm.guard.always")}</Quiet>
      <Btn icon="pen" onClick={() => setDraft({ ...data, topics: data.not_topics.join(comma()) })}>{t("sm.guard.change")}</Btn>
      {draft && (
        <Sheet title={t("sm.guard.of", { name })} sub={t("sm.guard.sub")} width={620} busy={busy} onClose={shut} foot={<><Btn onClick={shut}>{t("kit.cancel")}</Btn><Btn kind="primary" icon="check" busy={busy} onClick={save}>{t("sm.care.save")}</Btn></>}>
          <Wrong error={wrong} />
          {!!subjects.data?.length && <><b>{t("sm.guard.subjects")}</b><Many label={t("sm.guard.subjects")} value={draft.subjects} set={(v) => setDraft({ ...draft, subjects: v })} options={subjects.data.map((s) => ({ value: s.code, label: s.name }))} /></>}
          <b>{t("sm.guard.grades")}</b>
          <Many label={t("sm.guard.grades")} value={draft.grades.map(String)} set={(v) => setDraft({ ...draft, grades: v.map(Number) })} options={[...new Set([...grades, ...draft.grades])].sort((a, b) => a - b).map((g) => ({ value: String(g), label: g }))} />
          <b>{t("sm.guard.languages")}</b>
          <Many label={t("sm.guard.languages")} value={draft.languages} set={(v) => setDraft({ ...draft, languages: v })} options={LANGUAGES.map((l) => ({ value: l.code as string, label: languages.of(l.code) }))} />
          <TextInput label={t("sm.guard.topics")} hint={t("sm.guard.topics_hint")} value={draft.topics} maxLength={600} dir="auto" onChange={(e) => setDraft({ ...draft, topics: e.target.value })} />
          <form className="sf-col" onSubmit={(e) => (e.preventDefault(), text.trim() && void attempt())}>
            <TextInput label={t("sm.guard.try")} hint={t("sm.guard.try_hint")} value={text} maxLength={300} dir="auto" onChange={(e) => setText(e.target.value)} />
            <Btn type="submit" disabled={!text.trim() || busy}>{t("sm.guard.try_go")}</Btn>
          </form>
          <div ref={said}>{tried && <Note kind={tried.ok ? "good" : "info"} title={tried.ok ? t("sm.guard.ok") : tried.say} />}</div>
        </Sheet>
      )}
    </Fold>
  );
}
