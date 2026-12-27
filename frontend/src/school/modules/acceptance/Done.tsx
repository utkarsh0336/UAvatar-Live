import { useEffect, useId, useMemo, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { useCall } from "../../kit/api";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, Notice, PageHead, Pager, Pill, Table, Wrong, ltr, pageCount, pageOf } from "../../kit/ui";
import { choose, some, was, type Line, type State } from "./find";

export const ORDER: State[] = ["works", "first", "practice", "open", "unknown"];
/** The colour only repeats the word beside it: never by colour alone. Open is no fault: grey, without a sign. */
const KIND = { works: "good", first: "info", practice: "warning", unknown: "warning" } as const;
const Mark = ({ state, children }: { state: State; children: ReactNode }) => (state === "open" ? <span className="ks-pill acc-open">{children}</span> : <Pill kind={KIND[state]}>{children}</Pill>);

interface Lines {
  there: boolean;
  fault: "missing" | "unreadable" | "no_table" | null;
  folder: string;
  file: string;
  changed_at: string | null;
  total: number;
  expected: number;
  missing: number[];
  strange: number[];
  skipped: number;
  counts: Record<State, number>;
  lines: Line[];
}

const SIZE = 10;

/** Open today, but a part was there on 26 December already: the pill says so, the line still counts as open. */
const partly = (l: Line) => l.state === "open" && l.before.trim().toLowerCase() === "partly";

