import { useEffect } from "react";
import { create, useAvatar, useAvatars, useCall, type State } from "../api";
import { Frame, Start, type Card, type StudioProps } from "../Frame";
import { Hint, Sounds, type OpenPage } from "../ui";
import { Face, running } from "./parts";
import { Avatar, Done, Lesson } from "./Ready";
import { Plan, Training } from "./Run";
import { Photos, Voice } from "./Setup";
import { Check } from "./Yes";
import "./trainer.css";

const PAGES = { photos: Photos, voice: Voice, plan: Plan, training: Training, check: Check, done: Done, avatar: Avatar, lesson: Lesson };
type At = keyof typeof PAGES;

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

/** "Create your own avatar" with the service of trainer/ on this PC: the switch VITE_TRAINER=1. Without it Studio.tsx shows the preview. */
export default function Trainer({ page, open, ...site }: StudioProps) {
  const { avatar, link } = useAvatar(page.at === "start" ? "" : page.id);
  useEffect(() => {
    if (link === "gone") open({ at: "start" }, true);
  }, [link, open]);
  // While something runs there is nothing to check: this happens after the browser's Back button.
  const at = page.at === "start" ? undefined : page.at === "check" && avatar && running(avatar) ? "training" : page.at;
  const Page = at && PAGES[at];
  const practice = avatar?.practice || avatar?.run?.example;
  const names: Record<At, string> = { photos: "Photos", voice: "Name and voice", plan: "Time and cost", training: "Progress", check: avatar?.yes.first ? "Your second yes" : "Your first yes", done: "Published", avatar: "Avatar", lesson: "Lesson" };
  const back = at && ({ voice: "photos", plan: avatar?.yes.first ? "check" : "voice", lesson: "avatar" } as Partial<Record<At, At>>)[at];
  return (
    <Frame
      {...site}
      open={open}
      label={practice ? "Practice mode" : "On this PC"}
      about={practice ? "Nothing is trained or charged. What the module makes are stand-ins from the sample Eitan; times and rupees are examples." : "Your photos stay on this PC. Nothing is trained, rented or charged before your yes."}
      where={avatar && at && { avatar: avatar.name, page: names[at], back: back && { name: names[back], page: { at: back, id: avatar.id } } }}
    >
      <Sounds key={`${at} ${avatar?.id}`}>
        {link === "lost" && <NoService />}
        {Page ? avatar && <Page avatar={avatar} open={open} /> : <Mine open={open} />}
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
function Mine({ open }: { open: OpenPage }) {
  const { list = [], lost } = useAvatars();
  const { say, run } = useCall();
  /** A new, empty avatar. An empty draft that is there already is used again. */
  const begin = () => run(async () => open({ at: "photos", id: (list.find((a) => a.state === "draft" && !a.name && !a.face) ?? (await create())).id }));
  const cards = list.map((a): Card => {
    const [stage, state, action, at] = STATES[a.state];
    const percent = running(a) ? ` · ${a.percent} %` : "";
    return { id: a.id, name: a.name, face: <Face avatar={a} alt={a.name ? `${a.name}, an AI avatar` : ""} />, stage, state: state + percent, action, page: { at, id: a.id } };
  });
  return (
    <>
      {lost && <NoService />}
      <Start cards={cards} onNew={begin} open={open}>
        {say || "These avatars are stored on this PC, each in a folder of its own."}
      </Start>
    </>
  );
}
