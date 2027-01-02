import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { useTexts } from "../../kit/texts";
import { Button, Icon, keepMath } from "../../kit/ui";

/** What every page of module 5 shares: the kinds of questions, a question with all ways to answer, the pictures, the voice, an answer as text. */
export type Kind = "one" | "many" | "number" | "text" | "match" | "picture";
export type Names = Record<string, string>;
export interface Item {
  id: string;
  n: number;
  kind: Kind;
  level: number;
  topic: Names;
  text: string;
  body: { options?: string[]; left?: string[]; right?: string[] };
  key: { right?: number | number[]; value?: string; within?: number; pairs?: number[]; ideas?: { says: string; words: string[] }[] } | null;
  marks: number;
  source: string;
  answers?: number;
  right?: number;
}
export type Given = { choice?: number; choices?: number[]; value?: string; text?: string; pairs?: number[] };
export type Way = "voice" | "text" | "picture";
export interface Idea {
  idea: number;
  says: string;
  at: [number, number];
  words: string;
}
/** A question as the screens of a class get it (classroom.send, /learning/quizzes/{id}/board): never with its key. */
export interface Sent {
  quiz: string;
  id: string;
  n: number;
  of: number;
  kind: Kind;
  text: string;
  body: Item["body"];
  language: string;
  marks: number;
  title?: string;
}
export interface Marked {
  points: number;
  out_of: number;
  correct: boolean | null;
  how: "key" | "sum" | "rubric" | "teacher" | "nobody" | "late";
  final: boolean;
  why: {
    found?: Idea[];
    missing?: number[];
    turned?: Idea[];
    read?: string | false;
    wanted?: string;
    written?: string;
    reason?: "two_ways" | "too_big" | "unreadable" | "unsure" | "person";
    /** made, allowed, arrived: only for a teacher of the class. Who has more time the office does not learn. */
    late?: { reason: "time" | "closed" | "handed_in"; made?: number | null; allowed?: number | null; arrived?: number | null; suggested: string };
  };
  note: string;
  by: string | null;
  at: string;
}

/** The name of a topic in the language of the page, else in English. */
export const named = (names: Names | undefined, language: string) => (names ? names[language] || names.en || "" : "");
/** Letters of options in the language of the page: a b c, א ב ג, أ ب ج. */
const LETTERS: Record<string, string[]> = { en: [..."abcdefghij"], he: [..."אבגדהוזחטי"], ar: ["أ", "ب", "ج", "د", "هـ", "و", "ز", "ح", "ط", "ي"] };
export const letter = (i: number, language: string) => (LETTERS[language] ?? LETTERS.en)[i] ?? String(i + 1);
/** The name of a subject in the language of the page (the service gives the school's own name, "Mathematics"). */
export const subjectName = (t: (key: string) => string, name: string) => (t(`learning.subject.${name}`) === `learning.subject.${name}` ? name : t(`learning.subject.${name}`));

/**
 * A numbered or lettered list of options or pairs: the number or letter comes first in reading order, in the language of the page (or of the paper),
 * apart from the text, so that it never sticks to a formula. `marks`: "n" 1 2 3, "a" a b c / א ב ג / أ ب ج.
 */
export function Listed({ items, lang, language, marks = "n", className = "", lead, after }: { items: string[]; lang: string; language: string; marks?: "n" | "a"; className?: string; lead?: ReactNode; after?: (i: number) => ReactNode }) {
  return (
    <ol className={`ln-listed ${className}`} dir={sideOf(language)}>
      {items.map((o, i) => (
        <li key={i}>
          <span className="ln-listed__mark">{marks === "a" ? letter(i, language) : number(i + 1, language)}</span>
          {lead}
          <Said text={o} lang={lang} />
          {after?.(i)}
        </li>
      ))}
    </ol>
  );
}

/** Numbers of the page: 1.5 → "1.5", "١٫٥" */
export const number = (n: number, language: string) => new Intl.NumberFormat(language, { maximumFractionDigits: 2 }).format(n);

const RIGHT_TO_LEFT = /[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]/;
/** The direction of a text of a question: right to left only with Hebrew or Arabic letters in it; "-3" or "4(x + 6) = 30" alone is left to right. */
export const dirOf = (text: string) => (RIGHT_TO_LEFT.test(text) ? "rtl" : "ltr");
/** The same for a plain string (an option of a drop-down, a title): every piece of mathematics left to right, in every browser (embedding marks). */
export const plain = (text: string) => (RIGHT_TO_LEFT.test(text) ? keepMath(text) : `\u202A${text}\u202C`).replace(/\u2066/g, "\u202A").replace(/\u2069/g, "\u202C");
/** The side of a language. */
export const sideOf = (language: string) => (language === "he" || language === "ar" ? "rtl" : "ltr");