/** 16.1, first version: the table of all lines of the requirements, read at this moment from the private folder of this PC. */
export function Done() {
  const { t, date, language } = useTexts();
  const { data, error, again } = useCall<Lines>("/acceptance/lines");
  const [state, setState] = useState<State | "all">("all");
  const [word, setWord] = useState("");
  const [page, setPage] = useState(1);
  const printing = usePrinting();
  const search = useId();
  const shown = useMemo(() => (data?.there ? choose(data.lines, state, word) : []), [data, state, word]);
  const number = (n: number) => new Intl.NumberFormat(language).format(n);
  const pick = (s: State | "all") => (setState(state === s ? "all" : s), setPage(1));
  const pages = pageCount(shown.length, SIZE), at = Math.min(page, pages);

  return (
    <div className="acc">
      <PageHead title={t("acceptance.title")} text={t("acceptance.lead")}>
        <a className="uav-btn uav-btn--secondary" href={link("/home/modules")}>{t("acceptance.all_modules")}</a>
        <a className="uav-btn uav-btn--secondary" href={link("/acceptance/guides")}>{t("acceptance.guides")}</a>
        {data?.there && <Button onClick={() => window.print()}>{t("acceptance.guides.print")}</Button>}
      </PageHead>
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && !data.there && (
        <Notice kind="warning" title={t(`acceptance.${data.fault ?? "missing"}.title`)}>
          <p>{t(`acceptance.${data.fault ?? "missing"}.text`, { folder: ltr(data.folder) })}</p>
        </Notice>
      )}
      {data?.there && (data.missing.length > 0 || data.strange.length > 0) && (
        <Notice kind="warning" title={t("acceptance.count.title")}>
          <p>{t("acceptance.count.text", { total: number(data.total), expected: number(data.expected) })}</p>
          {data.missing.length > 0 && <p>{t("acceptance.count.missing", { which: ltr(some(data.missing, number)) })}</p>}
          {data.strange.length > 0 && <p>{t("acceptance.count.strange", { which: ltr(some(data.strange, number)) })}</p>}
        </Notice>
      )}
      {data?.there && (
        <>
          <section className="acc" aria-label={t("acceptance.chart")}>
            <ul className="acc-facts">
              {(["all", ...ORDER] as const)
                .filter((s) => s !== "unknown" || data.counts.unknown > 0)
                .map((s) => (
                  <li key={s}>
                    <button type="button" className="acc-fact" aria-pressed={state === s} onClick={() => pick(s)}>
                      <b>{number(s === "all" ? data.total : data.counts[s])}</b>
                      {s === "all" ? <span>{t("acceptance.state.all")}</span> : <Mark state={s}>{t(`acceptance.state.${s}`)}</Mark>}
                    </button>
                  </li>
                ))}
            </ul>
            <div className="acc-bar" aria-hidden="true">
              {ORDER.map((s) => data.counts[s] > 0 && <i key={s} className={`acc--${s}`} style={{ inlineSize: `${(100 * data.counts[s]) / data.total}%` }} />)}
            </div>
            <p>{t("acceptance.parts", { n: number(data.counts.works + data.counts.first + data.counts.practice), total: number(data.total) })}</p>
            <p className="acc-small">
              {t("acceptance.where", { folder: ltr(data.folder), date: data.changed_at ? date(data.changed_at, { dateStyle: "medium", timeStyle: "short" }) : "" })}
              {data.skipped > 0 && <> {t("acceptance.skipped", { n: data.skipped })}</>}
            </p>
          </section>

          <Card title={t("acceptance.means")}>
            <ul className="acc-means">
              {ORDER.filter((s) => s !== "unknown" || data.counts.unknown > 0).map((s) => (
                <li key={s}>
                  <Mark state={s}>{t(`acceptance.state.${s}`)}</Mark>
                  <span>{t(`acceptance.means.${s}`)}</span>
                </li>
              ))}
              {data.lines.some(partly) && (
                <li>
                  <Mark state="open">{t("acceptance.state.open_partly")}</Mark>
                  <span>{t("acceptance.means.open_partly")}</span>
                </li>
              )}
            </ul>
            {language !== "en" && <p className="acc-small">{t("acceptance.english")}</p>}
            <p className="acc-small acc-screen">{t("acceptance.evidence_only")}</p>
          </Card>

          <div className="acc-find">
            <div className="uav-field">
              <label className="uav-field__label" htmlFor={search}>{t("acceptance.search")}</label>
              <input id={search} className="uav-input" type="search" dir="auto" aria-describedby={`${search}-hint`} value={word} onChange={(e) => (setWord(e.currentTarget.value), setPage(1))} />
              <p id={`${search}-hint`} className="uav-field__hint">{t("acceptance.search_hint")}</p>
            </div>
            <p className="acc-small" role="status">{t("acceptance.found", { n: shown.length })}</p>
          </div>

          {!shown.length && (
            <Notice title={t("acceptance.none")}>
              <Button small onClick={() => (setState("all"), setWord(""), setPage(1))}>{t("acceptance.none.all")}</Button>
            </Notice>
          )}
          {shown.length > 0 && <Table
            title={t("acceptance.title")}
            rows={printing ? shown : pageOf(shown, at, SIZE)}
            rowKey={(l) => String(l.no)}
            columns={[
              { title: t("acceptance.col.no"), cell: (l) => number(l.no), number: true },
              { title: t("acceptance.col.section"), cell: (l) => <bdi dir="ltr">{l.section}</bdi> },
              { title: t("acceptance.col.wanted"), cell: (l) => <span className="acc-wanted" lang="en" dir="auto">{l.wanted}</span> },
              {
                title: t("acceptance.col.state"),
                cell: (l) => (
                  <span className="acc-state">
                    <Mark state={l.state}>{l.state === "unknown" ? <span lang="en" dir="auto">{l.said}</span> : t(partly(l) ? "acceptance.state.open_partly" : `acceptance.state.${l.state}`)}</Mark>
                    {l.before && <span className="acc-small">{t("acceptance.before", { said: was(l.before) ? t(`acceptance.was.${was(l.before)}`) : ltr(l.before) })}</span>}
                  </span>
                ),
              },
              { title: t("acceptance.col.tasks"), cell: (l) => (l.tasks.length ? <bdi dir="ltr">{l.tasks.join(" · ")}</bdi> : "–") },
              ...(printing ? [] : [{ title: t("acceptance.col.evidence"), cell: (l: Line) => (l.evidence ? <span className="acc-evidence" lang="en" dir="auto">{l.evidence}</span> : <span className="acc-small">{t("acceptance.no_evidence")}</span>) }]), // for UAvatar only, never on paper
            ]}
          />}
          {!printing && <Pager page={at} pages={pages} onPage={setPage} />}
        </>
      )}
    </div>
  );
}

/** True while the browser prints: then the table has all the lines that were chosen, not only those of one page. */
function usePrinting(): boolean {
  const [on, setOn] = useState(false);
  useEffect(() => {
    const begin = () => flushSync(() => setOn(true)), end = () => setOn(false);
    window.addEventListener("beforeprint", begin);
    window.addEventListener("afterprint", end);
    return () => (window.removeEventListener("beforeprint", begin), window.removeEventListener("afterprint", end));
  }, []);
  return on;
}
