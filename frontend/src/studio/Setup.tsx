import { useId, useRef, useState, type DragEvent, type FormEvent, type ReactNode } from "react";
import { Icon } from "../components/Icon";
import { CARD_PRICE, media, PHOTO_RULES, PICTURES, PLACES, PLANS, RECOMMENDED, type PlaceId } from "./data";
import { called, change, checkPhoto, find, isTheirs, release, samplePhotos, type Own } from "./store";
import { Ask, Choice, Face, Shot, type PageProps } from "./ui";

const STEPS = ["Photos", "Name and voice", "Time and cost"];
const PAGE = ["photos", "voice", "plan"] as const;

function Stepper({ now, avatar, open }: PageProps & { now: number }) {
  return (
    <ol className="st-stepper" aria-label="Steps">
      {STEPS.map((name, i) => (
        <li key={name} data-state={i < now ? "done" : i === now ? "now" : "next"} aria-current={i === now ? "step" : undefined}>
          <span className="st-number" aria-hidden="true">
            {i < now ? <Icon name="check" size={16} /> : i + 1}
          </span>
          {i < now ? (
            <button type="button" onClick={() => open({ at: PAGE[i], id: avatar.id })}>
              {name}
            </button>
          ) : (
            <span>{name}</span>
          )}
        </li>
      ))}
    </ol>
  );
}

/** The end of each step: what is still missing, and the way on. */
function Foot({ missing, onBack, children }: { missing: string; onBack?: () => void; children: ReactNode }) {
  return (
    <div className="st-foot">
      {onBack && (
        <button type="button" className="hm-btn hm-btn--line hm-btn--large" onClick={onBack}>
          Back
        </button>
      )}
      {children}
      <p role="status">{missing}</p>
    </div>
  );
}

/* ---------- 1. Photos ---------- */

