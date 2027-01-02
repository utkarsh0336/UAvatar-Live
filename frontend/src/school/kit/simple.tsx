import { createContext, useContext, useEffect, useId, useRef, useState, useSyncExternalStore, type ComponentProps, type CSSProperties, type MouseEvent, type ReactNode } from "react";
import { giveBack, scrollStop } from "./focus";
import { PATHS, type IcName } from "./icons";
import { boardDir } from "./parts";
import { link } from "./router";
import { useTexts } from "./texts";
import { Button } from "./ui";

/**
 * The parts of the simple design (canvas "UAvatar simple UI"): one page answers one question with few large things, and everything else opens in a <Sheet>.
 * The rules for a page: at most 110 words at first sight, one main button, no table with more than three columns, nothing chosen beforehand where a person
 * decides about a person, a question before what cannot be undone. All words through t("..."), all measures in simple.css. /languages/simple shows them all.
 */
export type Kind = "good" | "warn" | "bad" | "info" | "wait" | "off" | "acc";
export type { IcName };
const style = (o: Record<string, string | number | undefined>) => o as CSSProperties;

export function Ic({ name, size = 20, weight = 1.75, className }: { name: IcName; size?: number; weight?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={weight} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false" className={className} style={{ flex: "none" }}>
      <path d={PATHS[name]} />
    </svg>
  );
}
/** The arrow at the end of what can be opened; from right to left it points to the left. */
export const Go = ({ size = 20 }: { size?: number }) => <Ic name="next" size={size} className="sf-go" />;

/** The sign of UAvatar. */
export function Mark({ size = 38 }: { size?: number }) {
  const id = useId();
  return (
    <svg width={size} height={size} viewBox="0 0 34 34" aria-hidden="true" focusable="false" style={{ flex: "none" }}>
      <defs><linearGradient id={id} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#8b5cf6" /><stop offset="1" stopColor="#5b21b6" /></linearGradient></defs>
      <rect x="1" y="1" width="32" height="32" rx="8" fill={`url(#${id})`} />
      <circle cx="15" cy="14" r="5" fill="#fff" />
      <path d="M7.5 26c1.4-4.2 4.3-6.2 7.5-6.2s6.1 2 7.5 6.2" fill="#fff" />
      <path d="M24 9.5c1.3 1.2 2 2.8 2 4.5s-.7 3.3-2 4.5" stroke="#ffd84d" strokeWidth="2.2" fill="none" strokeLinecap="round" />
    </svg>
  );
}

// ------------------------------------------------------------------ the size of the screen
/** A phone, or letters so large that the page needs the room of one: the menu lies at the bottom and things stand below each other (html[data-compact]).
 * It goes by how large the letters are, whoever made them so: the choice in module 8 or the settings of the browser. Without that a page of 200 % ran out of its fields. */
const compact = () => window.innerWidth < 900 * ((parseFloat(getComputedStyle(document.documentElement).fontSize) || 16) / 16);
export function watchCompact(): () => void {
  const look = () => document.documentElement.toggleAttribute("data-compact", compact());
  look();
  const letter = Object.assign(document.createElement("i"), { ariaHidden: "true" }); // as wide as one letter: no event tells that the browser has other letters now, but this grows
  letter.style.cssText = "position:absolute;inset-block-start:0;inline-size:1rem;block-size:0;visibility:hidden";
  document.body.append(letter);
  const sizes = new ResizeObserver(look);
  sizes.observe(letter);
  window.addEventListener("resize", look);
  return () => (sizes.disconnect(), letter.remove(), window.removeEventListener("resize", look));
}
export const useCompact = () => useSyncExternalStore((l) => {
  const seen = new MutationObserver(l);
  seen.observe(document.documentElement, { attributeFilter: ["data-compact"] });
  return () => seen.disconnect();
}, () => document.documentElement.hasAttribute("data-compact"));

