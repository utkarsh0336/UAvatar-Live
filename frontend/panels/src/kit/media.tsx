import { useEffect, useRef, useState } from "react";
import { fingerprint } from "../print";

import { Btn } from "./kit";

/** Speaks with the voice of the reader's own browser: a stand-in, so that pace and pitch can be heard without any file of a real avatar. Without one, soft tones in the same rhythm. */
let tones: AudioContext | undefined;
export function speak(text: string, rate = 1, pitch = 1, end: () => void = () => {}): () => void {
  const synth = window.speechSynthesis, voices = synth?.getVoices().filter((v) => v.lang.startsWith("en")) ?? [];
  if (synth && voices.length) { synth.cancel(); const u = new SpeechSynthesisUtterance(text); u.voice = voices[0]!; u.rate = rate; u.pitch = pitch; u.onend = u.onerror = end; synth.speak(u); return () => { u.onend = u.onerror = null; synth.cancel(); }; }
  const length = Math.max(1.5, text.length / 14 / rate); let timer = setTimeout(end, length * 1000);
  try { tones ??= new AudioContext(); void tones.resume(); const gain = tones.createGain(); gain.gain.value = 0.05; gain.connect(tones.destination); let t = tones.currentTime; const all: OscillatorNode[] = []; for (const word of text.split(" ")) { const o = tones.createOscillator(); o.type = "triangle"; o.frequency.value = 150 * pitch + (word.length % 5) * 14; o.connect(gain); o.start(t); t += (0.09 + word.length * 0.04) / rate; o.stop(t); t += 0.05 / rate; all.push(o); } return () => { clearTimeout(timer); all.forEach((o) => { try { o.stop(); } catch { /* it has ended */ } }); }; } catch { return () => clearTimeout(timer); }
}
/** A sample with its wave. Only one plays at a time. */
let hush: (() => void) | undefined;
export function Wave({ text, rate = 1, pitch = 1, label, bars = 44 }: { text: string; rate?: number; pitch?: number; label: string; bars?: number }) {
  const [on, setOn] = useState(false), [p, setP] = useState(0), stop = useRef<() => void>(undefined), seed = fingerprint(text + rate + pitch);
  useEffect(() => { if (!on) return; const t0 = performance.now(), ms = Math.max(1500, (text.length / 14 / rate) * 1000); let f = 0; const step = () => { setP(Math.min(1, (performance.now() - t0) / ms)); f = requestAnimationFrame(step); }; step(); return () => cancelAnimationFrame(f); }, [on]);
  useEffect(() => () => stop.current?.(), []);
  const off = () => { stop.current?.(); setOn(false); setP(0); }, play = () => { if (on) return off(); hush?.(); hush = off; setOn(true); stop.current = speak(text, rate, pitch, off); };
  return <div className="wave"><Btn small icon={on ? "stop" : "play"} label={`${on ? "Stop" : "Play"}: ${label}`} onClick={play} /><div className="wave__bars" aria-hidden="true">{Array.from({ length: bars }, (_, i) => { const a = parseInt(seed[i % 8]!, 16), h = 14 + Math.abs(Math.sin(i * 0.55 + a) * Math.cos(i * 0.13)) * 76; return <i key={i} className={on && i / bars <= p ? "on" : ""} style={{ height: `${h}%` }} />; })}</div></div>;
}

