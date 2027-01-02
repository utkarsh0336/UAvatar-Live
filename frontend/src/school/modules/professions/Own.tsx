import { useEffect, useRef, useState, type FormEvent } from "react";
import { Refused, call, useCall } from "../../kit/api";
import { Btn, Chips, Face, Line, Lines, Many, None, Note, OnOff, Page, Part, Quiet, Say, Sheet, Tag, Tile, Views } from "../../kit/simple";
import { comma, row, useTexts } from "../../kit/texts";
import { LANGUAGES, type Language } from "../../kit/texts-core";
import { Busy, TextInput, Wrong, tell } from "../../kit/ui";

interface Fact { asks: string; says: string }
interface Words { greeting: string; goal: string; facts: Fact[] }
interface Settings { role: string; company: string; avatar: string; avatar_name?: string; languages: Language[]; words: Partial<Record<Language, Words>>; not_topics: string[]; ready: boolean; practice: boolean }
type Kept = Settings & { id: string };
interface Answer { kind: string; language: string; sentences: string[]; fact: string; left: number | null }
export interface Ready { id: string; role: string; company: string; avatar: string; avatar_name: string; languages: Language[]; practice: boolean; greeting: Partial<Record<Language, string>>; tries: Partial<Record<Language, string[]>> }

const EMPTY: Words = { greeting: "", goal: "", facts: [{ asks: "", says: "" }] };
const PICTURE = (avatar: string) => (avatar === "eitan" ? "/school-api/professions/demo/picture/head_front" : undefined);
const known = (e: unknown) => (e instanceof Refused ? e : undefined);

/** UMaster's page: an AI avatar for other work, made of settings and without code (task 13.7). */
export function Own() {
  const { t, language } = useTexts(), { data, error, again } = useCall<Kept[]>("/professions/own"), choices = useCall<{ avatars: { avatar: string; name: string }[]; example: Settings }>("/professions/own/choices");
  const [edit, setEdit] = useState<Settings & { id?: string }>(), [talk, setTalk] = useState<Kept>();
  if (error) return <Wrong error={error} again={again} />;
  if (!data || !choices.data) return choices.error ? <Wrong error={choices.error} again={choices.again} /> : <Busy />;
  const names = new Intl.DisplayNames([language], { type: "language" });
  const fresh = (): Settings => ({ role: "", company: "", avatar: choices.data!.avatars[0].avatar, languages: [language], words: { [language]: EMPTY }, not_topics: [], ready: false, practice: false });
  const buttons = <><Btn icon="sparkle" onClick={() => setEdit({ ...choices.data!.example, ready: false })}>{t("professions.own.example")}</Btn><Btn kind="primary" icon="plus" onClick={() => setEdit(fresh())}>{t("professions.own.new")}</Btn></>;
  return (
    <Page title={t("professions.own.title")} sub={t("professions.own.sub")} act={data.length ? buttons : undefined}>
      {data.length ? (
        <div className="sf-card pr-mine">
          <Lines label={t("professions.own.title")}>
            {data.map((p) => (
              <Line key={p.id} lead={<Face name={p.avatar_name ?? p.role} picture={PICTURE(p.avatar)} />} name={p.role} sub={row([p.company, p.languages.map((l) => names.of(l)).join(comma())])}
                right={<span className="sf-row sf-row--wrap">{p.practice && <Tag kind="warn">{t("professions.own.practice")}</Tag>}<Say kind={p.ready ? "good" : "wait"}>{t(p.ready ? "professions.own.ready" : "professions.own.draft")}</Say><span className="sf-row"><Btn small onClick={() => setTalk(p)}>{t("professions.own.try")}</Btn><Btn small icon="pen" label={t("professions.own.change", { name: p.role })} onClick={() => setEdit(p)} /></span></span>} />
            ))}
          </Lines>
        </div>
      ) : <None icon="sparkle" title={t("professions.own.none")} act={<div className="sf-row sf-row--wrap">{buttons}</div>}>{t("professions.own.none_why")}</None>}
      {edit && <Form start={edit} avatars={choices.data.avatars} done={() => (setEdit(undefined), again())} shut={() => setEdit(undefined)} />}
      {talk && <Sheet title={t("professions.own.try_of", { name: talk.role })} width={620} onClose={() => setTalk(undefined)}><Talking who={talk} greeting={talk.words[language]?.greeting ?? talk.words[talk.languages[0]]!.greeting} tries={[]} ask={(text) => call<Answer>("POST", `/professions/own/${talk.id}/try`, { text, language })} /></Sheet>}
    </Page>
  );
}