// ------------------------------------------------------------------ the page
/** A page: its name, at most one short line under it, and the one main button (`act`). `back`: the address of the page it belongs to. */
export function Page({ title, sub, act, back, children }: { title: ReactNode; sub?: ReactNode; act?: ReactNode; back?: string; children: ReactNode }) {
  const { t } = useTexts();
  return (
    <>
      <div className="sf-head">
        <div className="sf-head__text">
          {back && <a className="uav-btn uav-btn--ghost sf-btn--icon" href={link(back)} aria-label={t("kit.back")}><Ic name="prev" className="sf-go" /></a>}
          <div><h1 dir="auto">{title}</h1>{sub && <p dir="auto">{sub}</p>}</div>
        </div>
        {act && <div className="sf-head__do">{act}</div>}
      </div>
      {children}
    </>
  );
}
/** A part of a page with its heading; `right`: one small thing at the end of the line. `grow`: it takes the room that is left, so that no page ends in a hole. */
export function Part({ title, right, grow, children }: { title?: ReactNode; right?: ReactNode; grow?: boolean; children: ReactNode }) {
  const id = useId();
  return (
    <section className={`sf-part${grow ? " sf-part--grow" : ""}`} aria-labelledby={title ? id : undefined}>
      {title && <div className="sf-h2row"><h2 className="sf-h2" id={id}>{title}</h2>{right}</div>}
      {children}
    </section>
  );
}
export const Quiet = ({ children }: { children: ReactNode }) => <p className="sf-quiet">{children}</p>;

/** A button in the look of the design. kinds: primary (one on a page), soft, line, ghost, warn (leads to a question), danger (the answer that cannot be undone). `href`: it leads to a page. */
export function Btn({ kind = "line", icon, after, href, small, target, large, wide, round, label, id, "aria-labelledby": by, children, className = "", ...rest }: Omit<ComponentProps<typeof Button>, "kind" | "icon"> & {
  kind?: "primary" | "soft" | "line" | "ghost" | "warn" | "danger"; icon?: IcName; after?: IcName; href?: string; target?: "_blank"; large?: boolean; wide?: boolean; round?: boolean; label?: string;
}) {
  const own = `${{ soft: "sf-btn--soft", warn: "sf-btn--warn" }[kind as "soft"] ?? ""} ${large ? "sf-btn--large" : ""} ${wide ? "sf-btn--wide" : ""} ${round ? "sf-btn--round" : ""} ${children ? "" : "sf-btn--icon"} ${className}`.replace(/\s+/g, " ").trim();
  const base = kind === "line" || kind === "soft" || kind === "warn" ? "secondary" : kind;
  const inner = <>{icon && <Ic name={icon} size={small ? 18 : 20} />}{children}{after && <Ic name={after} size={18} className={after === "next" ? "sf-go" : undefined} />}</>;
  if (href) return <a className={`uav-btn uav-btn--${base} ${small ? "ks-btn--small" : ""} ${own}`} href={href.startsWith("/") ? link(href) : href} target={target} aria-label={label} id={id} aria-labelledby={by}>{inner}</a>;
  return <Button kind={base} small={small} aria-label={label} id={id} aria-labelledby={by} className={own} {...rest}>{inner}</Button>;
}
/** Words that can be pressed, for the second thing beside a heading. */
export function Link({ href, onClick, icon, children }: { href?: string; onClick?: () => void; icon?: IcName; children: ReactNode }) {
  const inner = <>{icon && <Ic name={icon} size={18} />}<span>{children}</span><Go size={16} /></>;
  return href ? <a className="sf-link" href={link(href)}>{inner}</a> : <button type="button" className="sf-link" onClick={onClick}>{inner}</button>;
}

