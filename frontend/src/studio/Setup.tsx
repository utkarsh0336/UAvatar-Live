import { useId, useRef, useState, type DragEvent, type FormEvent, type ReactNode } from "react";
import { Icon } from "../components/Icon";
import { CARD_PRICE, media, PHOTO_RULES, PICTURES, PLACES, PLANS, RECOMMENDED, type PlaceId } from "./data";
import { called, change, checkPhoto, find, isTheirs, release, samplePhotos, type Own } from "./store";
import { Ask, Choice, Face, Foot, Shot, Stepper, type PageProps } from "./ui";

const STEPS: Parameters<typeof Stepper>[0]["steps"] = [
  ["Photos", "photos"],
  ["Name and voice", "voice"],
  ["Time and cost", "plan"],
];

/* ---------- 1. Photos ---------- */

/** One photo in its place, as the page shows it. */
interface Shown {
  url: string;
  problem: string;
  sample?: boolean;
}
interface PlacesProps {
  places: readonly { id: string; label: string }[];
  photos: Partial<Record<string, Shown>>;
  /** What the field for all photos says about them. */
  about: string;
  /** What the last photos have brought: which could not be read, for example. */
  note: string;
  /** The places whose photos are being checked now. */
  busy?: string[];
  /** No photo can be added yet. */
  locked?: boolean;
  onAdd: (files: File[], to: string | null) => void;
  onOut: (place: string) => void;
  /** Another photo without choosing a file: true when there was one. */
  onBetter?: (place: string) => boolean;
  onSamples?: () => void;
}

