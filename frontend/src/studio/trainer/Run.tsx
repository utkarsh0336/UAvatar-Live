import { useId, useRef, useState, type FormEvent } from "react";
import { Icon } from "../../components/Icon";
import { fileUrl, goOn, makePictures, stop, train, useCall, usePlaces, type PlaceId, type Result, type Step } from "../api";
import { count } from "../Setup";
import { Ask, Choice, Foot, Hear, Hint, Shot, Stepper } from "../ui";
import { toLookAt } from "./Look";
import { called, charged, Face, Film, Help, madeIn, phaseOf, rupees, running, time, type At, type PageProps } from "./parts";
import { STEPS } from "./Setup";

/** Whole rupees out of what was typed: "2,500" is 2500. Not a number when it could mean something else. */
const amount = (text: string) => (/^[1-9]\d*$/.test(text.replace(/[\s,₹]/g, "")) ? Number(text.replace(/[\s,₹]/g, "")) : NaN);
const cards = (n: number) => (n === 1 ? "one graphics card" : `${n} graphics cards`);

/* ---------- Before a run: where, on how many graphics cards, and my limit ---------- */

export function Plan({ avatar, open }: PageProps) {
  const { id, name } = avatar;
  const places = usePlaces(avatar);
  const { problem, busy, once } = useCall();
  const [pictures, setPictures] = useState(false); // the stand-ins of practice mode have to be made at a real place first
  const phase = pictures ? "checking" : phaseOf(avatar), first = phase === "checking";
  const on = avatar.before === phase, last = avatar.costs.filter((c) => c.phase === phase).at(-1);
  const [placeId, setPlace] = useState<PlaceId>(last?.place ?? "practice");
  const [wanted, setWanted] = useState(last?.gpus); // undefined: as many as the place suggests
  const [limit, setLimit] = useState("");
  const [left, setLeft] = useState(false); // I was in the field for the limit and have left it
  const [asking, setAsking] = useState(false);
  const field = useRef<HTMLInputElement>(null), choices = useRef<HTMLFieldSetElement>(null);
  const ids = { limit: useId(), hint: useId(), problem: useId() };

  const place = places?.find((p) => p.id === placeId);
  const gpus = first || !place ? 1 : Math.min(wanted ?? place.best_gpus, place.most_gpus);
  const guess = first ? place?.checking : place?.training[gpus - 1];
  // "Go on" without a new limit means what is left of the last one.
  const before = on && last?.place === placeId && last.limit_inr ? last : undefined, usedUp = before?.end === "limit";
  const rest = before && !usedUp ? before.limit_inr! - before.inr : undefined;
  const required = usedUp || (!!place?.needs_limit && rest === undefined);
  const sum = amount(limit);
  const wrong = limit.trim() ? (sum ? "" : "Please enter whole rupees, for example 2,500.") : usedUp ? "Your last limit is used up. Please enter a new one." : required ? "A rented place needs a limit in rupees." : "";
  const toLimit = () => field.current?.focus();
  const go = (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setLeft(true);
    if (wrong) return toLimit();
    setAsking(true);
  };
  const start = () => {
    setAsking(false);
    void once(async () => {
      await (on ? goOn : first ? makePictures : train)(id, { place: placeId, gpus, limit_inr: sum || null });
      open({ at: "training", id }, true);
    });
  };

  const all = madeIn(avatar, phase), still = all.filter((r) => r.state !== "done" || (r.practice && !place?.example));
  const marked = avatar.parts.some((p) => p.word === "again");
  const many = (some: Result[], word: string) => count(some.filter((r) => still.includes(r)).length, word);
  const mine = avatar.pictures.filter((p) => p.by_me).length;
  const facts = [
    ["Name", name || "None yet"],
    ["Voice", avatar.voices.find((v) => v.id === avatar.voice)?.name ?? (avatar.voice_words || "Your choice after this step")],
    ["Pictures", mine === avatar.pictures.length ? `All ${mine} are yours` : `${mine} are yours, the module makes the rest`],
    ["Still to make", first ? [many(avatar.pictures, "picture"), many(avatar.voices, "voice")].filter((some) => !some.startsWith("0 ")).join(", ") : still.length < all.length ? `${still.length} of ${all.length} parts` : `The look, ${many(avatar.movements, "movement")}, ${many(avatar.expressions, "facial expression")}, the voice and a sample lesson`],
  ];
  const [title, lead, button, question] = marked
    ? ["Make it again", "Only what you marked is made again. Everything else stays as it is.", "Make it again", `Make ${count(still.length, "part")} again?`]
    : on
      ? ["Go on", "What is finished is kept. Only the rest is made.", "Go on", `Go on with ${called(avatar)}?`]
      : first
        ? ["Pictures and voices", "The module makes the missing pictures and four voices. You look at them before the big training is paid.", "Make them now", `Make the pictures and voices of ${called(avatar)}?`]
        : ["Time and cost", "More graphics cards make it faster, and the cost stays almost the same.", "Start training", `Start the training of ${called(avatar)}?`];
  return (
    <form onSubmit={go} noValidate>
      {avatar.state === "draft" && <Stepper steps={STEPS} now={2} id={id} open={open} />}
      <h1>{title}</h1>
      <p className="hm-lead">{lead}</p>
      {on && avatar.problem && <Hint>{avatar.problem.say}</Hint>}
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
          <fieldset ref={choices} className="st-where">
            <legend>Where does it run?</legend>
            {places ? (
              places.map((p) => (
                <Choice key={p.id} name="place" checked={p.id === placeId} disabled={!p.ready} onChoose={() => setPlace(p.id)}>
                  <span>
                    <b>{p.name}</b>
                    {p.why || p.about}
                  </span>
                  <span className="st-tag">{p.example ? "Practice" : p.inr_per_hour ? `${rupees(p.inr_per_hour)} an hour` : "Free"}</span>
                </Choice>
              ))
            ) : (
              <p className="uav-muted">One moment …</p>
            )}
          </fieldset>
          {!first && place && place.training.length > 1 && (
            <fieldset className="st-plans">
              <legend>How many graphics cards?</legend>
              {place.training.map((e) => (
                <Choice key={e.gpus} name="cards" checked={e.gpus === gpus} onChoose={() => setWanted(e.gpus)}>
                  <b>{e.gpus}</b>
                  <span>{time(e.seconds)}</span>
                  <span>{rupees(e.inr)}</span>
                  {e.gpus === place.best_gpus && <span className="st-tag">Recommended</span>}
                </Choice>
              ))}
            </fieldset>
          )}
          {(place?.needs_limit || place?.example) && (
            <div className="uav-field st-limit">
              <label className="uav-field__label" htmlFor={ids.limit}>
                My limit in rupees {!required && <span className="uav-field__optional">(optional)</span>}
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
                required={required}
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
                {rest !== undefined && ` Without a new limit it stops when the rest of the last one is used up: ${rupees(rest)}.`}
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
      <Foot missing={problem?.say ?? (place && !guess ? "Everything is made already." : "")} onBack={() => open({ at: avatar.state === "draft" ? "voice" : avatar.before ? "training" : "check", id })}>
        <button type="submit" className="hm-btn hm-btn--main hm-btn--large" disabled={!guess} aria-disabled={busy}>
          {button}
          <Icon name="arrowRight" size={16} />
        </button>
        <Help problem={problem} at="plan" avatar={avatar} open={open} here={{ go_on: toLimit, train: toLimit, check: () => setPictures(true), places: () => choices.current?.querySelector<HTMLInputElement>("input:enabled")?.focus() }} />
      </Foot>
      <Ask open={asking} title={question} no="Not yet" yes="Start now" onNo={() => setAsking(false)} onYes={start}>
        {guess && (
          <p>
            With {cards(gpus)} it takes about <b>{time(guess.seconds)}</b> and costs about <b>{rupees(guess.inr)}</b>. That is an estimate.
          </p>
        )}
        {(sum || rest !== undefined) && (
          <p>
            It stops by itself at <b>{rupees(sum || rest!)}</b>.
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

const WORDS: Record<Step["state"], string> = { done: "Done", running: "Running", waiting: "Waiting", failed: "Problem" };
const progress = (s: Step) => (s.state !== "done" && s.total > 1 && s.done ? `${s.done} of ${s.total}` : WORDS[s.state]);
/** The newest first. */
const newest = <T extends Result>(some: T[]) => some.filter((r) => r.at && r.state === "done").sort((a, b) => Date.parse(b.at!) - Date.parse(a.at!)).slice(0, 5);

/** What is happening now, in every state. While something runs, the pages before it lead here. */
export function Training({ avatar, news, open }: PageProps) {
  const [stopping, setStopping] = useState(false);
  const { problem, busy, once } = useCall();
  const { id, state, percent } = avatar, name = called(avatar);
  const on = running(avatar), first = phaseOf(avatar) === "checking", run = avatar.costs.at(-1);
  const voice = avatar.voices.find((v) => v.id === avatar.voice);
  const say = avatar.problem?.say ?? "";
  const now: { title: string; lead: string; button?: string; at?: At } = {
    draft: { title: "Nothing is running", lead: "First come the photos, a name and a voice.", button: "Go on", at: "photos" as const },
    checking: { title: `The pictures and voices of ${name} are being made`, lead: "You can close this page. The work goes on." },
    training: { title: `${name} is being trained`, lead: "You can close this page. The training goes on." },
    stopped: { title: first ? "The pictures and voices are stopped" : "The training is stopped", lead: say },
    failed: { title: first ? "The pictures and voices have a problem" : "The training has a problem", lead: say },
    first_yes: avatar.yes.first
      ? { title: "The training can begin", lead: "You have said yes to the pictures and the voice.", button: "Time and cost", at: "plan" as const }
      : { title: "The pictures and voices are ready", lead: "Look at them and choose a voice. Nothing is trained before your yes.", button: "Look at them", at: "check" as const },
    second_yes: { title: `${name} is trained`, lead: "Watch the lesson, then decide on each part.", button: "Check the result", at: "check" as const },
    ready: { title: `${name} is ready`, lead: "You have said yes to every part.", button: "Open avatar", at: "avatar" as const },
  }[state];
  const still = first && !["second_yes", "ready"].includes(state);
  const pictures = newest(avatar.pictures), clips = newest([...avatar.movements, ...avatar.expressions]);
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
                  <dd>{avatar.progress ? `about ${time(avatar.progress.seconds_left)}` : "–"}</dd>
                </div>
                <div>
                  <dt>Cost of this run{run.example && " (example)"}</dt>
                  <dd>
                    {rupees(run.inr)}
                    {run.limit_inr !== null && run.limit_inr !== undefined && ` of ${rupees(run.limit_inr)}`}
                  </dd>
                </div>
              </dl>
            )}
            {run && <p>{run.example ? `Practice with ${cards(run.gpus)}. Nothing is charged.` : `With ${cards(run.gpus)}. Charged for this avatar so far: ${rupees(charged(avatar))}.`}</p>}
            {!!avatar.progress?.now.length && <p>Now: {avatar.progress.now.join(", ")}</p>}
          </section>
          <ol className="st-steps" aria-label="The steps of the training">
            {avatar.steps.map((s, i) => (
              <li key={s.id} data-state={s.state}>
                <span className="st-number" aria-hidden="true">
                  {s.state === "done" ? <Icon name="check" size={16} /> : i + 1}
                </span>
                <p>
                  <b>{s.name}</b>
                  <span>{s.result || s.text}</span>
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
            {news.length ? (
              <ol className="st-notes">
                {news
                  .slice(-8)
                  .reverse()
                  .map((e) => (
                    <li key={e.id} data-kind={e.kind}>
                      <time dateTime={e.at}>{new Date(e.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</time>
                      <span>{e.say}</span>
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
        <h2 id="new-title">{still ? "Newest pictures" : "Newest movements"}</h2>
        {(still ? pictures : clips).length ? (
          <ul className="st-moves st-moves--square">
            {(still ? pictures : clips).map((r) => (
              <li key={r.id} data-again={r.again ? true : undefined}>
                {still ? <Shot url={fileUrl(id, r.file)} alt={r.name} /> : <Film id={id} clip={r} />}
                <b>{r.name}</b>
                {r.again && <span>Made again: {r.again}</span>}
              </li>
            ))}
          </ul>
        ) : (
          <p className="uav-muted">{still ? "None yet." : "None yet. They come when the look is right."}</p>
        )}
      </section>

      <p className="hm-hidden" role="status">
        {!on && now.title}
      </p>
      <Foot missing={problem?.say ?? ""}>
        {now.button && (
          <button type="button" className="hm-btn hm-btn--main hm-btn--large" onClick={() => open({ at: now.at!, id })}>
            {now.button}
            <Icon name="arrowRight" size={16} />
          </button>
        )}
        <Help problem={avatar.problem ?? null} at="training" avatar={avatar} open={open} main />
        {avatar.before && toLookAt(avatar).length > 0 && (
          <button type="button" className="hm-btn hm-btn--line hm-btn--large" onClick={() => open({ at: "look", id })}>
            Look at the {first ? "pictures" : "poses"}
          </button>
        )}
        {on && (
          <button type="button" className="hm-btn hm-btn--line hm-btn--large" aria-disabled={busy} onClick={() => busy || setStopping(true)}>
            {first ? "Stop" : "Stop training"}
          </button>
        )}
      </Foot>
      <Ask
        open={stopping && on}
        title={first ? "Stop making the pictures and voices?" : `Stop the training of ${name}?`}
        no="Let it run"
        yes={first ? "Stop now" : "Stop training"}
        danger
        onNo={() => setStopping(false)}
        onYes={() => {
          setStopping(false);
          void once(() => stop(id));
        }}
      >
        <p>What is finished is kept, and you can go on later. Parts that are being made right now begin again then.</p>
        {run && <p>{run.example ? "This is practice mode: you pay nothing." : `So far this run costs ${rupees(run.inr)}.`}</p>}
      </Ask>
    </>
  );
}