// ------------------------------------------------------------------ small signs
const SIGN: Record<Kind, IcName> = { good: "ok", warn: "alert", bad: "no", info: "info", wait: "clock", off: "minus", acc: "sparkle" };
/** How something stands, without a ground: always a word and a sign, never only a colour. */
export const Say = ({ kind = "good", icon, children }: { kind?: Kind; icon?: IcName; children: ReactNode }) => <span className={`sf-say sf-say--${kind}`}><Ic name={icon ?? SIGN[kind]} size={18} weight={2} /><span>{children}</span></span>;
/** The same on a coloured ground. live: "now", with the yellow of the board. dark: on a picture. */
export const Tag = ({ kind = "info", icon, children }: { kind?: "good" | "warn" | "bad" | "info" | "acc" | "live" | "dark"; icon?: IcName; children: ReactNode }) => <span className={`sf-tag sf-tag--${kind}`}>{icon && <Ic name={icon} size={15} weight={2} />}<span>{children}</span></span>;
/** How many. `say`: what the number means, for somebody who hears the page ("17 wait for you"). */
export function Count({ n, say }: { n: number; say?: string }) {
  const { language } = useTexts(), words = new Intl.NumberFormat(language).format(n);
  return <span className="sf-count">{say ? <><span aria-hidden="true">{words}</span><span className="ks-hidden">, {say}</span></> : words}</span>;
}
export const Badge = ({ icon, kind = "acc", size = 44 }: { icon: IcName; kind?: Kind; size?: number }) => <span className={`sf-badge sf-badge--${kind}`} style={style({ "--s": `${size}px` })} aria-hidden="true"><Ic name={icon} size={Math.round(size * 0.54)} weight={1.9} /></span>;

const TONES = ["#5b3fa6", "#1f5fa8", "#0f6b5c", "#8a3f6b", "#7a4a12", "#3f5a1e", "#8c3a2b", "#38507a"];
export const initials = (name: string) => name.trim().split(/[\s-]+/).filter((w) => /\p{L}/u.test(w)).slice(0, 2).map((w) => [...w].find((c) => /\p{L}/u.test(c))).join("").toUpperCase();
/** A person as a round field with their initials. Never a photograph of a student. `picture`: only of an AI-made teacher. */
export function Face({ name, size = 44, picture }: { name: string; size?: number; picture?: string }) {
  const tone = TONES[[...name].reduce((n, c) => n + (c.codePointAt(0) ?? 0), 0) % TONES.length];
  return <span className="sf-face" style={style({ "--s": `${size}px`, "--tone": tone })} aria-hidden="true">{picture ? <img src={picture} alt="" /> : initials(name)}</span>;
}
/** The first faces of a group and how many more there are. */
export function Faces({ names, most = 5, size = 40 }: { names: string[]; most?: number; size?: number }) {
  const { language } = useTexts();
  const more = names.length - most;
  return <span className="sf-faces" aria-hidden="true">{names.slice(0, most).map((n, i) => <Face key={i} name={n} size={size} />)}{more > 0 && <small>+{new Intl.NumberFormat(language).format(more)}</small>}</span>;
}
/** One colour for each subject, everywhere the same. */
export const SUBJECTS: Record<string, string> = { Mathematics: "#257de0", Math: "#257de0", Maths: "#257de0", Science: "#f47230", Physics: "#f47230", Biology: "#f47230", English: "#00b894", Language: "#00b894", History: "#f2a600" };
const OTHERS = ["#7c5cd6", "#c2528b", "#2f8f9d", "#8a7a2f"];
export const colourOf = (subject: string) => SUBJECTS[subject] ?? OTHERS[[...subject].reduce((n, c) => n + (c.codePointAt(0) ?? 0), 0) % OTHERS.length];
export const Dot = ({ subject, colour }: { subject?: string; colour?: string }) => <span className="sf-dot" style={style({ "--dot": colour ?? colourOf(subject ?? "") })} aria-hidden="true" />;