export interface Look { top: string; hair: number; skin: string; cut?: string; frame?: string; back?: string }
export type Mood = "calm" | "smile" | "serious" | "thinking" | "surprised";
export type Pose = "rest" | "open" | "point" | "count" | "write";
/** A drawn stand-in with the points that the renderer follows. Never a photo: the page can be public, and the real faces stay in the private service. */
export function Rig({ look, mood = "calm", pose = "rest", talk, points = true, label }: { look: Look; mood?: Mood; pose?: Pose; talk?: boolean; points?: boolean; label: string }) {
  const [t, setT] = useState(0);
  useEffect(() => { if (!talk) { setT(0); return; } const i = setInterval(() => setT((x) => x + 1), 130); return () => clearInterval(i); }, [talk]);
  const open = talk ? [2, 7, 4, 9, 3, 6][t % 6]! : mood === "surprised" ? 8 : 0, wide = mood === "smile" ? 20 : mood === "serious" ? 13 : 16, lift = mood === "smile" ? 6 : mood === "serious" ? -2 : 1, brow = mood === "surprised" ? -6 : mood === "serious" ? 3 : mood === "thinking" ? -3 : 0, tilt = mood === "thinking" ? -5 : 0;
  const arms: Record<Pose, [string, string, [number, number][]]> = { rest: ["M84 268C66 300 62 334 66 372", "M236 268c18 32 22 66 18 104", []], open: ["M84 268C58 296 52 318 74 330s30-4 40-16", "M236 268c26 28 32 50 10 62s-30-4-40-16", [[114, 314], [206, 314]]], point: ["M84 268C66 300 62 334 66 372", "M236 268c30 2 44-18 58-44", [[294, 224]]], count: ["M84 268C66 300 62 334 66 372", "M236 268c24 20 20 2 4-24", [[240, 244]]], write: ["M84 268C66 300 62 334 66 372", "M236 268c34-8 44-50 46-92", [[282, 176]]] };
  const [l, r, hands] = arms[pose], box = look.frame === "Head" ? "70 40 180 180" : look.frame === "Full figure" ? "-40 20 400 400" : "10 30 300 320", dark = ["#2a211d", "#3a2920", "#57402c"][look.hair] ?? "#2a211d";
  return <svg viewBox={box} role="img" aria-label={label} style={{ background: look.back }} preserveAspectRatio="xMidYMax meet">
    <path d="M84 268c8-26 34-38 58-42h36c24 4 50 16 58 42l12 152H72Z" fill={look.top} />
    {look.cut === "Blazer" || !look.cut ? <><path d="M142 226l18 46 18-46-4-4h-28Z" fill="#fff" /><path d="M142 226l18 62 18-62 12 4-24 84h-12l-24-84Z" fill={look.top} stroke="rgba(0,0,0,.22)" /></> : look.cut === "Shirt" ? <path d="M140 226l20 26 20-26M160 252v168" fill="none" stroke="rgba(0,0,0,.28)" strokeWidth="2" /> : look.cut === "Kurta" ? <path d="M146 224c4 14 24 14 28 0M160 236v56" fill="none" stroke="rgba(0,0,0,.28)" strokeWidth="3" /> : <path d="M138 228c8 18 36 18 44 0" fill="none" stroke="rgba(0,0,0,.24)" strokeWidth="7" />}
    {[l, r].map((d) => <g key={d} fill="none" strokeLinecap="round"><path d={d} stroke="rgba(0,0,0,.2)" strokeWidth="33" /><path d={d} stroke={look.top} strokeWidth="31" /></g>)}{hands.map(([x, y]) => <circle key={x} cx={x} cy={y} r="14" fill={look.skin} />)}
    <g transform={`rotate(${tilt} 160 200)`}>
      {look.hair > 0 && <path d={look.hair === 1 ? "M112 128c0-44 22-64 48-64s48 20 48 64c0 30 8 62-4 82H116c-12-20-4-52-4-82Z" : "M110 128c0-44 22-64 50-64s50 20 50 64v24c0 12-4 20-10 24h-80c-6-4-10-12-10-24Z"} fill={dark} />}
      <path d="M145 188h30v34c-6 12-24 12-30 0Z" fill={look.skin} /><path d="M145 200c10 9 20 9 30 0v8c-10 10-20 10-30 0Z" fill="rgba(0,0,0,.1)" />
      <path d="M118 130c0-34 18-52 42-52s42 18 42 52c0 42-20 72-42 72s-42-30-42-72Z" fill={look.skin} />
      <path d={look.hair === 0 ? "M114 134c-4-46 18-66 48-66 28 0 48 18 44 66-4-22-12-32-20-36-20 6-40 6-54 0-8 6-14 16-18 36Z" : "M116 130c0-40 20-58 44-58s44 18 44 58c-6-18-20-34-38-40-14 16-34 26-50 40Z"} fill={dark} />
      <g stroke={dark} strokeWidth="3" strokeLinecap="round" fill="none"><path d={`M132 ${121 + brow}q9-5 18 0`} /><path d={`M170 ${121 + (mood === "thinking" ? 2 : brow)}q9-5 18 0`} /></g>
      <g fill="#fff"><ellipse cx="141" cy="134" rx="7.500" ry={mood === "surprised" ? 6 : 4.600} /><ellipse cx="179" cy="134" rx="7.500" ry={mood === "surprised" ? 6 : 4.600} /></g><circle cx={mood === "thinking" ? 143 : 141} cy={mood === "thinking" ? 132 : 134} r="3.400" fill="#33241b" /><circle cx={mood === "thinking" ? 181 : 179} cy={mood === "thinking" ? 132 : 134} r="3.400" fill="#33241b" />
      <path d="M160 138c-2 10-5 16-4 19 2 2 6 2 8 1" fill="none" stroke="rgba(0,0,0,.28)" strokeWidth="2" strokeLinecap="round" />
      <path d={`M${160 - wide} 174q${wide} ${lift + 2} ${wide * 2} 0q-${wide} ${lift + open * 2 + 5}-${wide * 2} 0Z`} fill={open ? "#5b2220" : "#a8564c"} stroke="#9a4a42" strokeWidth="2" strokeLinejoin="round" />
      {points && <g fill="#6d28d9">{[[118, 138], [124, 168], [140, 192], [160, 202], [180, 192], [196, 168], [202, 138], [132, 121 + brow], [150, 121 + brow], [170, 121 + brow], [188, 121 + brow], [133, 134], [149, 134], [171, 134], [187, 134], [160, 157], [160 - wide, 174], [160, 176 + lift], [160 + wide, 174], [160, 178 + lift + open * 2]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r="1.700" />)}</g>}
    </g>
    {points && <g fill="#6d28d9">{[[84, 268], [236, 268], ...hands].map(([x, y], i) => <circle key={i} cx={x} cy={y} r="3" />)}</g>}
  </svg>;
}

