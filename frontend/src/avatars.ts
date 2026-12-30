import type { AliveMap } from "./visit/alive";

/**
 * Avatar registry. The avatars that can be called come from the profiles in ./profiles, the same files that the server
 * reads. A new file there with "listed": true (and its own consented portrait) appears in the selection grid by itself.
 *
 * Portraits are private media: they are linked into public/local-media/ by
 * `npm run link-media` and are git-ignored. They are never committed.
 */
export interface AvatarProfile {
  id: string;
  name: string;
  role: string;
  description: string;
  languages: string[];
  /** Served from the git-ignored public/local-media/ folder. */
  portraitUrl: string;
  /** CSS object-position that keeps the face in frame for this portrait. */
  portraitPosition: string;
  /** The middle of the face in the portrait (0 to 1 from the left and from the top) and how much larger the portrait is drawn for a round picture. */
  face: { x: number; y: number; zoom: number };
  /** Width of the portrait divided by its height. Without it: a square. */
  ratio?: number;
  /** The square of a wide portrait that the live face is made from and shown in: its left, top and width as parts of the portrait's width, height and width. Without it: all of the portrait. */
  live?: { x: number; y: number; width: number };
  /** Where eyes, head, shoulders and hands are in the portrait: with it the still picture breathes, blinks and listens in a call (visit/alive.ts). A real person has only the private `keys`: without that file her picture stands still. */
  alive?: AliveMap;
}

/** The part of a profile file that the website shows. The rest is for the server. */
interface ProfileFile {
  id: string;
  name: string;
  listed: boolean;
  role: string;
  description: string;
  languages: string[];
  portrait: { url: string; position: string } & Pick<AvatarProfile, "face" | "ratio" | "live" | "alive">;
}

const FILES = import.meta.glob<ProfileFile>("./profiles/*.json", { eager: true, import: "default" });

/** Nancy comes first: she is the one whom "Start a call" on the home page calls. The others follow in the order of their file names. */
const show = (files: ProfileFile[]): AvatarProfile[] => files
  .map(({ id, name, role, description, languages, portrait }) => ({
    id,
    name,
    role,
    description,
    languages,
    portraitUrl: portrait.url,
    portraitPosition: portrait.position,
    face: portrait.face,
    ratio: portrait.ratio,
    live: portrait.live,
    alive: portrait.alive,
  }))
  .sort((a, b) => Number(b.id === "nancy") - Number(a.id === "nancy"));
export const AVATARS: AvatarProfile[] = show(Object.values(FILES).filter((p) => p.listed === true));

/** The avatars of the public calls: those that the server names, also when they are not listed otherwise. Jarvis comes before Nancy. */
export const visitAvatars = (ids: string[]): AvatarProfile[] => show(Object.values(FILES).filter((p) => ids.includes(p.id))).reverse();

/**
 * The first AI teachers. They are still being built: the home page shows them, but nobody can call them yet.
 * Noa and Eitan are made-up people, and their pictures are AI-made. The pictures are git-ignored like Nancy's portrait:
 * public/local-media/noa.jpg and eitan.jpg, 1280 x 720, the person on the left and the board on the right.
 */
export const TEACHERS: AvatarProfile[] = [
  {
    id: "noa",
    name: "Noa",
    role: "AI teacher for schools",
    description: "Noa is being built to explain at a smart board and to answer the class at any moment.",
    languages: ["English"],
    portraitUrl: "/local-media/noa.jpg",
    portraitPosition: "0% 50%",
    face: { x: 0.165, y: 0.3, zoom: 2.7 },
  },
  {
    id: "eitan",
    name: "Eitan",
    role: "AI teacher for schools",
    description: "Eitan is being built to teach like Noa: lessons at a smart board, with time for every question.",
    languages: ["English"],
    portraitUrl: "/local-media/eitan.jpg",
    portraitPosition: "0% 50%",
    face: { x: 0.185, y: 0.3, zoom: 2.7 },
  },
];

/**
 * Avatars that are planned: so far there is only a picture of each. Nobody can call them, and Sofia says so.
 * The pictures come from the presenters of our own prototype, whose texts call them fictional. They are git-ignored too: 480 x 480, the face in the middle.
 */
const planned = (id: string, name: string, role: string): AvatarProfile => ({
  id,
  name,
  role,
  description: `${name} is planned. The voice and the answers still have to be made.`,
  languages: ["English"],
  portraitUrl: `/local-media/${id}.jpg`,
  portraitPosition: "50% 30%",
  face: { x: 0.5, y: 0.45, zoom: 1.5 },
});
export const PLANNED: AvatarProfile[] = [planned("riya", "Riya", "Product specialist"), planned("daniel", "Daniel", "Physics tutor"), planned("meera", "Meera", "Maths tutor"), planned("kabir", "Kabir", "Career mentor")];

export function findAvatar(id: string): AvatarProfile | undefined {
  return AVATARS.find((a) => a.id === id);
}
