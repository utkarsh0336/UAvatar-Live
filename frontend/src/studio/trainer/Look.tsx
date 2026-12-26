import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Icon } from "../../components/Icon";
import { fileUrl, lookAt, useCall, type Avatar, type Result } from "../api";
import { count } from "../Setup";
import { Foot, Hint, Shot } from "../ui";
import { atSecond, Face, Help, Origin, phaseOf, type PageProps } from "./parts";

/** What I look at in large, one after the other: before my first yes the pictures that the module made, after it the poses in which every movement begins and ends. */
export const toLookAt = (a: Avatar): { item: string; r: Result }[] =>
  (phaseOf(a) === "checking" && !atSecond(a) ? a.pictures.filter((p) => !p.by_me).map((r) => ({ item: `pictures/${r.id}`, r })) : a.poses.map((r) => ({ item: `poses/${r.id}`, r }))).filter(({ r }) => r.file && (r.state === "done" || r.word === "again"));

/** What goes wrong most often. One click marks the picture and says why. */
const REASONS = ["A hand is not right", "The eyes look strange", "This looks like another person", "The clothes are different"];
const SAYS: Record<Result["word"], string> = { good: "Good", again: "Make again", "": "" };

/** One part of a picture, so large that every finger can be seen. `left`, `top` and `width` are parts of the picture. */
const Zoom = ({ url, alt, left, top, width, wide }: { url: string; alt: string; left: number; top: number; width: number; wide: boolean }) => (
  <span className="st-zoom" data-wide={wide || undefined}>
    <img src={url} alt={alt} draggable={false} style={{ width: `${100 / width}%`, transform: `translate(${-100 * left}%, ${-100 * top}%)` }} />
  </span>
);

