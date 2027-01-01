import { useEffect, useMemo, useRef, useState } from "react";
import { standIn } from "../../kit/api";
import { useTexts } from "../../kit/texts";
import { Button, Notice } from "../../kit/ui";
import { drawShown, PLACE, readDrawing, shownNow } from "./drawn";
import { pictureOf } from "./picture";

/**
 * The lesson on the smart board, as the class will see it: the trainer's own timeline (trainer/live/timeline.py, worked out by the service),
 * the board with what he writes, and Eitan in the real pictures of his poses from the service of module 1. Never a drawing of him:
 * without module 1 the board stands alone and the page says why. The frame is that of module 1: a stage of 1536 x 864.
 */
export interface Cue {
  at: number;
  seconds: number;
  step: string;
  what: "view" | "say" | "movement" | "write" | "wait" | "page";
  id: string;
}
interface Part {
  say: string;
  write: string;
}
export interface Step {
  id: string;
  event: string;
  say?: string;
  line?: number;
  color?: string;
  target?: string;
  wait?: number;
  parts?: Part[];
}
interface Stage {
  size: [number, number];
  board_glass: { left: number; top: number; right: number; bottom: number };
  text_area: { left: number; right: number; lines_y: number[]; letter_height: number };
}
export interface Teacher {
  poses: Record<string, { file: string; frame: [number, number, number, number] }>;
  ways: Record<string, [string, string]>;
}
export interface Shown {
  lesson: { title: string; steps: Step[] };
  cues: Cue[];
  length: number;
  avatar: string;
  stage: Stage;
  teacher: Teacher | null;
  why: string;
  avatar_name?: string;
  /** What each picture and drawing shows, in words. */
  shown?: Record<string, string>;
}

const INK: Record<string, string> = { white: "#f4f4f0", yellow: "#ffd447", blue: "#8ec5ff", green: "#9be7a4", red: "#ff9a8a" };
const LIGHT = 0.8;

/** What stands on the board at second t: the lines of the page, each as far as it is written, and a mark that is being drawn. */
export function boardAt(shown: Shown, t: number) {
  const steps = new Map(shown.lesson.steps.map((s) => [s.id, s]));
  let lines: { line: number; text: string; color: string; step: string }[] = [];
  let mark: { kind: "underline" | "circle" | "glow"; target: string; k: number } | null = null;
  for (const cue of shown.cues) {
    if (cue.at > t) break;
    const step = steps.get(cue.step);
    if (cue.what === "page") lines = [];
    if (cue.what !== "write" || !step) continue;
    const k = cue.seconds > 0 ? Math.min(1, (t - cue.at) / cue.seconds) : 1;
    if (step.event === "board.write") {
      const parts = step.parts ?? [];
      const n = Number(cue.id);
      const before = parts.slice(0, n).map((p) => p.write).join(" ");
      const piece = parts[n]?.write ?? "";
      const text = [before, piece.slice(0, Math.ceil(piece.length * k))].filter(Boolean).join(" ");
      const at = lines.findIndex((l) => l.step === step.id);
      const row = { line: step.line ?? lines.length + 1, text, color: INK[step.color ?? "white"] ?? INK.white, step: step.id };
      if (at >= 0) lines[at] = row;
      else lines = [...lines.filter((l) => l.line !== row.line), row];
    } else if (t < cue.at + Math.max(cue.seconds, LIGHT) + 1.5) {
      const kind = cue.id === "glow" ? "glow" : step.event === "board.circle" ? "circle" : step.event === "board.underline" ? "underline" : "glow";
      mark = { kind, target: step.target ?? "", k };
    }
  }
  return { lines, mark };
}

/** The pose he stands in at second t, and the next one while he moves: [from, to, share of the way]. */
export function poseAt(shown: Shown, t: number): [string, string, number] {
  const ways = shown.teacher?.ways ?? {};
  const first = shown.cues.find((c) => c.what === "movement" && ways[c.id]);
  let pose = first ? ways[first.id][0] : Object.keys(shown.teacher?.poses ?? {})[0] ?? "";
  for (const cue of shown.cues) {
    if (cue.at > t) break;
    if (cue.what !== "movement" || !ways[cue.id]) continue;
    const [from, to] = ways[cue.id];
    if (t < cue.at + cue.seconds) return [from, to, cue.seconds > 0 ? (t - cue.at) / cue.seconds : 1];
    pose = to;
  }
  return [pose, pose, 1];
}