/** One line against its limit. Under it the same numbers as a table. */
export function Chart({ data, unit, limit, limitName, name, low }: { data: [string, number][]; unit: string; limit: number; limitName: string; name: string; low?: boolean }) {
  const box = useRef<HTMLDivElement>(null), [w, setW] = useState(600), [at, setAt] = useState<number>();
  useEffect(() => { const ro = new ResizeObserver(([e]) => setW(e!.contentRect.width)); ro.observe(box.current!); return () => ro.disconnect(); }, []);
  const H = 168, L = 34, B = 22, T = 14, top = Math.max(limit, ...data.map(([, v]) => v)) * 1.15, X = (i: number) => L + (i / (data.length - 1)) * (w - L - 8), Y = (v: number) => T + (1 - v / top) * (H - T - B), step = top > 200 ? 100 : top > 40 ? 20 : top > 10 ? 10 : top > 2.5 ? 1 : 0.5, worst = data.filter(([, v]) => (low ? v < limit : v > limit));
  return <div><div className="chart" ref={box}><svg height={H} role="img" aria-label={`${name}: ${worst.length ? `${worst.length} of ${data.length} values beyond the limit of ${limit} ${unit}` : `always within the limit of ${limit} ${unit}`}`} onPointerMove={(e) => { const r = e.currentTarget.getBoundingClientRect(); setAt(Math.max(0, Math.min(data.length - 1, Math.round(((e.clientX - r.left - L) / (w - L - 8)) * (data.length - 1))))); }} onPointerLeave={() => setAt(undefined)}>
    {Array.from({ length: Math.floor(top / step) + 1 }, (_, i) => i * step).map((v) => <g key={v}><line x1={L} x2={w - 8} y1={Y(v)} y2={Y(v)} stroke="var(--seam)" /><text x={L - 6} y={Y(v) + 4} textAnchor="end">{v}</text></g>)}
    {data.map(([k], i) => (i % Math.ceil(data.length / (w < 420 ? 4 : 7)) === 0 ? <text key={k} x={X(i)} y={H - 6} textAnchor={i ? "middle" : "start"}>{k}</text> : null))}
    <line x1={L} x2={w - 8} y1={Y(limit)} y2={Y(limit)} stroke="var(--fault)" strokeDasharray="4 3" /><text x={w - 8} y={Y(limit) - 5} textAnchor="end" style={{ fill: "var(--fault)" }}>{limitName}</text>
    <polyline points={data.map(([, v], i) => `${X(i)},${Y(v)}`).join(" ")} fill="none" stroke="var(--uav-violet-600)" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
    {at !== undefined && <g><line x1={X(at)} x2={X(at)} y1={T} y2={H - B} stroke="var(--field)" /><circle cx={X(at)} cy={Y(data[at]![1])} r="4.500" fill="var(--uav-violet-600)" stroke="#fff" strokeWidth="2" /></g>}
  </svg>{at !== undefined && <div className="tip" style={{ left: Math.max(60, Math.min(w - 60, X(at))) }}>{data[at]![0]}: {data[at]![1]} {unit}</div>}</div>
    <details style={{ marginTop: 4 }}><summary className="sub" style={{ cursor: "pointer" }}>Numbers</summary><div className="tw"><table><thead><tr><th>Time</th><th className="num">{unit}</th></tr></thead><tbody>{data.map(([k, v]) => <tr key={k}><td>{k}</td><td className="num">{v}</td></tr>)}</tbody></table></div></details></div>;
}
