import { useState } from "react";
import { Icon } from "../components/Icon";
import { EXPRESSIONS, LESSON, MOMENTS, MOVEMENTS, NEW_MOVES, NOA_LESSON, NOA_VOICE, PARTS, QUESTION, TRAINING, TRIES, VOICE_TEXT, VOICES, type Part, type Scene } from "./data";
import { called, change, type Own } from "./store";
import { Ask, Choice, Hear, Hint, Shot, useSound, type PageProps } from "./ui";

/** Whose pictures the results show: Noa has her own, every other avatar shows the example Eitan. */
export const folder = (a: Own) => (a.noa ? "noa" : "eitan");
export const voiceOf = (a: Own) => (a.noa ? NOA_VOICE.file : VOICES[a.voice].file);

/* ---------- The training ---------- */

export const Training = (props: PageProps) => (props.avatar.redoing.length ? <PartsAgain {...props} /> : <FirstTraining {...props} />);

const STATE = { done: "Done", running: "Running", waiting: "Waiting" } as const;

function FirstTraining({ avatar, open }: PageProps) {
  const [stopping, setStopping] = useState(false);
  const { id, moment } = avatar;
  const now = MOMENTS[moment], ready = moment === MOMENTS.length - 1;
  const stop = () => {
    change(id, { stage: "draft" });
    open({ at: "start" }, true);
  };
  return (
    <>
      <h1>{ready ? `${called(avatar)} is trained` : `${called(avatar)} is being trained`}</h1>
      <p className="hm-lead">You can close this page. The training goes on.</p>
      <fieldset className="st-moments">
        <legend>An example with six graphics cards, at three moments:</legend>
        {MOMENTS.map((m, i) => (
          <Choice key={m.label} className="st-pill" name="moment" checked={i === moment} onChoose={() => change(id, { moment: i })}>
            <span>{m.label}</span>
          </Choice>
        ))}
      </fieldset>

      <div className="st-two st-two--even">
        <div>
          <section className="st-card" aria-labelledby="progress-title">
            <h2 id="progress-title" className="st-percent">
              {now.done} %
            </h2>
            <progress max={100} value={now.done} aria-labelledby="progress-title" />
            <dl className="st-pair">
              <div>
                <dt>Time left</dt>
                <dd>{now.left}</dd>
              </div>
              <div>
                <dt>Cost so far</dt>
                <dd>{now.cost}</dd>
              </div>
            </dl>
            {now.note && <p>{now.note}</p>}
          </section>
          <ol className="st-steps" aria-label="The steps of the training">
            {TRAINING.map((step, i) => {
              const state = step.state[moment];
              return (
                <li key={step.name} data-state={state}>
                  <span className="st-number" aria-hidden="true">
                    {state === "done" ? <Icon name="check" size={16} /> : i + 1}
                  </span>
                  <p>
                    <b>{step.name}</b>
                    <span>{(state === "done" && step.result) || step.text}</span>
                  </p>
                  <span className="st-steps__state">{(state !== "waiting" && step.count?.[moment]) || STATE[state]}</span>
                </li>
              );
            })}
          </ol>
        </div>

        <div>
          <section className="st-card st-live" aria-labelledby="live-title">
            <Shot file={`${folder(avatar)}/head-speaking.jpg`} alt="The first live version, speaking" />
            <div>
              <h2 id="live-title">First live version</h2>
              <p>You don't like the face or the voice? Stop now. The first 15 minutes cost about ₹194.</p>
              <Hear file={voiceOf(avatar)} what="the first live version" />
            </div>
          </section>
          <section className="st-card" aria-labelledby="voices-title">
            <h2 id="voices-title">Choose the voice</h2>
            {moment === 0 ? (
              <p>The four voices are being made. They come after the first 15 minutes.</p>
            ) : (
              <>
                <p>All four say: “{VOICE_TEXT}”</p>
                <ul className="st-voices" aria-label="Voices">
                  {VOICES.map((v, i) => (
                    <li key={v.name}>
                      <Choice name="voice" checked={avatar.voice === i} onChoose={() => change(id, { voice: i })}>
                        <b>{v.name}</b>
                        {i === 0 && <span className="st-tag">Best result</span>}
                      </Choice>
                      <Hear file={v.file} what={`the voice “${v.name}”`} />
                    </li>
                  ))}
                </ul>
              </>
            )}
          </section>
        </div>
      </div>

      <section className="st-block" aria-labelledby="moves-title">
        <h2 id="moves-title">Newest movements</h2>
        {moment === 0 ? (
          <p className="uav-muted">None yet. They come when the look is right.</p>
        ) : (
          <ul className="st-moves">
            {NEW_MOVES.map((m) => (
              <li key={m.file} data-again={m.again ? true : undefined}>
                <Shot file={m.file} alt={`At the smart board: ${m.text.toLowerCase()}`} />
                <b>{m.text}</b>
                {m.again && <span>{m.again}</span>}
              </li>
            ))}
          </ul>
        )}
      </section>

      <div className="st-foot">
        <button
          type="button"
          className="hm-btn hm-btn--main hm-btn--large"
          disabled={!ready}
          onClick={() => {
            change(id, { stage: "check" });
            open({ at: "check", id });
          }}
        >
          Check the result
          <Icon name="arrowRight" size={16} />
        </button>
        {!ready && (
          <button type="button" className="hm-btn hm-btn--line hm-btn--large" onClick={() => setStopping(true)}>
            Stop training
          </button>
        )}
        <p role="status">{ready ? "" : `The result is ready at the end. In this preview, choose “${MOMENTS[2].label}” above.`}</p>
      </div>
      <Ask open={stopping} title={`Stop the training of ${called(avatar)}?`} no="Go on training" yes="Stop training" danger onNo={() => setStopping(false)} onYes={stop}>
        <p>What is trained so far is lost. In a real training you would pay {now.cost} for the time used until now.</p>
        <p>The photos, the name and the voice stay in your draft.</p>
      </Ask>
    </>
  );
}

