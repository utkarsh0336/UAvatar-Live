import { useState } from "react";
import { Icon } from "../../components/Icon";
import { addPhotos, change, fileUrl, leaveOut, samplePhotos, useAvatars, useCall, type Avatar } from "../api";
import { AboutPhotos, count, missingPhoto, PhotoPlaces, VoiceForm, WhoIsIt } from "../Setup";
import { Choice, Foot, Stepper } from "../ui";
import { Face, type PageProps } from "./parts";

/** The places for photos, with the names of trainer/data/pictures.json. */
const PLACES = [
  { id: "head_front", label: "Front" },
  { id: "head_45_left", label: "45° left" },
  { id: "head_45_right", label: "45° right" },
  { id: "head_90_left", label: "Left side" },
  { id: "head_90_right", label: "Right side" },
  { id: "head_back", label: "Back of the head" },
  { id: "body_front", label: "Whole body, front" },
  { id: "body_back", label: "Whole body, back" },
];
export const STEPS: Parameters<typeof Stepper>[0]["steps"] = [
  ["Photos", "photos"],
  ["Name and voice", "voice"],
  ["Pictures and voices", "plan"],
];

export function Photos({ avatar, open }: PageProps) {
  const { id, consent } = avatar;
  const { say, run } = useCall();
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState<string[]>([]);
  const [chosen, setChosen] = useState<Partial<Pick<Avatar, "person" | "look">>>({}); // what I have just chosen, until the service has it
  const hasSamples = !!useAvatars().list?.some((a) => a.id === "eitan");
  const mine = avatar.pictures.filter((p) => p.from === "you"), good = mine.filter((p) => !p.problem).length;
  const photos = Object.fromEntries(mine.map((p) => [p.id, { url: fileUrl(id, p.file), problem: p.problem }]));
  const { person, look } = { ...avatar, ...chosen };
  const unsigned = person === "real" && !consent;
  const missing = missingPhoto(photos.head_front, mine.length - good, unsigned);

  const choose = (what: typeof chosen, form?: File) => {
    setChosen(what);
    // Photos are there already: "a real person" counts only together with the signed form.
    if (what.person === "real" && !consent && !form && mine.length) return;
    void run(() => change(id, what, form)).then(() => setChosen({}));
  };
  const send = async (files: Record<string, File | Blob>) => {
    setBusy(Object.keys(files));
    await run(() => addPhotos(id, files));
    setBusy([]);
  };
  const add = (files: File[], to: string | null) => {
    const free = to ? [to] : PLACES.map((p) => p.id).filter((p) => !photos[p]);
    const left = files.length - free.length;
    setNote(left > 0 ? `${count(left, "photo")} found no free place.` : "");
    void send(Object.fromEntries(free.slice(0, files.length).map((p, i) => [p, files[i]])));
  };
  return (
    <>
      <Stepper steps={STEPS} now={0} id={id} open={open} />
      <h1>Photos of your teacher</h1>
      <p className="hm-lead">One clear front photo is enough to start. Eight or more are better, from all sides.</p>
      <div className="st-two">
        <PhotoPlaces
          places={PLACES}
          photos={photos}
          about={unsigned ? "First add the signed form of this person." : "They are stored on this PC."}
          note={[say, note].filter(Boolean).join(" ")}
          busy={busy}
          locked={unsigned || busy.length > 0}
          onAdd={add}
          onOut={(place) => run(() => leaveOut(id, place))}
          onSamples={hasSamples && id !== "eitan" ? () => run(async () => send(await samplePhotos(PLACES))) : undefined}
        />
        <aside className="st-side" aria-label="About the photos">
          <AboutPhotos good={good} />
          <WhoIsIt
            person={person}
            signed={consent}
            form={consent ? "The signed form is stored on this PC." : "PDF or photo. It is stored on this PC."}
            onPerson={(p) => choose({ person: p })}
            onForm={(file) => choose({ person: "real" }, file)}
          />
          <fieldset className="st-card">
            <legend>In the texts for the movements</legend>
            {(["man", "woman"] as const).map((l) => (
              <Choice key={l} name="look" checked={look === l} onChoose={() => choose({ ...chosen, look: l })}>
                <b>{l === "man" ? "“The man writes on the board”" : "“The woman writes on the board”"}</b>
              </Choice>
            ))}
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

export function Voice({ avatar, open }: PageProps) {
  const { id } = avatar;
  const [name, setName] = useState(avatar.name);
  const [words, setWords] = useState(avatar.voice_words);
  const { say, run } = useCall();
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
      problem={say}
    />
  );
}
