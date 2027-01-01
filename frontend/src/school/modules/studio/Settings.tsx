import { useState } from "react";
import { call, useCall } from "../../kit/api";
import { go, link, newTab } from "../../kit/router";
import { Btn, Chips, Dot, Fold, Ic, Lines, OneFold, Quiet, Say, Sheet } from "../../kit/simple";
import { subjectName, useTexts } from "../../kit/texts";
import { LANGUAGES as ALL } from "../../kit/texts-core";
import { Busy, Progress, TextInput, Wrong } from "../../kit/ui";
import { forget, useAvatar, type Detail, type Language } from "./api";
import { Hear, Portrait, books, erase, home, useDo, type Mod } from "./simple-parts";
import { InClass, Wear, useWorn } from "./Wishes";

/** A question with the name of the avatar to type: everything of it goes for good, as the studio always asks. */
export function Erase({ a, why = "delete", onClose, onGone }: { a: Detail; why?: "delete" | "consent_withdrawn"; onClose: () => void; onGone: () => void }) {
  const { t } = useTexts(), { wrong, busy, run } = useDo(), [name, setName] = useState("");
  const yes = () => void run(() => erase(a.id, name.trim(), why)).then((ok) => ok && (forget(a.id), onGone()));
  return (
    <Sheet title={t(why === "delete" ? "studio.simple.delete_title" : "studio.withdraw", { name: a.name })} width={520} busy={busy} onClose={onClose}
      foot={<><Btn onClick={onClose} disabled={busy}>{t("studio.simple.keep")}</Btn><Btn kind="danger" onClick={yes} disabled={busy || !name.trim()}>{t("studio.delete.yes")}</Btn></>}>
      <Quiet>{t(a.person === "real" ? "studio.delete.text_real" : "studio.delete.text", { name: a.name })}</Quiet>
      <TextInput label={t("studio.delete.type", { name: a.name })} autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} data-first />
      {busy && <Progress label={t("studio.delete.busy")} />}
      <Wrong error={wrong} />
    </Sheet>
  );
}

interface BookSet {
  id: string;
  name: string;
  subject: string;
  grade: number;
  books: { state: string }[];
  avatars: string[];
}
/** Which subjects an avatar of UAvatar teaches: UMaster attaches the sets of approved books, as in the knowledge admin (module 4). `key` is its name there. */
export function useTeaches(key: string | undefined) {
  const { data, error, again } = useCall<BookSet[]>(key ? "/knowledge/admin/sets" : ""), [set, setChosen] = useState<string[]>();
  const all = new Map<string, BookSet[]>();
  const others = (s: BookSet) => s.name.startsWith("Knowledge base: ") && !s.name.startsWith(`Knowledge base: ${key}, `); // the single documents of another avatar (school/modules/knowledge/offers.py, SET)
  for (const s of data ?? []) if (!others(s) && s.books.some((b) => b.state === "approved")) all.set(s.subject.toLowerCase(), [...(all.get(s.subject.toLowerCase()) ?? []), s]);
  const has = (s: BookSet) => s.avatars.includes(key ?? ""), now = [...all].filter(([, sets]) => sets.some(has)).map(([subject]) => subject), chosen = set ?? now;
  const save = async () => {
    for (const [subject, sets] of all) {
      if (chosen.includes(subject) === now.includes(subject)) continue;
      for (const s of sets)
        if (chosen.includes(subject) && !has(s)) await call("POST", `/knowledge/admin/avatars/${key}/sets`, { set_id: s.id });
        else if (!chosen.includes(subject) && has(s)) await call("DELETE", `/knowledge/admin/avatars/${key}/sets/${s.id}`);
    }
    again();
  };
  return { all, chosen, setChosen, save, ready: !!data, error, again, changed: chosen.length !== now.length || chosen.some((s) => !now.includes(s)) };
}
/** "maths" is "Mathematics" in the words of the page. */
export const nameOf = (subject: string) => (/^maths?$/i.test(subject) ? "Mathematics" : (subject[0]?.toUpperCase() ?? "") + subject.slice(1));

/** The four subjects of the first year, and every other one that has lessons. One without lessons cannot be chosen yet. */
export function Subjects({ of, label }: { of: ReturnType<typeof useTeaches>; label: string }) {
  const { t, language } = useTexts();
  if (of.error) return <Wrong error={of.error} again={of.again} />;
  if (!of.ready) return <Busy />;
  const names = [...new Set(["maths", "science", "english", "history", ...of.all.keys()])];
  return (
    <fieldset className="av-pick" aria-label={label}>
      {names.map((s) => {
        const sets = of.all.get(s) ?? [], on = of.chosen.includes(s), grades = [...new Set(sets.map((x) => x.grade))].sort((a, b) => a - b);
        return (
          <label key={s}>
            <input type="checkbox" checked={on} disabled={!sets.length} onChange={() => of.setChosen(on ? of.chosen.filter((x) => x !== s) : [...of.chosen, s])} />
            <Dot subject={nameOf(s)} />
            <span>{subjectName(t, nameOf(s))}<small>{sets.length ? t("studio.simple.grades", { n: grades.length, grades: new Intl.ListFormat(language).format(grades.map(String)) }) : t("studio.lessons.none")}</small></span>
          </label>
        );
      })}
    </fieldset>
  );
}

