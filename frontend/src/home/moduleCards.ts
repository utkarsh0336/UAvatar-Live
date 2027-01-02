/** The three modules on the home page: Sales, Education and Training, each with the avatar who stands for it. What a card opens follows what really works today. */
export type ModuleId = "sales" | "education" | "training";
export interface ModuleCard {
  id: ModuleId;
  title: string;
  who: string;
  text: string;
  /** What is true today, in a word or two. */
  state: string;
  live: boolean;
  /** call: a live call with this avatar. sign-in: the education module. ask: Sofia tells about it. avatars: the page with all avatars. */
  go: "call" | "sign-in" | "ask" | "avatars";
}

/** In the profiles Jarvis has the id "eitan"; the teacher Eitan is another person (TEACHERS in avatars.ts). */
export const JARVIS = "eitan";

/** `open`: the ids that every visitor can call now, undefined when only Nancy can be called, with a code. `education`: is there an address of the education module? `video`: is this avatar called by video? */
export function moduleCards(open: string[] | undefined, education: boolean, video: (id: string) => boolean): ModuleCard[] {
  const nancy = !open || open.includes("nancy"), jarvis = !!open?.includes(JARVIS);
  const kind = (id: string) => (video(id) ? "Video call" : "Voice call");
  return [
    { id: "sales", title: "Sales", who: "Nancy", text: "Nancy shows your products and answers every customer's questions.", state: nancy ? kind("nancy") : "Closed right now", live: nancy, go: nancy ? "call" : "avatars" },
    { id: "education", title: "Education", who: "Eitan", text: "Eitan teaches at a smart board and stops for every question.", state: education ? "Preview" : "In the making", live: false, go: education ? "sign-in" : "ask" },
    { id: "training", title: "Training", who: "Jarvis", text: "Jarvis explains products to your team, as often as they ask.", state: jarvis ? kind(JARVIS) : "In the making", live: jarvis, go: jarvis ? "call" : "avatars" },
  ];
}
