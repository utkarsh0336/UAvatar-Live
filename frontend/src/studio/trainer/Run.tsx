import { useId, useRef, useState, type FormEvent } from "react";
import { Icon } from "../../components/Icon";
import { fileUrl, makePictures, stop, train, useCall, usePlaces, type Step } from "../api";
import { count } from "../Setup";
import { Ask, Choice, Foot, Hear, Hint, Shot, Stepper } from "../ui";
import { Clip } from "./Clip";
import { STEPS } from "./Setup";
import { called, Face, running, type PageProps } from "./parts";

export const rupees = (n: number) => `₹${Math.round(n).toLocaleString("en-IN")}`;
export function time(seconds: number) {
  const minutes = Math.max(1, Math.round(seconds / 60)), h = Math.floor(minutes / 60), m = minutes % 60;
  return [h && `${h} h`, (m || !h) && `${m} min`].filter(Boolean).join(" ");
}
/** Whole rupees out of what was typed: "2,500" is 2500. Not a number when it could mean something else. */
const amount = (text: string) => (/^[1-9]\d*$/.test(text.replace(/[\s,₹]/g, "")) ? Number(text.replace(/[\s,₹]/g, "")) : NaN);

/* ---------- Before a run: where, on how many graphics cards, and my limit ---------- */

