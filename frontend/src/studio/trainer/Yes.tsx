import { useId, useRef, useState, type ReactNode } from "react";
import { Icon } from "../../components/Icon";
import { fileUrl, firstYes, judge, secondYes, useCall, type Avatar, type Part, type PartId } from "../api";
import { GROUPS } from "../Ready";
import { count } from "../Setup";
import { Choice, Foot, Hear, Hint, Shot } from "../ui";
import { Player } from "./Lesson";
import { toLookAt } from "./Look";
import { atSecond, called, Face, Film, Help, Origin, resultsOf, type PageProps } from "./parts";

export const Check = (props: PageProps) => (atSecond(props.avatar) ? <Second {...props} /> : <First {...props} />);

const idsOf = (part: Part) => part.made.map((item) => item.split("/")[1]);
/** What I mark to be made again: of each part the single results. It stays on this page until I press the button, and `save` tells the service then. */
function useMarks({ id, parts }: Avatar) {
  const [marks, setMarks] = useState<Partial<Record<PartId, string[]>>>(() => Object.fromEntries(parts.filter((p) => p.word === "again").map((p) => [p.id, p.items.length ? p.items : idsOf(p)])));
  const of = (part: PartId) => marks[part] ?? [];
  return {
    of,
    /** The same clip can belong to two parts. */
    many: new Set(parts.flatMap((p) => p.made.filter((item) => of(p.id).includes(item.split("/")[1])))).size,
    set: (part: PartId, items: string[]) => setMarks((m) => ({ ...m, [part]: items })),
    toggle: (part: PartId, item: string, on: boolean) => setMarks((m) => ({ ...m, [part]: on ? [...(m[part] ?? []), item] : m[part]?.filter((i) => i !== item) })),
    save: async (wrong = "") => {
      for (const p of parts) {
        const items = of(p.id);
        if (items.length) await judge(id, p.id, "again", items.length < p.made.length ? items : [], wrong);
        else if (p.word === "again") await judge(id, p.id, "");
      }
    },
  };
}
type Marks = ReturnType<typeof useMarks>;

const Again = ({ what, on, onMark }: { what: string; on: boolean; onMark: (on: boolean) => void }) => (
  <label className="st-pill st-pill--again st-pill--small">
    <input type="checkbox" checked={on} aria-label={`Make again: ${what}`} onChange={(e) => onMark(e.target.checked)} />
    <span>Make again</span>
  </label>
);

/** The end of both pages: what I marked is made again, or else `children` holds my yes. */
function Decide({ avatar, marks, open, missing, problem, children }: Pick<PageProps, "avatar" | "open"> & { marks: Marks; missing: string; problem: ReturnType<typeof useCall>["problem"]; children: ReactNode }) {
  const [wrong, setWrong] = useState("");
  const { problem: refused, busy, once } = useCall();
  const field = useId();
  if (!marks.many)
    return (
      <Foot missing={problem?.say ?? missing}>
        {children}
        <Help problem={problem} at="check" avatar={avatar} open={open} />
      </Foot>
    );
  const redo = () =>
    once(async () => {
      await marks.save(wrong.trim());
      open({ at: "plan", id: avatar.id });
    });
  return (
    <>
      <div className="uav-field st-limit">
        <label className="uav-field__label" htmlFor={field}>
          What is wrong? <span className="uav-field__optional">(optional)</span>
        </label>
        <input id={field} className="uav-input" value={wrong} maxLength={300} autoComplete="off" placeholder="The hand looks strange" onChange={(e) => setWrong(e.target.value)} />
      </div>
      <Foot missing={refused?.say ?? "Next you see the time and the cost."}>
        <button type="button" className="hm-btn hm-btn--main hm-btn--large" aria-disabled={busy} onClick={redo}>
          <Icon name="again" size={16} />
          Make {marks.many} marked again
        </button>
        <Help problem={refused} at="check" avatar={avatar} open={open} />
      </Foot>
    </>
  );
}

/* ---------- My first yes: the pictures and the voice, before the big training is paid ---------- */