// ------------------------------------------------------------------ fields
/** Equal fields side by side: `n` on a computer, `phone` on a phone. `grow`: they share the height that is left. As a list (`list`), with one <li> each. */
export function Cards({ n = 3, phone = 1, least = 0, gap, grow, label, list, children }: { n?: number; phone?: number; least?: number; gap?: number; grow?: boolean; label?: string; list?: boolean; children: ReactNode }) {
  const props = { className: `sf-cards${grow ? " sf-cards--grow" : ""}`, "data-n": n, style: style({ "--n": n, "--p": phone, "--least": least ? `${least}px` : undefined, "--gap": gap ? `${gap}px` : undefined }), "aria-label": label };
  return list ? <ul {...props}>{children}</ul> : <div role={label ? "group" : undefined} {...props}>{children}</div>;
}
interface Pressed {
  href?: string;
  onClick?: () => void;
  /** The name of a field that cannot be pressed. One that can be pressed is called by the words in it: who speaks to the computer says what they read (WCAG 2.5.3). */
  label?: string;
}
interface Look {
  mid?: boolean;
  none?: boolean;
  dash?: boolean;
  className?: string;
}
const look = ({ mid, none, dash, className }: Look) => `sf-card${mid ? " sf-card--mid" : ""}${none ? " sf-card--none" : ""}${dash ? " sf-card--dash" : ""}${className ? ` ${className}` : ""}`;
/** A white field. With `href` or `onClick` it can be pressed as a whole. mid: everything in its middle; none: without room inside, for a picture; on: the chosen one of several. */
export function Tile({ href, onClick, label, on, disabled, children, ...l }: Pressed & Look & { on?: boolean; disabled?: boolean; children: ReactNode }) {
  if (href) return <a className={`${look(l)} sf-tap`} href={link(href)}>{children}</a>;
  if (onClick) return <button type="button" className={`${look(l)} sf-tap`} onClick={onClick} aria-pressed={on} disabled={disabled}>{children}</button>;
  return <section className={look(l)} aria-label={label}>{children}</section>;
}
/** A field with a sign or a face, a name, one short line, and how it stands. */
export function Tall({ top, name, sub, foot, ...p }: Pressed & { top?: ReactNode; name: ReactNode; sub?: ReactNode; foot?: ReactNode; on?: boolean; dash?: boolean; disabled?: boolean }) {
  return <Tile mid {...p}>{top}<span className="sf-name" dir="auto">{name}</span>{sub && <span className="sf-quiet" dir="auto">{sub}</span>}{foot}</Tile>;
}
/** One large figure and what it means. */
export function Num({ value, text, sub, icon, ...p }: Pressed & { value: ReactNode; text: ReactNode; sub?: ReactNode; icon: IcName }) {
  const { language } = useTexts();
  return <Tile className="sf-num" {...p}><Badge icon={icon} size={52} /><b>{typeof value === "number" ? new Intl.NumberFormat(language).format(value) : value}</b><span className="sf-num__t">{text}{sub && <small>{sub}</small>}</span></Tile>;
}
/** One thing that waits for this person, with the one button that settles it. On a phone the whole field is the button. */
export function Need({ icon, kind = "acc", text, act, href, onClick }: { icon: IcName; kind?: Kind; text: ReactNode; act: string; href?: string; onClick?: () => void }) {
  const small = useCompact(), id = useId();
  const inner = <><Badge icon={icon} kind={kind} size={small ? 42 : 44} /><span dir="auto" id={id}>{text}</span></>;
  // "Look" stands on a page more than once: its name says at what
  if (!small) return <div className="sf-need">{inner}<Btn kind="soft" small href={href} onClick={onClick} id={`${id}do`} aria-labelledby={`${id}do ${id}`}>{act}</Btn></div>;
  return href ? <a className="sf-need sf-tap" href={link(href)}>{inner}<Go /></a> : <button type="button" className="sf-need sf-tap" onClick={onClick}>{inner}<Go /></button>;
}
/** A short list, with a thin line between two. `grow`: the lines share the height that is left. */
export function Lines({ label, grow, children }: { label?: string; grow?: boolean; children: ReactNode }) {
  return <ul className={`sf-lines${grow ? " sf-lines--grow" : ""}`} aria-label={label}>{(Array.isArray(children) ? children.flat(3) : [children]).filter(Boolean).map((c, i) => <li key={i}>{c}</li>)}</ul>;
}
/** One line of <Lines>: a sign or a face, the thing, one short line. With `href` or `onClick` the whole line can be pressed. */
export function Line({ lead, icon, name, sub, right, href, onClick }: Omit<Pressed, "label"> & { lead?: ReactNode; icon?: IcName; name: ReactNode; sub?: ReactNode; right?: ReactNode }) {
  const inner = <>{lead ?? (icon && <Ic name={icon} size={22} weight={1.9} />)}<span className="sf-line__t"><b dir="auto">{name}</b>{sub && <small dir="auto">{sub}</small>}</span>{right}{(href || onClick) && <Go />}</>;
  if (href) return <a className="sf-line" href={link(href)}>{inner}</a>;
  if (onClick) return <button type="button" className="sf-line" onClick={onClick}>{inner}</button>;
  return <div className="sf-line">{inner}</div>;
}
/** What it is and how it stands now, on one line. A press opens the choices under it, a second press closes them. Inside <OneFold> only one is open at a time. */
export function Fold({ icon, label, value, children }: { icon: IcName; label: ReactNode; value: ReactNode; children?: ReactNode }) {
  const id = useId(), group = useContext(Folds), [own, setOwn] = useState(false), open = group ? group.open === id : own;
  const words = <><Ic name={icon} size={22} weight={1.9} /><span className="sf-line__t"><small className="is-first">{label}</small><b dir="auto">{value}</b></span></>;
  if (!children) return <div className="sf-line">{words}</div>;
  return (
    <>
      <button type="button" className="sf-line" aria-expanded={open} aria-controls={id} onClick={() => (group ? group.set(open ? "" : id) : setOwn(!open))}>{words}<Ic name="down" className="sf-turn" /></button>
      {open && <div className="sf-fold__in" id={id}>{children}</div>}
    </>
  );
}
const Folds = createContext<{ open: string; set: (id: string) => void } | null>(null);
export function OneFold({ children }: { children: ReactNode }) {
  const [open, set] = useState("");
  return <Folds.Provider value={{ open, set }}>{children}</Folds.Provider>;
}
/** A sentence that stands out, with at most one button. */
export function Note({ kind = "acc", icon, title, act, children }: { kind?: Kind; icon?: IcName; title: ReactNode; act?: ReactNode; children?: ReactNode }) {
  return <div className={`sf-note sf-note--${kind}`} role={kind === "bad" ? "alert" : "status"}><Ic name={icon ?? SIGN[kind]} size={24} weight={2} /><span className="sf-note__t"><b dir="auto">{title}</b>{children && <small>{children}</small>}</span>{act}</div>;
}
/** Nothing is there yet: what it will be, and the button with which it begins. */
export function None({ icon, title, act, children }: { icon: IcName; title: ReactNode; act?: ReactNode; children?: ReactNode }) {
  return <div className="sf-empty"><Badge icon={icon} size={56} /><b className="sf-h2">{title}</b>{children && <Quiet>{children}</Quiet>}{act}</div>;
}