/** The real training costs money and waits for UAvatar's yes, which also starts it. Where it is made, and for how much at most, is UAvatar's decision. */
export function Real({ a, set }: { a: Detail; set: (a: Detail) => void }) {
  const { t } = useTexts(), { wrong, busy, run } = useDo(), r = a.request, open = r?.open && !r.used_up;
  const ask = (method: "POST" | "DELETE") => void run(() => call<Detail>(method, `/studio/avatars/${a.id}/request`, method === "POST" ? {} : undefined).then(set));
  return (
    <>
      <Quiet>{t(open ? "studio.request.open" : r?.used_up ? "studio.request.used_up" : "studio.train.rented.text")}</Quiet>
      {open ? <div className="av-row av-row--start"><Btn small disabled={busy} onClick={() => ask("DELETE")}>{t("studio.request.take_back")}</Btn></div> : r?.state === "waiting" ? (
        <div className="av-row av-row--start"><Say kind="wait">{t("studio.request.waiting")}</Say><Btn small disabled={busy} onClick={() => ask("DELETE")}>{t("studio.request.withdraw")}</Btn></div>
      ) : (
        <>
          {r && r.state !== "withdrawn" && !r.used_up && <Say kind={r.state === "no" ? "warn" : "info"}>{t(`studio.request.${r.state}`)} {r.answer && <span dir="auto">{r.answer}</span>}</Say>}
          {a.person === "real" && !a.rented ? <Say kind="warn">{t("problem.not_rented")}</Say> : (
            <div className="av-row av-row--start"><Btn small kind="soft" disabled={busy} onClick={() => ask("POST")}>{t("studio.request.ask")}</Btn></div>
          )}
        </>
      )}
      <Wrong error={wrong} />
    </>
  );
}

const SPEEDS = { slow: 0.85, normal: 1, fast: 1.15 } as const;
type Speed = keyof typeof SPEEDS;
const speedOf = (n: number): Speed => (n < 0.95 ? "slow" : n > 1.05 ? "fast" : "normal");
const LANGUAGES: Language[] = ALL.map((l) => l.code);

/** Canvas "UmAvatarOne": one avatar that is ready, with its settings one press deeper. */
export function Settings({ id, mod, onClose }: { id: string; mod: Mod; onClose: () => void }) {
  const { t } = useTexts(), { data: a, error, load, set } = useAvatar(id);
  if (!a) return <Sheet title={t("studio.one.title")} width={780} onClose={onClose}>{error ? <Wrong error={error} again={load} /> : <Busy />}</Sheet>;
  return <Inside a={a} mod={mod} set={set} onClose={onClose} />;
}

/** The same person in other clothes: a second avatar from the same pictures. This one stays as it is. */
function Second({ a, mod }: { a: Detail; mod: Mod }) {
  const { t } = useTexts(), { wrong, busy, run } = useDo(), [clothes, setClothes] = useState(""), [name, setName] = useState("");
  const make = () => void run(() => call<Detail>("POST", `/studio/avatars/${a.id}/dressed`, { name: name.trim(), clothes }).then((new_) => go(home(mod, new_.id))));
  return (
    <>
      <Wear other value={clothes} set={setClothes} />
      {clothes && <TextInput label={t("studio.wear.name")} maxLength={20} autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} />}
      <Quiet>{t("studio.wear.second_text")} {t("studio.wear.real")}</Quiet>
      <Wrong error={wrong} />
      <div className="av-row av-row--start"><Btn small kind="soft" icon="sparkle" disabled={busy || !clothes || !name.trim()} onClick={make}>{t("studio.wear.second")}</Btn></div>
    </>
  );
}