/** Only the parts that the visitor marked run again. */
function PartsAgain({ avatar, open }: PageProps) {
  const { id, redoing, tries } = avatar;
  return (
    <>
      <h1>{redoing.length === 1 ? "One part is" : `${redoing.length} parts are`} made again</h1>
      <p className="hm-lead">Only what you marked runs again. Everything else about {called(avatar)} stays as it is.</p>
      <section className="st-card st-again" aria-label="The parts that run now">
        <progress aria-label="The marked parts are being made again" />
        <ol className="st-steps">
          {redoing.map((part, i) => (
            <li key={part} data-state="running">
              <span className="st-number" aria-hidden="true">
                {i + 1}
              </span>
              <p>
                <b>{part}</b>
                <span>A new version is being made</span>
              </p>
              <span className="st-steps__state">{STATE.running}</span>
            </li>
          ))}
        </ol>
        <p>
          Try {tries} of {TRIES}. The reserve pays for it.
        </p>
      </section>
      <div className="st-foot">
        <button
          type="button"
          className="hm-btn hm-btn--main hm-btn--large"
          onClick={() => {
            change(id, { stage: "check", redone: redoing, redoing: [] });
            open({ at: "check", id }, true);
          }}
        >
          Check the new version
          <Icon name="arrowRight" size={16} />
        </button>
        <p>In this preview you don't have to wait.</p>
      </div>
    </>
  );
}

/* ---------- The check ---------- */

export function Check({ avatar, open }: PageProps) {
  const { id, verdict, tries } = avatar;
  const again = PARTS.filter((p) => verdict[p] === "again"), good = PARTS.filter((p) => verdict[p] === "good").length;
  const decide = (part: Part, v: "good" | "again") => change(id, { verdict: { ...verdict, [part]: v } });
  const redo = () => {
    const rest = Object.fromEntries(Object.entries(verdict).filter(([, v]) => v === "good"));
    change(id, { stage: "training", verdict: rest, redoing: again, redone: [], tries: tries + 1 });
    open({ at: "training", id }, true);
  };
  const publish = () => {
    change(id, { stage: "ready", redone: [], tries: 0 });
    open({ at: "done", id }, true);
  };
  return (
    <>
      <h1>Check {called(avatar)}</h1>
      <p className="hm-lead">Watch the lesson, then decide on each part. Nothing goes live without your yes.</p>
      <div className="st-two st-two--even">
        <Player avatar={avatar} />
        <section className="st-card" aria-labelledby="parts-title">
          <div className="st-card__head">
            <h2 id="parts-title">Six parts</h2>
            {good < PARTS.length && (
              <button type="button" className="hm-textlink" onClick={() => change(id, { verdict: Object.fromEntries(PARTS.map((p) => [p, "good" as const])) })}>
                Everything looks good
              </button>
            )}
          </div>
          <ul className="st-parts">
            {PARTS.map((part) => (
              <li key={part}>
                <fieldset>
                  <legend>
                    {part}
                    {avatar.redone.includes(part) && <span className="st-tag">New version</span>}
                  </legend>
                  <Choice className="st-pill" name={part} checked={verdict[part] === "good"} onChoose={() => decide(part, "good")}>
                    <span>Looks good</span>
                  </Choice>
                  <Choice className="st-pill st-pill--again" name={part} checked={verdict[part] === "again"} disabled={tries >= TRIES} onChoose={() => decide(part, "again")}>
                    <span>Make again</span>
                  </Choice>
                </fieldset>
                {part === "Movements" && <Movements />}
                {part === "Facial expressions" && <Expressions />}
              </li>
            ))}
          </ul>
        </section>
      </div>
      <div className="st-foot">
        {again.length ? (
          <>
            <button type="button" className="hm-btn hm-btn--main hm-btn--large" onClick={redo}>
              <Icon name="again" size={16} />
              Make marked parts again
            </button>
            <p role="status">The reserve pays for this. Three tries at most.</p>
          </>
        ) : (
          <>
            <button type="button" className="hm-btn hm-btn--main hm-btn--large" disabled={good < PARTS.length} onClick={publish}>
              <Icon name="check" size={16} />
              Approve and publish
            </button>
            <p role="status">{good < PARTS.length ? `${good} of ${PARTS.length} parts look good to you so far.` : tries >= TRIES ? "The three tries are used." : ""}</p>
          </>
        )}
      </div>
    </>
  );
}