function Form({ start, avatars, done, shut }: { start: Settings & { id?: string }; avatars: { avatar: string; name: string }[]; done: () => void; shut: () => void }) {
  const { t, language } = useTexts(), [s, setS] = useState(start), [at, setAt] = useState<Language>(start.languages[0]), [topics, setTopics] = useState(start.not_topics.join(comma())), [busy, setBusy] = useState(false), [wrong, setWrong] = useState<Refused>();
  const names = new Intl.DisplayNames([language], { type: "language" }), now = s.languages.includes(at) ? at : s.languages[0], words = (now && s.words[now]) ?? EMPTY;
  const put = (w: Partial<Words>) => setS({ ...s, words: { ...s.words, [now]: { ...words, ...w } } }), fact = (i: number, f: Partial<Fact>) => put({ facts: words.facts.map((x, n) => (n === i ? { ...x, ...f } : x)) });
  const choose = (languages: Language[]) => languages.length && setS({ ...s, languages, words: { ...Object.fromEntries(languages.map((l) => [l, EMPTY])), ...s.words } });
  const work = async (what: () => Promise<unknown>, said: string) => {
    setBusy(true);
    setWrong(undefined);
    try {
      await what();
      tell(t(said));
      done();
    } catch (e) {
      if (!known(e)) throw e;
      setWrong(known(e));
    } finally {
      setBusy(false);
    }
  };
  const full = (w?: Words) => ({ ...(w ?? EMPTY), facts: (w ?? EMPTY).facts.filter((f) => f.asks.trim() && f.says.trim()) });
  const body = { ...s, not_topics: topics.split(/[,،\n]/).map((w) => w.trim()).filter((w) => w.length > 1), words: Object.fromEntries(s.languages.map((l) => [l, full(s.words[l])])) };
  const missing = s.languages.filter((l) => !full(s.words[l]).facts.length || !s.words[l]?.greeting.trim()), can = s.role.trim().length > 1 && s.company.trim().length > 1 && !missing.length;
  const save = () => work(() => call(s.id ? "PUT" : "POST", s.id ? `/professions/own/${s.id}` : "/professions/own", body), "professions.own.saved");
  return (
    <Sheet title={s.id ? t("professions.own.change", { name: start.role }) : t("professions.own.new")} width={760} busy={busy} onClose={shut}
      foot={<>{s.id && <Btn icon="bin" onClick={() => work(() => call("DELETE", `/professions/own/${s.id}`), "professions.own.gone")}>{t("professions.own.delete")}</Btn>}<Btn onClick={shut}>{t("kit.cancel")}</Btn><Btn kind="primary" icon="check" busy={busy} disabled={!can} onClick={save}>{t("professions.own.save")}</Btn></>}>
      <Wrong error={wrong} />
      <TextInput label={t("professions.own.role")} hint={t("professions.own.role_hint")} value={s.role} maxLength={60} dir="auto" onChange={(e) => setS({ ...s, role: e.target.value })} />
      <TextInput label={t("professions.own.company")} value={s.company} maxLength={80} dir="auto" onChange={(e) => setS({ ...s, company: e.target.value })} />
      <b>{t("professions.own.look")}</b>
      <Chips label={t("professions.own.look")} value={s.avatar} set={(avatar) => setS({ ...s, avatar })} options={avatars.map((a) => ({ value: a.avatar, label: a.name }))} />
      <b>{t("professions.own.languages")}</b>
      <Many label={t("professions.own.languages")} value={s.languages} set={choose} options={LANGUAGES.map((l) => ({ value: l.code, label: names.of(l.code) }))} />
      {s.languages.length > 1 && <Views label={t("professions.own.words_in")} value={now} set={setAt} options={s.languages.map((l) => ({ value: l, label: names.of(l) }))} />}
      <div lang={now} className="sf-col">
        <TextInput label={t("professions.own.greeting")} value={words.greeting} maxLength={300} dir="auto" onChange={(e) => put({ greeting: e.target.value })} />
        <TextInput label={t("professions.own.goal")} hint={t("professions.own.goal_hint")} value={words.goal} maxLength={200} dir="auto" onChange={(e) => put({ goal: e.target.value })} />
        <b>{t("professions.own.facts")}</b>
        <Quiet>{t("professions.own.facts_sub")}</Quiet>
        {words.facts.map((f, i) => (
          <Tile key={i}>
            <TextInput label={t("professions.own.asks", { n: i + 1 })} hint={i ? undefined : t("professions.own.asks_hint")} value={f.asks} maxLength={300} dir="auto" onChange={(e) => fact(i, { asks: e.target.value })} />
            <TextInput label={t("professions.own.says")} value={f.says} maxLength={300} dir="auto" onChange={(e) => fact(i, { says: e.target.value })} />
            {words.facts.length > 1 && <Btn small kind="ghost" icon="bin" onClick={() => put({ facts: words.facts.filter((_, n) => n !== i) })}>{t("professions.own.fact_away")}</Btn>}
          </Tile>
        ))}
        <Btn icon="plus" onClick={() => put({ facts: [...words.facts, { asks: "", says: "" }] })}>{t("professions.own.fact_more")}</Btn>
      </div>
      <TextInput label={t("professions.own.topics")} hint={t("professions.own.topics_hint")} value={topics} maxLength={600} dir="auto" onChange={(e) => setTopics(e.target.value)} />
      <OnOff icon="eye" name={t("professions.own.open")} sub={t("professions.own.open_sub")} on={s.ready} set={(ready) => setS({ ...s, ready })} />
      {!!missing.length && <Quiet>{t("professions.own.missing", { languages: missing.map((l) => names.of(l)).join(comma()) })}</Quiet>}
    </Sheet>
  );
}