/** Mathematics and words of a question, in its own language and direction. Every formula stays whole and left to right. */
export function Said({ text, lang, as = "span" }: { text: string; lang?: string; as?: "span" | "p" | "b" }) {
  const Tag = as;
  return <Tag dir={dirOf(text)} lang={lang}>{keepMath(text)}</Tag>;
}

// --- pictures: drawn here, never a photo ---------------------------------------------------------------------------------------------------------------------

export const PICTURES = ["balance_left", "balance_level", "balance_right", "triangle", "square", "circle"] as const;
export function Picture({ name, size = 96 }: { name: string; size?: number }) {
  const tilt = name === "balance_left" ? -12 : name === "balance_right" ? 12 : 0;
  return (
    <svg className="ln-picture" width={size} height={size} viewBox="0 0 100 100" aria-hidden="true" focusable="false">
      {name.startsWith("balance") && (
        <g>
          <path d="M50 30 L50 86 M34 88 H66" />
          <g transform={`rotate(${tilt} 50 30)`}>
            <path d="M14 30 H86" />
            <path d="M14 30 L6 52 H22 Z M86 30 L78 52 H94 Z" className="ln-picture__fill" />
          </g>
          <circle cx="50" cy="30" r="4" className="ln-picture__fill" />
        </g>
      )}
      {name === "triangle" && <path d="M50 16 L88 82 H12 Z" className="ln-picture__fill" />}
      {name === "square" && <rect x="18" y="18" width="64" height="64" rx="4" className="ln-picture__fill" />}
      {name === "circle" && <circle cx="50" cy="50" r="34" className="ln-picture__fill" />}
    </svg>
  );
}

// --- the voice: only on this device ---------------------------------------------------------------------------------------------------------------------------

const VOICE: Record<string, string> = { en: "en-US", he: "he-IL", ar: "ar-SA" };
type Ear = { lang: string; processLocally?: boolean; interimResults: boolean; start(): void; stop(): void; onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null; onend: (() => void) | null; onerror: (() => void) | null };
type EarClass = { new (): Ear; available?: (o: { langs: string[]; processLocally: boolean }) => Promise<string> };

/**
 * Reading aloud uses only a voice that speaks ON this device (localService): others send the text to the maker of the browser. Listening only where the browser listens ON this device (processLocally):
 * the voice of a child never leaves it. Where that is not possible, there is no button for it; the answer is typed or chosen.
 */
export function useVoice(language: string) {
  const [can, setCan] = useState(false);
  const [reads, setReads] = useState(false);
  const ear = useRef<Ear | null>(null);
  const own = () => speechSynthesis.getVoices().find((v) => v.localService && v.lang.toLowerCase().startsWith(language));
  useEffect(() => {
    if (!("speechSynthesis" in window)) return;
    const look = () => setReads(!!own());
    look(); // Chrome knows its voices a moment later
    speechSynthesis.addEventListener("voiceschanged", look);
    return () => speechSynthesis.removeEventListener("voiceschanged", look);
  }, [language]);
  useEffect(() => {
    const Kind = ((window as unknown as { SpeechRecognition?: EarClass }).SpeechRecognition) as EarClass | undefined;
    if (!Kind?.available) return void setCan(false);
    let here = true;
    Kind.available({ langs: [VOICE[language] ?? "en-US"], processLocally: true }).then((state) => here && setCan(state === "available"), () => here && setCan(false));
    return () => void (here = false);
  }, [language]);
  const listen = () =>
    new Promise<string>((done) => {
      const Kind = (window as unknown as { SpeechRecognition: EarClass }).SpeechRecognition;
      const one = new Kind();
      one.lang = VOICE[language] ?? "en-US";
      one.processLocally = true;
      one.interimResults = false;
      let heard = "";
      one.onresult = (e) => (heard = Array.from(e.results).map((r) => r[0].transcript).join(" "));
      one.onend = () => done(heard.trim());
      one.onerror = () => done("");
      ear.current = one;
      one.start();
    });
  const say = (text: string) => {
    const voice = "speechSynthesis" in window && own();
    if (!voice) return;
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    [u.voice, u.lang] = [voice, voice.lang];
    u.rate = Number(document.documentElement.dataset.speech) || 1; // slower speech, if he chose it (module 8)
    speechSynthesis.speak(u);
  };
  return { can, listen, say, stop: () => ear.current?.stop(), reads };
}

// --- one question with every way to answer ----------------------------------------------------------------------------------------------------------------------

/** Is this answer complete enough to be sent? */
export function ready(kind: Kind, given: Given, item: Item): boolean {
  if (kind === "one" || kind === "picture") return typeof given.choice === "number";
  if (kind === "many") return !!given.choices?.length;
  if (kind === "number") return !!given.value?.trim();
  if (kind === "text") return !!given.text?.trim();
  return (given.pairs?.length ?? 0) === (item.body.left?.length ?? 0) && given.pairs!.every((p) => p >= 0);
}

