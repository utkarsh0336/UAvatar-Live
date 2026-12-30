import { useCallback, useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { Icon, type IconName } from "../components/Icon";

export interface CarouselCard {
  id: string;
  name: string;
  about: string;
  chip: string;
  /** A red dot in the chip: this avatar can talk now. */
  live?: boolean;
  picture: ReactNode;
  icon: IconName;
  action: string;
  /** What the button does, when its text alone does not say it. */
  actionLabel?: string;
  onAction: () => void;
}

const SEEN = 2; // cards on each side of the middle one
const SHIFT = [0, 1, 1.65], SIZE = [1, 0.82, 0.62], VEIL = [0, 0.15, 0.5]; // for a card in the middle, next to it, and behind that

/**
 * The cards of the avatars: one in the middle, two on each side behind it. They can be scrolled like a list: pulled with a finger or the mouse,
 * with a trackpad or Shift and the wheel, with the arrow keys, the arrows and the dots. After the last card comes the first. Nothing moves by itself.
 */
export function Carousel({ cards }: { cards: CarouselCard[] }) {
  const n = cards.length, order = cards.map((c) => c.id).join(" ");
  const [at, setAt] = useState(0);
  const track = useRef<HTMLDivElement>(null);
  const pos = useRef(0); // the card in the middle; between two whole numbers while the cards move
  const goal = useRef(0);
  const frame = useRef(0);
  const pull = useRef<{ x: number; from: number; id: number; moving: boolean; last: number; speed: number; time: number } | null>(null);
  const pulled = useRef(false);
  const middle = useRef(cards[0].id);

  const paint = useCallback(() => {
    [...track.current!.children].forEach((el, i) => {
      const d = mod(i - pos.current + n / 2, n) - n / 2, far = Math.abs(d), k = Math.min(Math.floor(far), SEEN - 1), t = Math.min(far, SEEN) - k;
      const mix = (v: number[]) => v[k] + (v[k + 1] - v[k]) * t;
      const { style } = el as HTMLElement;
      style.transform = `translateX(calc(-50% + ${(Math.sign(d) * mix(SHIFT)).toFixed(4)} * var(--step))) scale(${mix(SIZE).toFixed(4)})`;
      style.zIndex = String(10 - Math.round(far * 2));
      style.opacity = String(Math.min(1, Math.max(0, (SEEN + 0.5 - far) * 2))); // it goes round to the other side unseen
      style.setProperty("--veil", mix(VEIL).toFixed(3));
    });
    const now = mod(Math.round(pos.current), n);
    middle.current = order.split(" ")[now];
    setAt(now);
  }, [n, order]);
  // The cards can change after the first look, when the server has said who can be called. The places belong to the numbers of the cards,
  // so they are given out anew, and the card in the middle stays there.
  useLayoutEffect(() => {
    cancelAnimationFrame(frame.current);
    pos.current = goal.current = Math.max(0, order.split(" ").indexOf(middle.current));
    paint();
  }, [paint, order]);
  useEffect(() => () => cancelAnimationFrame(frame.current), []);

  const go = useCallback(
    (to: number) => {
      cancelAnimationFrame(frame.current);
      goal.current = to;
      const from = pos.current, start = performance.now(), time = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 500;
      const step = (now: number) => {
        const t = time ? Math.min(1, Math.max(0, now - start) / time) : 1;
        pos.current = from + (to - from) * (1 - (1 - t) ** 3);
        paint();
        if (t < 1) frame.current = requestAnimationFrame(step);
      };
      step(start);
    },
    [paint],
  );
  const show = (i: number) => go(goal.current + mod(i - goal.current + n / 2, n) - n / 2); // the shorter way round

  // One card further is --step in home.css.
  const stepWidth = () => {
    const width = track.current!.clientWidth;
    return width < 448 ? width * 0.52 : Math.min(143, width * 0.21);
  };

  // Sideways on a trackpad, or Shift and the wheel. Up and down still scrolls the page.
  useEffect(() => {
    const el = track.current!;
    let rest = 0;
    const wheel = (e: WheelEvent) => {
      const dx = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.shiftKey ? e.deltaY : 0;
      if (!dx) return;
      e.preventDefault(); // no "back" gesture of the browser
      cancelAnimationFrame(frame.current);
      pos.current += dx / stepWidth();
      paint();
      window.clearTimeout(rest);
      rest = window.setTimeout(() => go(Math.round(pos.current)), 110);
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => {
      el.removeEventListener("wheel", wheel);
      window.clearTimeout(rest);
    };
  }, [go, paint]);

  const down = (e: PointerEvent) => {
    pulled.current = false;
    if (e.button === 0) pull.current = { x: e.clientX, from: pos.current, id: e.pointerId, moving: false, last: e.clientX, speed: 0, time: e.timeStamp };
  };
  const move = (e: PointerEvent) => {
    const p = pull.current;
    if (!p || p.id !== e.pointerId) return;
    if (!p.moving) {
      if (Math.abs(e.clientX - p.x) < 8) return; // still a click
      p.moving = pulled.current = true;
      p.x = e.clientX;
      p.from = pos.current;
      cancelAnimationFrame(frame.current);
      track.current!.setPointerCapture(e.pointerId);
      track.current!.dataset.pulled = "true";
    }
    p.speed = (e.clientX - p.last) / Math.max(1, e.timeStamp - p.time);
    p.last = e.clientX;
    p.time = e.timeStamp;
    pos.current = p.from - (e.clientX - p.x) / stepWidth();
    paint();
  };
  const up = (e: PointerEvent) => {
    const p = pull.current;
    pull.current = null;
    if (!p?.moving) return;
    delete track.current!.dataset.pulled;
    const swing = e.type === "pointerup" && e.timeStamp - p.time < 60 ? (p.speed * 160) / stepWidth() : 0; // a quick swipe goes on a little
    go(Math.round(pos.current - swing));
  };
  const key = (e: KeyboardEvent) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    go(goal.current + step);
  };

  return (
    <section className="hm-carousel" aria-roledescription="carousel" aria-label="The avatars" onKeyDown={key}>
      <div className="hm-carousel__bar">
        <button type="button" className="hm-round" onClick={() => go(goal.current - 1)} aria-label="Previous avatar">
          <Icon name="arrowRight" size={16} />
        </button>
        <div className="hm-dots">
          {cards.map((c, i) => (
            <button key={c.id} type="button" className="hm-dot" aria-label={`Show ${c.name}`} aria-current={i === at ? "true" : undefined} onClick={() => show(i)} />
          ))}
        </div>
        <button type="button" className="hm-round" onClick={() => go(goal.current + 1)} aria-label="Next avatar">
          <Icon name="arrowRight" size={16} />
        </button>
      </div>
      <div
        ref={track}
        className="hm-carousel__track"
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerCancel={up}
        onDragStart={(e) => e.preventDefault()}
        onClickCapture={(e) => {
          if (pulled.current) e.stopPropagation(); // the end of a pull is no click
          pulled.current = false;
        }}
      >
        {cards.map((c, i) => {
          const d = mod(i - at + Math.floor(n / 2), n) - Math.floor(n / 2);
          return (
            <article key={c.id} className="hm-card" data-place={d} role="group" aria-roledescription="slide" aria-label={`${i + 1} of ${n}: ${c.name}`}>
              {c.picture}
              <div className="hm-card__shade" />
              <span className="hm-chip hm-card__chip">
                {c.live && <span className="hm-red" aria-hidden="true" />}
                {c.chip}
              </span>
              <div className="hm-card__text">
                <h2>{c.name}</h2>
                <p>{c.about}</p>
                <button type="button" className="hm-card__go" onClick={c.onAction} aria-label={c.actionLabel}>
                  <Icon name={c.icon} size={16} />
                  {c.action}
                </button>
              </div>
              {d !== 0 && <button type="button" className="hm-card__pick" onClick={() => show(i)} aria-label={`Show ${c.name}`} tabIndex={-1} />}
            </article>
          );
        })}
      </div>
      <p className="hm-hidden" aria-live="polite">
        {cards[at].name}, {cards[at].about}
      </p>
    </section>
  );
}

const mod = (a: number, n: number) => ((a % n) + n) % n;