function First({ avatar, open }: PageProps) {
  const { id } = avatar;
  const marks = useMarks(avatar);
  const [voice, setVoice] = useState(avatar.voice);
  const { problem, busy, once } = useCall();
  const yes = () =>
    once(async () => {
      await marks.save(); // a mark that I took back
      await firstYes(id, voice);
      open({ at: "plan", id });
    });
  return (
    <>
      <h1>Your first yes</h1>
      <p className="hm-lead">Is this the right person, from all sides? Which voice fits? Only after your yes comes the big training.</p>
      <div className="st-two st-two--even">
        <section className="st-card" aria-labelledby="voices-title">
          <h2 id="voices-title">Choose the voice</h2>
          <p>All four say: “{avatar.voices[0].says}”</p>
          <ul className="st-voices" aria-label="Voices">
            {avatar.voices.map((v) => (
              <li key={v.id}>
                <Choice name="voice" checked={voice === v.id} disabled={v.state !== "done"} onChoose={() => setVoice(v.id)}>
                  <b>{v.name}</b>
                  <Origin item={v} />
                </Choice>
                {v.file && <Hear file={fileUrl(id, v.file)} what={`the voice “${v.name}”`} />}
                <Again what={`the voice “${v.name}”`} on={marks.of("voices").includes(v.id)} onMark={(on) => marks.toggle("voices", v.id, on)} />
              </li>
            ))}
          </ul>
        </section>
        <section className="st-card st-live" aria-labelledby="live-title">
          <Face avatar={avatar} alt="The front photo" />
          <div>
            <h2 id="live-title">First live version</h2>
            <p>Here the face will speak with the voice you choose, before the big training is paid. This part of the module is not built yet.</p>
          </div>
        </section>
      </div>
      <Pictures avatar={avatar} marks={marks}>
        {toLookAt(avatar).length > 0 && (
          <button type="button" className="hm-btn hm-btn--line" onClick={() => open({ at: "look", id })}>
            Look at every picture in large
          </button>
        )}
        <button type="button" className="hm-textlink" onClick={() => open({ at: "photos", id })}>
          Change my photos
        </button>
      </Pictures>
      <Decide avatar={avatar} marks={marks} open={open} problem={problem} missing={voice ? "Next you see the time and the cost of the training." : "Next: choose one of the four voices."}>
        <button type="button" className="hm-btn hm-btn--main hm-btn--large" disabled={!voice} aria-disabled={busy} onClick={yes}>
          <Icon name="check" size={16} />
          Yes, go on to the training
        </button>
      </Decide>
    </>
  );
}

/** All 27 pictures in three groups. With `marks` those that the module made can be marked. */
export function Pictures({ avatar, marks, children }: { avatar: Avatar; marks?: Marks; children?: ReactNode }) {
  return (
    <section className="st-block" aria-labelledby="pictures-title">
      <div className="st-card__head">
        <h2 id="pictures-title">All {avatar.pictures.length} pictures</h2>
        {children}
      </div>
      {GROUPS.map(([title, look, test]) => (
        <div key={look}>
          <h3>{title}</h3>
          <ul className={`st-gallery st-gallery--${look}`}>
            {avatar.pictures
              .filter((p) => test.test(p.id))
              .map((p) => (
                <li key={p.id}>
                  <Shot url={fileUrl(avatar.id, p.file)} alt={p.name} />
                  <span aria-hidden="true">{p.name}</span>
                  <Origin item={p} />
                  {p.again && <span className="st-made">Made again: {p.again}</span>}
                  {marks && !p.by_me && <Again what={p.name} on={marks.of("pictures").includes(p.id)} onMark={(on) => marks.toggle("pictures", p.id, on)} />}
                </li>
              ))}
          </ul>
        </div>
      ))}
    </section>
  );
}

/* ---------- My second yes: the trained avatar, before it is published ---------- */