/** A talk in writing. It is always called an AI. */
function Talking({ who, greeting, tries, ask }: { who: { role: string; company: string; avatar: string; avatar_name?: string }; greeting: string; tries: string[]; ask: (text: string) => Promise<Answer> }) {
  const { t } = useTexts(), [said, setSaid] = useState<{ you: boolean; text: string; language?: string; fact?: string }[]>([{ you: false, text: greeting }]), [text, setText] = useState(""), [busy, setBusy] = useState(false), [wrong, setWrong] = useState<Refused>();
  const list = useRef<HTMLOListElement>(null), name = t("professions.own.ai", { name: who.avatar_name ?? who.role });
  useEffect(() => void list.current?.scrollTo(0, list.current.scrollHeight), [said]); // "void": in a new Chrome scrollTo gives a promise, and React takes what comes back for its tidying up
  const send = async (words: string) => {
    if (!words.trim() || busy) return;
    setBusy(true);
    setWrong(undefined);
    setSaid((s) => [...s, { you: true, text: words.trim() }]);
    setText("");
    try {
      const a = await ask(words.trim());
      setSaid((s) => [...s, { you: false, text: a.sentences.join(" "), language: a.language, fact: a.fact }]);
    } catch (e) {
      if (!known(e)) throw e;
      setWrong(known(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="sf-col">
      <div className="sf-row sf-row--wrap"><Face name={who.avatar_name ?? who.role} size={56} picture={PICTURE(who.avatar)} /><span className="sf-line__t"><b dir="auto">{who.avatar_name ?? who.role}</b><small dir="auto">{who.company}</small></span><Tag kind="info" icon="sparkle">{t("professions.own.ai_tag")}</Tag></div>
      <ol className="pr-own" aria-live="polite" aria-label={t("professions.demo.talk")} ref={list} tabIndex={0}>
        {said.map((s, i) => <li key={i} className={`pr-said pr-said--${s.you ? "you" : "teacher"}`}><b>{s.you ? t("professions.demo.you") : name}</b><span lang={s.language} dir="auto">{s.text}</span>{s.fact && <small dir="auto">{t("professions.own.from", { fact: s.fact })}</small>}</li>)}
      </ol>
      <Wrong error={wrong} />
      <form className="sf-col" onSubmit={(e: FormEvent) => (e.preventDefault(), void send(text))}>
        <TextInput label={t("professions.own.question")} value={text} maxLength={300} dir="auto" onChange={(e) => setText(e.target.value)} />
        <Btn kind="primary" type="submit" icon="chat" disabled={busy || !text.trim()}>{t("professions.demo.ask.send")}</Btn>
      </form>
      {!!tries.length && <div className="pr-tries"><span>{t("professions.demo.tries")}</span>{tries.map((q) => <button key={q} type="button" className="pr-try" dir="auto" disabled={busy} onClick={() => void send(q)}>{q}</button>)}</div>}
    </div>
  );
}

/** A visitor meets a profession that UMaster has opened: /professions/talk/:id */
export function Talk({ params }: { params: Record<string, string> }) {
  const { t, language } = useTexts(), { data, error, again } = useCall<Ready[]>("/professions/ready"), visit = useRef<string | undefined>(undefined), who = data?.find((p) => p.id === params.id);
  if (error) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  if (!who) return <None icon="sparkle" title={t("professions.own.not_here")} act={<Btn href="/professions/professional">{t("professions.professional.title")}</Btn>} />;
  const spoken = who.languages.includes(language) ? language : who.languages[0];
  const ask = async (text: string) => {
    visit.current ??= (await call<{ id: string }>("POST", "/professions/demo/visits", { language })).id;
    return call<Answer>("POST", `/professions/ready/${who.id}/ask`, { visit: visit.current, text, language });
  };
  return (
    <Page title={who.role} sub={who.company} back="/professions/professional">
      {who.practice && <Note kind="warn" title={t("professions.own.practice")}>{t("professions.own.practice_sub")}</Note>}
      <Part><Talking who={who} greeting={who.greeting[spoken] ?? ""} tries={who.tries[spoken] ?? []} ask={ask} /></Part>
      <Quiet>{t("professions.own.kept")}</Quiet>
    </Page>
  );
}

/** On the page "Professional": who is there already. */
export function Here() {
  const { t } = useTexts(), { data } = useCall<Ready[]>("/professions/ready");
  if (!data?.length) return null;
  return (
    <section className="pr-section" aria-labelledby="pr-here">
      <h2 id="pr-here" className="pr-h2">{t("professions.own.here")}</h2>
      <Lines label={t("professions.own.here")}>{data.map((p) => <Line key={p.id} href={`/professions/talk/${p.id}`} lead={<Face name={p.avatar_name} picture={PICTURE(p.avatar)} />} name={p.role} sub={row([p.company, p.practice && t("professions.own.practice")])} />)}</Lines>
    </section>
  );
}