export function Photos({ avatar, open }: PageProps) {
  const [note, setNote] = useState("");
  const [over, setOver] = useState<string | null>(null);
  const chooser = useRef<HTMLInputElement>(null);
  const place = useRef<PlaceId | null>(null);
  const formFile = useId();
  const { id, photos, person, consent } = avatar;
  const all = Object.values(photos), good = all.filter((p) => !p.problem).length, bad = all.length - good;
  const missing = !photos.front
    ? "Next: add a front photo."
    : photos.front.problem
      ? "The front photo has a problem. Please replace it."
      : bad
        ? `${bad === 1 ? "One photo has" : `${bad} photos have`} a problem: replace or leave out.`
        : person === "real" && !consent
          ? "Next: add the signed consent form."
          : "";

  const choose = (to: PlaceId | null) => {
    place.current = to;
    chooser.current!.click();
  };
  /** Puts the visitor's photos into one place, or one after the other into the free ones. The sample photos make room for them. */
  const add = async (files: File[], to: PlaceId | null) => {
    const read = (await Promise.all(files.slice(0, 24).map(checkPhoto))).filter((p) => p !== null);
    const now = find(id);
    if (!now) return read.forEach(release);
    const samples = !isTheirs(now), next = samples ? {} : { ...now.photos };
    const free: PlaceId[] = to ? [to] : PLACES.map((p) => p.id).filter((p) => !next[p]);
    read.forEach((photo, i) => {
      if (!free[i]) return release(photo);
      release(next[free[i]]);
      next[free[i]] = photo;
    });
    const failed = files.length - read.length, left = Math.max(0, read.length - free.length);
    setNote([failed && `${count(failed, "file")} could not be read as a picture.`, left && `${count(left, "photo")} found no free place.`].filter(Boolean).join(" "));
    if (read.length) change(id, { photos: next, name: samples && now.name === "Eitan" ? "" : now.name });
  };
  const drop = (to: PlaceId | null) => ({
    "data-over": over === (to ?? "all") || undefined,
    onDragOver: (e: DragEvent) => {
      if (!e.dataTransfer.types.includes("Files")) return;
      e.preventDefault();
      e.stopPropagation();
      setOver(to ?? "all");
    },
    onDragLeave: () => setOver(null),
    onDrop: (e: DragEvent) => {
      e.preventDefault();
      e.stopPropagation();
      setOver(null);
      void add([...e.dataTransfer.files], to);
    },
  });
  const samples = () => {
    all.forEach(release);
    setNote("");
    change(id, { photos: samplePhotos(), name: avatar.name || "Eitan" });
  };
  const leaveOut = (p: PlaceId) => {
    const rest = { ...photos };
    release(rest[p]);
    delete rest[p];
    change(id, { photos: rest });
  };
  const replace = (p: (typeof PLACES)[number]) => {
    if (!photos[p.id]?.sample || !("better" in p)) return choose(p.id);
    change(id, { photos: { ...photos, [p.id]: { url: media(p.better), problem: "", sample: true } } });
  };

  return (
    <>
      <Stepper now={0} avatar={avatar} open={open} />
      <h1>Photos of your teacher</h1>
      <p className="hm-lead">One clear front photo is enough to start. Eight or more are better, from all sides.</p>
      <div className="st-two">
        <div>
          <div className="st-drop" {...drop(null)}>
            <span className="hm-tile">
              <Icon name="upload" size={20} />
            </span>
            <p>
              <b>Drag photos here</b>
              <span>They stay in this browser tab and are not uploaded.</span>
            </p>
            <div className="st-drop__do">
              <button type="button" className="hm-btn hm-btn--main" onClick={() => choose(null)}>
                Choose photos
              </button>
              <button type="button" className="hm-btn hm-btn--line" onClick={samples}>
                Use sample photos
              </button>
            </div>
            <input
              ref={chooser}
              type="file"
              accept="image/*"
              multiple
              hidden
              onChange={(e) => {
                const files = [...(e.target.files ?? [])];
                e.target.value = "";
                if (files.length) void add(files, files.length > 1 ? null : place.current);
              }}
            />
          </div>
          <p className="st-say" role="status">
            {note}
          </p>
          <ul className="st-places" aria-label="Places for the photos">
            {PLACES.map((p) => {
              const photo = photos[p.id];
              return (
                <li key={p.id} data-state={!photo ? "empty" : photo.problem ? "problem" : "good"} {...drop(p.id)}>
                  <div className="st-places__frame">
                    {photo ? (
                      <Shot url={photo.url} alt={`${p.label}, ${photo.sample ? "sample photo" : "your photo"}`} />
                    ) : (
                      <button type="button" onClick={() => choose(p.id)} aria-label={`Add a photo: ${p.label}`}>
                        <Icon name="user" size={34} />
                        <span>Add</span>
                      </button>
                    )}
                    {photo && !photo.problem && (
                      <button type="button" className="st-places__out" onClick={() => leaveOut(p.id)} aria-label={`Take out: ${p.label}`}>
                        <Icon name="close" size={14} />
                      </button>
                    )}
                  </div>
                  <p>
                    <b>{p.label}</b>
                    <span>
                      {photo && <Icon name={photo.problem ? "alert" : "check"} size={14} />}
                      {photo ? photo.problem || "Good" : p.id === "front" ? "Required" : "The module makes it"}
                    </span>
                  </p>
                  {photo?.problem && (
                    <div className="st-places__do">
                      <button type="button" onClick={() => replace(p)} aria-label={`Replace: ${p.label}`}>
                        Replace
                      </button>
                      {p.id !== "front" && (
                        <button type="button" onClick={() => leaveOut(p.id)} aria-label={`Leave out: ${p.label}`}>
                          Leave out
                        </button>
                      )}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </div>

        <aside className="st-side" aria-label="About the photos">
          <section className="st-card">
            <h2>
              {good} of {PICTURES} pictures
            </h2>
            <progress max={PICTURES} value={good} aria-label="Your pictures" />
            <p>{good ? `${good} of ${PICTURES} pictures are yours. The module makes the other ${PICTURES - good}.` : `One front photo is enough: the module makes the other ${PICTURES - 1} pictures.`}</p>
          </section>
          <section className="st-card">
            <h2>Good photos</h2>
            <ul className="hm-ticks">
              {PHOTO_RULES.map((rule) => (
                <li key={rule}>
                  <Icon name="check" size={16} />
                  <span>{rule}</span>
                </li>
              ))}
            </ul>
          </section>
          <fieldset className="st-card">
            <legend>Who is in the photos?</legend>
            <Choice name="person" checked={person === "ai"} onChoose={() => change(id, { person: "ai" })}>
              <b>An AI-made person</b>
            </Choice>
            <Choice name="person" checked={person === "real"} onChoose={() => change(id, { person: "real" })}>
              <b>A real person</b>
            </Choice>
            {person === "real" && (
              <div className="st-consent">
                <p>This person has to agree in writing before anything is trained.</p>
                <label className="hm-btn hm-btn--line" htmlFor={formFile}>
                  <Icon name={consent ? "check" : "upload"} size={16} />
                  {consent ? "Choose another form" : "Add the signed form"}
                </label>
                <input id={formFile} className="hm-hidden" type="file" accept=".pdf,image/*" onChange={(e) => change(id, { consent: e.target.files?.[0]?.name ?? consent })} />
                <p className="st-consent__name">{consent || "PDF or photo. It is not uploaded."}</p>
              </div>
            )}
          </fieldset>
        </aside>
      </div>
      <Foot missing={missing}>
        <button type="button" className="hm-btn hm-btn--main hm-btn--large" disabled={!!missing} onClick={() => open({ at: "voice", id })}>
          Next: name and voice
          <Icon name="arrowRight" size={16} />
        </button>
      </Foot>
    </>
  );
}
const count = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

/* ---------- 2. Name and voice ---------- */

const ROLES = ["Teacher", "Sales presenter", "Trainer"], LANGUAGES = ["English", "Hebrew", "Arabic"];
const VOICE_IDEAS = ["calm, about 35", "lively and young", "warm and deep"];

export function Voice({ avatar, open }: PageProps) {
  const [left, setLeft] = useState(false); // the visitor was in the field for the name and has left it
  const name = useRef<HTMLInputElement>(null);
  const ids = { name: useId(), problem: useId(), voice: useId(), hint: useId() };
  const { id } = avatar;
  const wrong = left && !avatar.name.trim();
  const next = (e: FormEvent) => {
    e.preventDefault();
    setLeft(true);
    if (!avatar.name.trim()) return name.current?.focus();
    change(id, { name: avatar.name.trim() });
    open({ at: "plan", id });
  };
  return (
    <form onSubmit={next} noValidate>
      <Stepper now={1} avatar={avatar} open={open} />
      <h1>Name and voice</h1>
      <p className="hm-lead">How should your avatar be called, and how should it sound?</p>
      <div className="st-two">
        <div className="st-fields">
          <div className="uav-field">
            <label className="uav-field__label" htmlFor={ids.name}>
              Name
            </label>
            <input ref={name} id={ids.name} className="uav-input" value={avatar.name} maxLength={20} autoComplete="off" required aria-invalid={wrong} aria-describedby={wrong ? ids.problem : undefined} onChange={(e) => change(id, { name: e.target.value })} onBlur={() => setLeft(true)} />
            {wrong && (
              <p id={ids.problem} className="uav-field__error">
                Please enter a name for your avatar.
              </p>
            )}
          </div>
          <Options legend="Role" name="role" items={ROLES} />
          <Options legend="Language" name="language" items={LANGUAGES} />
          <div className="uav-field">
            <label className="uav-field__label" htmlFor={ids.voice}>
              The voice in your words <span className="uav-field__optional">(optional)</span>
            </label>
            <input id={ids.voice} className="uav-input" value={avatar.voiceWords} maxLength={80} autoComplete="off" placeholder="calm, about 35" aria-describedby={ids.hint} onChange={(e) => change(id, { voiceWords: e.target.value })} />
            <div className="st-ideas">
              {VOICE_IDEAS.map((idea) => (
                <button key={idea} type="button" className="hm-ask__chip" aria-pressed={avatar.voiceWords === idea} onClick={() => change(id, { voiceWords: idea })}>
                  {idea}
                </button>
              ))}
            </div>
            <p id={ids.hint} className="uav-field__hint">
              You choose one of four voices while the avatar is being trained.
            </p>
          </div>
        </div>
        <aside className="st-side" aria-label="Your avatar so far">
          <div className="st-portrait">
            <Face avatar={avatar} />
            <span className="hm-chip hm-card__chip">Draft</span>
            <div className="hm-card__shade" />
            <p>
              <b>{avatar.name || "Your avatar"}</b>
              <span>AI teacher · English</span>
            </p>
          </div>
        </aside>
      </div>
      <Foot missing="" onBack={() => open({ at: "photos", id })}>
        <button type="submit" className="hm-btn hm-btn--main hm-btn--large">
          Next: time and cost
          <Icon name="arrowRight" size={16} />
        </button>
      </Foot>
    </form>
  );
}

/** A choice of which only the first option exists so far. */
function Options({ legend, name, items }: { legend: string; name: string; items: string[] }) {
  return (
    <fieldset className="st-options">
      <legend className="uav-field__label">{legend}</legend>
      {items.map((item, i) => (
        <Choice key={item} name={name} checked={i === 0} disabled={i > 0} onChoose={() => undefined}>
          <b>{item}</b>
          {i > 0 && <span className="st-tag">Later</span>}
        </Choice>
      ))}
    </fieldset>
  );
}

/* ---------- 3. Time and cost ---------- */

export function Plan({ avatar, open }: PageProps) {
  const [asking, setAsking] = useState(false);
  const { id } = avatar;
  const plan = PLANS.find((p) => p.cards === avatar.cards)!;
  const photos = Object.keys(avatar.photos).length;
  const start = () => {
    setAsking(false);
    change(id, { stage: "training", moment: 1, verdict: {}, redoing: [], redone: [], tries: 0 });
    open({ at: "training", id }, true);
  };
  const facts: [string, string][] = [
    ["Name", avatar.name],
    ["Role", "Teacher"],
    ["Language", "English"],
    ["Voice", avatar.voiceWords || "Your choice during the training"],
    ["Photos", `${photos} of ${PICTURES}, the module makes ${PICTURES - photos}`],
  ];
  return (
    <>
      <Stepper now={2} avatar={avatar} open={open} />
      <h1>Time and cost</h1>
      <p className="hm-lead">More graphics cards make it faster, and the cost stays almost the same.</p>
      <div className="st-two">
        <div>
          <dl className="st-big">
            <div>
              <dt>Time, estimate</dt>
              <dd>{plan.time}</dd>
            </div>
            <div>
              <dt>Cost, estimate</dt>
              <dd>{plan.cost}</dd>
            </div>
          </dl>
          <fieldset className="st-plans">
            <legend>How many graphics cards?</legend>
            {PLANS.map((p) => (
              <Choice key={p.cards} name="cards" checked={p.cards === avatar.cards} onChoose={() => change(id, { cards: p.cards })}>
                <b>{p.cards}</b>
                <span>{p.time}</span>
                <span>{p.cost}</span>
                {p.cards === RECOMMENDED && <span className="st-tag">Recommended</span>}
              </Choice>
            ))}
          </fieldset>
          <p className="hm-tiny hm-tiny--left">{CARD_PRICE}</p>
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
      <Foot missing="" onBack={() => open({ at: "voice", id })}>
        <button type="button" className="hm-btn hm-btn--main hm-btn--large" onClick={() => setAsking(true)}>
          Start training
          <Icon name="arrowRight" size={16} />
        </button>
      </Foot>
      <StartDialog avatar={avatar} plan={plan} open={asking} onNo={() => setAsking(false)} onYes={start} />
    </>
  );
}

function StartDialog({ avatar, plan, open, onNo, onYes }: { avatar: Own; plan: (typeof PLANS)[number]; open: boolean; onNo: () => void; onYes: () => void }) {
  return (
    <Ask open={open} title={`Start the training of ${called(avatar)}?`} no="Not yet" yes="Start training" onNo={onNo} onYes={onYes}>
      <p>
        With {plan.cards === 1 ? "one graphics card" : `${plan.cards} graphics cards`} it takes about <b>{plan.time}</b> and costs about <b>{plan.cost}</b>. That is an estimate.
      </p>
      <p>This is a preview: no graphics card is rented, and you pay nothing. You will see an example of a training.</p>
    </Ask>
  );
}
