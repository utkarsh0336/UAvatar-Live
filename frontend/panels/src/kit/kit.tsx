import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { Dialog } from "../../../src/components/Dialog";
import { GATES, gateOf, MOD_NAME, type GateState, type PanelId, type Release, type Row, type Status } from "../model";
import { Icon, type IconName } from "./icons";
import { go, useKit } from "./state";

/* ---------- small parts ---------- */
export const A = ({ to, children, className, ...rest }: { to: string; children: ReactNode; className?: string; "aria-label"?: string; title?: string }) => <a href={`#${to}`} className={className} {...rest}>{children}</a>;

/** One button for everything. `why`: it cannot be used now, and this is the reason; a press on it says so. */
export function Btn({ children, icon, v, small, why, to, on, label, type = "button", onClick, disabled }: { children?: ReactNode; icon?: IconName; v?: "main" | "quiet" | "bad" | "bad-main"; small?: boolean; why?: string; to?: string; on?: boolean; label?: string; type?: "button" | "submit"; onClick?: () => void; disabled?: boolean }) {
  const { act } = useKit();
  const cls = ["btn", v === "main" && "main-do", v === "quiet" && "quiet", v?.startsWith("bad") && "bad", v === "bad-main" && "main-do", small && "sm", !children && "icon", on && "on"].filter(Boolean).join(" ");
  const inside = <>{icon && <Icon name={icon} size={small ? 14 : 16} />}{children}</>;
  if (to && !why) return <a className={cls} href={`#${to}`} aria-label={label} title={label}>{inside}</a>;
  return <button type={why ? "button" : type} className={cls} disabled={disabled} aria-disabled={why ? true : undefined} aria-pressed={on} aria-label={label} title={why ?? label} onClick={why ? () => act({ t: "say", text: why, kind: "info" }) : onClick}>{inside}</button>;
}

const SIGN: Record<string, [IconName, string]> = {
  Draft: ["ring", "off"], "In Development": ["half", ""], Submitted: ["send", "cue"], "Under Review": ["eye", "cue"], "Changes Requested": ["back", "warn"], Approved: ["check", "ok"], "Ready for Release": ["checks", "ok"], Live: ["live", "ok"], Retired: ["minus", "off"], "Rolled Back": ["undo", "bad"],
  Active: ["check", "ok"], Trial: ["clock", "cue"], Suspended: ["pause", "bad"], Invited: ["send", "cue"], Waiting: ["clock", "warn"], Declined: ["close", "bad"], Testing: ["eye", "cue"], "In review": ["eye", "cue"], Refused: ["close", "bad"], Eligible: ["check", "ok"], Blocked: ["lock", "bad"], "Needs repair": ["tool", "warn"], Candidate: ["half", "cue"], Running: ["play", "now"], Done: ["check", "ok"], Stopped: ["pause", "warn"], Failed: ["alert", "bad"], Open: ["ring", "warn"], "Ready for retest": ["back", "cue"], Resolved: ["check", "ok"], Investigating: ["search", "warn"], Watching: ["eye", "cue"], "With Dev": ["tool", "cue"], Closed: ["check", "off"], Healthy: ["check", "ok"], Busy: ["gauge", "warn"], "Not answering": ["alert", "bad"], Good: ["check", "ok"], "Weak line": ["alert", "warn"], Reconnecting: ["back", "warn"], Paid: ["check", "ok"], Overdue: ["alert", "bad"], "In use": ["play", "ok"], Idle: ["pause", "off"], Paused: ["pause", "warn"], "In development": ["half", ""], Planned: ["ring", "off"], On: ["check", "ok"], Off: ["minus", "off"], Certified: ["medal", "ok"], "Changes requested": ["back", "warn"], Summary: ["doc", "off"], Pass: ["check", "ok"], Fail: ["close", "bad"], "Not tested": ["ring", "off"], High: ["up", "bad"], Medium: ["sort", "warn"], Low: ["down", "off"], Draftlike: ["ring", "off"], Offline: ["pause", "bad"], Online: ["live", "ok"],
};
/** A state is always a sign and a word; the colour only helps. */
export function St({ v, text }: { v: Status | string; text?: string }) { const [icon, tone] = SIGN[v] ?? ["ring", "off"]; return <span className={`st ${tone}`}><Icon name={icon} size={14} />{text ?? v}</span>; }
export const Tag = ({ children, v }: { children: ReactNode; v?: "ok" | "warn" | "bad" | "now" }) => <span className={`tag ${v ?? ""}`}>{children}</span>;
/** Where a result comes from. What is no proof has the colour for “careful”. */
export const Proof = ({ v }: { v: string }) => <Tag v={v === "Stand-in" ? "warn" : undefined}>{v}</Tag>;

