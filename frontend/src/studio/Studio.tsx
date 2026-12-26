import { Frame, Start, type StudioProps } from "./Frame";
import { Avatar, Done, Lesson } from "./Ready";
import { Photos, Plan, Voice } from "./Setup";
import { create, called, isTheirs, STAGE, useAvatars, type Stage } from "./store";
import { Check, Training } from "./Training";
import { Face, Hint, Sounds } from "./ui";

const PAGES = { photos: Photos, voice: Voice, plan: Plan, training: Training, check: Check, done: Done, avatar: Avatar, lesson: Lesson };
const NAMES: Record<keyof typeof PAGES, string> = { photos: "Photos", voice: "Name and voice", plan: "Time and cost", training: "Training", check: "Check", done: "Published", avatar: "Avatar", lesson: "Lesson" };
const BACK: Partial<Record<keyof typeof PAGES, keyof typeof PAGES>> = { voice: "photos", plan: "voice", lesson: "avatar" };
/** What the button of an avatar says, and which page it opens. */
const NEXT: Record<Stage, [label: string, at: "photos" | "training" | "check" | "avatar"]> = {
  draft: ["Go on", "photos"],
  training: ["See the training", "training"],
  check: ["Check the result", "check"],
  ready: ["Open", "avatar"],
};

/**
 * "Create your own avatar", the custom module for teaching avatars: photos, name and voice, time and cost, training, check, and a lesson at the smart board.
 * This is the preview of the public website: pages only, and data.ts holds the examples. With the switch VITE_TRAINER=1 trainer/Trainer.tsx takes its place.
 */
export default function Studio({ page, open, ...site }: StudioProps) {
  const avatars = useAvatars();
  const avatar = page.at === "start" ? undefined : avatars.find((a) => a.id === page.id); // gone after a reload: then the first page opens
  const at = page.at === "start" || !avatar ? undefined : page.at === "look" ? "check" : page.at; // the page for single pictures needs the service
  const Page = at && PAGES[at];
  const back = at && BACK[at];
  return (
    <Frame
      {...site}
      open={open}
      label="Preview"
      about="Nothing is uploaded, trained or charged here. Progress, times, costs and results are examples."
      where={avatar && at && { avatar: avatar.name, page: NAMES[at], back: back && { name: NAMES[back], page: { at: back, id: avatar.id } } }}
    >
      {avatar && at && isTheirs(avatar) && !["photos", "voice", "plan"].includes(at) && <Hint>These are your photos, but the results on this page show the example Eitan. The real module will show {called(avatar)} here.</Hint>}
      <Sounds key={`${at} ${avatar?.id}`}>
        {avatar && Page ? (
          <Page avatar={avatar} open={open} />
        ) : (
          <Start
            cards={avatars.map((a) => ({
              id: a.id,
              name: a.name,
              face: <Face avatar={a} alt={a.name ? `${a.name}, an AI avatar` : ""} />,
              stage: a.stage,
              state: STAGE[a.stage],
              action: NEXT[a.stage][0],
              page: { at: NEXT[a.stage][1], id: a.id },
            }))}
            onNew={() => open({ at: "photos", id: create() })}
            open={open}
          >
            This list lives only in this browser tab. When you reload the page, it is empty again, except for Noa.
          </Start>
        )}
      </Sounds>
    </Frame>
  );
}
