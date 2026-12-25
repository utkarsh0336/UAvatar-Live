import { useId, useState, type ReactNode } from "react";
import { Icon } from "../../components/Icon";
import { again, fileUrl, firstYes, secondYes, useCall, type Avatar, type Clip as OneClip, type Item, type Part } from "../api";
import { GROUPS } from "../Ready";
import { count } from "../Setup";
import { Player } from "../Training";
import { example } from "../store";
import { Choice, Foot, Hear, Hint, Shot, type OpenPage } from "../ui";
import { Clip } from "./Clip";
import { called, Face, type PageProps } from "./parts";

export const Check = (props: PageProps) => (props.avatar.yes.first ? <Second {...props} /> : <First {...props} />);

/** What I have marked: a part and one item of it, for example "movements point_2". Without an item it is the whole part. */
type Mark = `${Part} ${string}`;
function useMarks() {
  const [marks, setMarks] = useState<readonly Mark[]>([]);
  const mark = (key: Mark, on: boolean) => setMarks((m) => (on ? [...m, key] : m.filter((k) => k !== key)));
  return { marks, mark };
}
const Again = ({ what, on, onMark }: { what: string; on: boolean; onMark: (on: boolean) => void }) => (
  <label className="st-pill st-pill--again st-pill--small">
    <input type="checkbox" checked={on} aria-label={`Make again: ${what}`} onChange={(e) => onMark(e.target.checked)} />
    <span>Make again</span>
  </label>
);
/** Where a result comes from, as long as it is not a real one of the module. */
const Origin = ({ item }: { item: Item & { from?: string } }) => (item.from === "you" ? <span className="st-tag">Yours</span> : item.practice ? <span className="st-tag">Stand-in</span> : null);

/** The end of both pages: what I marked is made again, or else `children` holds my yes. */
function Decide({ avatar, marks, open, say, children }: { avatar: Avatar; marks: readonly Mark[]; open: OpenPage; say: string; children: ReactNode }) {
  const { id } = avatar;
  const [wrong, setWrong] = useState("");
  const { say: refused, busy, run } = useCall();
  const field = useId();
  const plan = () => open({ at: "plan", id });
  const redo = () =>
    run(async () => {
      for (const key of marks) {
        const [part, item] = key.split(" ") as [Part, string];
        await again(id, part, item, wrong.trim());
      }
      plan();
    });
  if (!marks.length && !avatar.open) return <Foot missing={say}>{children}</Foot>;
  return (
    <>
      {marks.length > 0 && (
        <div className="uav-field st-limit">
          <label className="uav-field__label" htmlFor={field}>
            What is wrong? <span className="uav-field__optional">(optional)</span>
          </label>
          <input id={field} className="uav-input" value={wrong} maxLength={300} autoComplete="off" placeholder="The hand looks strange" onChange={(e) => setWrong(e.target.value)} />
        </div>
      )}
      <Foot missing={refused || (marks.length ? "Next you see the time and the cost." : `${count(avatar.open, "part")} still ${avatar.open === 1 ? "has" : "have"} to be made again.`)}>
        <button type="button" className="hm-btn hm-btn--main hm-btn--large" disabled={busy} onClick={marks.length ? redo : plan}>
          <Icon name="again" size={16} />
          {marks.length ? `Make ${marks.length} marked again` : "Go on"}
        </button>
      </Foot>
    </>
  );
}

/* ---------- My first yes: the pictures and the voice, before the big training is paid ---------- */

