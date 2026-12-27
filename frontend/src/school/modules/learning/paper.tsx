import { useState } from "react";
import { useCall } from "../../kit/api";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { text as say, type Language, type Values } from "../../kit/texts-core";
import { Busy, Button, keepMath, PageHead, Wrong } from "../../kit/ui";
import { letter, Listed, number, Picture, RightAnswer, Said, subjectName, type Item } from "./parts";
import type { PaperRow } from "./teacher";

/**
 * A question paper to print, A4: version A or B (the same questions in another order), and the answers on a sheet of their own.
 * The sheet speaks the language of the paper, whatever the language of the page: a Hebrew paper is printed in Hebrew. The browser prints it or saves it as PDF.
 */
interface PaperOut extends PaperRow {
  school: string;
  items: Item[];
  versions: Record<"A" | "B", number[]>;
}
const OWN = Object.fromEntries(Object.entries(import.meta.glob<Record<string, string>>("./texts/*.json", { eager: true, import: "default" })).map(([f, texts]) => [f.match(/(\w+)\.json$/)![1], texts])) as Record<Language, Record<string, string>>;
const DIR = { en: "ltr", he: "rtl", ar: "rtl" } as const;

export function PaperPage({ params }: { params: Record<string, string> }) {
  const { t, language } = useTexts();
  const { data: p, error, again } = useCall<PaperOut>(`/learning/papers/${params.id}`);
  const [version, setVersion] = useState<"A" | "B">("A");
  const [answers, setAnswers] = useState(false);
  if (!p) return error ? <main className="ks-main"><PageHead title={t("learning.paper.title")} /><Wrong error={error} again={again} /></main> : <main className="ks-main"><Busy /></main>;
  const lang = p.language as Language;
  const named = (v: "A" | "B", l: string) => (l === "en" ? v : letter(v === "A" ? 0 : 1, l)); // version A and B in the letters of the language: א/ב, أ/ب
  const s = (key: string, values?: Values) => say(OWN, lang, key, values);
  const byN = Object.fromEntries(p.items.map((i) => [i.n, i]));
  const order = p.versions[version].map((n) => byN[n]);
  return (
    <div className="ln-print">
      <div className="ln-print__bar">
        <h1>{t("learning.paper.title")}</h1>
        <a className="uav-btn uav-btn--secondary" href={link("/learning/papers")}>{t("learning.paper.back")}</a>
        <div className="ln-seg" role="group" aria-label={t("learning.paper.version")}>
          {(["A", "B"] as const).map((v) => <Button key={v} small kind={version === v && !answers ? "primary" : "ghost"} aria-pressed={version === v && !answers} onClick={() => (setVersion(v), setAnswers(false))}>{t("learning.paper.version_n", { v: named(v, language) })}</Button>)}
          <Button small kind={answers ? "primary" : "ghost"} aria-pressed={answers} onClick={() => setAnswers(true)}>{t("learning.paper.answers", { v: named(version, language) })}</Button>
        </div>
        <Button kind="primary" icon="layout" onClick={() => window.print()}>{t("learning.paper.print")}</Button>
        <p className="ln-muted">{t("learning.paper.print_hint")}</p>
      </div>
      <article className="ln-sheet" lang={lang} dir={DIR[lang]} aria-label={answers ? s("learning.sheet.answers", { v: named(version, lang) }) : s("learning.sheet.version", { v: named(version, lang) })}>
        <header className="ln-sheet__head">
          <div>
            <p className="ln-sheet__school">{p.school}</p>
            <h2>{keepMath(p.title)}</h2>
            <p>{subjectName(s, p.subject)} · {answers ? s("learning.sheet.answers", { v: named(version, lang) }) : s("learning.sheet.version", { v: named(version, lang) })} · {s("learning.sheet.total", { n: p.marks })}</p>
          </div>
          {!answers && (
            <dl className="ln-sheet__who">
              <div><dt>{s("learning.sheet.name")}</dt><dd /></div>
              <div><dt>{s("learning.sheet.class")}</dt><dd /></div>
              <div><dt>{s("learning.sheet.date")}</dt><dd /></div>
            </dl>
          )}
        </header>
        <ol className="ln-sheet__list">
          {order.map((i, k) => (
            <li key={i.id} className="ln-sheet__q">
              <p className="ln-sheet__text"><b className="ln-sheet__n">{number(k + 1, lang)}.</b><span><Said text={i.text} lang={lang} /> <span className="ln-sheet__marks">({s("learning.sheet.marks", { n: i.marks })})</span></span></p>
              {answers ? <div className="ln-sheet__key"><RightAnswer item={i} lang={lang} say={s} side={DIR[lang]} /></div> : <Space item={i} s={s} lang={lang} />}
            </li>
          ))}
        </ol>
        <footer className="ln-sheet__foot">{s("learning.sheet.foot")}</footer>
      </article>
    </div>
  );
}

function Space({ item, s, lang }: { item: Item; s: (k: string, v?: Values) => string; lang: Language }) {
  const options = item.body.options ?? [];
  if (item.kind === "one" || item.kind === "many") return <Listed className="ln-sheet__options" items={options} lang={lang} language={lang} marks="a" lead={<span className="ln-box" aria-hidden="true" />} />;
  if (item.kind === "picture") return <div className="ln-sheet__pics">{options.map((o) => <figure key={o}><Picture name={o} size={84} /><figcaption><span className="ln-box" aria-hidden="true" />{s(`learning.picture.${o}`)}</figcaption></figure>)}</div>;
  if (item.kind === "match") {
    return (
      <div className="ln-sheet__match">
        <Listed items={item.body.left ?? []} lang={lang} language={lang} after={() => <span className="ln-line ln-line--short" />} />
        <Listed items={item.body.right ?? []} lang={lang} language={lang} marks="a" />
      </div>
    );
  }
  return <div className="ln-sheet__lines">{Array.from({ length: item.kind === "text" ? 4 : 2 }, (_, i) => <span key={i} className="ln-line" />)}</div>;
}
