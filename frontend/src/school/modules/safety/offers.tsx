import { useEffect, useState, type ReactNode } from "react";
import { Refused, call, standIn } from "../../kit/api";
import { Badge, Btn, Cards, Chips, Go, None, Tall, Tile, useCompact, type IcName, type Kind } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { LANGUAGES } from "../../kit/texts-core";
import { Busy, Wrong } from "../../kit/ui";
import "./safety.css";

/** What the pages of School Master (/sm/privacy, /sm/audit) and UMaster (/um/audit, /um/links) have in common. */

export interface Door {
  key: string;
  icon: IcName;
  kind?: Kind;
  name: string;
  sub?: ReactNode;
  foot?: ReactNode;
  dash?: boolean;
  open: () => void;
}
/** The things of a page as large fields; on a phone each is a line with its sign in front. */
export function Doors({ n, least = 200, label, doors }: { n: number; least?: number; label: string; doors: Door[] }) {
  const small = useCompact();
  if (!small)
    return (
      <Cards n={n} least={least} grow label={label}>
        {doors.map((d) => <Tall key={d.key} top={<Badge icon={d.icon} kind={d.kind} size={64} />} name={d.name} sub={d.sub} foot={d.foot} dash={d.dash} onClick={d.open} />)}
      </Cards>
    );
  return (
    <Cards label={label}>
      {doors.map((d) => (
        <Tile key={d.key} className="care-door" dash={d.dash} onClick={d.open}>
          <Badge icon={d.icon} kind={d.kind} size={46} />
          <span className="sf-line__t"><b>{d.name}</b>{d.sub && <small><bdi>{d.sub}</bdi></small>}{d.foot}</span>
          <Go />
        </Tile>
      ))}
    </Cards>
  );
}

/** Prints one sheet, and only that: it is written into an empty frame of its own, so the page around it is not on the paper. */
export function printPage(language: string, title: string, points: string[]) {
  const safe = (s: string) => s.replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
  const frame = Object.assign(document.createElement("iframe"), {
    title,
    srcdoc: `<!doctype html><html lang="${language}" dir="${LANGUAGES.find((l) => l.code === language)?.dir ?? "ltr"}"><meta charset="utf-8"><title>${safe(title)}</title><style>
      body { font: 13pt/1.55 system-ui, sans-serif; margin: 0 6mm; } h1 { font-size: 20pt; line-height: 1.25; } li { margin-block: 3mm; }
    </style><h1>${safe(title)}</h1><ul>${points.map((p) => `<li dir="auto">${safe(p)}</li>`).join("")}</ul></html>`,
  });
  frame.className = "ks-safety-paper";
  frame.onload = () => (frame.contentWindow?.print(), setTimeout(() => frame.remove(), 60_000));
  document.body.append(frame);
}