/** The signature of the system: the fingerprint of one exact version, drawn as a little waveform. Another content has another wave. */
export function Seal({ fp, big }: { fp: string; big?: boolean }) {
  return <span className={`seal${big ? " big" : ""}`} title={`Fingerprint ${fp}`}><svg width={big ? 30 : 22} height={big ? 18 : 12} viewBox="0 0 22 12" aria-hidden="true">{[...fp].map((c, i) => { const h = 2 + (parseInt(c, 16) / 15) * 10; return <rect key={i} x={i * 2.8} y={6 - h / 2} width="1.800" height={h} rx=".6" fill="currentColor" />; })}</svg><span className="sr">Fingerprint </span>{fp.slice(0, 4)}·{fp.slice(4)}</span>;
}
/** An avatar: a square with the signal of the brand mark. A person: a round one. */
export const Face = ({ name, l }: { name: string; l?: boolean }) => <span className={`face${l ? " l" : ""}`} aria-hidden="true">{name[0]}</span>;
export const Man = ({ name }: { name: string }) => <span className="face man" aria-hidden="true" data-i={name.split(" ").map((x) => x[0]).slice(0, 2).join("")} />;
export const Who = ({ name, sub, avatar }: { name: string; sub?: string; avatar?: boolean }) => <span className="row">{avatar ? <Face name={name} /> : <Man name={name} />}<span>{name}{sub && <small style={{ display: "block" }}>{sub}</small>}</span></span>;
export const Kv = ({ rows }: { rows: [string, ReactNode][] }) => <dl className="kv">{rows.map(([k, v]) => <div key={k} style={{ display: "contents" }}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>;
export const Note = ({ children, v, icon = "info" }: { children: ReactNode; v?: "warn" | "bad" | "ok"; icon?: IconName }) => <div className={`note ${v ?? ""}`}><Icon name={v === "warn" || v === "bad" ? "alert" : v === "ok" ? "check" : icon} size={15} /><div>{children}</div></div>;
export const Blank = ({ icon = "inbox", title, children, action }: { icon?: IconName; title: string; children?: ReactNode; action?: ReactNode }) => <div className="blank"><Icon name={icon} size={24} /><b>{title}</b>{children && <p>{children}</p>}{action && <div className="row wrap">{action}</div>}</div>;
export const Box = ({ title, note, actions, children, full, id }: { title?: ReactNode; note?: ReactNode; actions?: ReactNode; children: ReactNode; full?: boolean; id?: string }) => <section className="box" id={id}>{title && <div className="box__h"><div><h2>{title}</h2>{note && <p>{note}</p>}</div>{actions && <div className="row wrap">{actions}</div>}</div>}<div className={`box__b${full ? " full" : ""}`}>{children}</div></section>;

export interface Stat { k: string; v: ReactNode; sub?: ReactNode; to?: string; tone?: "bad" | "warn" }
/** One ruled strip of figures; each of them leads to where it comes from. */
export const Stats = ({ items }: { items: Stat[] }) => <div className="stats">{items.map((x) => { const inside = <><span className="stats__k">{x.k}</span><span className="stats__v"><b>{x.v}</b>{x.sub && <small>{x.sub}</small>}</span></>; return x.to ? <a key={x.k} href={`#${x.to}`} className={x.tone}>{inside}</a> : <div key={x.k} className={x.tone}>{inside}</div>; })}</div>;
export function Meter({ v, max, label, unit = "", thin }: { v: number; max: number; label?: ReactNode; unit?: string; thin?: boolean }) {
  const p = max ? Math.min(100, (v / max) * 100) : 0;
  return <div className={`meter ${v >= max ? "bad" : p >= 85 ? "warn" : ""}${thin ? " thin" : ""}`}>{label !== undefined && <span>{label && <span>{label}</span>}{!(thin && label) && <span className="mut nw">{unit}{v.toLocaleString("en")} of {unit}{max.toLocaleString("en")}</span>}</span>}<div role="meter" aria-valuenow={v} aria-valuemin={0} aria-valuemax={max} aria-label={(typeof label === "string" && label) || "Used"}><i style={{ width: `${p}%` }} /></div></div>;
}
export const Bars = ({ rows }: { rows: { k: ReactNode; v: number; text: string; bad?: boolean }[] }) => { const max = Math.max(...rows.map((r) => r.v), 1); return <ul className="bars">{rows.map((r, i) => <li key={i} className={r.bad ? "bad" : ""}><span>{r.k}</span><div><i style={{ width: `${(r.v / max) * 100}%` }} /></div><span className="num">{r.text}</span></li>)}</ul>; };

/* ---------- fields ---------- */
export const Field = ({ label, hint, err, children }: { label: string; hint?: ReactNode; err?: string; children: ReactNode }) => <label className={`field${err ? " err" : ""}`}><span>{label}</span>{children}{(err || hint) && <small>{err || hint}</small>}</label>;
export const Text = ({ value, set, area, ph, label }: { value: string; set: (v: string) => void; area?: boolean; ph?: string; label?: string }) => area ? <textarea className="in" value={value} placeholder={ph} aria-label={label} onChange={(e) => set(e.target.value)} /> : <input className="in" value={value} placeholder={ph} aria-label={label} onChange={(e) => set(e.target.value)} />;
export const Pick = ({ value, set, of, label, soft, fit }: { value: string; set: (v: string) => void; of: (string | [string, string])[]; label?: string; soft?: boolean; fit?: boolean }) => <select className={`in${soft ? " soft" : ""}${fit ? " fit" : ""}`} value={value} aria-label={label} onChange={(e) => set(e.target.value)}>{of.map((o) => { const [v, t] = typeof o === "string" ? [o, o] : o; return <option key={v} value={v}>{t}</option>; })}</select>;
export function Switch({ on, set, children, why, label }: { on: boolean; set: (v: boolean) => void; children?: ReactNode; why?: string; label?: string }) { const { act } = useKit(); return <button type="button" role="switch" aria-checked={on} aria-label={label} aria-disabled={why ? true : undefined} title={why} className="switch" style={why ? { opacity: 0.6, cursor: "not-allowed" } : undefined} onClick={() => (why ? act({ t: "say", text: why, kind: "info" }) : set(!on))}><i />{children}</button>; }
export const Range = ({ label, v, set, min = 0, max = 100, ends, show }: { label: string; v: number; set: (v: number) => void; min?: number; max?: number; ends?: [string, string]; show?: string }) => <label className="field"><span className="row between"><span>{label}</span><span className="mut">{show ?? v}</span></span><input type="range" min={min} max={max} value={v} onChange={(e) => set(+e.target.value)} />{ends && <small className="row between"><span>{ends[0]}</span><span>{ends[1]}</span></small>}</label>;
export const Seg = ({ value, set, of, label }: { value: string; set: (v: string) => void; of: (string | [string, string])[]; label: string }) => <div className="seg" role="group" aria-label={label}>{of.map((o) => { const [v, t] = typeof o === "string" ? [o, o] : o; return <button key={v} type="button" aria-pressed={v === value} onClick={() => set(v)}>{t}</button>; })}</div>;

/* ---------- tabs ---------- */
export type TabDef = [string, string, number?];
/** The tab stands in the address (the part after the last --), so a link opens it; choosing one does not fill the way back. */
export function Tabs({ of, value, set }: { of: TabDef[]; value: string; set: (v: string) => void }) {
  const key = (e: KeyboardEvent) => { const i = of.findIndex(([id]) => id === value), n = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? of.length - 1 : -9; if (n === -9) return; e.preventDefault(); const at = (n + of.length) % of.length; set(of[at]![0]); (e.currentTarget.children[at] as HTMLElement).focus(); };
  return <div className="tabs" role="tablist" onKeyDown={key}>{of.map(([id, name, n]) => <button key={id} type="button" role="tab" aria-selected={id === value} tabIndex={id === value ? 0 : -1} onClick={() => set(id)}>{name}{n !== undefined && <em>{n}</em>}</button>)}</div>;
}
export function useTab(of: TabDef[], base: string, index = 0): [string, (v: string) => void] { const { args } = useKit(), got = args[index]; return [of.some(([id]) => id === got) ? got! : of[0]![0], (v) => go(`${base}--${v}`, true)]; }

/* ---------- dialog and drawer: the project's own native dialog, dressed by kit.css ---------- */
export function Sheet({ open, close, title, children, foot, kind = "dialog" }: { open: boolean; close: () => void; title: string; children: ReactNode; foot?: ReactNode; kind?: "dialog" | "drawer" | "nav" | "wide" | "finder" }) {
  return <div className={kind}><Dialog open={open} title={title} onClose={close}><div className="sheet__b">{children}</div>{foot && <div className="sheet__f">{foot}</div>}</Dialog></div>;
}
/** A question before something that is hard to take back. `word`: has to be typed first. */
export function Ask({ open, close, title, children, yes, run, bad, word, why, note, setNote, noteLabel }: { open: boolean; close: () => void; title: string; children?: ReactNode; yes: string; run: () => void; bad?: boolean; word?: string; why?: string; note?: string; setNote?: (v: string) => void; noteLabel?: string }) {
  const [typed, type] = useState("");
  useEffect(() => { if (open) type(""); }, [open]);
  const stop = word && typed.trim().toLowerCase() !== word.toLowerCase() ? `Type “${word}” first.` : why;
  return <Sheet open={open} close={close} title={title} foot={<><Btn onClick={close}>Cancel</Btn><Btn v={bad ? "bad-main" : "main"} why={stop} onClick={() => { run(); close(); }}>{yes}</Btn></>}>{children}{setNote && <Field label={noteLabel ?? "Reason"}><Text area value={note ?? ""} set={setNote} /></Field>}{word && <Field label={`Type “${word}” to go on`}><Text value={typed} set={type} /></Field>}</Sheet>;
}
/** A small menu at its button. Esc, a click beside it or the focus leaving it closes it. */
export function Pop({ button, children, left, label }: { button: (p: { onClick: () => void; "aria-expanded": boolean }) => ReactNode; children: (close: () => void) => ReactNode; left?: boolean; label: string }) {
  const [open, setOpen] = useState(false), box = useRef<HTMLDivElement>(null);
  useEffect(() => { if (!open) return; const off = (e: Event) => !box.current?.contains(e.target as Node) && setOpen(false); addEventListener("pointerdown", off); addEventListener("focusin", off); return () => { removeEventListener("pointerdown", off); removeEventListener("focusin", off); }; }, [open]);
  const key = (e: KeyboardEvent) => { if (e.key === "Escape" && open) { e.stopPropagation(); setOpen(false); box.current?.querySelector("button")?.focus(); return; } if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return; const all = [...(box.current?.querySelectorAll<HTMLElement>(".menu button:not(:disabled), .menu a") ?? [])]; if (!all.length || !open) return; e.preventDefault(); const i = all.indexOf(document.activeElement as HTMLElement); all[(i + (e.key === "ArrowDown" ? 1 : -1) + all.length) % all.length]!.focus(); };
  return <div className={`pop${left ? " left" : ""}`} ref={box} onKeyDown={key}>{button({ onClick: () => setOpen(!open), "aria-expanded": open })}{open && <div className="pop__c" role="group" aria-label={label}>{children(() => setOpen(false))}</div>}</div>;
}

/* ---------- table ---------- */
export interface Col { k: string; h: string; r?: (x: any) => ReactNode; n?: boolean; s?: (x: any) => string | number; w?: string }
/** Short names in the data, written out in a filter. */
const NAMES: Record<string, string> = { ...MOD_NAME, all: "All modules", ...Object.fromEntries(GATES.map((g) => [g.id, g.name])) };
export interface Filter { k: string; h: string; of?: string[] }
/** Search, filters, sorting, and one block for each row on a phone. `to`: where a row leads. */
export function Table({ rows, cols, to, find, filters = [], empty, start, tools, name, size = 12 }: { rows: any[]; cols: Col[]; to?: (x: any) => string | undefined; find?: string[]; filters?: Filter[]; empty?: ReactNode; start?: [string, 1 | -1]; tools?: ReactNode; name: string; size?: number }) {
  const [q, setQ] = useState(""), [pick, setPick] = useState<Record<string, string>>({}), [sort, setSort] = useState<[string, 1 | -1] | undefined>(start), [show, setShow] = useState(size), { preview } = useKit();
  const val = (x: any, k: string) => { const c = cols.find((y) => y.k === k); return c?.s ? c.s(x) : x[k]; };
  const list = useMemo(() => {
    const has = rows.filter((x) => filters.every((f) => !pick[f.k] || (Array.isArray(x[f.k]) ? x[f.k].includes(pick[f.k]) : String(x[f.k]) === pick[f.k])) && (!q || (find ?? ["name"]).some((k) => String(x[k]).toLowerCase().includes(q.toLowerCase()))));
    return sort ? [...has].sort((a, b) => { const x = val(a, sort[0]), y = val(b, sort[0]); return sort[1] * (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), "en", { numeric: true })); }) : has;
  }, [rows, pick, q, sort, cols]);
  const none = preview === "empty" ? [] : list, clear = () => { setQ(""); setPick({}); }, on = q || Object.values(pick).some(Boolean);
  return <>
    {(find || filters.length > 0 || tools) && <div className="tools">
      {find && <div className="find"><Icon name="search" size={14} /><input className="in" type="search" value={q} placeholder={`Search ${name}`} aria-label={`Search ${name}`} onChange={(e) => setQ(e.target.value)} /></div>}
      {filters.map((f) => <Pick key={f.k} soft fit label={f.h} value={pick[f.k] ?? ""} set={(v) => setPick({ ...pick, [f.k]: v })} of={[["", `${f.h}: all`], ...(f.of ?? [...new Set(rows.flatMap((x) => x[f.k]).filter(Boolean).map(String))].sort()).map((v): [string, string] => [v, NAMES[v] ?? v])]} />)}
      {on ? <Btn v="quiet" small onClick={clear}>Clear</Btn> : null}{tools}
      <span className="sub nw" role="status">{none.length === rows.length ? `${rows.length} ${name}` : `${none.length} of ${rows.length} ${name}`}</span>
    </div>}
    {none.length === 0 ? (empty && !on && preview !== "empty" ? empty : <Blank icon={on ? "search" : "inbox"} title={on ? "Nothing fits these filters" : `No ${name} yet`} action={on ? <Btn small onClick={clear}>Clear filters</Btn> : undefined}>{on ? "Search for something else, or take a filter away." : "New ones appear here."}</Blank>) :
      <div className="tw"><table className="stack"><caption className="sr">{name}</caption><thead><tr>{cols.map((c) => <th key={c.k} className={c.n ? "num" : ""} style={{ width: c.w }} aria-sort={sort?.[0] === c.k ? (sort[1] === 1 ? "ascending" : "descending") : undefined}>{c.h ? <button type="button" onClick={() => setSort(sort?.[0] === c.k ? [c.k, sort[1] === 1 ? -1 : 1] : [c.k, 1])}>{c.h}<Icon name={sort?.[0] === c.k ? (sort[1] === 1 ? "up" : "down") : "sort"} size={12} /></button> : <span className="sr">Actions</span>}</th>)}</tr></thead>
        <tbody>{none.slice(0, show).map((x) => { const t = to?.(x); return <tr key={x.id} className={t ? "go" : ""}>{cols.map((c, i) => <td key={c.k} data-l={c.h} className={c.n ? "num" : ""}>{i === 0 && t ? <a className="name" href={`#${t}`}>{c.r ? c.r(x) : x[c.k]}</a> : i === 0 ? <span className="name">{c.r ? c.r(x) : x[c.k]}</span> : c.r ? c.r(x) : x[c.k]}</td>)}</tr>; })}</tbody></table></div>}
    {none.length > show && <div className="row" style={{ justifyContent: "center", padding: 8 }}><Btn small v="quiet" onClick={() => setShow(show + size)}>Show {Math.min(size, none.length - show)} more</Btn></div>}
  </>;
}