// ------------------------------------------------------------------ choosing
export interface Choice<T extends string> {
  value: T;
  label: ReactNode;
  icon?: IcName;
}
/** One of several. */
export function Chips<T extends string>({ label, value, options, set }: { label: string; value?: T; options: Choice<T>[]; set: (v: T) => void }) {
  return <div className="sf-chips" role="group" aria-label={label}>{options.map((o) => <button key={o.value} type="button" className="sf-chip" aria-pressed={o.value === value} onClick={() => set(o.value)}>{o.icon && <Ic name={o.icon} size={19} />}<span dir="auto">{o.label}</span></button>)}</div>;
}
/** As many as one likes. */
export function Many<T extends string>({ label, value, options, set }: { label: string; value: T[]; options: Choice<T>[]; set: (v: T[]) => void }) {
  return (
    <div className="sf-chips" role="group" aria-label={label}>
      {options.map((o) => {
        const on = value.includes(o.value);
        return <button key={o.value} type="button" className="sf-chip sf-chip--many" aria-pressed={on} onClick={() => set(on ? value.filter((v) => v !== o.value) : [...value, o.value])}><Ic name={on ? "check" : "plus"} size={17} weight={on ? 2.8 : 2} /><span dir="auto">{o.label}</span></button>;
      })}
    </div>
  );
}
/** Two or three views of one page. */
export function Views<T extends string>({ label, value, options, set }: { label: string; value: T; options: Choice<T>[]; set: (v: T) => void }) {
  return <div className="sf-views" role="group" aria-label={label}>{options.map((o) => <button key={o.value} type="button" aria-pressed={o.value === value} onClick={() => set(o.value)} dir="auto">{o.label}</button>)}</div>;
}
export function Switch({ label, on, set, disabled }: { label: string; on: boolean; set: (on: boolean) => void; disabled?: boolean }) {
  return <button type="button" role="switch" className="sf-switch" aria-checked={on} aria-label={label} disabled={disabled} onClick={() => set(!on)}><span aria-hidden="true" /></button>;
}
/** A line with a switch at its end. */
export function OnOff({ icon, name, sub, on, set, disabled }: { icon?: IcName; name: string; sub?: ReactNode; on: boolean; set: (on: boolean) => void; disabled?: boolean }) {
  return <Line icon={icon} name={name} sub={sub} right={<Switch label={name} on={on} set={set} disabled={disabled} />} />;
}
export function Find({ label, value, set }: { label: string; value: string; set: (v: string) => void }) {
  return <div className="sf-find"><Ic name="search" /><input className="uav-input" type="search" aria-label={label} placeholder={label} value={value} onChange={(e) => set(e.target.value)} dir="auto" /></div>;
}
/** Where one is in a few steps. */
export function Steps({ label, steps, at }: { label: string; steps: string[]; at: number }) {
  const { language } = useTexts();
  return <ol className="sf-steps" aria-label={label}>{steps.map((s, i) => <li key={s} aria-current={i === at ? "step" : undefined} data-done={i < at || undefined}><span aria-hidden="true">{i < at ? <Ic name="check" size={16} weight={2.8} /> : new Intl.NumberFormat(language).format(i + 1)}</span>{s}</li>)}</ol>;
}