function First({ avatar, open }: PageProps) {
  const { id } = avatar;
  const { marks, mark } = useMarks();
  const [voice, setVoice] = useState(avatar.voice);
  const { say, busy, run } = useCall();
  const yes = () =>
    run(async () => {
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
          <p>All four say the same words.</p>
          <ul className="st-voices" aria-label="Voices">
            {avatar.voices.map((v) => (
              <li key={v.id}>
                <Choice name="voice" checked={voice === v.id} onChoose={() => setVoice(v.id)}>
                  <b>{v.name}</b>
                  <Origin item={v} />
                </Choice>
                {v.file && <Hear file={fileUrl(id, v.file)} what={`the voice “${v.name}”`} />}
                <Again what={`the voice “${v.name}”`} on={marks.includes(`voices ${v.id}`)} onMark={(on) => mark(`voices ${v.id}`, on)} />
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
      <section className="st-block" aria-labelledby="pictures-title">
        <h2 id="pictures-title">All {avatar.pictures.length} pictures</h2>
        {GROUPS.map(([title, look, test]) => (
          <div key={look}>
            <h3>{title}</h3>
            <ul className={`st-gallery st-gallery--${look}`}>
              {avatar.pictures
                .filter((p) => test.test(p.id))
                .map((p) => (
                  <li key={p.id} data-again={p.again ? true : undefined}>
                    <Shot url={fileUrl(id, p.file)} alt={p.text} />
                    <span>{p.text}</span>
                    <Origin item={p} />
                    {p.again && <span className="st-made">Made again: {p.again}</span>}
                    {p.from === "module" && <Again what={p.text} on={marks.includes(`pictures ${p.id}`)} onMark={(on) => mark(`pictures ${p.id}`, on)} />}
                  </li>
                ))}
            </ul>
          </div>
        ))}
      </section>
      <Decide avatar={avatar} marks={marks} open={open} say={say || (voice ? "" : "Next: choose one of the four voices.")}>
        <button type="button" className="hm-btn hm-btn--main hm-btn--large" disabled={!voice || busy} onClick={yes}>
          <Icon name="check" size={16} />
          Yes, this is right
        </button>
      </Decide>
    </>
  );
}

/* ---------- My second yes: the trained avatar, before it is published ---------- */

const PARTS: [Part, string][] = [
  ["look", "Look"],
  ["movements", "Movements"],
  ["expressions", "Facial expressions"],
  ["voice", "Voice"],
  ["writing", "Writing on the smart board"],
  ["questions", "Answering questions"],
];

function Second({ avatar, open }: PageProps) {
  const { id } = avatar;
  const { marks, mark } = useMarks();
  const [good, setGood] = useState<readonly Part[]>([]);
  const { say, busy, run } = useCall();
  const marked = (part: Part) => marks.filter((m) => m.startsWith(`${part} `));
  const decide = (part: Part, isGood: boolean) => {
    setGood((g) => (isGood ? [...g.filter((p) => p !== part), part] : g.filter((p) => p !== part)));
    if (isGood) marked(part).forEach((m) => mark(m, false));
    else mark(`${part} `, true);
  };
  const markClip = (part: Part, clip: string, on: boolean) => {
    if (on) setGood((g) => g.filter((p) => p !== part));
    mark(`${part} ${clip}`, on);
  };
  const publish = () =>
    run(async () => {
      await secondYes(id);
      open({ at: "done", id }, true);
    });
  const clips = { movements: avatar.movements, expressions: avatar.expressions } as Partial<Record<Part, OneClip[]>>;
  return (
    <>
      <h1>Check {called(avatar)}</h1>
      <p className="hm-lead">Watch the lesson, then decide on each part. Nothing goes live without your yes.</p>
      <div className="st-two st-two--even">
        <Player avatar={example(id, avatar.name)} />
        <section className="st-card" aria-labelledby="parts-title">
          <div className="st-card__head">
            <h2 id="parts-title">Six parts</h2>
            {good.length < PARTS.length && !marks.length && (
              <button type="button" className="hm-textlink" onClick={() => setGood(PARTS.map(([p]) => p))}>
                Everything looks good
              </button>
            )}
          </div>
          <ul className="st-parts">
            {PARTS.map(([part, title]) => (
              <li key={part}>
                <fieldset>
                  <legend>
                    {title}
                    {clips[part] && marked(part).length > 0 && <span className="st-tag">{marked(part).length} marked</span>}
                  </legend>
                  <Choice className="st-pill" name={part} checked={good.includes(part)} onChoose={() => decide(part, true)}>
                    <span>Looks good</span>
                  </Choice>
                  {clips[part] ? (
                    <button type="button" className="hm-textlink" onClick={() => showClips(part)}>
                      Look at all {clips[part].length}
                    </button>
                  ) : (
                    <Choice className="st-pill st-pill--again" name={part} checked={marked(part).length > 0} onChoose={() => decide(part, false)}>
                      <span>Make again</span>
                    </Choice>
                  )}
                </fieldset>
              </li>
            ))}
          </ul>
        </section>
      </div>
      {PARTS.map(([part, title]) => clips[part] && <Clips key={part} avatar={avatar} part={part} title={title} clips={clips[part]} marks={marks} onMark={(clip, on) => markClip(part, clip, on)} />)}
      <Decide avatar={avatar} marks={marks} open={open} say={say || (good.length < PARTS.length ? `${good.length} of ${PARTS.length} parts look good to you so far.` : "")}>
        <button type="button" className="hm-btn hm-btn--main hm-btn--large" disabled={good.length < PARTS.length || busy} onClick={publish}>
          <Icon name="check" size={16} />
          Approve and publish
        </button>
      </Decide>
    </>
  );
}
/** Opens the list of the clips and goes there. */
function showClips(part: Part) {
  const list = document.getElementById(part) as HTMLDetailsElement;
  list.open = true;
  list.querySelector("summary")!.focus({ preventScroll: true });
  list.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
}

/** All movements or all facial expressions, in their groups. With `onMark` single clips can be marked. */
export function Clips({ avatar, part, title, clips, marks = [], onMark }: { avatar: Avatar; part: Part; title: string; clips: OneClip[]; marks?: readonly Mark[]; onMark?: (clip: string, on: boolean) => void }) {
  const groupOf = (c: OneClip) => (part === "movements" ? c.name.replace(/ \d+$/, "") : title);
  const groups = [...new Set(clips.map(groupOf))];
  return (
    <details id={part} className="st-list st-clips">
      <summary>
        {title}: {clips.length} clips
        <Icon name="chevronDown" size={14} />
      </summary>
      {groups.map((group) => (
        <div key={group}>
          {groups.length > 1 && <h3>{group}</h3>}
          <ul className="st-moves st-moves--square">
            {clips.filter((c) => groupOf(c) === group).map((c) => (
              <li key={c.id} data-again={c.again ? true : undefined}>
                <Clip id={avatar.id} file={c.file} alt={c.name} />
                <b>{c.name}</b>
                {c.again && <span>Made again: {c.again}</span>}
                {onMark && <Again what={c.name} on={marks.includes(`${part} ${c.id}`)} onMark={(on) => onMark(c.id, on)} />}
              </li>
            ))}
          </ul>
        </div>
      ))}
      {avatar.practice && <Hint>Practice mode: every clip is a still picture of the sample Eitan. After a real training they move.</Hint>}
    </details>
  );
}
