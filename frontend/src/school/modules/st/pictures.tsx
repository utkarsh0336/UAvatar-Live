import type { ReactNode } from "react";
import type { IcName } from "../../kit/icons";
import { colourOf, Ic } from "../../kit/simple";
import { useTexts } from "../../kit/texts";

/** The pictures of the quizzes: drawn here, never a photo. */
const rad = (deg: number) => (deg * Math.PI) / 180;

/** The balance: blocks of x and small weights on the left, small weights on the right. `tilt`: more than 0, the right side sinks. */
export function Scale({ xs = 0, ones, right, tilt = 0, label }: { xs?: number; ones: number; right: number; tilt?: number; label?: string }) {
  const dx = 92 * Math.cos(rad(tilt)), dy = 92 * Math.sin(rad(tilt));
  const pan = (cx: number, y: number, x: number, n: number) => {
    const per = x && n ? 3 : 6, from = cx - (x * 25 + (x && n ? 39 : Math.min(n, 6) * 13)) / 2, base = y + 63;
    return (
      <>
        <path d={`M${cx} ${y}L${cx - 50} ${y + 66}M${cx} ${y}L${cx + 50} ${y + 66}`} strokeWidth="1.5" strokeOpacity="0.55" />
        <path d={`M${cx - 56} ${y + 66}h112`} strokeWidth="4" />
        {Array.from({ length: x }, (_, i) => <g key={`x${i}`} stroke="none"><rect x={from + i * 25} y={base - 23} width="22" height="22" rx="4" className="st-scale__x" /><text x={from + i * 25 + 11} y={base - 7}>x</text></g>)}
        {Array.from({ length: n }, (_, i) => <rect key={i} x={from + x * 25 + (x ? 2 : 0) + (i % per) * 13} y={base - 12 - Math.floor(i / per) * 13} width="11" height="11" rx="2.5" stroke="none" className="st-scale__one" />)}
      </>
    );
  };
  return (
    <svg className="st-scale" viewBox="0 0 300 156" role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true} strokeLinecap="round">
      <path d="M150 30V148M118 150h64" strokeWidth="4" />
      <path d={`M${150 - dx} ${30 - dy}L${150 + dx} ${30 + dy}`} strokeWidth="4" />
      <circle cx="150" cy="30" r="6" fill="currentColor" stroke="none" />
      {pan(150 - dx, 30 - dy, xs, ones)}
      {pan(150 + dx, 30 + dy, 0, right)}
    </svg>
  );
}

/** "2x + 3 = 11" as a balance, only where its weights can be counted at one look. It says no more than the question itself. */
export function scaleOf(text: string) {
  const m = /^\s*(\d?)x\s*(?:\+\s*(\d+))?\s*=\s*(\d+)\s*$/.exec(text);
  if (!m) return null;
  const [xs, ones, right] = [Number(m[1] || 1), Number(m[2] || 0), Number(m[3])];
  return xs >= 1 && xs <= 3 && ones <= 9 && right <= 20 ? <Scale xs={xs} ones={ones} right={right} /> : null;
}

/** The pictures that a question of module 5 can offer as answers. */
const DRAWN: Record<string, ReactNode> = {
  balance_left: <Scale ones={6} right={3} tilt={-9} />,
  balance_level: <Scale ones={6} right={6} />,
  balance_right: <Scale ones={3} right={6} tilt={9} />,
  triangle: <svg viewBox="0 0 100 100" className="st-shape" aria-hidden="true"><path d="M50 16 88 82H12Z" /></svg>,
  square: <svg viewBox="0 0 100 100" className="st-shape" aria-hidden="true"><rect x="18" y="18" width="64" height="64" rx="4" /></svg>,
  circle: <svg viewBox="0 0 100 100" className="st-shape" aria-hidden="true"><circle cx="50" cy="50" r="34" /></svg>,
};
export const drawn = (name: string) => DRAWN[name] ?? null;
export function useDrawnName() {
  const { t } = useTexts();
  return (name: string) => (name in DRAWN ? t(`st.picture.${name}`) : name);
}

const SIGNS: Record<string, IcName> = { Science: "bulb", Physics: "bulb", Biology: "bulb", English: "text", Language: "text", History: "clock", Geography: "globe" };
/** The picture above a quiz: the balance for mathematics, else the sign of the subject in its colour. */
export const Art = ({ subject }: { subject: string }) => (
  <span className="st-art" style={{ color: colourOf(subject) }} aria-hidden="true">{/^math/i.test(subject) ? <Scale xs={2} ones={3} right={11} /> : <Ic name={SIGNS[subject] ?? "pen"} size={96} weight={1.4} />}</span>
);