/** The sentence he says at second t, for the caption under the board. */
export function sayingAt(shown: Shown, t: number): string {
  const steps = new Map(shown.lesson.steps.map((s) => [s.id, s]));
  const cue = [...shown.cues].reverse().find((c) => c.what === "say" && c.at <= t && t < c.at + c.seconds + 0.6);
  return cue ? steps.get(cue.step)?.say ?? "" : "";
}

function usePictures(shown: Shown) {
  const [pictures, setPictures] = useState<Record<string, HTMLImageElement>>({});
  useEffect(() => {
    if (!shown.teacher) return;
    const used = new Set<string>();
    for (const c of shown.cues) if (c.what === "movement" && shown.teacher.ways[c.id]) shown.teacher.ways[c.id].forEach((p) => used.add(p));
    if (!used.size) Object.keys(shown.teacher.poses).slice(0, 1).forEach((p) => used.add(p));
    const urls: string[] = [];
    let here = true;
    for (const pose of used) {
      if (!shown.teacher.poses[pose]) continue;
      fetch(`/school-api/lessons/board/${shown.avatar}/${pose}`, { credentials: "same-origin", headers: standIn.get() ? { "X-Stand-In": standIn.get() } : {} })
        .then((r) => (r.ok ? r.blob() : Promise.reject(new Error(String(r.status)))))
        .then((blob) => {
          const url = URL.createObjectURL(blob);
          urls.push(url);
          const picture = new Image();
          picture.onload = () => here && setPictures((p) => ({ ...p, [pose]: picture }));
          picture.src = url;
        })
        .catch(() => undefined);
    }
    return () => {
      here = false;
      urls.forEach((u) => URL.revokeObjectURL(u));
    };
  }, [shown]);
  return pictures;
}

/** The picture or drawing that stands on the board at second t: its step begins with its sentence. */
export function hangingAt(shown: Shown, t: number) {
  const says = new Map(shown.cues.filter((c) => c.what === "say" || c.what === "page").map((c) => [c.step, c.at]));
  return shownNow(shown.lesson.steps.map((s) => ({ ...s, start: says.get(s.id) ?? 0 })).filter((s) => says.has(s.id)), t);
}

function draw(ctx: CanvasRenderingContext2D, shown: Shown, t: number, pictures: Record<string, HTMLImageElement>, again: () => void) {
  const [width, height] = shown.stage.size;
  const glass = shown.stage.board_glass, area = shown.stage.text_area;
  const wall = ctx.createLinearGradient(0, 0, 0, height);
  wall.addColorStop(0, "#eceaf3");
  wall.addColorStop(1, "#d9d5e6");
  ctx.fillStyle = wall;
  ctx.fillRect(0, 0, width, height);
  ctx.fillStyle = "#3b3f48";
  ctx.fillRect(glass.left - 14, glass.top - 14, glass.right - glass.left + 28, glass.bottom - glass.top + 28);
  ctx.fillStyle = "#15191f";
  ctx.fillRect(glass.left, glass.top, glass.right - glass.left, glass.bottom - glass.top);

  const up = hangingAt(shown, t), drawing = up && readDrawing(up.step.target);
  if (up && drawing) drawShown(ctx, drawing, PLACE, Math.min(1, up.since / 0.6), drawing.kind === "picture" ? pictureOf(drawing.id, again) : null);
  const { lines, mark } = boardAt(shown, t);
  ctx.textBaseline = "middle";
  ctx.direction = "ltr"; // mathematics runs left to right on the board, whatever the language of the page
  ctx.textAlign = "left";
  ctx.font = `500 ${area.letter_height}px "Rubik Variable", system-ui, sans-serif`;
  const place = new Map<string, { x: number; y: number; w: number }>();
  for (const row of lines) {
    const y = area.lines_y[Math.min(area.lines_y.length, Math.max(1, row.line)) - 1];
    ctx.fillStyle = row.color;
    ctx.fillText(row.text, area.left, y, area.right - area.left);
    place.set(row.text, { x: area.left, y, w: Math.min(ctx.measureText(row.text).width, area.right - area.left) });
  }
  if (mark) {
    const row = [...lines].reverse().find((l) => mark.target && l.text.includes(mark.target)) ?? lines[lines.length - 1];
    const at = row && place.get(row.text);
    if (at) {
      let x = at.x, w = at.w;
      if (mark.target && row.text.includes(mark.target)) {
        x = at.x + ctx.measureText(row.text.slice(0, row.text.indexOf(mark.target))).width;
        w = ctx.measureText(mark.target).width;
      }
      ctx.strokeStyle = INK.yellow;
      ctx.lineWidth = 6;
      ctx.beginPath();
      if (mark.kind === "underline") {
        ctx.moveTo(x, at.y + area.letter_height * 0.62);
        ctx.lineTo(x + w * mark.k, at.y + area.letter_height * 0.62);
      } else if (mark.kind === "circle") {
        ctx.ellipse(x + w / 2, at.y, w / 2 + 24, area.letter_height * 0.7, 0, 0, Math.PI * 2 * mark.k);
      } else {
        ctx.globalAlpha = 0.28;
        ctx.fillStyle = INK.yellow;
        ctx.fillRect(x - 10, at.y - area.letter_height * 0.6, w + 20, area.letter_height * 1.2);
        ctx.globalAlpha = 1;
      }
      ctx.stroke();
    }
  }

  if (!shown.teacher) return;
  const [from, to, k] = poseAt(shown, t);
  const put = (pose: string, alpha: number) => {
    const picture = pictures[pose], frame = shown.teacher?.poses[pose]?.frame;
    if (!picture || !frame) return;
    ctx.globalAlpha = alpha;
    ctx.drawImage(picture, frame[0], frame[1], frame[2], frame[3]);
    ctx.globalAlpha = 1;
  };
  put(k >= 1 || from === to ? to : from, 1);
  if (from !== to && k > 0 && k < 1) put(to, k);
}