/** Saves a file of the service on this computer. With `body` it is asked for with a POST: a password never stands in an address. */
export async function fetchFile(path: string, body?: unknown) {
  const answer = await fetch(`/school-api${path}`, {
    method: body === undefined ? "GET" : "POST", body: body === undefined ? undefined : JSON.stringify(body), credentials: "same-origin",
    headers: { ...(body !== undefined && { "Content-Type": "application/json" }), ...(standIn.get() && { "X-Stand-In": standIn.get() }) },
  }).catch(() => {
    throw new Refused(0, { say: "There is no connection.", do: "", code: "no_line" });
  });
  if (!answer.ok) throw new Refused(answer.status, await answer.json().catch(() => ({ say: `The service answers ${answer.status}.`, do: "", code: "mistake" })));
  const head = answer.headers.get("Content-Disposition") ?? "";
  const name = decodeURIComponent(/filename\*=UTF-8''([^;]+)/.exec(head)?.[1] ?? /filename="([^"]+)"/.exec(head)?.[1] ?? "file");
  const url = URL.createObjectURL(await answer.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

/** A number of days as people say it: "2 years". */
export function useSpan(language: string) {
  return (days: number) => {
    const [n, unit] = days % 365 === 0 ? [days / 365, "year"] : days % 30 === 0 ? [days / 30, "month"] : [days, "day"];
    return new Intl.NumberFormat(language, { style: "unit", unit, unitDisplay: "long" }).format(n);
  };
}

// ------------------------------------------------------------------ the log in plain words
export interface Happened { n: number; at: string; who: string; by: string; module: string; what: string; about: string; said: { key: string; value: string }[]; practice: boolean }
export type Group = "" | "seen" | "signins" | "changes" | "rights";
interface Log { zone: string; lines: Happened[]; page: number; pages: number }

/** The sign of a line: what was looked at, a sign-in, a file, something deleted, or a change. */
function sign(what: string): [IcName, Kind] {
  if (/failed|\.locked/.test(what)) return ["lock", "bad"];
  if (/deleted|erased/.test(what)) return ["bin", "acc"];
  if (/exported|copy_made/.test(what)) return ["download", "acc"];
  if (/^report\.read|\.seen$/.test(what)) return ["eye", "acc"];
  return /^(people\.(sign|factor|password|start|spare)|key\.)/.test(what) ? ["key", "acc"] : ["pen", "acc"];
}
export function useHappened() {
  const { t, date, language } = useTexts(), known = (key: string, otherwise: string) => (t(key) === key ? otherwise : t(key));
  return {
    who: (l: Happened) => (l.by ? t(l.by === "key" && !l.who ? "safety.by.unknown" : `safety.by.${l.by}`, { name: l.who }) : l.who),
    what: (l: Happened) => known(`safety.what.${l.what}`, l.what.replace(/[._]/g, " ")),
    /** Whom or what it was about; nothing where only a number is left of it (an incident, a deleted student). */
    about: (l: Happened) => (l.about === t("safety.log.gone") ? "" : l.about),
    /** By the clock of the school: today only the hour. */
    when: (at: string, zone: string, long = false) => {
      const today = new Date(at).toLocaleDateString("sv", { timeZone: zone }) === new Date().toLocaleDateString("sv", { timeZone: zone });
      return date(at, long ? { dateStyle: "long", timeStyle: "short", hourCycle: "h23", timeZone: zone } : today ? { hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: zone } : { day: "numeric", month: "short", timeZone: zone });
    },
    language,
  };
}
/** Who did what, the newest first: eight lines, then more. `groups`: the questions on top; `open`: what a press on a line does; `end`: what stands beside "Show more". */
export function LogList({ groups, open, end }: { groups: { value: Group; label: string }[]; open?: (l: Happened, zone: string) => void; end?: ReactNode }) {
  const { t } = useTexts(), { who, what, about, when, language } = useHappened();
  const [group, setGroup] = useState<Group>(""), [most, setMost] = useState(8), [log, setLog] = useState<Log>(), [error, setError] = useState<Refused>(), [turn, setTurn] = useState(0);
  const page = Math.ceil(most / 50); // the service gives 50 lines at once
  useEffect(() => {
    let here = true;
    call<Log>("GET", `/safety/log?group=${group}&page=${page}&language=${language}`).then((l) => here && (setError(undefined), setLog((old) => (page > 1 && old ? { ...l, lines: [...old.lines.slice(0, (page - 1) * 50), ...l.lines] } : l))), (e: Refused) => here && setError(e));
    return () => void (here = false);
  }, [group, page, language, turn]);
  return (
    <>
      <Chips label={t("safety.simple.show")} value={group} options={groups} set={(g) => (setGroup(g), setMost(8), setLog(undefined))} />
      <Wrong error={error} again={() => setTurn((n) => n + 1)} />
      {!log && !error && <Busy />}
      {log && !log.lines.length && <None icon="ok" title={t("safety.simple.empty")} />}
      {log && log.lines.length > 0 && (
        <Tile className="care-log">
          <ul aria-label={t("safety.simple.log")}>
            {log.lines.slice(0, most).map((l) => {
              const [icon, kind] = sign(l.what), at = <time dateTime={l.at}>{when(l.at, log.zone)}</time>;
              const inner = <><Badge icon={icon} kind={kind} size={44} /><b><bdi>{who(l)}</bdi></b><span>{what(l)}{about(l) && <>: <bdi>{about(l)}</bdi></>}</span>{at}</>;
              return <li key={l.n}>{open ? <button type="button" onClick={() => open(l, log.zone)}>{inner}</button> : <div>{inner}</div>}</li>;
            })}
          </ul>
          <div className="care-log__end">{most < log.lines.length || log.page < log.pages ? <Btn kind="ghost" icon="down" onClick={() => setMost(most + 12)}>{t("safety.simple.more")}</Btn> : <span />}{end}</div>
        </Tile>
      )}
    </>
  );
}