export function Plan({ avatar, open }: PageProps) {
  const { id, yes, run: last, state, reason } = avatar;
  const first = !yes.first; // step 2: the pictures and voices come before my first yes, the training after it
  const places = usePlaces(avatar);
  const { say, busy, run } = useCall();
  const [placeId, setPlace] = useState(last?.place ?? "practice");
  const [cards, setCards] = useState(last?.for === "training" ? last.gpus : 6);
  const [limit, setLimit] = useState("");
  const [left, setLeft] = useState(false); // I was in the field for the limit and have left it
  const [asking, setAsking] = useState(false);
  const field = useRef<HTMLInputElement>(null);
  const ids = { limit: useId(), hint: useId(), problem: useId() };

  const place = places.find((p) => p.id === placeId);
  const gpus = first ? 1 : Math.min(cards, place?.most_gpus ?? 1);
  const guess = first ? place?.check : place?.estimates[gpus - 1];
  const sum = amount(limit);
  const wrong = limit.trim() ? (sum ? "" : "Please enter whole rupees, for example 2,500.") : place?.needs_limit ? "A rented place needs a limit in rupees." : "";
  const go = (e: FormEvent) => {
    e.preventDefault();
    setLeft(true);
    if (wrong) return field.current?.focus();
    setAsking(true);
  };
  const start = () => {
    setAsking(false);
    void run(async () => {
      await (first ? makePictures(id, placeId, sum || null) : train(id, placeId, gpus, sum || null));
      open({ at: "training", id }, true);
    });
  };

  const missing = [avatar.pictures, avatar.voices].map((some) => some.filter((x) => x.state !== "done" || x.practice && !place?.example).length);
  const voice = avatar.voices.find((v) => v.id === avatar.voice)?.name;
  const mine = avatar.pictures.filter((p) => p.from === "you").length;
  const facts = [
    ["Name", avatar.name || "None yet"],
    ["Voice", voice ?? (avatar.voice_words || "Your choice after this step")],
    ["Pictures", mine === avatar.pictures.length ? `All ${mine} are yours` : `${mine} are yours, ${avatar.pictures.length - mine} come from the module`],
    ["Still to make", first ? `${count(missing[0], "picture")}, ${count(missing[1], "voice")}` : avatar.open ? count(avatar.open, "part") : "80 movements, 16 facial expressions, the look and the voice"],
  ];
  const stopped = state === "stopped" || state === "failed";
  return (
    <form onSubmit={go} noValidate>
      {first && <Stepper steps={STEPS} now={2} id={id} open={open} />}
      <h1>{first ? "Pictures and voices" : stopped ? "Go on with the training" : avatar.open ? "Make the marked parts again" : "Time and cost"}</h1>
      <p className="hm-lead">
        {first
          ? "The module makes the missing pictures and four voices. You look at them before the big training is paid."
          : "More graphics cards make it faster, and the cost stays almost the same."}
      </p>
      {stopped && <Hint>{reason}</Hint>}
      <div className="st-two">
        <div>
          <dl className="st-big">
            <div>
              <dt>Time, estimate</dt>
              <dd>{guess ? time(guess.seconds) : "–"}</dd>
            </div>
            <div>
              <dt>Cost, estimate{place?.example && " (example)"}</dt>
              <dd>{guess ? rupees(guess.inr) : "–"}</dd>
            </div>
          </dl>
          <fieldset className="st-where">
            <legend>Where does it run?</legend>
            {places.map((p) => (
              <Choice key={p.id} name="place" checked={p.id === placeId} disabled={!p.ready} onChoose={() => setPlace(p.id)}>
                <span>
                  <b>{p.name}</b>
                  {p.ready ? p.note : p.why}
                </span>
                <span className="st-tag">{p.example ? "Practice" : p.inr_per_hour ? `${rupees(p.inr_per_hour)} an hour` : "Free"}</span>
              </Choice>
            ))}
          </fieldset>
          {!first && place && place.most_gpus > 1 && (
            <fieldset className="st-plans">
              <legend>How many graphics cards?</legend>
              {place.estimates.map((e) => (
                <Choice key={e.gpus} name="cards" checked={e.gpus === gpus} onChoose={() => setCards(e.gpus)}>
                  <b>{e.gpus}</b>
                  <span>{time(e.seconds)}</span>
                  <span>{rupees(e.inr)}</span>
                </Choice>
              ))}
            </fieldset>
          )}
          {(place?.needs_limit || place?.example) && (
            <div className="uav-field st-limit">
              <label className="uav-field__label" htmlFor={ids.limit}>
                My limit in rupees {!place.needs_limit && <span className="uav-field__optional">(optional)</span>}
              </label>
              <input
                ref={field}
                id={ids.limit}
                className="uav-input"
                value={limit}
                inputMode="numeric"
                autoComplete="off"
                maxLength={9}
                placeholder={guess ? (Math.ceil(guess.inr / 100) * 100).toLocaleString("en-IN") : ""}
                required={place.needs_limit}
                aria-invalid={left && !!wrong}
                aria-describedby={left && wrong ? `${ids.problem} ${ids.hint}` : ids.hint}
                onChange={(e) => setLimit(e.target.value)}
                onBlur={() => setLeft(true)}
              />
              {left && wrong && (
                <p id={ids.problem} className="uav-field__error">
                  {wrong}
                </p>
              )}
              <p id={ids.hint} className="uav-field__hint">
                {guess && sum < guess.inr ? `The estimate is ${rupees(guess.inr)}, so this may stop before the end. ` : ""}
                At this sum the run stops by itself. What is finished is kept.
              </p>
            </div>
          )}
        </div>
        <aside className="st-side" aria-label="Summary">
          <section className="st-card st-summary">
            <div className="st-summary__face">
              <Face avatar={avatar} />
            </div>
            <h2>Summary</h2>
            <dl>
              {facts.map(([what, value]) => (
                <div key={what}>
                  <dt>{what}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
          </section>
        </aside>
      </div>
      <Foot missing={say} onBack={() => open({ at: first ? "voice" : "check", id })}>
        <button type="submit" className="hm-btn hm-btn--main hm-btn--large" disabled={!place || busy}>
          {first ? "Make them now" : stopped ? "Go on" : avatar.open ? "Make them again" : "Start training"}
          <Icon name="arrowRight" size={16} />
        </button>
      </Foot>
      <Ask open={asking} title={first ? `Make the pictures and voices of ${called(avatar)}?` : `Start the training of ${called(avatar)}?`} no="Not yet" yes="Start now" onNo={() => setAsking(false)} onYes={start}>
        {guess && (
          <p>
            With {gpus === 1 ? "one graphics card" : `${gpus} graphics cards`} it takes about <b>{time(guess.seconds)}</b> and costs about <b>{rupees(guess.inr)}</b>. That is an estimate.
          </p>
        )}
        {!!sum && (
          <p>
            It stops by itself at <b>{rupees(sum)}</b>.
          </p>
        )}
        <p>
          {place?.example
            ? "This is practice mode: nothing is trained, no graphics card is rented, and you pay nothing. The hours pass within a minute."
            : place?.needs_limit
              ? `This rents graphics cards at ${place.name} for real money.`
              : "This runs on your own graphics card. You pay only for the electricity."}
        </p>
      </Ask>
    </form>
  );
}

/* ---------- A run ---------- */

const ABOUT: Record<string, string> = {
  upload: "The photos arrive.",
  check: "Missing sides are added, and four voices.",
  look: "The avatar must look like the photos.",
  movements: "Teaching at the board, clip by clip.",
  voice: "The chosen voice learns to teach.",
  face: "The lips must fit the voice.",
  teach: "The avatar gives a first lesson.",
  publish: "Only after your yes.",
};
const WORDS = { done: "Done", running: "Running", waiting: "Waiting" };
const progress = (s: Step) => (s.total > 1 && s.done ? `${s.done} of ${s.total}` : WORDS[s.state]);

export function Training({ avatar, open }: PageProps) {
  const [stopping, setStopping] = useState(false);
  const { say, busy, run: call } = useCall();
  const { id, run, state, percent } = avatar, name = called(avatar);
  const first = run?.for !== "training", on = running(avatar);
  const voice = avatar.voices.find((v) => v.id === avatar.voice);
  const pictures = avatar.pictures.filter((p) => p.from === "module" && p.state === "done").slice(-5).reverse();
  const moves = avatar.movements.filter((m) => m.state === "done").slice(-5).reverse();

  const goOn = () => open({ at: "plan", id });
  const look = () => open({ at: "check", id });
  const now: { title: string; lead: string; button?: string; act?: () => void } = {
    draft: { title: "Nothing is running", lead: "First come the photos, a name and a voice.", button: "Go on", act: () => open({ at: "photos", id }) },
    checking: { title: `The pictures and voices of ${name} are being made`, lead: "You can close this page. The work goes on." },
    training: { title: `${name} is being trained`, lead: "You can close this page. The training goes on." },
    stopped: { title: first ? "The pictures and voices are stopped" : "The training is stopped", lead: avatar.reason, button: avatar.go_on?.say, act: goOn },
    failed: { title: "One part did not succeed", lead: avatar.reason, button: avatar.go_on?.say, act: goOn },
    first_yes: { title: "The pictures and voices are ready", lead: "Look at them and choose a voice. Nothing is trained before your yes.", button: "Look at them", act: look },
    second_yes: { title: `${name} is trained`, lead: "Watch the lesson, then decide on each part.", button: "Check the result", act: look },
    ready: { title: `${name} is ready`, lead: "You have said yes to every part.", button: "Open avatar", act: () => open({ at: "avatar", id }) },
  }[state];

  return (
    <>
      <h1>{now.title}</h1>
      <p className="hm-lead">{now.lead}</p>
      <div className="st-two st-two--even">
        <div>
          <section className="st-card" aria-labelledby="progress-title">
            <h2 id="progress-title" className="st-percent">
              {percent} %
            </h2>
            <progress max={100} value={percent} aria-labelledby="progress-title" />
            {run && (
              <dl className="st-pair">
                <div>
                  <dt>Time left</dt>
                  <dd>{on ? `about ${time(run.seconds_left)}` : "none"}</dd>
                </div>
                <div>
                  <dt>Cost of this run{run.example && " (example)"}</dt>
                  <dd>
                    {rupees(run.inr)}
                    {run.limit_inr && ` of ${rupees(run.limit_inr)}`}
                  </dd>
                </div>
              </dl>
            )}
            {run && <p>{run.example ? `Practice with ${count(run.gpus, "graphics card")}. Nothing is charged.` : `${count(run.gpus, "graphics card")}. Really charged for this avatar so far: ${rupees(avatar.inr)}.`}</p>}
          </section>
          <ol className="st-steps" aria-label="The steps of the training">
            {avatar.steps.map((s, i) => (
              <li key={s.id} data-state={s.state}>
                <span className="st-number" aria-hidden="true">
                  {s.state === "done" ? <Icon name="check" size={16} /> : i + 1}
                </span>
                <p>
                  <b>{s.name}</b>
                  <span>{ABOUT[s.id]}</span>
                </p>
                <span className="st-steps__state">{progress(s)}</span>
              </li>
            ))}
          </ol>
        </div>
        <div>
          {voice?.file && (
            <section className="st-card st-live" aria-labelledby="voice-title">
              <Face avatar={avatar} />
              <div>
                <h2 id="voice-title">The voice you chose</h2>
                <p>
                  {voice.name}: {voice.about}
                </p>
                <Hear file={fileUrl(id, voice.file)} what={`the voice “${voice.name}”`} />
              </div>
            </section>
          )}
          <section className="st-card" aria-labelledby="notes-title">
            <h2 id="notes-title">What happened</h2>
            {avatar.notes.length ? (
              <ol className="st-notes">
                {avatar.notes
                  .slice(-7)
                  .reverse()
                  .map((n, i) => (
                    <li key={`${n.at} ${n.say} ${i}`} data-kind={n.kind}>
                      <time dateTime={n.at}>{new Date(n.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</time>
                      <span>{n.say}</span>
                    </li>
                  ))}
              </ol>
            ) : (
              <p>Nothing special so far.</p>
            )}
          </section>
        </div>
      </div>

      <section className="st-block" aria-labelledby="new-title">
        <h2 id="new-title">{first ? "Newest pictures" : "Newest movements"}</h2>
        {(first ? pictures : moves).length ? (
          <ul className="st-moves st-moves--square">
            {first
              ? pictures.map((p) => (
                  <li key={p.id}>
                    <Shot url={fileUrl(id, p.file)} alt={p.text} />
                    <b>{p.text}</b>
                  </li>
                ))
              : moves.map((m) => (
                  <li key={m.id} data-again={m.again ? true : undefined}>
                    <Clip id={id} file={m.file} alt={m.name} />
                    <b>{m.name}</b>
                    {m.again && <span>Made again: {m.again}</span>}
                  </li>
                ))}
          </ul>
        ) : (
          <p className="uav-muted">{first ? "None yet." : "None yet. They come when the look is right."}</p>
        )}
      </section>

      <Foot missing={say || (on ? "" : now.title)}>
        {now.button && (
          <button type="button" className="hm-btn hm-btn--main hm-btn--large" onClick={now.act}>
            {now.button}
            <Icon name="arrowRight" size={16} />
          </button>
        )}
        {on && (
          <button type="button" className="hm-btn hm-btn--line hm-btn--large" disabled={busy} onClick={() => setStopping(true)}>
            {first ? "Stop" : "Stop training"}
          </button>
        )}
      </Foot>
      <Ask
        open={stopping && on}
        title={first ? "Stop making the pictures and voices?" : `Stop the training of ${name}?`}
        no="Go on"
        yes={first ? "Stop now" : "Stop training"}
        danger
        onNo={() => setStopping(false)}
        onYes={() => {
          setStopping(false);
          void call(() => stop(id));
        }}
      >
        <p>What is finished is kept, and you can go on later. Parts that are being made right now are lost.</p>
        {run && <p>{run.example ? "This is practice mode: you pay nothing." : `So far this run costs ${rupees(run.inr)}.`}</p>}
      </Ask>
    </>
  );
}
