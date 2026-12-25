import { useId, useState, type FormEvent, type ReactNode } from "react";
import { Dialog } from "../components/Dialog";
import { Icon } from "../components/Icon";
import { GALLERY, LESSON, NOA_LESSON, NOA_VOICE, PICTURES, QUESTION, VOICE_TEXT, VOICES } from "./data";
import { called, change, isTheirs, remove, STAGE, type Stage } from "./store";
import { Expressions, folder, Movements, Scenery, voiceOf } from "./Training";
import { Ask, Face, Hear, Hint, Shot, useSound, type PageProps } from "./ui";

/* ---------- Published ---------- */

export function IsReady({ name, face, onLesson, onOpen }: { name: string; face: ReactNode; onLesson: () => void; onOpen: () => void }) {
  return (
    <section className="st-done" aria-labelledby="done-title">
      <div className="st-done__face">
        {face}
        <span aria-hidden="true">
          <Icon name="check" size={20} />
        </span>
      </div>
      <h1 id="done-title">{name} is ready to teach</h1>
      <p className="hm-lead">You looked at every part and said yes. Now {name} can stand at the smart board.</p>
      <div className="hm-actions">
        <button type="button" className="hm-btn hm-btn--main hm-btn--large" onClick={onLesson}>
          Use in a lesson
          <Icon name="arrowRight" size={16} />
        </button>
        <button type="button" className="hm-btn hm-btn--line hm-btn--large" onClick={onOpen}>
          Open avatar
        </button>
      </div>
    </section>
  );
}
export const Done = ({ avatar, open }: PageProps) => <IsReady name={called(avatar)} face={<Face avatar={avatar} />} onLesson={() => open({ at: "lesson", id: avatar.id })} onOpen={() => open({ at: "avatar", id: avatar.id })} />;

/* ---------- The page of one avatar ---------- */

/** The pictures of an avatar in three groups. */
export const GROUPS: [title: string, look: string, test: RegExp][] = [
  ["Face", "face", /^head/],
  ["Whole body", "body", /^body/],
  ["At the smart board", "board", /^(board|hand)/],
];

interface ProfileProps {
  name: string;
  face: ReactNode;
  stage: Stage;
  state: string;
  voice: ReactNode;
  onLesson: () => void;
  onAgain: () => void;
  onRename: (name: string) => void;
  onDelete?: () => void;
  /** A button and a question of its own for deleting, instead of `onDelete`. */
  deleting?: ReactNode;
  /** A real avatar has more to say about itself here. */
  children?: ReactNode;
}

/** The upper part of the page of one avatar: its portrait, its facts, and what can be done with it. */
export function Profile({ name, face, stage, state, voice, onLesson, onAgain, onRename, onDelete, deleting, children }: ProfileProps) {
  const [asking, setAsking] = useState<"name" | "delete" | null>(null);
  const close = () => setAsking(null);
  return (
    <>
      <div className="st-avatar">
        <div className="st-portrait">
          {face}
          <span className="hm-chip hm-card__chip st-stage" data-stage={stage}>
            {state}
          </span>
        </div>
        <div>
          <p className="hm-eyebrow">AI teacher</p>
          <h1>{name}</h1>
          <dl className="st-facts">
            <div>
              <dt>Role</dt>
              <dd>Teacher</dd>
            </div>
            <div>
              <dt>Language</dt>
              <dd>English</dd>
            </div>
            <div>
              <dt>Voice</dt>
              <dd>{voice}</dd>
            </div>
            {children}
          </dl>
          <div className="hm-actions hm-actions--row">
            <button type="button" className="hm-btn hm-btn--main hm-btn--large" onClick={onLesson}>
              Use in a lesson
              <Icon name="arrowRight" size={16} />
            </button>
            <button type="button" className="hm-btn hm-btn--line hm-btn--large" onClick={onAgain}>
              Make a part again
            </button>
          </div>
          <div className="st-small">
            <button type="button" className="hm-textlink" onClick={() => setAsking("name")}>
              Rename
            </button>
            {deleting ?? (
              <button type="button" className="hm-textlink st-delete" onClick={() => setAsking("delete")}>
                Delete avatar
              </button>
            )}
          </div>
          <Hint>What the avatar teaches comes from your documents. The knowledge base gets its own page later.</Hint>
        </div>
      </div>
      <Rename
        open={asking === "name"}
        name={name}
        onClose={close}
        onSave={(next) => {
          onRename(next);
          close();
        }}
      />
      {onDelete && (
        <Ask open={asking === "delete"} title={`Delete ${name}?`} no="Keep" yes="Delete avatar" danger onNo={close} onYes={onDelete}>
          <p>The photos, the voice and everything that was trained are gone then. You can't take this back.</p>
        </Ask>
      )}
    </>
  );
}