function Second({ avatar, open }: PageProps) {
  const { id, state } = avatar;
  const marks = useMarks(avatar);
  const { problem, busy, run, once } = useCall();
  const parts = avatar.parts.filter((p) => p.at === "second");
  const good = parts.filter((p) => p.word === "good" && !marks.of(p.id).length);
  const line = useRef<Promise<void>>(Promise.resolve());
  const isGood = (some: Part[]) => {
    some.forEach((p) => marks.set(p.id, []));
    // One after the other: I can go on to the next part while the service still answers
    line.current = line.current.then(() =>
      run(async () => {
        for (const p of some) if (p.word !== "good") await judge(id, p.id, "good");
      }),
    );
  };
  const publish = () =>
    once(async () => {
      await secondYes(id);
      open({ at: "done", id }, true);
    });
  const spoken = avatar.others.find((r) => r.id === "voice_test" && /\.(mp3|wav)$/.test(r.file));
  return (
    <>
      <h1>{state === "ready" ? `Make a part of ${called(avatar)} again` : `Check ${called(avatar)}`}</h1>
      <p className="hm-lead">{state === "ready" ? "Mark what you don't like. The new version needs your yes again." : "Watch the lesson, then decide on each part. Nothing goes live without your yes."}</p>
      <div className="st-two st-two--even">
        <Player avatar={avatar} />
        <section className="st-card" aria-labelledby="parts-title">
          <div className="st-card__head">
            <h2 id="parts-title">Six parts</h2>
            {good.length < parts.length && !marks.many && (
              <button type="button" className="hm-textlink" aria-disabled={busy} onClick={() => isGood(parts)}>
                Everything looks good
              </button>
            )}
          </div>
          <ul className="st-parts">
            {parts.map((p) => {
              const marked = marks.of(p.id).length, clips = shown(avatar, p).length;
              return (
                <li key={p.id}>
                  <fieldset>
                    <legend>
                      {p.name}
                      {p.new && !marked && <span className="st-tag">New version</span>}
                      {marked > 0 && marked < p.made.length && <span className="st-tag">{marked} marked</span>}
                    </legend>
                    <Choice className="st-pill" name={p.id} checked={good.includes(p)} onChoose={() => isGood([p])}>
                      <span>Looks good</span>
                    </Choice>
                    <Choice className="st-pill st-pill--again" name={p.id} checked={marked > 0} disabled={p.again >= p.most_again} onChoose={() => marks.set(p.id, idsOf(p))}>
                      <span>Make again</span>
                    </Choice>
                    {p.id === "voice" && spoken && <Hear file={fileUrl(id, spoken.file)} what="the trained voice" />}
                    {clips > 1 && (
                      <button type="button" className="hm-textlink" onClick={() => (p.id === "look" ? open({ at: "look", id }) : showClips(p.id))}>
                        Look at all {clips}
                      </button>
                    )}
                    {p.again > 0 && (
                      <span className="st-times">
                        Made again {p.again} of {p.most_again} times
                      </span>
                    )}
                  </fieldset>
                </li>
              );
            })}
          </ul>
        </section>
      </div>
      <section className="st-block st-lists" aria-labelledby="clips-title">
        <h2 id="clips-title">Look at single clips</h2>
        {parts.map((p) => shown(avatar, p).length > 1 && <Clips key={p.id} avatar={avatar} part={p} marks={marks} />)}
      </section>
      <Decide avatar={avatar} marks={marks} open={open} problem={problem} missing={state === "ready" ? "Every part has your yes." : good.length < parts.length ? `${good.length} of ${parts.length} parts look good to you so far.` : ""}>
        {state === "ready" ? (
          <button type="button" className="hm-btn hm-btn--line hm-btn--large" onClick={() => open({ at: "avatar", id })}>
            Open avatar
          </button>
        ) : (
          <button type="button" className="hm-btn hm-btn--main hm-btn--large" disabled={good.length < parts.length} aria-disabled={busy} onClick={publish}>
            <Icon name="check" size={16} />
            Approve and publish
          </button>
        )}
      </Decide>
    </>
  );
}
/** Opens the list of the clips and goes there. */
function showClips(part: PartId) {
  const list = document.getElementById(part) as HTMLDetailsElement;
  list.open = true;
  list.querySelector("summary")!.focus({ preventScroll: true });
  list.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
}

/** The results of a part that can be looked at. */
const shown = (avatar: Avatar, part: Part) => resultsOf(avatar, part).filter((r) => r.preview || r.file.endsWith(".png"));

/** The clips of a part, or its pictures, in their groups. With `marks` single ones can be marked. */
export function Clips({ avatar, part, marks }: { avatar: Avatar; part: Part; marks?: Marks }) {
  const clips = shown(avatar, part), groups = [...new Set(clips.map((c) => c.group ?? ""))];
  const full = part.again >= part.most_again;
  return (
    <details id={part.id} className="st-list st-clips">
      <summary>
        {part.name}: {count(clips.length, part.id === "look" ? "picture" : "clip")}
        <Icon name="chevronDown" size={14} />
      </summary>
      {groups.map((group) => (
        <div key={group}>
          {groups.length > 1 && <h3>{group}</h3>}
          <ul className="st-moves st-moves--square">
            {clips
              .filter((c) => (c.group ?? "") === group)
              .map((c) => (
                <li key={c.id}>
                  <Film id={avatar.id} clip={c} />
                  <b>{c.name}</b>
                  {c.again && <span>Made again: {c.again}</span>}
                  {marks && !full && <Again what={c.name} on={marks.of(part.id).includes(c.id)} onMark={(on) => marks.toggle(part.id, c.id, on)} />}
                </li>
              ))}
          </ul>
        </div>
      ))}
      {clips.some((c) => c.practice) && <Hint>Practice mode: they are drawn from still pictures and only show where the real ones will stand.</Hint>}
    </details>
  );
}