const clock = (s: number, language: string) => {
  const f = new Intl.NumberFormat(language, { minimumIntegerDigits: 2 });
  return `${Math.floor(s / 60)}:${f.format(Math.floor(s % 60))}`;
};

export function Board({ shown }: { shown: Shown }) {
  const { t, language } = useTexts();
  const dir = document.documentElement.dir === "rtl" ? "rtl" : "ltr";
  const canvas = useRef<HTMLCanvasElement>(null);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const pictures = usePictures(shown), [came, setCame] = useState(0); // came: a picture of the board has arrived
  const starts = useMemo(() => [...new Set(shown.cues.filter((c) => c.what === "say" || c.what === "write").map((c) => c.at))].sort((a, b) => a - b), [shown]);

  useEffect(() => {
    const ctx = canvas.current?.getContext("2d");
    if (ctx) draw(ctx, shown, time, pictures, () => setCame((n) => n + 1));
  }, [shown, time, pictures, came]);

  useEffect(() => {
    if (!playing) return;
    let frame = 0, last = performance.now();
    const tick = (now: number) => {
      setTime((s) => {
        const next = Math.min(shown.length, s + (now - last) / 1000);
        if (next >= shown.length) setPlaying(false);
        return next;
      });
      last = now;
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing, shown.length]);

  const back = () => setTime([...starts].reverse().find((s) => s < time - 0.5) ?? 0);
  const forward = () => setTime(starts.find((s) => s > time + 0.05) ?? shown.length);
  const saying = sayingAt(shown, time), hangs = shown.shown?.[hangingAt(shown, time)?.step.id ?? ""];

  return (
    <div className="ls-board">
      {!shown.teacher && (
        <Notice kind="warning" title={t("lessons.board.alone")}>
          <p>{t("lessons.board.alone_why")}</p>
        </Notice>
      )}
      <div className="ls-board__stage" dir="ltr">
        <canvas ref={canvas} className="ls-board__canvas" dir="ltr" width={shown.stage.size[0]} height={shown.stage.size[1]} role="img"
          aria-label={t("lessons.board.picture", { title: shown.lesson.title })} />
        {shown.teacher && <div className="ls-board__ai"><span dir={dir} lang={language}>{t("lessons.board.ai", { name: shown.avatar_name ?? "" })}</span></div>}
      </div>
      <p className="ls-board__caption" dir="ltr" lang="en" aria-live="polite">{hangs && <span className="ks-hidden">{hangs} </span>}{saying || "\u00a0"}</p>
      <div className="ls-board__do">
        <Button small kind="ghost" icon="again" onClick={back} aria-label={t("lessons.board.back")}>{t("lessons.board.back")}</Button>
        <Button small kind="primary" icon={playing ? "pause" : "play"} onClick={() => (time >= shown.length && setTime(0), setPlaying((p) => !p))}>
          {playing ? t("lessons.board.pause") : t("lessons.board.play")}
        </Button>
        <Button small kind="ghost" onClick={forward}>{t("lessons.board.next")}</Button>
        <label className="ls-board__time">
          <span className="ks-hidden">{t("lessons.board.where")}</span>
          <input type="range" min={0} max={shown.length} step={0.1} value={time} onChange={(e) => (setPlaying(false), setTime(Number(e.target.value)))} />
        </label>
        <span className="ls-muted" dir="ltr">{clock(Math.min(time, shown.length), language)} / {clock(shown.length, language)}</span>
      </div>
    </div>
  );
}
