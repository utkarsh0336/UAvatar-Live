import { useEffect, useRef, useState } from "react";
import { useCall } from "../../kit/api";
import { Btn, Chips, Line, Lines, None, Quiet, Sheet, Switch } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, Select, TextInput, Wrong } from "../../kit/ui";
import type { Step } from "./Board";
import { drawShown, readDrawing, type Drawing } from "./drawn";
import { pictureOf } from "./picture";

const BOX = { x: 24, y: 20, w: 752, h: 460 };
/** What the class will see, small. */
export function Small({ target, words }: { target: string; words?: string }) {
  const { t } = useTexts(), canvas = useRef<HTMLCanvasElement>(null), [came, setCame] = useState(0), drawing = readDrawing(target);
  useEffect(() => {
    const c = canvas.current?.getContext("2d"), d = readDrawing(target);
    if (!c) return;
    c.fillStyle = "#15191f";
    c.fillRect(0, 0, 800, 500);
    if (d) drawShown(c, d, BOX, 1, d.kind === "picture" ? pictureOf(d.id, () => setCame((n) => n + 1)) : null);
  }, [target, came]);
  return <canvas ref={canvas} className="ls-small" width={800} height={500} role="img" aria-label={words || (drawing ? t(`lessons.show.${drawing.kind}`) : t("lessons.show.none"))} />;
}

type Kind = Drawing["kind"];
const KINDS: Kind[] = ["line", "triangle", "bars", "plane", "picture"];
/** Its fields as they are typed. What is not a number yet is no drawing yet. */
type Typed = { low: string; high: string; marks: string; a: string; b: string; c: string; unit: string; rows: [string, string, string][]; joined: boolean; id: string; words: string };
const EMPTY: Typed = { low: "0", high: "10", marks: "", a: "3", b: "4", c: "5", unit: "cm", rows: [["", "", ""], ["", "", ""]], joined: false, id: "", words: "" };
const value = (s: string) => (s.trim() ? Number(s.trim().replace("−", "-").replace(",", ".")) : NaN);
const typed = (d: Drawing | null): Typed => !d ? EMPTY : d.kind === "line" ? { ...EMPTY, low: String(d.low), high: String(d.high), marks: d.marks.join("; ") }
  : d.kind === "triangle" ? { ...EMPTY, a: String(d.sides[0]), b: String(d.sides[1]), c: String(d.sides[2]), unit: d.unit }
  : d.kind === "bars" ? { ...EMPTY, rows: d.bars.map((x) => [x.name, String(x.value), ""]) }
  : d.kind === "plane" ? { ...EMPTY, rows: d.points.map((p) => [p.name, String(p.x), String(p.y)]), joined: d.joined } : { ...EMPTY, id: d.id, words: d.words };
/** The drawing of these fields, or null as long as it cannot be drawn. The service checks it again (shown.py). */
export function made(kind: Kind | undefined, f: Typed): Drawing | null {
  const all = (...v: number[]) => v.every(Number.isFinite), rows = f.rows.filter((r) => r.some((x) => x.trim()));
  if (kind === "line") {
    const low = value(f.low), high = value(f.high), marks = f.marks.split(/[;\s]+/).filter(Boolean).map(value);
    return all(low, high, ...marks) && Number.isInteger(low) && Number.isInteger(high) && high - low >= 2 && high - low <= 40 && marks.length <= 6 && marks.every((m) => m >= low && m <= high) ? { kind, low, high, marks } : null;
  }
  if (kind === "triangle") {
    const sides: [number, number, number] = [value(f.a), value(f.b), value(f.c)], [s, m, l] = [...sides].sort((x, y) => x - y);
    return all(...sides) && s > 0 && s + m > l * 1.0001 && s / l >= 0.05 ? { kind, sides, unit: f.unit.trim() } : null;
  }
  if (kind === "bars") {
    const bars = rows.map(([name, v]) => ({ name: name.trim(), value: value(v) }));
    return bars.length >= 2 && bars.every((b) => b.name && b.value >= 0) && bars.some((b) => b.value > 0) ? { kind, bars } : null;
  }
  if (kind === "plane") {
    const points = rows.map(([name, x, y]) => ({ name: name.trim(), x: value(x), y: value(y) }));
    return points.length && points.every((p) => Math.abs(p.x) <= 10 && Math.abs(p.y) <= 10) ? { kind, points, joined: f.joined } : null;
  }
  return kind === "picture" && f.id && f.words.trim().length > 2 ? { kind, id: f.id, words: f.words.trim() } : null;
}