export function Avatar({ avatar, open }: PageProps) {
  const { id } = avatar;
  return (
    <>
      <Profile
        name={called(avatar)}
        face={<Face avatar={avatar} alt={`${called(avatar)}, an AI avatar`} />}
        stage={avatar.stage}
        state={STAGE[avatar.stage]}
        voice={
          <>
            {avatar.noa ? "Noa's voice" : VOICES[avatar.voice].name}
            <Hear file={voiceOf(avatar)} what={`the voice: “${avatar.noa ? NOA_VOICE.text : VOICE_TEXT}”`} />
          </>
        }
        onLesson={() => open({ at: "lesson", id })}
        onAgain={() => {
          change(id, { stage: "check", verdict: {}, redone: [], tries: 0 });
          open({ at: "check", id });
        }}
        onRename={(name) => change(id, { name })}
        onDelete={() => {
          open({ at: "start" }, true);
          remove(id);
        }}
      />

      <section className="st-block" aria-labelledby="pictures-title">
        <h2 id="pictures-title">All {PICTURES} pictures</h2>
        {isTheirs(avatar) && <p className="uav-muted">These are the pictures of the example Eitan.</p>}
        {GROUPS.map(([title, look, test]) => (
          <div key={look}>
            <h3>{title}</h3>
            <ul className={`st-gallery st-gallery--${look}`}>
              {GALLERY.filter(([file]) => test.test(file)).map(([file, text]) => (
                <li key={file}>
                  <Shot file={`${folder(avatar)}/${file}.jpg`} alt={text} />
                  <span aria-hidden="true">{text}</span>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </section>
      <section className="st-block st-lists" aria-labelledby="can-title">
        <h2 id="can-title">What {called(avatar)} can do</h2>
        <Movements />
        <Expressions />
      </section>
    </>
  );
}

function Rename({ open, name, onSave, onClose }: { open: boolean; name: string; onSave: (name: string) => void; onClose: () => void }) {
  const [wrong, setWrong] = useState(false);
  const field = useId(), problem = useId();
  const save = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const next = String(new FormData(e.currentTarget).get("name")).trim();
    setWrong(!next);
    if (next) onSave(next);
  };
  return (
    <Dialog open={open} title="Rename the avatar" onClose={onClose}>
      <form onSubmit={save} noValidate>
        <div className="uav-field">
          <label className="uav-field__label" htmlFor={field}>
            Name
          </label>
          <input id={field} name="name" className="uav-input" defaultValue={name} maxLength={20} autoComplete="off" required aria-invalid={wrong} aria-describedby={wrong ? problem : undefined} onChange={(e) => e.target.value.trim() && setWrong(false)} data-first />
          {wrong && (
            <p id={problem} className="uav-field__error" role="alert">
              Please enter a name.
            </p>
          )}
        </div>
        <div className="uav-dialog__answers">
          <button type="button" className="hm-btn hm-btn--line" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="hm-btn hm-btn--main">
            Save
          </button>
        </div>
      </form>
    </Dialog>
  );
}

/* ---------- A lesson at the smart board ---------- */

export function Lesson({ avatar, open }: PageProps) {
  const sound = useSound();
  const steps = avatar.noa ? NOA_LESSON : LESSON;
  const [at, setAt] = useState(0);
  const [question, setQuestion] = useState(-1); // which part of the student's question plays now
  const scene = question < 0 ? steps[at] : QUESTION[question];
  const playing = sound.file === scene.sound && !sound.paused;

  const speak = (i: number) => {
    setQuestion(-1);
    setAt(i);
    sound.play(steps[i].sound, sound.stop);
  };
  /** The teacher stops, listens and answers. Afterwards the lesson stands at the same step again. */
  const interrupt = (i = 0) => {
    setQuestion(i);
    sound.play(QUESTION[i].sound, () => {
      if (i + 1 < QUESTION.length) return interrupt(i + 1);
      setQuestion(-1);
      sound.stop();
    });
  };
  return (
    <>
      <h1>A lesson with {called(avatar)}</h1>
      <p className="hm-lead">The teacher and the smart board share one picture. Students can ask at any moment.</p>
      <div className="st-lesson">
        <Scenery scene={scene} chip={question < 0 ? `Step ${at + 1} of ${steps.length}` : "A student asks"} who={avatar.noa ? "Noa" : "Eitan"} />
        <div className="st-lesson__bar">
          <button type="button" className="hm-btn hm-btn--night" disabled={at === 0 || question >= 0} onClick={() => speak(at - 1)}>
            Previous step
          </button>
          <button type="button" className="hm-btn hm-btn--main" onClick={() => (question >= 0 || sound.file === scene.sound ? sound.toggle() : speak(at))}>
            <Icon name={playing ? "pause" : "play"} size={16} />
            {playing ? "Pause" : "Play"}
          </button>
          <button type="button" className="hm-btn hm-btn--night" disabled={at === steps.length - 1 || question >= 0} onClick={() => speak(at + 1)}>
            Next step
          </button>
          {!avatar.noa && (
            <button type="button" className="hm-btn hm-btn--night" disabled={question >= 0} onClick={() => interrupt()}>
              <Icon name="hand" size={16} />
              Interrupt
            </button>
          )}
          <button type="button" className="hm-btn hm-btn--danger" onClick={() => open({ at: "avatar", id: avatar.id })}>
            End lesson
          </button>
        </div>
      </div>
      <Hint>Still pictures with sound, as an example. In a real lesson the avatar moves, and it teaches from your own documents.</Hint>
    </>
  );
}