function Inside({ a, mod, set, onClose }: { a: Detail; mod: Mod; set: (a: Detail) => void; onClose: () => void }) {
  const { t, date } = useTexts(), { wrong, busy, run } = useDo(), teaches = useTeaches(a.known_as || undefined);
  const [name, setName] = useState(a.name), [language, setLanguage] = useState(a.language), [speed, setSpeed] = useState<Speed>(speedOf(a.speed)), [spoken, setSpoken] = useState(a.voice), worn = useWorn(), [gone, setGone] = useState<"delete" | "consent_withdrawn">();
  if (gone) return <Erase a={a} why={gone} onClose={() => setGone(undefined)} onGone={onClose} />;
  const voice = a.voices.find((v) => v.id === spoken), words = (key: string, else_ = "") => (t(key) === key ? else_ : t(key));
  const subjects = a.known_as ? teaches.chosen : [...new Set(a.lessons.map((l) => l.subject))], teach = subjects.map((s) => subjectName(t, nameOf(s))).join(", ") || t("studio.lessons.none");
  const save = () => void run(async () => {
    const new_ = { ...(a.trainer && name.trim() !== a.name ? { name: name.trim() } : {}), ...(language !== a.language ? { language } : {}), ...(speed !== speedOf(a.speed) ? { speed: SPEEDS[speed] } : {}) };
    if (Object.keys(new_).length) await call("PATCH", `/studio/avatars/${a.id}`, new_);
    if (a.known_as && teaches.changed) await teaches.save();
    if (a.trainer && spoken !== a.voice) await call("POST", `/studio/avatars/${a.id}/voice`, { voice: spoken });
  }).then((ok) => ok && (spoken !== a.voice ? go(home(mod, a.id)) : onClose())); // with another voice something is made again, and the maker says yes once more
  return (
    <Sheet title={a.name} sub={t(a.practice ? "studio.state.ready_practice" : "studio.state.ready")} width={780} busy={busy} onClose={onClose}
      foot={<><Btn kind="ghost" icon="bin" onClick={() => setGone("delete")}>{t("studio.simple.delete")}</Btn><span style={{ flex: "1 1 auto" }} /><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" disabled={busy || !name.trim()} onClick={save}>{t("kit.save")}</Btn></>}>
      <div className="av-half">
        <Portrait avatar={a.id} path={a.face} name={a.name} />
        <div>
          <OneFold>
            <Lines label={a.name}>
              <Fold icon="book" label={t("studio.simple.teaches")} value={teach}>
                {a.known_as ? <Subjects of={teaches} label={t("studio.simple.teaches")} /> : <Quiet>{t("studio.lessons.none.text")}</Quiet>}
                {a.known_as && <Btn kind="ghost" small icon="file" href={books(mod)}>{t("studio.simple.document")}</Btn>}
              </Fold>
              <Fold icon="sound" label={t("studio.step.voice")} value={[voice && words(`studio.voice.${voice.id}`, voice.name), t(`studio.simple.speed.${speed}`)].filter(Boolean).join(", ")}>
                <Chips label={t("studio.speed")} value={speed} set={setSpeed} options={(["slow", "normal", "fast"] as const).map((v) => ({ value: v, label: t(`studio.simple.speed.${v}`) }))} />
                {a.voices.length > 1 ? (
                  <fieldset className="av-pick" aria-label={t("studio.voice.title")}>
                    {a.voices.map((v) => (
                      <div key={v.id}>
                        <label><input type="radio" name="voice" checked={spoken === v.id} onChange={() => setSpoken(v.id)} /><span>{words(`studio.voice.${v.id}`, v.name)}<small dir="auto">{words(`studio.voice.${v.id}.about`, v.about)}</small></span></label>
                        <Hear avatar={a.id} path={v.file} speed={SPEEDS[speed]} name={words(`studio.voice.${v.id}`, v.name)} />
                      </div>
                    ))}
                  </fieldset>
                ) : a.sound && <div className="av-row av-row--start"><Hear avatar={a.id} path={a.sound} speed={SPEEDS[speed]} name={a.name} /></div>}
                {(a.voices.length > 1 || a.sound) && <Quiet>{spoken !== a.voice ? t("studio.voice.later") : t("studio.voice.english")}</Quiet>}
              </Fold>
              <Fold icon="face" label={t("studio.simple.name_language")} value={`${name}, ${t(`studio.language.${language}`)}`}>
                {a.trainer && <TextInput label={t("studio.name")} maxLength={20} autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} />}
                <Chips label={t("studio.language")} value={language} set={setLanguage} options={LANGUAGES.map((l) => ({ value: l, label: t(`studio.language.${l}`) }))} />
              </Fold>
              <Fold icon="image" label={t("studio.simple.clothes")} value={worn(a.clothes)}>
                {a.person === "ai" && a.trainer ? <Second a={a} mod={mod} /> : <Quiet>{t("studio.simple.clothes_text")}</Quiet>}
                <a className="sf-link" href={link(`/studio/avatar/${a.id}`)} {...newTab}><span>{t("studio.simple.all_pictures")}</span><Ic name="out" size={16} /></a>
              </Fold>
              {a.practice && <Fold icon="sync" label={t("studio.step.train")} value={t(a.request?.state === "waiting" ? "studio.request.waiting" : "studio.simple.practice")}><Real a={a} set={set} /></Fold>}
              {a.person === "real" && (
                <Fold icon="pen" label={t("studio.simple.consent")} value={t("studio.simple.form_signed")}>
                  {a.consent_at && <Quiet>{t("studio.privacy.consent", { at: date(a.consent_at) })} {t(a.rented ? "studio.privacy.rented" : "studio.privacy.not_rented")}</Quiet>}
                  <Btn kind="warn" small onClick={() => setGone("consent_withdrawn")}>{t("studio.withdraw")}</Btn>
                </Fold>
              )}
            </Lines>
          </OneFold>
          <InClass a={a} set={set} />
          <Wrong error={wrong} />
        </div>
      </div>
    </Sheet>
  );
}