/** A picture or a drawing becomes a step of the lesson, on a page of the board of its own. `places`: after which page it can stand. */
export function ShowForm({ avatar, step, places, onClose, done }: { avatar: string; step?: Step; places: { value: string; label: string }[]; onClose: () => void; done: (s: { target: string; say: string }, place: string) => void }) {
  const { t } = useTexts(), old = readDrawing(step?.target), [kind, setKind] = useState<Kind | undefined>(old?.kind), [f, setF] = useState<Typed>(() => typed(old)), [say, setSay] = useState(step?.say ?? ""), [place, setPlace] = useState(places.at(-1)?.value ?? "");
  const shelf = useCall<{ id: string; title: string; words: string }[]>(kind === "picture" ? `/lessons/pictures?avatar_id=${avatar}` : ""), put = (x: Partial<Typed>) => setF((o) => ({ ...o, ...x })), drawing = made(kind, f), target = drawing ? JSON.stringify(drawing) : "";
  const field = (key: "low" | "high" | "marks" | "a" | "b" | "c" | "unit", more: object = {}) => <TextInput label={t(`lessons.show.${key}`)} value={f[key]} dir="ltr" inputMode={key === "unit" || key === "marks" ? "text" : "decimal"} maxLength={key === "marks" ? 60 : 8} onChange={(e) => put({ [key]: e.target.value })} {...more} />;
  const cell = (i: number, n: 0 | 1 | 2, key: string) => <TextInput label={t(`lessons.show.${key}`)} value={f.rows[i][n]} dir={n ? "ltr" : "auto"} inputMode={n ? "decimal" : "text"} maxLength={n ? 9 : kind === "bars" ? 14 : 3} onChange={(e) => put({ rows: f.rows.map((r, k) => (k === i ? (r.map((x, m) => (m === n ? e.target.value : x)) as Typed["rows"][number]) : r)) })} />;
  return (
    <Sheet title={t(step ? "lessons.show.change" : "lessons.show.new")} width={620} onClose={onClose} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" disabled={!drawing} onClick={() => done({ target, say: say.trim() }, place)}>{t(step ? "lessons.show.take" : "lessons.show.add")}</Btn></>}>
      <Chips label={t("lessons.show.what")} value={kind} set={(k) => (setKind(k), put({ rows: EMPTY.rows }))} options={KINDS.map((k) => ({ value: k, label: t(`lessons.show.${k}`) }))} />
      {kind === "line" && <div className="ls-row">{field("low")}{field("high")}{field("marks", { optional: true })}</div>}
      {kind === "triangle" && <div className="ls-row">{field("a")}{field("b")}{field("c")}{field("unit", { optional: true })}</div>}
      {(kind === "bars" || kind === "plane") && f.rows.map((_, i) => <div className="ls-row" key={i}>{cell(i, 0, "name")}{kind === "bars" ? cell(i, 1, "value") : <>{cell(i, 1, "x")}{cell(i, 2, "y")}</>}</div>)}
      {(kind === "bars" || kind === "plane") && f.rows.length < 8 && <Btn small icon="plus" onClick={() => put({ rows: [...f.rows, ["", "", ""]] })}>{t(kind === "bars" ? "lessons.show.more_bar" : "lessons.show.more_point")}</Btn>}
      {kind === "plane" && <Line name={t("lessons.show.joined")} right={<Switch label={t("lessons.show.joined")} on={f.joined} set={(joined) => put({ joined })} />} />}
      {kind === "picture" && (shelf.error ? <Wrong error={shelf.error} again={shelf.again} /> : !shelf.data ? <Busy /> : !shelf.data.length ? <None icon="image" title={t("lessons.show.no_picture")}>{t("lessons.show.no_picture_sub")}</None>
        : <><Lines label={t("lessons.show.picture")}>{shelf.data.map((p) => <Line key={p.id} icon={p.id === f.id ? "ok" : "image"} name={p.title} onClick={() => put({ id: p.id, words: f.words || p.words.slice(0, 300) })} />)}</Lines>{f.id && <TextInput label={t("lessons.show.words")} value={f.words} maxLength={300} dir="auto" onChange={(e) => put({ words: e.target.value })} />}</>)}
      {drawing ? <Small target={target} /> : kind && (kind !== "picture") && <Quiet>{t(`lessons.show.not_yet.${kind}`)}</Quiet>}
      {drawing && <TextInput label={t("lessons.show.say")} optional value={say} maxLength={300} dir="auto" onChange={(e) => setSay(e.target.value)} />}
      {drawing && !step && places.length > 1 && <Select label={t("lessons.show.place")} value={place} onChange={(e) => setPlace(e.target.value)} options={places} />}
    </Sheet>
  );
}
