import { useState, type FormEvent } from "react";
import { Icon } from "../../components/Icon";
import { addPhotos, change, deletePhoto, fileUrl, movePhoto, samplePhotos, useAvatars, useCall, type About, type Avatar, type Photo, type Upload } from "../api";
import { AboutPhotos, count, missingPhoto, PhotoPlaces, VoiceForm, WhoIsIt } from "../Setup";
import { Choice, Foot, Hint, Shot, Stepper } from "../ui";
import { Delete } from "./Ready";
import { Face, Help, type PageProps } from "./parts";

/** The eight places that help most, as in trainer/names.py. The first one has to be filled. Every other photo is welcome too, and stands below them. */
const PLACES = ["head_front", "head_45_left", "head_45_right", "head_90_left", "head_90_right", "head_back", "body_front", "body_back"];
export const STEPS: Parameters<typeof Stepper>[0]["steps"] = [
  ["Photos", "photos"],
  ["Name and voice", "voice"],
  ["Pictures and voices", "plan"],
];

export function Photos({ avatar, open }: PageProps) {
  const { id, consent } = avatar;
  const { problem, busy, run, once } = useCall();
  const [sending, setSending] = useState({ many: 0, to: "" });
  const [came, setCame] = useState<Upload[]>([]);
  const [chosen, setChosen] = useState<About>({}); // what I have just chosen, until the service has it
  const sample = useAvatars().list?.find((a) => a.example && a.id !== id)?.id;
  const nameOf = (place: string) => avatar.pictures.find((p) => p.id === place)!.name;

  const mine = avatar.pictures.filter((p) => p.by_me), good = mine.filter((p) => !p.problem).length;
  const inPlace = mine.filter((p) => PLACES.includes(p.id));
  const shown = Object.fromEntries(inPlace.map((p) => [p.id, { url: fileUrl(id, p.file), problem: p.problem }]));
  const others = avatar.photos.filter((photo) => !inPlace.some((p) => p.file === photo.file));
  const { person, look, rented } = { rented: consent?.rented, person: avatar.person, look: avatar.look, ...chosen };
  const unsigned = person === "real" && !consent, trained = avatar.before === "training" || ["second_yes", "ready"].includes(avatar.state);
  const missing = missingPhoto(shown.head_front, mine.length - good, unsigned);

  const choose = (what: About) => {
    const all = { ...chosen, ...what };
    setChosen(all);
    // Photos are there already: "a real person" counts only together with the signed form.
    if (all.person === "real" && !consent && !all.consent && avatar.photos.length) return;
    void run(() => change(id, all)).then(() => setChosen({}));
  };
  /** One photo for one place replaces what is there. Otherwise the service finds the places, or asks me. The very first photo is the one from the front, if its name says nothing else. */
  const send = (files: File[], to: string | null) => {
    const named = avatar.pictures.some((p) => files[0].name.toLowerCase().replaceAll("-", "_").includes(p.id));
    const place = files.length > 1 ? "" : (to ?? (named || avatar.photos.length ? "" : PLACES[0]));
    setSending({ many: files.length, to: place });
    setCame([]);
    void run(async () => setCame(await addPhotos(id, files, place))).then(() => setSending({ many: 0, to: "" }));
  };
  const takeOut = (place: string) => run(() => deletePhoto(id, avatar.photos.find((p) => p.file === mine.find((x) => x.id === place)!.file)!.id));
  const notes = [sending.many && `${count(sending.many, "photo")} ${sending.many === 1 ? "is" : "are"} being uploaded and checked.`, problem?.say, ...came.filter((u) => !u.photo).map((u) => `${u.file}: ${u.problem}`)];
  return (
    <>
      <Stepper steps={STEPS} now={0} id={id} open={open} />
      <h1>Photos of your teacher</h1>
      <p className="hm-lead">One clear front photo is enough to start. Eight or more are better, from all sides.</p>
      {trained && <Hint>This avatar is trained with the photos that it has. Create a new avatar for other photos.</Hint>}
      <div className="st-two">
        <div>
          <PhotoPlaces
            places={PLACES.map((place) => ({ id: place, label: nameOf(place) }))}
            photos={shown}
            about={unsigned ? "First add the signed form of this person." : "They are stored on this PC."}
            note={notes.filter(Boolean).join(" ")}
            busy={[sending.to]}
            locked={unsigned || trained || sending.many > 0}
            onAdd={send}
            onOut={takeOut}
            onSamples={sample ? () => run(async () => send(await samplePhotos(sample, PLACES), null)) : undefined}
          />
          <Help problem={problem} at="photos" avatar={avatar} open={open} />
          {others.length > 0 && <MorePhotos avatar={avatar} photos={others} busy={busy} onPlace={(photo, place) => once(() => movePhoto(id, photo, place))} onOut={(photo) => run(() => deletePhoto(id, photo))} />}
        </div>
        <aside className="st-side" aria-label="About the photos">
          <AboutPhotos good={good} all={avatar.pictures.length} />
          <WhoIsIt
            person={person}
            signed={!!consent}
            form={consent ? "The signed form is stored on this PC." : "PDF or photo. It is stored on this PC."}
            onPerson={(p) => choose({ person: p })}
            onForm={(file) => choose({ person: "real", consent: file })}
          >
            {consent && (
              <label className="st-check">
                <input type="checkbox" checked={rented} onChange={(e) => choose({ rented: e.target.checked })} />
                <span>The form also allows rented computers to get the photos.</span>
              </label>
            )}
          </WhoIsIt>
          <fieldset className="st-card">
            <legend>In the texts for the movements</legend>
            {(["man", "woman"] as const).map((l) => (
              <Choice key={l} name="look" checked={look === l} disabled={trained} onChoose={() => choose({ look: l })}>
                <b>{l === "man" ? "“The man writes on the board”" : "“The woman writes on the board”"}</b>
              </Choice>
            ))}
          </fieldset>
        </aside>
      </div>
      <Foot missing={missing}>
        <button type="button" className="hm-btn hm-btn--main hm-btn--large" disabled={!!missing} aria-disabled={busy} onClick={() => busy || open({ at: "voice", id })}>
          Next: name and voice
          <Icon name="arrowRight" size={16} />
        </button>
        <Delete avatar={avatar} open={open} />
      </Foot>
    </>
  );
}

