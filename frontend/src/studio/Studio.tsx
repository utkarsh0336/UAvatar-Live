import { SiteHeader } from "../home/SiteHeader";
import { Icon } from "../components/Icon";
import { useSofia } from "../sofia/Sofia";
import { Avatar, Done, Lesson } from "./Ready";
import { Photos, Plan, Voice } from "./Setup";
import { create, called, isTheirs, STAGE, useAvatars, type Own, type Stage } from "./store";
import { Check, Training } from "./Training";
import { Face, Hint, Shot, Sounds, type OpenPage, type StudioPage } from "./ui";
import "../home/home.css";
import "./studio.css";

interface Props {
  page: StudioPage;
  open: OpenPage;
  onHome: () => void;
  onPart: (part: string) => void;
  onStart: () => void;
}

const PAGES = { photos: Photos, voice: Voice, plan: Plan, training: Training, check: Check, done: Done, avatar: Avatar, lesson: Lesson };
const NAMES: Record<keyof typeof PAGES, string> = { photos: "Photos", voice: "Name and voice", plan: "Time and cost", training: "Training", check: "Check", done: "Published", avatar: "Avatar", lesson: "Lesson" };
const BACK: Partial<Record<keyof typeof PAGES, keyof typeof PAGES>> = { voice: "photos", plan: "voice", lesson: "avatar" };

/**
 * "Create your own avatar", the custom module for teaching avatars: photos, name and voice, time and cost, training, check, and a lesson at the smart board.
 * These are the pages only. The training itself is not built yet: data.ts holds the examples that it will replace.
 */
export default function Studio({ page, open, onHome, onPart, onStart }: Props) {
  const { talk } = useSofia();
  const avatars = useAvatars();
  const avatar = page.at === "start" ? undefined : avatars.find((a) => a.id === page.id); // gone after a reload: then the first page opens
  const at = page.at === "start" || !avatar ? undefined : page.at;
  const Page = at && PAGES[at];
  const back = at && BACK[at];

  return (
    <div className="hm hm-choose st">
      <div className="hm-hero__lines" aria-hidden="true" />
      <div className="hm-hero__glow" aria-hidden="true" />
      <SiteHeader home={false} onHome={onHome} onPart={onPart} onStart={onStart} onTalk={() => talk()} />
      <main className="hm-wrap hm-choose__in st-in">
        <p className="st-strip">
          <b>Preview</b>
          <span>Nothing is uploaded, trained or charged here. Progress, times, costs and results are examples.</span>
        </p>
        {avatar && at && (
          <nav className="st-crumbs" aria-label="Where you are">
            <button type="button" className="hm-round" onClick={() => open(back ? { at: back, id: avatar.id } : { at: "start" })} aria-label={back ? `Back to: ${NAMES[back]}` : "Back to my avatars"}>
              <Icon name="arrowLeft" size={16} />
            </button>
            <ol>
              <li>
                <button type="button" onClick={() => open({ at: "start" })}>
                  My avatars
                </button>
              </li>
              <li>{avatar.name || "New avatar"}</li>
              <li aria-current="page">{NAMES[at]}</li>
            </ol>
          </nav>
        )}
        {avatar && at && isTheirs(avatar) && !["photos", "voice", "plan"].includes(at) && <Hint>These are your photos, but the results on this page show the example Eitan. The real module will show {called(avatar)} here.</Hint>}
        <Sounds key={`${at} ${avatar?.id}`}>{avatar && Page ? <Page avatar={avatar} open={open} /> : <Start avatars={avatars} open={open} />}</Sounds>
      </main>
    </div>
  );
}

const STEPS: [string, string][] = [
  ["Upload", "One clear front photo is enough to start. Eight or more are better."],
  ["Train", "One button. You see a first live version after 15 minutes."],
  ["Approve", "You watch a sample lesson. Nothing goes live without your yes."],
];
/** What the button of an avatar says, and which page it opens. */
const NEXT: Record<Stage, [label: string, at: "photos" | "training" | "check" | "avatar"]> = {
  draft: ["Go on", "photos"],
  training: ["See the training", "training"],
  check: ["Check the result", "check"],
  ready: ["Open", "avatar"],
};

function Start({ avatars, open }: { avatars: Own[]; open: OpenPage }) {
  const { talk } = useSofia();
  const begin = () => open({ at: "photos", id: create() });
  return (
    <>
      <section className="st-start" aria-labelledby="studio-title">
        <div>
          <p className="hm-eyebrow">Custom module</p>
          <h1 id="studio-title">Create your own avatar</h1>
          <p className="hm-lead">Upload photos. The module trains the look, the movements, the voice and the lips. You approve the result.</p>
          <div className="hm-actions">
            <button type="button" className="hm-btn hm-btn--main hm-btn--large" onClick={begin}>
              New avatar
              <Icon name="arrowRight" size={16} />
            </button>
            <button type="button" className="hm-btn hm-btn--line hm-btn--large" onClick={() => talk("Can I have an avatar of my own?")}>
              Ask Sofia about it
            </button>
          </div>
        </div>
        <figure className="hm-call st-example">
          <div className="hm-call__picture">
            <Shot file="lesson/eitan-4-points.jpg" alt="Eitan, an AI teacher, points at the smart board: x = 5" eager />
            <span className="hm-chip hm-call__left">Example: Eitan</span>
            <span className="hm-chip hm-call__right">AI avatar</span>
          </div>
          <figcaption className="hm-call__note">
            <b>3 h</b>
            <span>for one avatar, estimate</span>
          </figcaption>
        </figure>
      </section>

      <ol className="hm-ways st-three">
        {STEPS.map(([title, text], i) => (
          <li key={title} className="hm-way">
            <span className="st-number" aria-hidden="true">
              {i + 1}
            </span>
            <h2>{title}</h2>
            <p>{text}</p>
          </li>
        ))}
      </ol>

      <section className="st-mine" aria-labelledby="mine-title">
        <h2 id="mine-title">My avatars</h2>
        <ul className="hm-people">
          {avatars.map((a) => (
            <li key={a.id} className="hm-person">
              <div className="hm-person__picture">
                <Face avatar={a} alt={a.name ? `${a.name}, an AI avatar` : ""} />
                <span className="hm-chip st-stage" data-stage={a.stage}>
                  {STAGE[a.stage]}
                </span>
              </div>
              <div className="hm-person__text">
                <h3>{a.name || "New avatar"}</h3>
                <p>Teacher</p>
                <button type="button" className="hm-btn hm-btn--line" onClick={() => open({ at: NEXT[a.stage][1], id: a.id })} aria-label={`${NEXT[a.stage][0]}: ${a.name || "New avatar"}`}>
                  {NEXT[a.stage][0]}
                </button>
              </div>
            </li>
          ))}
          <li>
            <button type="button" className="st-new" onClick={begin}>
              <span className="hm-tile">
                <Icon name="plus" size={20} />
              </span>
              New avatar
            </button>
          </li>
        </ul>
        <p className="hm-tiny hm-tiny--left">This list lives only in this browser tab. When you reload the page, it is empty again, except for Noa.</p>
      </section>
    </>
  );
}