/* ---------- the release: line, gates, history ---------- */
const STOPS = ["Dev", "Quality", "Admin", "Staging", "Live"];
/** How far a version is: 0 to 4, and what is wrong with it. */
export function stand(r: Release): { now: number; kind: "now" | "stop" | "done" } {
  const i: Record<Status, number> = { Draft: 0, "In Development": 0, Submitted: 1, "Under Review": 1, "Changes Requested": 1, Approved: 2, "Ready for Release": r.share >= 0 ? 4 : 3, Live: 5, Retired: r.released ? 5 : 1, "Rolled Back": 4 };
  return { now: i[r.status], kind: ["Changes Requested", "Rolled Back"].includes(r.status) || (r.status === "Retired" && !r.released) ? "stop" : i[r.status] > 4 ? "done" : "now" };
}
export const Mini = ({ r }: { r: Release }) => { const { now, kind } = stand(r); return <span className="mini" role="img" aria-label={`At ${STOPS[Math.min(now, 4)]}`}>{STOPS.map((x, i) => <i key={x} className={i < now ? "done" : i === now ? kind : ""} />)}</span>; };
export function Line({ r }: { r: Release }) {
  const { now, kind } = stand(r), by = (panel: PanelId, kindOf?: string) => [...r.steps].reverse().find((x) => x.panel === panel && (!kindOf || x.kind === kindOf));
  const text = [by("dev")?.at, r.certified ? `Certified ${r.certified.at}` : r.status === "Under Review" ? "Testing" : r.status === "Submitted" ? "Waits for a tester" : r.status === "Changes Requested" ? "Sent back" : "", r.released ? `Approved ${r.released.at}` : r.status === "Approved" ? "Waits for a decision" : "", r.share >= 0 || now > 3 ? "Passed" : r.status === "Ready for Release" ? "Waits for Live" : "", r.status === "Live" ? "All calls" : r.share > 0 ? `${r.share} % of calls` : r.status === "Rolled Back" ? "Rolled back" : r.status === "Retired" && r.released ? "Replaced" : ""];
  return <ol className="line">{STOPS.map((x, i) => <li key={x} className={i < now ? "done" : i === now ? kind : ""}><span>{x}</span><small>{text[i] || "Not yet"}</small></li>)}</ol>;
}
const CELL: Record<GateState, [string, IconName, string]> = { pass: ["ok", "check", "passed"], fail: ["bad", "close", "failed"], part: ["part", "half", "partly tested"], unproven: ["part", "alert", "tested, proof missing"], open: ["", "minus", "not tested"] };
export const GateCell = ({ r, id }: { r: Release; id: (typeof GATES)[number]["id"] }) => { const g = gateOf(r, id), [cls, icon, say] = CELL[g.state]; return <span className={`cell ${cls}`} title={`${g.done} of ${g.all} proven: ${say}`}><span className="row" style={{ gap: 4 }}><Icon name={icon} size={12} />{g.done}/{g.all}<span className="sr"> {say}</span></span></span>; };
/** Versions against gates. The row leads to the version, the column says what is missing. */
export function GateTable({ list, to }: { list: Release[]; to: (r: Release) => string }) {
  return <div className="tw" tabIndex={0} role="region" aria-label="Gates" style={{ padding: "0 10px 10px" }}><table className="gates" style={{ minWidth: 620 }}><caption className="sr">Gates of each version</caption><thead><tr style={{ background: "none" }}><th style={{ paddingInlineStart: 2 }}>Version</th>{GATES.map((g) => <th key={g.id} style={{ padding: "0 2px", textAlign: "center" }}>{g.name.split(" ")[0]}</th>)}</tr></thead><tbody>{list.map((r) => <tr key={r.id}><td style={{ border: 0, padding: "2px 8px 2px 2px", height: 30 }}><A to={to(r)} className="name">{r.title}</A></td>{GATES.map((g) => <td key={g.id} style={{ border: 0, padding: 0, height: 30 }}><GateCell r={r} id={g.id} /></td>)}</tr>)}</tbody></table></div>;
}
export const Past = ({ r, max }: { r: Release; max?: number }) => <ol className="past">{[...r.steps].reverse().slice(0, max).map((x, i) => <li key={i} className={x.kind ?? ""}><span>{x.text}</span><span className="sub row wrap" style={{ gap: 6 }}>{x.at} · {x.who} · {x.panel[0]!.toUpperCase() + x.panel.slice(1)} <Seal fp={x.fp} /></span></li>)}</ol>;
export const Ver = ({ r }: { r: Release }) => <span className="row"><Face name={r.title} /><span>{r.title}<small className="mut">{r.changes[0]}</small></span></span>;