export function Look({ avatar, open }: PageProps) {
  const { id } = avatar;
  const all = toLookAt(avatar);
  const [at, setAt] = useState(() => Math.max(0, all.findIndex(({ r }) => !r.word)));
  const [said, setSaid] = useState("");
  const [own, setOwn] = useState("");
  const { problem, busy, once } = useCall();
  const field = useId();
  const before = useRef<HTMLButtonElement>(null), next = useRef<HTMLButtonElement>(null);
  const section = useRef<HTMLElement>(null), strip = useRef<HTMLOListElement>(null);
  const last = all.length - 1, here = Math.min(at, last);
  const go = (to: number) => {
    setAt(to);
    setOwn("");
    // A button that switches itself off would lose the focus: the other one gets it
    if (to === 0 && document.activeElement === before.current) next.current?.focus();
    if (to === last && document.activeElement === next.current) before.current?.focus();
  };

  const shown = useRef(here);
  useEffect(() => {
    const row = strip.current, small = row?.children[here] as HTMLElement | undefined;
    if (row && small) row.scrollLeft = small.offsetLeft - row.offsetLeft - (row.clientWidth - small.offsetWidth) / 2;
    if (shown.current !== here && section.current && section.current.getBoundingClientRect().top < 0) section.current.scrollIntoView(); // I stand at the buttons below: first the new picture
    shown.current = here;
  }, [here]);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (!step || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || (e.target instanceof HTMLElement && e.target.matches("input, textarea, select"))) return;
      if (here + step >= 0 && here + step <= last) go(here + step);
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });

  const poses = all[0]?.item.startsWith("poses/"), word = poses ? "pose" : "picture";
  const back = { at: ["first_yes", "second_yes", "ready"].includes(avatar.state) ? "check" : "training", id } as const;
  if (!all.length)
    return (
      <>
        <h1>Nothing to look at yet</h1>
        <p className="hm-lead">The {word}s appear here as soon as they are made.</p>
      </>
    );

  const { item, r } = all[here], part = avatar.parts.find((p) => p.made.includes(item))!;
  const url = fileUrl(id, r.file), full = part.again >= part.most_again;
  const marked = all.filter((x) => x.r.word === "again").length, good = all.filter((x) => x.r.word === "good").length;
  const decide = (my: "good" | "again" | "", wrong = "") =>
    once(async () => {
      await lookAt(id, item, my, wrong);
      setSaid(my === "again" ? `“${r.name}” will be made again: ${wrong}.` : my ? `“${r.name}” is good.` : `“${r.name}” is open again.`);
      if (!my) return;
      const open_ = [...all.keys()].map((i) => (here + 1 + i) % all.length).find((i) => i !== here && !all[i].r.word);
      if (open_ !== undefined) go(open_);
    });
  const send = (e: FormEvent) => {
    e.preventDefault();
    if (own.trim()) void decide("again", own.trim().replace(/\.$/, ""));
    else document.getElementById(field)?.focus();
  };
  const failed = r.checks.filter((c) => c.ok === false), doubts = r.checks.filter((c) => c.ok == null && c.say); // the program is not sure: I look myself
  return (
    <>
      <h1>Look at every {word}</h1>
      <p className="hm-lead">{poses ? "Every movement begins and ends in one of these poses. What is wrong here is wrong in all of them." : "The whole training is built on these pictures. Is it the same person, from every side?"}</p>
      <section ref={section} className="st-look" aria-roledescription="carousel" aria-label={`${count(all.length, word)}, one after the other`}>
        <div className="st-look__one" role="group" aria-roledescription="slide" aria-label={`${here + 1} of ${all.length}: ${r.name}`}>
          <figure className="st-look__big" data-kind={r.id.split("_")[0]}>
            <Shot key={url} url={url} alt={r.name} eager />
            <figcaption>
              <b>{r.name}</b>
              <span>
                {here + 1} of {all.length}
              </span>
              <Origin item={r} />
              {r.word && <span className={`st-tag st-tag--${r.word}`}>{SAYS[r.word]}</span>}
            </figcaption>
          </figure>
          <div className="st-look__near">
            {r.closer?.map((c, i) => (
              <figure key={`${url} ${i}`}>
                <Zoom url={url} alt={`${c.what === "eyes" ? "The eyes" : "A hand"} in large`} {...c} wide={c.what === "eyes"} />
                <figcaption>{c.what === "eyes" ? "Eyes" : "Hand"}</figcaption>
              </figure>
            ))}
            <figure>
              <span className="st-zoom">
                <Face avatar={avatar} alt="The front photo, to compare" />
              </span>
              <figcaption>The front photo</figcaption>
            </figure>
          </div>
        </div>
        <div className="st-look__say">
          {r.word === "again" && (
            <Hint>
              Will be made again: {r.wrong || part.wrong || "you asked for it"}.{" "}
              <button type="button" className="hm-textlink" aria-disabled={busy} onClick={() => decide("")}>
                Take it back
              </button>
            </Hint>
          )}
          {r.again && !r.word && <Hint>Made again: {r.again}.</Hint>}
          {doubts.map((c) => (
            <Hint key={c.name}>{c.say}.</Hint>
          ))}
          <div className="st-look__words">
            <button type="button" className="hm-btn hm-btn--main" aria-disabled={busy} aria-pressed={r.word === "good"} onClick={() => decide("good")}>
              <Icon name="check" size={16} />
              Good
            </button>
            {full ? (
              <p>Made again {part.again} times already. More is not possible.</p>
            ) : (
              <>
                <span id={`${field}-why`}>Make again, because:</span>
                <ul aria-labelledby={`${field}-why`}>
                  {REASONS.map((reason) => (
                    <li key={reason}>
                      <button type="button" className="hm-btn hm-btn--line hm-btn--small" aria-disabled={busy} aria-pressed={r.word === "again" && r.wrong === reason} onClick={() => decide("again", reason)}>
                        {reason}
                      </button>
                    </li>
                  ))}
                </ul>
                <form onSubmit={send}>
                  <label className="hm-hidden" htmlFor={field}>
                    Something else is wrong
                  </label>
                  <input id={field} className="uav-input" value={own} maxLength={300} autoComplete="off" placeholder="Something else" onChange={(e) => setOwn(e.target.value)} />
                  <button type="submit" className="hm-btn hm-btn--line hm-btn--small" aria-disabled={busy}>
                    Make again
                  </button>
                </form>
              </>
            )}
          </div>
          {r.checks.length > 0 && (
            <details className="st-look__checks">
              <summary>
                {failed.length ? `${count(failed.length, "check")} not passed` : `Passed the checks of the program (${r.checks.filter((c) => c.ok).length})`}
                <Icon name="chevronDown" size={14} />
              </summary>
              <ul>
                {r.checks.map((c) => (
                  <li key={c.name} data-ok={c.ok ?? "none"}>
                    {c.ok ? "✓" : c.ok === false ? "✗" : "–"} {c.name}
                    {c.say && `: ${c.say}`}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
        <nav className="st-look__all" aria-label={`Choose a ${word}`}>
          <button ref={before} type="button" className="hm-btn hm-btn--line hm-btn--small" disabled={here === 0} onClick={() => go(here - 1)}>
            Previous
          </button>
          <ol ref={strip}>
            {all.map((x, i) => (
              <li key={x.item}>
                <button type="button" aria-current={i === here || undefined} aria-label={`${i + 1}: ${x.r.name}${x.r.word ? `, ${SAYS[x.r.word].toLowerCase()}` : ""}`} data-word={x.r.word || undefined} onClick={() => go(i)}>
                  <Shot url={fileUrl(id, x.r.file)} alt="" />
                  {x.r.word && <Icon name={x.r.word === "good" ? "check" : "again"} size={12} />}
                </button>
              </li>
            ))}
          </ol>
          <button ref={next} type="button" className="hm-btn hm-btn--line hm-btn--small" disabled={here === last} onClick={() => go(here + 1)}>
            Next
          </button>
        </nav>
        <p className="hm-hidden" role="status">
          {said} {here + 1} of {all.length}: {r.name}
        </p>
      </section>
      <Foot missing={problem?.say ?? (marked ? "Next you see the time and the cost." : good === all.length ? `All ${all.length} look good to you.` : `${good} of ${all.length} look good to you so far.`)} onBack={() => open(back)}>
        {marked > 0 && (
          <button type="button" className="hm-btn hm-btn--main hm-btn--large" aria-disabled={busy} onClick={() => busy || open({ at: "plan", id })}>
            <Icon name="again" size={16} />
            Make {marked} marked again
          </button>
        )}
        <Help problem={problem} at="look" avatar={avatar} open={open} />
      </Foot>
    </>
  );
}