/** Photos without a place, for other places, or more than one for the same place. */
function MorePhotos({ avatar, photos, busy, onPlace, onOut }: { avatar: Avatar; photos: Photo[]; busy: boolean; onPlace: (photo: string, place: string) => void; onOut: (photo: string) => void }) {
  const lost = photos.filter((p) => !p.place).length;
  const place = (e: FormEvent<HTMLFormElement>, photo: Photo) => {
    e.preventDefault();
    const to = String(new FormData(e.currentTarget).get("place"));
    if (to && to !== photo.place) onPlace(photo.id, to);
  };
  return (
    <details className="st-list st-more" open={lost > 0 || photos.some((p) => p.problem)}>
      <summary>
        {lost ? `${count(lost, "photo")} without a place: which side is it?` : `${count(photos.length, "more photo")}`}
        <Icon name="chevronDown" size={14} />
      </summary>
      <ul className="st-places">
        {photos.map((photo, i) => {
          const picture = avatar.pictures.find((p) => p.id === photo.place), counts = picture?.file === photo.file, what = picture ? picture.name : `Photo ${i + 1}`;
          return (
            <li key={photo.id} data-state={photo.problem || !picture ? "problem" : counts ? "good" : "empty"}>
              <div className="st-places__frame">
                <Shot url={fileUrl(avatar.id, photo.file)} alt={`${what}, your photo`} />
                <button type="button" className="st-places__out" onClick={() => onOut(photo.id)} aria-label={`Take out this photo: ${what}`}>
                  <Icon name="close" size={14} />
                </button>
              </div>
              <p>
                <b>{what}</b>
                <span>
                  <Icon name={photo.problem || !picture ? "alert" : counts ? "check" : "info"} size={14} />
                  {photo.problem || (!picture ? "Which side is it?" : counts ? "Good" : "Another photo is used here")}
                </span>
              </p>
              <form onSubmit={(e) => place(e, photo)}>
                <select name="place" className="uav-input uav-select-input" aria-label={`Place of ${what}`} defaultValue={photo.place}>
                  {!picture && <option value="">Choose a side</option>}
                  {avatar.pictures.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
                <button type="submit" className="hm-btn hm-btn--line hm-btn--small" aria-disabled={busy}>
                  Put it there
                </button>
              </form>
            </li>
          );
        })}
      </ul>
    </details>
  );
}

export function Voice({ avatar, open }: PageProps) {
  const { id } = avatar;
  const [name, setName] = useState(avatar.name);
  const [words, setWords] = useState(avatar.voice_words);
  const { problem, run } = useCall();
  const save = (next: string) =>
    run(async () => {
      await change(id, { name: next, voice_words: words.trim() });
      open({ at: "plan", id });
    });
  return (
    <VoiceForm
      steps={<Stepper steps={STEPS} now={1} id={id} open={open} />}
      name={name}
      words={words}
      face={<Face avatar={avatar} />}
      onName={setName}
      onWords={setWords}
      onBack={() => open({ at: "photos", id })}
      onNext={save}
      next="Next: pictures and voices"
      hint="The module makes four voices. You choose one before the big training."
      problem={problem?.say}
    />
  );
}