/* ---------- a page ---------- */
export interface PageProps { title: string; say?: ReactNode; actions?: ReactNode; up?: [string, string][]; children: ReactNode; tabs?: TabDef[]; tab?: string; setTab?: (v: string) => void; mark?: ReactNode; right?: boolean }
/** Head, way back, tabs, and the five states a page can be in. The demo menu can show each of them on every page. */
export function Page({ title, say, actions, up = [], children, tabs, tab, setTab, mark }: PageProps) {
  const { preview, setPreview, path, act, who, panel } = useKit(), head = useRef<HTMLHeadingElement>(null), first = useRef(true), last = up[up.length - 1];
  const base = path.split("--").slice(0, up.length ? 2 : 1).join("--");
  useEffect(() => { document.title = `${title} · ${panel[0]!.toUpperCase() + panel.slice(1)} · UAvatar`; if (!first.current) head.current?.focus({ preventScroll: true }); first.current = false; document.querySelector(".main")?.scrollTo(0, 0); }, [base]);
  return <>
    {last && <nav className="crumbs" aria-label="Where you are"><A to={last[1]} className="back"><Icon name="arrowLeft" size={14} />Back</A>{up.map(([n, to]) => <span key={to} className="row" style={{ gap: 4 }}><A to={to}>{n}</A><Icon name="chevronRight" size={12} /></span>)}<span aria-current="page">{title}</span></nav>}
    <header className="head"><div className="head__t"><div className="row wrap"><h1 ref={head} tabIndex={-1}>{title}</h1>{mark}</div>{say && <p>{say}</p>}</div>{actions && preview !== "denied" && <div className="row wrap">{actions}</div>}</header>
    {tabs && preview !== "denied" && <Tabs of={tabs} value={tab!} set={setTab!} />}
    {preview === "loading" ? <div className="box"><div className="box__b skel" role="status" aria-label="Loading">{[38, 92, 84, 88, 62, 90, 71, 86].map((w, i) => <i key={i} style={{ width: `${w}%` }} />)}</div></div>
      : preview === "error" ? <div className="box"><Blank icon="alert" title="This page could not be loaded" action={<><Btn v="main" onClick={() => setPreview("normal")}>Try again</Btn><Btn onClick={() => act({ t: "say", text: "Noted for the operations team (simulated).", kind: "ok" })}>Report it</Btn></>}>The service did not answer within ten seconds. Nothing you entered is lost.</Blank></div>
        : preview === "denied" ? <NoAccess title={title} role={who.role} />
          : preview === "empty" ? <div className="box"><Blank title={`Nothing in ${title} yet`} action={<Btn onClick={() => setPreview("normal")}>Show the demo data</Btn>}>This is how the page looks before the first entry.</Blank></div> : children}
  </>;
}
export function NoAccess({ title, role }: { title: string; role: string }) { const { act } = useKit(); return <div className="box"><Blank icon="lock" title={`${title} is closed for your role`} action={<Btn v="main" onClick={() => act({ t: "say", text: "The platform owner gets your request (simulated).", kind: "ok" })}>Ask for access</Btn>}>You are signed in as {role}. The platform owner decides who opens this page.</Blank></div>; }
/** Nobody has this id: an old link, or a demo that was set back. */
export const Gone = ({ what, to }: { what: string; to: string }) => <Page title="Not found" up={[[what, to]]}><div className="box"><Blank icon="search" title="This entry does not exist" action={<Btn v="main" to={to}>Back to {what}</Btn>}>It was removed, or the demo was set back to its beginning.</Blank></div></Page>;

