import { useEffect, useState } from "react";
import { create, useAvatar, useAvatars, useCall, type Avatar as OneAvatar, type State } from "../api";
import { Frame, Start, type Card, type StudioProps } from "../Frame";
import { Hint, Sounds, type OpenPage } from "../ui";
import { Lesson } from "./Lesson";
import { Look, toLookAt } from "./Look";
import { atSecond, Face, phaseOf, running, type At } from "./parts";
import { Avatar, Done } from "./Ready";
import { Plan, Training } from "./Run";
import { Photos, Voice } from "./Setup";
import { Check } from "./Yes";
import "./trainer.css";

const PAGES = { photos: Photos, voice: Voice, plan: Plan, training: Training, check: Check, look: Look, done: Done, avatar: Avatar, lesson: Lesson };

/** The state of an avatar in the list: its colour, its words, what its button says, and which page it opens. */
const STATES: Record<State, [Card["stage"], state: string, action: string, At]> = {
  draft: ["draft", "Draft", "Go on", "photos"],
  checking: ["training", "Pictures are being made", "See the progress", "training"],
  first_yes: ["check", "Waiting for your first yes", "Look at it", "check"],
  training: ["training", "In training", "See the training", "training"],
  second_yes: ["check", "Waiting for your second yes", "Check the result", "check"],
  ready: ["ready", "Ready", "Open", "avatar"],
  stopped: ["draft", "Stopped", "Go on", "training"],
  failed: ["check", "Stopped by a problem", "See why", "training"],
};

/** A page that does not fit the state of the avatar: the browser's Back button leads there, or something has happened in another window. Then the progress says how things stand. */
function pageFor(at: At, avatar?: OneAvatar): At {
  if (!avatar) return at;
  const fits = at === "check" ? ["first_yes", "second_yes", "ready"].includes(avatar.state) : at === "done" ? avatar.state === "ready" : at === "look" ? !running(avatar) && toLookAt(avatar).length > 0 : !["photos", "voice", "plan"].includes(at) || !running(avatar);
  return fits ? at : "training";
}
function pageBefore(at: At, avatar: OneAvatar): At | undefined {
  if (at === "plan") return avatar.before ? "training" : avatar.state === "draft" ? "voice" : "check";
  if (at === "look") return avatar.before ? "training" : "check";
  return at === "voice" ? "photos" : at === "lesson" ? "avatar" : undefined;
}

/** "Create your own avatar" with the service of trainer/ on this PC: the switch VITE_TRAINER=1. Without it Studio.tsx shows the preview. */
export default function Trainer({ page, open, ...site }: StudioProps) {
  const { avatar, link, news } = useAvatar(page.at === "start" ? "" : page.id);
  const [gone, setGone] = useState(false);
  useEffect(() => {
    if (page.at !== "start") setGone(link === "gone");
    if (link === "gone") open({ at: "start" }, true);
  }, [link, open, page.at]);
  const at = page.at === "start" ? undefined : pageFor(page.at, avatar), id = avatar?.id;
  useEffect(() => {
    if (at && id && at !== page.at) open({ at, id }, true); // and it stays there when the run is over
  }, [at, id, open, page.at]);
  const Page = at && PAGES[at];
  const last = avatar?.costs.at(-1), practice = last ? last.example : avatar?.practice; // the last run says it: a real one may stand on stand-ins, and they have a label of their own
  const names: Record<At, string> = {
    photos: "Photos",
    voice: "Name and voice",
    plan: avatar && phaseOf(avatar) === "checking" ? "Pictures and voices" : "Time and cost",
    training: "Progress",
    check: avatar && atSecond(avatar) ? "Your second yes" : "Your first yes",
    look: avatar && phaseOf(avatar) === "checking" ? "Every picture" : "Every pose",
    done: "Published",
    avatar: "Avatar",
    lesson: "Lesson",
  };
  const back = at && avatar && pageBefore(at, avatar);
  return (
    <Frame
      {...site}
      open={open}
      label={practice ? "Practice mode" : "On this PC"}
      about={practice ? "Nothing is trained or charged. What the module makes are stand-ins; times and rupees are examples." : "Your photos stay on this PC. Nothing is trained, rented or charged before your yes."}
      where={avatar && at && { avatar: avatar.name, page: names[at], back: back && { name: names[back], page: { at: back, id: avatar.id } } }}
    >
      <Sounds key={`${at} ${avatar?.id}`}>
        {link === "lost" && <NoService />}
        {Page ? avatar && <Page avatar={avatar} news={news} open={open} /> : <Mine open={open} note={gone ? "The avatar was deleted. " : ""} />}
      </Sounds>
    </Frame>
  );
}

const NoService = () => (
  <div role="status">
    <Hint>
      The service on this PC does not answer. Start it in the folder of the project with <code>python -m trainer</code>. This page goes on by itself then.
    </Hint>
  </div>
);

/** The first page with the avatars of this PC. */
function Mine({ open, note }: { open: OpenPage; note: string }) {
  const { list = [], lost } = useAvatars();
  const { problem, run } = useCall();
  const begin = () => run(async () => open({ at: "photos", id: (await create(list)).id }));
  const cards = list.map((a): Card => {
    const [stage, state, action, at] = STATES[a.state];
    return { id: a.id, name: a.name, face: <Face avatar={a} alt={a.name ? `${a.name}, an AI avatar` : ""} />, stage, state: running(a) ? `${state} · ${a.percent} %` : state, action, page: { at, id: a.id } };
  });
  return (
    <>
      {lost && <NoService />}
      <Start cards={cards} onNew={begin} open={open}>
        <span role="status">{problem?.say ?? note}</span>
        {!problem && "These avatars are stored on this PC, each in a folder of its own."}
      </Start>
    </>
  );
}
