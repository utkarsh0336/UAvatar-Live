import { useId, useState, type FormEvent } from "react";
import { Dialog } from "../../components/Dialog";
import { change, fileUrl, remove, useCall, usePlaces, type Cost } from "../api";
import { IsReady, Profile } from "../Ready";
import { Hear } from "../ui";
import { called, charged, Face, Help, rupees, time, type PageProps } from "./parts";
import { Clips, Pictures } from "./Yes";

export const Done = ({ avatar, open }: PageProps) => <IsReady name={called(avatar)} face={<Face avatar={avatar} />} onLesson={() => open({ at: "lesson", id: avatar.id })} onOpen={() => open({ at: "avatar", id: avatar.id })} />;

export function Avatar({ avatar, open }: PageProps) {
  const { id, state } = avatar;
  const { problem, run } = useCall();
  const voice = avatar.voices.find((v) => v.id === avatar.voice);
  return (
    <>
      <Profile
        name={called(avatar)}
        face={<Face avatar={avatar} alt={`${called(avatar)}, an AI avatar`} />}
        stage={state === "ready" ? "ready" : "check"}
        state={state === "ready" ? "Ready" : "Not published"}
        voice={
          voice ? (
            <>
              {voice.name}
              <Hear file={fileUrl(id, voice.file)} what={`the voice “${voice.name}”`} />
            </>
          ) : (
            "None yet"
          )
        }
        onLesson={() => open({ at: "lesson", id })}
        onAgain={() => open({ at: "check", id })}
        onRename={(name) => run(() => change(id, { name }))}
        deleting={<Delete avatar={avatar} open={open} />}
      >
        <div>
          <dt>Charged</dt>
          <dd>{charged(avatar) ? rupees(charged(avatar)) : "₹0, practice only"}</dd>
        </div>
      </Profile>
      <p className="st-say" role="status">
        {problem?.say}
      </p>
      <Help problem={problem} at="avatar" avatar={avatar} open={open} />
      <Runs {...{ avatar }} />
      <Pictures avatar={avatar} />
      <section className="st-block st-lists" aria-labelledby="can-title">
        <h2 id="can-title">What {called(avatar)} can do</h2>
        {avatar.parts.filter((p) => ["movements", "expressions"].includes(p.id)).map((p) => (
          <Clips key={p.id} avatar={avatar} part={p} />
        ))}
      </section>
    </>
  );
}

const END: Record<Cost["end"], string> = { "": "Running", done: "Finished", me: "Stopped by you", limit: "Stopped at your limit", failed: "Stopped by a problem" };
/** Every run of this avatar: where, how long, for how much. */
function Runs({ avatar }: Pick<PageProps, "avatar">) {
  const places = usePlaces(avatar);
  if (!avatar.costs.length) return null;
  return (
    <section className="st-block" aria-labelledby="runs-title">
      <h2 id="runs-title">Time and cost</h2>
      <ul className="st-runs">
        {avatar.costs.map((c) => (
          <li key={c.began}>
            <b>{c.phase === "checking" ? "Pictures and voices" : "Training"}</b>
            <span>
              {places?.find((p) => p.id === c.place)?.name ?? c.place}, {c.gpus} × graphics card
            </span>
            <span>{time(c.seconds)}</span>
            <span>
              {rupees(c.inr)}
              {c.example && " (example)"}
            </span>
            <span>{END[c.end]}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Everything of an avatar goes, after its name was typed. */
export function Delete({ avatar, open }: Pick<PageProps, "avatar" | "open">) {
  const { id, name } = avatar;
  const [asking, setAsking] = useState(false);
  const [typed, setTyped] = useState("");
  const { problem, busy, once } = useCall();
  const field = useId(), hint = useId();
  const go = (e: FormEvent) => {
    e.preventDefault();
    void once(async () => {
      await remove(id, typed);
      open({ at: "start" }, true);
    });
  };
  return (
    <>
      <button type="button" className="hm-textlink st-delete" onClick={() => setAsking(true)}>
        Delete avatar
      </button>
      <Dialog
        open={asking}
        title={`Delete ${name || "this draft"}?`}
        onClose={() => {
          setAsking(false);
          setTyped("");
        }}
      >
        <form className="uav-dialog__text" onSubmit={go} noValidate>
          <p>The photos, the voice and everything that was made are gone then, on this PC and for good. You can't take this back.</p>
          {name && (
            <div className="uav-field">
              <label className="uav-field__label" htmlFor={field}>
                Type the name of the avatar: {name}
              </label>
              <input id={field} className="uav-input" value={typed} autoComplete="off" aria-invalid={!!problem} aria-describedby={problem ? hint : undefined} onChange={(e) => setTyped(e.target.value)} data-first />
            </div>
          )}
          <p id={hint} className="uav-field__error" role="alert">
            {problem?.say}
          </p>
          <div className="uav-dialog__answers">
            <button type="button" className="hm-btn hm-btn--line" onClick={() => setAsking(false)} data-first={name ? undefined : true}>
              Keep
            </button>
            <button type="submit" className="hm-btn hm-btn--danger" disabled={typed.trim() !== name} aria-disabled={busy}>
              Delete avatar
            </button>
          </div>
        </form>
      </Dialog>
    </>
  );
}