/** The field for new photos, and the places for them. The first place is the one that has to be filled. */
export function PhotoPlaces({ places, photos, about, note, busy = [], locked = false, onAdd, onOut, onBetter, onSamples }: PlacesProps) {
  const [over, setOver] = useState<string | null>(null);
  const chooser = useRef<HTMLInputElement>(null);
  const place = useRef<string | null>(null);
  const choose = (to: string | null) => {
    place.current = to;
    chooser.current!.click();
  };
  const drop = (to: string | null) => ({
    "data-over": over === (to ?? "all") || undefined,
    onDragOver: (e: DragEvent) => {
      if (locked || !e.dataTransfer.types.includes("Files")) return;
      e.preventDefault();
      e.stopPropagation();
      setOver(to ?? "all");
    },
    onDragLeave: () => setOver(null),
    onDrop: (e: DragEvent) => {
      if (locked) return;
      e.preventDefault();
      e.stopPropagation();
      setOver(null);
      onAdd([...e.dataTransfer.files], to);
    },
  });
  return (
    <div>
      <div className="st-drop" {...drop(null)}>
        <span className="hm-tile">
          <Icon name="upload" size={20} />
        </span>
        <p>
          <b>Drag photos here</b>
          <span>{about}</span>
        </p>
        <div className="st-drop__do">
          <button type="button" className="hm-btn hm-btn--main" disabled={locked} onClick={() => choose(null)}>
            Choose photos
          </button>
          {onSamples && (
            <button type="button" className="hm-btn hm-btn--line" disabled={locked} onClick={onSamples}>
              Use sample photos
            </button>
          )}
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
            if (files.length) onAdd(files, files.length > 1 ? null : place.current);
          }}
        />
      </div>
      <p className="st-say" role="status">
        {note}
      </p>
      <ul className="st-places" aria-label="Places for the photos">
        {places.map((p, i) => {
          const photo = photos[p.id], waits = busy.includes(p.id);
          return (
            <li key={p.id} data-state={!photo ? "empty" : photo.problem ? "problem" : "good"} {...drop(p.id)}>
              <div className="st-places__frame">
                {photo ? (
                  <Shot url={photo.url} alt={`${p.label}, ${photo.sample ? "sample photo" : "your photo"}`} />
                ) : (
                  <button type="button" disabled={locked} onClick={() => choose(p.id)} aria-label={`Add a photo: ${p.label}`}>
                    <Icon name="user" size={34} />
                    <span>Add</span>
                  </button>
                )}
                {photo && !photo.problem && (
                  <button type="button" className="st-places__out" onClick={() => onOut(p.id)} aria-label={`Take out: ${p.label}`}>
                    <Icon name="close" size={14} />
                  </button>
                )}
              </div>
              <p>
                <b>{p.label}</b>
                <span>
                  {photo && !waits && <Icon name={photo.problem ? "alert" : "check"} size={14} />}
                  {waits ? "Checking" : photo ? photo.problem || "Good" : i ? "The module makes it" : "Required"}
                </span>
              </p>
              {photo?.problem && (
                <div className="st-places__do">
                  <button type="button" onClick={() => onBetter?.(p.id) || choose(p.id)} aria-label={`Replace: ${p.label}`}>
                    Replace
                  </button>
                  {i > 0 && (
                    <button type="button" onClick={() => onOut(p.id)} aria-label={`Leave out: ${p.label}`}>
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
  );
}

/** How many of the 27 pictures are there, and what a good photo is. */
export const AboutPhotos = ({ good, all = PICTURES }: { good: number; all?: number }) => (
  <>
    <section className="st-card">
      <h2>
        {good} of {all} pictures
      </h2>
      <progress max={all} value={good} aria-label="Your pictures" />
      <p>{good === all ? `All ${all} pictures are yours.` : good ? `${good} of ${all} pictures are yours. The module makes the other ${all - good}.` : `One front photo is enough: the module makes the other ${all - 1} pictures.`}</p>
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
  </>
);

/** A real person has to agree in writing, and `form` says what is there of it. */
export function WhoIsIt({ person, signed, form, onPerson, onForm, children }: { person: Own["person"]; signed: boolean; form: string; onPerson: (person: Own["person"]) => void; onForm: (file: File) => void; children?: ReactNode }) {
  const field = useId();
  return (
    <fieldset className="st-card">
      <legend>Who is in the photos?</legend>
      <Choice name="person" checked={person === "ai"} onChoose={() => onPerson("ai")}>
        <b>An AI-made person</b>
      </Choice>
      <Choice name="person" checked={person === "real"} onChoose={() => onPerson("real")}>
        <b>A real person</b>
      </Choice>
      {person === "real" && (
        <div className="st-consent">
          <p>This person has to agree in writing before anything is trained.</p>
          <label className="hm-btn hm-btn--line" htmlFor={field}>
            <Icon name={signed ? "check" : "upload"} size={16} />
            {signed ? "Choose another form" : "Add the signed form"}
          </label>
          <input id={field} className="hm-hidden" type="file" accept=".pdf,image/*" onChange={(e) => e.target.files?.[0] && onForm(e.target.files[0])} />
          <p className="st-consent__name">{form}</p>
          {children}
        </div>
      )}
    </fieldset>
  );
}

export function Photos({ avatar, open }: PageProps) {
  const [note, setNote] = useState("");
  const { id, photos, person, consent } = avatar;
  const all = Object.values(photos), good = all.filter((p) => !p.problem).length;
  const missing = missingPhoto(photos.front, all.length - good, person === "real" && !consent);

  /** Puts the visitor's photos into one place, or one after the other into the free ones. The sample photos make room for them. */
  const add = async (files: File[], to: string | null) => {
    const read = (await Promise.all(files.slice(0, 24).map(checkPhoto))).filter((p) => p !== null);
    const now = find(id);
    if (!now) return read.forEach(release);
    const samples = !isTheirs(now), next = samples ? {} : { ...now.photos };
    const free = to ? [to as PlaceId] : PLACES.map((p) => p.id).filter((p) => !next[p]);
    read.forEach((photo, i) => {
      if (!free[i]) return release(photo);
      release(next[free[i]]);
      next[free[i]] = photo;
    });
    const failed = files.length - read.length, left = Math.max(0, read.length - free.length);
    setNote([failed && `${count(failed, "file")} could not be read as a picture.`, left && `${count(left, "photo")} found no free place.`].filter(Boolean).join(" "));
    if (read.length) change(id, { photos: next, name: samples && now.name === "Eitan" ? "" : now.name });
  };
  const samples = () => {
    all.forEach(release);
    setNote("");
    change(id, { photos: samplePhotos(), name: avatar.name || "Eitan" });
  };
  const leaveOut = (p: string) => {
    const rest = { ...photos };
    release(rest[p as PlaceId]);
    delete rest[p as PlaceId];
    change(id, { photos: rest });
  };
  /** The dark sample photo has a better one. */
  const better = (place: string) => {
    const p = PLACES.find((x) => x.id === place)!;
    if (!photos[p.id]?.sample || !("better" in p)) return false;
    change(id, { photos: { ...photos, [p.id]: { url: media(p.better), problem: "", sample: true } } });
    return true;
  };

  return (
    <>
      <Stepper steps={STEPS} now={0} id={id} open={open} />
      <h1>Photos of your teacher</h1>
      <p className="hm-lead">One clear front photo is enough to start. Eight or more are better, from all sides.</p>
      <div className="st-two">
        <PhotoPlaces places={PLACES} photos={photos} about="They stay in this browser tab and are not uploaded." note={note} onAdd={(files, to) => void add(files, to)} onOut={leaveOut} onBetter={better} onSamples={samples} />
        <aside className="st-side" aria-label="About the photos">
          <AboutPhotos good={good} />
          <WhoIsIt person={person} signed={!!consent} form={consent || "PDF or photo. It is not uploaded."} onPerson={(who) => change(id, { person: who })} onForm={(file) => change(id, { consent: file.name })} />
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
export const count = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
/** What is still missing before the next step, or "". */
export const missingPhoto = (front: Shown | undefined, bad: number, unsigned: boolean) =>
  !front
    ? "Next: add a front photo."
    : front.problem
      ? "The front photo has a problem. Please replace it."
      : bad
        ? `${bad === 1 ? "One photo has" : `${bad} photos have`} a problem: replace or leave out.`
        : unsigned
          ? "Next: add the signed consent form."
          : "";

/* ---------- 2. Name and voice ---------- */

const ROLES = ["Teacher", "Sales presenter", "Trainer"], LANGUAGES = ["English", "Hebrew", "Arabic"];
const VOICE_IDEAS = ["calm, about 35", "lively and young", "warm and deep"];

interface VoiceProps {
  steps: ReactNode;
  name: string;
  words: string;
  face: ReactNode;
  onName: (name: string) => void;
  onWords: (words: string) => void;
  onBack: () => void;
  onNext: (name: string) => void;
  next: string;
  /** When the voice is chosen. */
  hint?: string;
  /** What went wrong at the last try, or "". */
  problem?: string;
}

export function VoiceForm({ steps, name, words, face, onName, onWords, onBack, onNext, next, hint = "You choose one of four voices while the avatar is being trained.", problem = "" }: VoiceProps) {
  const [left, setLeft] = useState(false); // the visitor was in the field for the name and has left it
  const field = useRef<HTMLInputElement>(null);
  const ids = { name: useId(), problem: useId(), voice: useId(), hint: useId() };
  const wrong = left && !name.trim();
  const send = (e: FormEvent) => {
    e.preventDefault();
    setLeft(true);
    if (!name.trim()) return field.current?.focus();
    onNext(name.trim());
  };
  return (
    <form onSubmit={send} noValidate>
      {steps}
      <h1>Name and voice</h1>
      <p className="hm-lead">How should your avatar be called, and how should it sound?</p>
      <div className="st-two">
        <div className="st-fields">
          <div className="uav-field">
            <label className="uav-field__label" htmlFor={ids.name}>
              Name
            </label>
            <input ref={field} id={ids.name} className="uav-input" value={name} maxLength={20} autoComplete="off" required aria-invalid={wrong} aria-describedby={wrong ? ids.problem : undefined} onChange={(e) => onName(e.target.value)} onBlur={() => setLeft(true)} />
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
            <input id={ids.voice} className="uav-input" value={words} maxLength={80} autoComplete="off" placeholder="calm, about 35" aria-describedby={ids.hint} onChange={(e) => onWords(e.target.value)} />
            <div className="st-ideas">
              {VOICE_IDEAS.map((idea) => (
                <button key={idea} type="button" className="hm-ask__chip" aria-pressed={words === idea} onClick={() => onWords(idea)}>
                  {idea}
                </button>
              ))}
            </div>
            <p id={ids.hint} className="uav-field__hint">
              {hint}
            </p>
          </div>
        </div>
        <aside className="st-side" aria-label="Your avatar so far">
          <div className="st-portrait">
            {face}
            <span className="hm-chip hm-card__chip">Draft</span>
            <div className="hm-card__shade" />
            <p>
              <b>{name || "Your avatar"}</b>
              <span>AI teacher · English</span>
            </p>
          </div>
        </aside>
      </div>
      <Foot missing={problem} onBack={onBack}>
        <button type="submit" className="hm-btn hm-btn--main hm-btn--large">
          {next}
          <Icon name="arrowRight" size={16} />
        </button>
      </Foot>
    </form>
  );
}

export function Voice({ avatar, open }: PageProps) {
  const { id } = avatar;
  return (
    <VoiceForm
      steps={<Stepper steps={STEPS} now={1} id={id} open={open} />}
      name={avatar.name}
      words={avatar.voiceWords}
      face={<Face avatar={avatar} />}
      onName={(name) => change(id, { name })}
      onWords={(voiceWords) => change(id, { voiceWords })}
      onBack={() => open({ at: "photos", id })}
      onNext={(name) => {
        change(id, { name });
        open({ at: "plan", id });
      }}
      next="Next: time and cost"
    />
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
      <Stepper steps={STEPS} now={2} id={id} open={open} />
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