export const Movements = () => (
  <details className="st-list">
    <summary>
      {MOVEMENTS.length} movements, {MOVEMENTS.reduce((sum, [, n]) => sum + n, 0)} clips
      <Icon name="chevronDown" size={14} />
    </summary>
    <ul>
      {MOVEMENTS.map(([name, n]) => (
        <li key={name}>
          {name} <span>{n}</span>
        </li>
      ))}
    </ul>
  </details>
);
export const Expressions = () => (
  <details className="st-list">
    <summary>
      {EXPRESSIONS.length} facial expressions
      <Icon name="chevronDown" size={14} />
    </summary>
    <ul>
      {EXPRESSIONS.map((name) => (
        <li key={name}>{name}</li>
      ))}
    </ul>
  </details>
);

/* ---------- Pictures with sound ---------- */

/** One wide picture as in a video call: the teacher and the smart board, and what is being said. */
export function Scenery({ scene, chip, who }: { scene: Scene; chip: string; who: string }) {
  return (
    <div className="hm-call__picture st-scene">
      <Shot key={scene.picture} file={scene.picture} alt={scene.alt} eager />
      <span className="hm-chip hm-call__left">{chip}</span>
      <span className="hm-chip hm-call__right">AI avatar</span>
      <div className="st-scene__text" aria-live="polite">
        <p>
          <b>{scene.who ?? who}</b>
          {scene.text}
        </p>
      </div>
    </div>
  );
}

const CHAPTERS = { lesson: "Sample lesson", question: "A student asks" };

/** The sample lesson: every picture stays as long as its sound. */
export function Player({ avatar }: { avatar: Own }) {
  const sound = useSound();
  const [chapter, setChapter] = useState<keyof typeof CHAPTERS>("lesson");
  const [at, setAt] = useState(0);
  const scenes = chapter === "question" ? QUESTION : avatar.noa ? NOA_LESSON : LESSON;
  const loaded = sound.file === scenes[at].sound, playing = loaded && !sound.paused;
  const run = (i: number) => {
    setAt(i);
    sound.play(scenes[i].sound, () => (i + 1 < scenes.length ? run(i + 1) : sound.stop()));
  };
  const step = (to: number) => {
    if (playing) return run(to);
    sound.stop();
    setAt(to);
  };
  return (
    <section aria-label="Sample lesson">
      {!avatar.noa && (
        <div className="st-chapters" role="group" aria-label="Chapters">
          {(Object.keys(CHAPTERS) as (keyof typeof CHAPTERS)[]).map((c) => (
            <button
              key={c}
              type="button"
              aria-pressed={c === chapter}
              onClick={() => {
                sound.stop();
                setChapter(c);
                setAt(0);
              }}
            >
              {CHAPTERS[c]}
            </button>
          ))}
        </div>
      )}
      <Scenery scene={scenes[at]} chip="Short version for this preview" who={avatar.noa ? "Noa" : "Eitan"} />
      <div className="st-controls">
        <button type="button" className="hm-round" disabled={at === 0} onClick={() => step(at - 1)} aria-label="Previous picture">
          <Icon name="arrowLeft" size={16} />
        </button>
        <button type="button" className="hm-btn hm-btn--main" onClick={() => (loaded ? sound.toggle() : run(at + 1 === scenes.length ? 0 : at))}>
          <Icon name={playing ? "pause" : "play"} size={16} />
          {playing ? "Pause" : "Play"}
        </button>
        <button type="button" className="hm-round" disabled={at === scenes.length - 1} onClick={() => step(at + 1)} aria-label="Next picture">
          <Icon name="arrowRight" size={16} />
        </button>
        <p>
          {at + 1} of {scenes.length}
        </p>
      </div>
      <Hint>Still pictures with sound. In a real lesson the avatar moves.</Hint>
    </section>
  );
}