/**
 * A question and its answer. `given` and `onGiven` hold the answer; `locked`: it was sent and cannot be changed any more.
 * The language of the question (`lang`) decides its direction, the page decides the language of the buttons.
 */
export function Question({ item, lang, given, onGiven, locked, way, onWay, of }: { item: Item; lang: string; given: Given; onGiven: (g: Given) => void; locked?: boolean; way?: Way; onWay?: (w: Way) => void; of?: number }) {
  const { t, language } = useTexts();
  const id = useId();
  const voice = useVoice(lang);
  const [hearing, setHearing] = useState(false);
  const options = item.body.options ?? [];
  const head = (
    <div className="ln-q__head">
      <span className="ln-q__n">{of ? t("learning.play.n_of", { n: item.n, of }) : t("learning.play.n", { n: item.n })}</span>
      <span className="ln-muted">{t("learning.marks_n", { n: item.marks })}</span>
      {voice.reads && <Button kind="ghost" small icon="voice" onClick={() => voice.say(item.text)}>{t("learning.play.read_aloud")}</Button>}
    </div>
  );
  const hear = async () => {
    setHearing(true);
    const heard = await voice.listen();
    setHearing(false);
    if (!heard) return;
    onWay?.("voice");
    onGiven(item.kind === "number" ? { value: heard } : { text: heard });
  };
  let answer: ReactNode = null;
  if (item.kind === "one" || item.kind === "picture" || item.kind === "many") {
    const many = item.kind === "many";
    answer = (
      <fieldset className={`ln-options ${item.kind === "picture" ? "ln-options--pictures" : ""}`} disabled={locked}>
        <legend className="ks-hidden">{t(many ? "learning.play.choose_many" : "learning.play.choose_one")}</legend>
        {options.map((o, i) => {
          const on = many ? !!given.choices?.includes(i) : given.choice === i;
          return (
            <label key={i} className={`ln-option ${on ? "ln-option--on" : ""}`}>
              <input type={many ? "checkbox" : "radio"} name={id} checked={on} onChange={() => {
                onWay?.(item.kind === "picture" ? "picture" : "text");
                onGiven(many ? { choices: on ? given.choices!.filter((c) => c !== i) : [...(given.choices ?? []), i].sort() } : { choice: i });
              }} />
              {item.kind === "picture" ? (<><Picture name={o} /><span>{t(`learning.picture.${o}`)}</span></>) : <Said text={o} lang={lang} />}
            </label>
          );
        })}
      </fieldset>
    );
  } else if (item.kind === "number" || item.kind === "text") {
    const field = item.kind === "number" ? (
      <input id={`${id}-a`} className="uav-input ln-number" dir="ltr" inputMode="decimal" autoComplete="off" maxLength={60} value={given.value ?? ""} disabled={locked}
        onChange={(e) => (onWay?.("text"), onGiven({ value: e.target.value }))} />
    ) : (
      <textarea id={`${id}-a`} className="uav-input ln-area" dir="auto" lang={lang} maxLength={1000} value={given.text ?? ""} disabled={locked}
        onChange={(e) => (onWay?.("text"), onGiven({ text: e.target.value }))} />
    );
    answer = (
      <div className="uav-field">
        <label className="uav-field__label" htmlFor={`${id}-a`}>{t(item.kind === "number" ? "learning.play.your_number" : "learning.play.your_text")}</label>
        {field}
        {item.kind === "number" && <p className="uav-field__hint">{keepMath(t("learning.play.number_hint"))}</p>}
        {!locked && voice.can && <Button small icon="mic" onClick={() => (hearing ? voice.stop() : void hear())} aria-pressed={hearing}>{hearing ? t("learning.play.listening") : t("learning.play.by_voice")}</Button>}
        {way === "voice" && <p className="ln-muted">{t("learning.play.heard")}</p>}
      </div>
    );
  } else if (item.kind === "match") {
    const left = item.body.left ?? [], right = item.body.right ?? [];
    const pairs = given.pairs ?? left.map(() => -1);
    answer = (
      <div className="ln-match">
        {left.map((l, i) => (
          <div key={i} className="ln-match__row">
            <label htmlFor={`${id}-m${i}`}><Said text={l} lang={lang} /></label>
            <Icon name="arrowRight" size={18} />
            <select id={`${id}-m${i}`} className="uav-input uav-select-input" value={pairs[i]} disabled={locked}
              onChange={(e) => (onWay?.("text"), onGiven({ pairs: pairs.map((p, j) => (j === i ? Number(e.target.value) : p)) }))}>
              <option value={-1}>{t("learning.play.choose")}</option>
              {right.map((r, j) => <option key={j} value={j}>{plain(r)}</option>)}
            </select>
          </div>
        ))}
      </div>
    );
  }
  return (
    <div className="ln-q">
      {head}
      <p className="ln-q__text"><Said text={item.text} lang={lang} /></p>
      {answer}
      <p className="ln-muted ln-q__topic ks-more">{[named(item.topic, language), item.level ? t(`learning.level.${item.level}`) : ""].filter(Boolean).join(" · ")}</p>
    </div>
  );
}