// ------------------------------------------------------------------ what opens over a page
/** One thing with its few facts, or a question: at most five lines or fields, the rest in <Fold>. On a phone it comes from below. `foot`: the buttons, the main one last. */
export function Sheet({ open = true, title, sub, lead, foot, width, busy, onClose, children }: { open?: boolean; title: ReactNode; sub?: ReactNode; lead?: ReactNode; foot?: ReactNode; width?: number; busy?: boolean; onClose: () => void; children?: ReactNode }) {
  const { t } = useTexts();
  const box = useRef<HTMLDialogElement>(null), name = useId(), wanted = useRef(open), from = useRef<Element | null>(null);
  useEffect(() => () => giveBack(from.current), []);
  useEffect(() => {
    wanted.current = open; // the browser says "closed" a moment later: by then the page may have opened the next window, which must stay
    const d = box.current;
    if (open && d && !d.open) {
      from.current = document.activeElement;
      d.showModal();
      (d.querySelector<HTMLElement>("[data-first]") ?? d.querySelector<HTMLElement>("h2"))?.focus();
    }
    if (!open && d?.open) (d.close(), giveBack(from.current));
  }, [open]);
  const beside = (e: MouseEvent<HTMLDialogElement>) => { // Safari does not know closedby
    if (busy || "closedBy" in HTMLDialogElement.prototype || e.target !== e.currentTarget) return;
    const r = e.currentTarget.getBoundingClientRect();
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) onClose();
  };
  return (
    <dialog ref={box} className="sf-sheet" aria-labelledby={name} closedby={busy ? "none" : "any"} style={width ? style({ "--w": `${width}px` }) : undefined} onClick={beside}
      onCancel={(e) => e.target === e.currentTarget && (busy ? e.preventDefault() : onClose())} onClose={(e) => e.target === e.currentTarget && !box.current?.open && wanted.current && onClose()}>
      {open && (
        <>
          <div className="sf-sheet__head">{lead}<div><h2 id={name} tabIndex={-1} dir="auto">{title}</h2>{sub && <p dir="auto">{sub}</p>}</div><Btn kind="ghost" icon="close" label={t("kit.close")} onClick={onClose} disabled={busy} /></div>
          {children && <div className="sf-sheet__body" ref={scrollStop}>{children}</div>}
          {foot && <div className="sf-sheet__foot">{foot}</div>}
        </>
      )}
    </dialog>
  );
}
/** A question before what cannot be undone. The safe answer has the focus. */
export function Ask({ open = true, title, yes, no, onYes, onClose, children }: { open?: boolean; title: string; yes: string; no?: string; onYes: () => unknown; onClose: () => void; children?: ReactNode }) {
  const { t } = useTexts();
  return <Sheet open={open} title={title} onClose={onClose} foot={<><Btn onClick={onClose} data-first>{no ?? t("kit.cancel")}</Btn><Btn kind="danger" onClick={onYes as () => void}>{yes}</Btn></>}>{children && <p className="sf-quiet" style={{ fontSize: "1rem" }}>{children}</p>}</Sheet>;
}

