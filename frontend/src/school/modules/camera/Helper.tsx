import { useEffect, useId, useLayoutEffect, useRef, useState, type RefObject } from "react";
import { call } from "../../kit/api";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { helper, helping, type How } from "./attention";
import { useOwn } from "./own";
import mira from "./face/mira.svg";
import "./camera.css";

// Her picture is never in git. Where it does not lie on this computer, the drawn face stands in for it.
const pictures = import.meta.glob<string>("./face/*.webp", { eager: true, query: "?url", import: "default" });
const FACE = { sofia: pictures["./face/sofia.webp"] ?? mira, mira };

/** What is really on in this lesson now. Asked every few seconds while something is on, else less often. Without an answer for 20 seconds nothing is known, and nothing is claimed. */
export function useHow(session: string, turn?: unknown) {
  const [how, setHow] = useState<How>(), [lost, setLost] = useState(false), busy = !!how && (how.camera || how.own || how.may);
  useEffect(() => {
    let here = true, last = performance.now();
    const look = () => void call<How>("GET", `/camera/attention/${session}`).then((h) => here && ((last = performance.now()), setHow(h), setLost(false)), () => here && performance.now() - last > 20_000 && setLost(true));
    look();
    const i = setInterval(look, busy ? 5_000 : 12_000);
    return () => ((here = false), clearInterval(i));
  }, [session, turn, busy]);
  return { how: lost ? undefined : how, lost };
}

/** A small window beside what opened it, above everything, also when the page fills the whole screen. The browser closes it with Escape and with a press beside it. */
export function usePop(button: RefObject<HTMLElement | null>, pop: RefObject<HTMLDivElement | null>, id: string) {
  const [open, setOpen] = useState(false);
  useLayoutEffect(() => {
    const b = button.current, p = pop.current;
    if (!b || !p) return;
    b.setAttribute("popovertarget", id);
    const put = () => {
      const from = b.getBoundingClientRect(), w = p.offsetWidth, h = p.offsetHeight, rtl = getComputedStyle(b).direction === "rtl";
      const x = rtl ? from.left : from.right - w, above = from.top - h - 12;
      p.style.left = `${Math.max(12, Math.min(innerWidth - w - 12, x))}px`;
      p.style.top = `${Math.max(12, above >= 12 ? above : Math.min(innerHeight - h - 12, from.bottom + 12))}px`;
    };
    const changed = (e: Event) => (setOpen((e as ToggleEvent).newState === "open"), put());
    const size = new ResizeObserver(put);
    p.addEventListener("toggle", changed);
    addEventListener("resize", put);
    size.observe(p);
    return () => (p.removeEventListener("toggle", changed), removeEventListener("resize", put), size.disconnect());
  }, [button, pop, id]);
  return open;
}

/**
 * `<Offered name="camera.Helper" session={id} teacher={name of the AI teacher} small />`: the second AI helper of a live class, a small round face at the end of the lower edge.
 * It says with a dot and with words what is really on now, and never more. It is quiet: only the AI teacher speaks. A press tells who this is, what it notices, what is never kept,
 * and how to say no. `small`: 48 px, else as large as its place allows (`--helper`).
 */
export function Helper({ session, teacher = "", small }: { session: string; teacher?: string; small?: boolean }) {
  const { t } = useTexts(), { how, lost } = useHow(session), own = useOwn(), id = useId(), button = useRef<HTMLButtonElement>(null), pop = useRef<HTMLDivElement>(null);
  const open = usePop(button, pop, id), who = helper(teacher), name = t(`camera.helper.${who}`), here = own.step === "on" && own.session === session;
  const does = how || lost ? helping(how, here) : [], first = does[0];
  const says = (what: string) => t(`camera.helper.${what}`, { name }), live = !!how?.live;
  return (
    <div className="cam-helper" data-small={small || undefined} data-does={first}>
      <button type="button" ref={button} aria-expanded={open} aria-label={`${t("camera.helper.label", { name })}${first ? `. ${says(first)}` : ""}`} title={first && says(first)}>
        <span className="cam-helper__ring"><img src={FACE[who]} alt="" /></span>
        {first && <i aria-hidden="true" />}
        {live && <b aria-hidden="true">{t("camera.helper.live")}</b>}
      </button>
      <span className="ks-hidden" role="status">{first && first !== "off" && first !== "quiet" ? says(first) : ""}</span>
      <div ref={pop} id={id} popover="auto" className="cam-pop" role="dialog" aria-label={t("camera.helper.label", { name })}>
        <p className="cam-pop__who"><img src={FACE[who]} alt="" /><b>{t("camera.helper.label", { name })}</b></p>
        <p>{t(teacher ? "camera.helper.who" : "camera.helper.who_alone", { name, teacher })}</p>
        {does.map((what) => <p key={what} className="cam-pop__now" data-does={what}><i aria-hidden="true" /><b>{says(what)}</b></p>)}
        <Notes how={how} />
        <p>{t("camera.helper.never", { name })}</p>
        <p>{t(how?.student ? "camera.helper.no.student" : "camera.helper.no.school")} <a href={link("/camera/sheet")}>{t("camera.sheet.link")}</a></p>
      </div>
    </div>
  );
}

/** For the human teacher only, and only while it is so: somebody seems to look away. Uncertain, without a number, and never an alarm. */
export function Notes({ how }: { how?: How }) {
  const { t } = useTexts();
  return <>{how?.notes.map((n) => <p key={n.name} className="cam-note" dir="auto">{n.name ? t("camera.note.one", { name: n.name }) : t("camera.note.room")}</p>)}</>;
}