/** A form in a drawer: fields from a list, one button. Everything that is typed stays until it is sent or closed. */
export interface FormField { k: string; h: string; of?: (string | [string, string])[]; area?: boolean; ph?: string; hint?: string; must?: boolean; v?: string }
export function Form({ open, close, title, fields, yes, run, top, why }: { open: boolean; close: () => void; title: string; fields: FormField[]; yes: string; run: (v: Record<string, string>) => void; top?: ReactNode; why?: string }) {
  const first = () => Object.fromEntries(fields.map((f) => [f.k, f.v ?? (f.of ? (typeof f.of[0] === "string" ? f.of[0] : f.of[0]![0]) : "")])), [v, setV] = useState<Record<string, string>>(first), [tried, setTried] = useState(false), id = useId();
  useEffect(() => { if (open) { setV(first()); setTried(false); } }, [open]);
  const miss = fields.filter((f) => f.must && !v[f.k]?.trim());
  const send = () => { setTried(true); if (!miss.length) { run(v); close(); } else document.getElementById(id + miss[0]!.k)?.querySelector<HTMLElement>(".in")?.focus(); };
  return <Sheet kind="drawer" open={open} close={close} title={title} foot={<><Btn onClick={close}>Cancel</Btn><Btn v="main" why={why} onClick={send}>{yes}</Btn></>}>{top}{fields.map((f) => <div key={f.k} id={id + f.k}><Field label={f.h + (f.must ? "" : " (optional)")} hint={f.hint} err={tried && f.must && !v[f.k]?.trim() ? `${f.h} is needed.` : undefined}>{f.of ? <Pick value={v[f.k]!} set={(x) => setV({ ...v, [f.k]: x })} of={f.of} /> : <Text area={f.area} ph={f.ph} value={v[f.k] ?? ""} set={(x) => setV({ ...v, [f.k]: x })} />}</Field></div>)}</Sheet>;
}
export const find = (list: Row[] | undefined, id?: string) => list?.find((x) => x.id === id);