// ------------------------------------------------------------------ the AI teacher at the board
export type Pose = "explains" | "points" | "listens" | "writes" | "board";
const FILE: Record<Pose, string> = { explains: "explains.webp", points: "points.webp", listens: "listens.webp", writes: "writes.webp", board: "board.jpg" };
export const scene = (pose: Pose | "face") => `/school-api/home/scene/${pose === "face" ? "face.jpg" : FILE[pose]}`;
/** He at the smart board with these lines on it; a line {gold: "x = 5"} is written in yellow. The picture comes from the private folder of this PC: where it is not there, the board stands alone.
 * It always carries the sign that he is an AI teacher. */
export function Stage({ pose = "explains", lines = [], live, alt, size = 1, x, y, fill, tag }: { pose?: Pose; lines?: (string | { gold: string })[]; live?: string; alt?: string; size?: number; x?: number; y?: number; fill?: boolean; tag?: string }) {
  const { t } = useTexts();
  const [gone, setGone] = useState(false), said = lines.map((l) => (typeof l === "string" ? l : l.gold));
  return (
    <span className={`sf-stage${fill ? " sf-stage--fill" : ""}`} data-empty={gone || undefined}>
      {!gone && <img src={scene(pose)} alt={alt ?? t("kit.stage")} onError={() => setGone(true)} loading="lazy" decoding="async" />}
      {lines.length > 0 && <span className="sf-stage__board" style={style({ "--size": size, "--x": x && `${x}%`, "--y": y && `${y}%` })}>{said.map((l, i) => <span key={i} className={lines[i] === l ? "" : "is-gold"} dir={boardDir(l, said)}>{l}</span>)}</span>}
      <span className="sf-stage__tags"><Tag kind="dark" icon="sparkle">{tag ?? t("kit.ai_teacher")}</Tag>{live && <Tag kind="live">{live}</Tag>}</span>
    </span>
  );
}

// ------------------------------------------------------------------ figures
/** Lying bars, one for each class or topic. `value` from 0 to `most`; `text` is what stands at its end. */
export function Bars({ label, rows, most = 100, wide }: { label: string; most?: number; wide?: string; rows: { name: string; value: number; text: string; colour?: string; href?: string; onClick?: () => void }[] }) {
  return (
    <ul className="sf-bars" aria-label={label}>
      {rows.map((r) => {
        const props = { className: "sf-bar", style: style({ "--wide": wide, "--c": r.colour }) };
        const inner = <><span dir="auto">{r.name}</span><span className="sf-bar__track" aria-hidden="true"><span style={{ width: `${Math.max(0, Math.min(100, (r.value / most) * 100))}%` }} /></span><span className="sf-bar__n">{r.text}</span>{r.href || r.onClick ? <Go /> : <span />}</>;
        return <li key={r.name}>{r.href ? <a {...props} href={link(r.href)}>{inner}</a> : r.onClick ? <button type="button" {...props} onClick={r.onClick}>{inner}</button> : <div {...props}>{inner}</div>}</li>;
      })}
    </ul>
  );
}
/** Standing bars, the last one is now. */
export function Columns({ label, rows }: { label: string; rows: { name: string; value: number; text?: string }[] }) {
  const most = Math.max(1, ...rows.map((r) => r.value));
  return <div className="sf-columns" role="img" aria-label={`${label}: ${rows.map((r) => `${r.name} ${r.text ?? r.value}`).join(", ")}`}>{rows.map((r) => <div key={r.name}><b>{r.text ?? r.value}</b><i style={{ height: `calc((100% - 62px) * ${(r.value / most).toFixed(3)})` }} /><small>{r.name}</small></div>)}</div>;
}