// --- an answer, read out as text -------------------------------------------------------------------------------------------------------------------------------

/** What a student answered, readable: the option, the number, the text (with the places that the rubric found), the pairs.
 * `say`: the words of the paper or page (a paper speaks its own language); `side`: its direction. */
export function Answered({ item, given, found, lang, say, side }: { item: Item; given: Given; found?: Marked["why"]["found"]; lang: string; say?: (key: string) => string; side?: "ltr" | "rtl" }) {
  const { t, language } = useTexts();
  const words = say ?? t;
  const dir = side ?? sideOf(language);
  const options = item.body.options ?? [];
  const option = (i: number) => (item.kind === "picture" ? <span key={i}>{words(`learning.picture.${options[i]}`)}</span> : <Said key={i} text={options[i] ?? "?"} lang={lang} />);
  if (item.kind === "one" || item.kind === "picture") return <span dir={dir}>{option(given.choice ?? -1)}</span>;
  if (item.kind === "many") return <span dir={dir} className="ln-answered-many">{(given.choices ?? []).map(option)}</span>;
  if (item.kind === "number") return <bdi dir="ltr" className="ks-formula">{given.value}</bdi>;
  if (item.kind === "match") {
    const right = item.body.right ?? [];
    return (
      <ul className="ln-pairs" dir={dir}>
        {(item.body.left ?? []).map((l, i) => <li key={i}><Said text={l} lang={lang} /> <span aria-hidden="true">{dir === "rtl" ? "←" : "→"}</span> <Said text={right[given.pairs?.[i] ?? -1] ?? "?"} lang={lang} /></li>)}
      </ul>
    );
  }
  const text = given.text ?? "", marks = [...(found ?? [])].sort((a, b) => a.at[0] - b.at[0]);
  const pieces: ReactNode[] = [];
  let at = 0;
  for (const f of marks) {
    if (f.at[0] < at) continue;
    pieces.push(text.slice(at, f.at[0]), <mark key={f.at[0]} className="ln-found" title={f.says}>{text.slice(f.at[0], f.at[1])}</mark>);
    at = f.at[1];
  }
  pieces.push(text.slice(at));
  return <span dir={dirOf(text)} lang={lang}>{pieces}</span>;
}

/** The right answer of a question, readable. */
export function RightAnswer({ item, lang, say, side }: { item: Item; lang: string; say?: (key: string) => string; side?: "ltr" | "rtl" }) {
  const { language } = useTexts();
  const key = item.key ?? {};
  if (item.kind === "text") return <ul className="ln-pairs" dir={side ?? sideOf(language)}>{(key.ideas ?? []).map((i, n) => <li key={n}><Said text={i.says} lang={lang} /></li>)}</ul>;
  const given: Given = item.kind === "many" ? { choices: key.right as number[] } : item.kind === "match" ? { pairs: key.pairs } : item.kind === "number" ? { value: key.value } : { choice: key.right as number };
  return <Answered item={item} given={given} lang={lang} say={say} side={side} />;
}

/** The question for the big screen of a class: big, without its key, and how many have answered it if that is known. */
export function Board({ question, answers, students }: { question: Sent; answers?: number; students?: number }) {
  const { t, language } = useTexts();
  return (
    <section className="ln-board" aria-live="polite">
      <p className="ln-board__n">{t("learning.play.n_of", { n: question.n, of: question.of })}</p>
      <Said as="p" text={question.text} lang={question.language} />
      {(question.kind === "one" || question.kind === "many") && <Listed className="ln-board__options" items={question.body.options ?? []} lang={question.language} language={language} />}
      {question.kind === "picture" && <div className="ln-pics">{(question.body.options ?? []).map((o) => <figure key={o}><Picture name={o} size={110} /><figcaption>{t(`learning.picture.${o}`)}</figcaption></figure>)}</div>}
      {question.kind === "match" && (
        <div className="ln-board__match">
          <Listed items={question.body.left ?? []} lang={question.language} language={language} />
          <Listed items={question.body.right ?? []} lang={question.language} language={language} marks="a" />
        </div>
      )}
      {answers !== undefined && students !== undefined && <p className="ln-board__count">{t("learning.class.answers", { n: answers, of: students })}</p>}
    </section>
  );
}

/** Seconds as minutes and seconds, 4:05. */
export const clock = (seconds: number | null | undefined) => (seconds == null ? "–" : `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`);
