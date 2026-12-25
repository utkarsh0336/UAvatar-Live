/**
 * Avatar registry. Only avatars that actually exist are listed; add a profile here
 * (with its own consented portrait) to make it appear in the selection grid.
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
}

export const AVATARS: AvatarProfile[] = [
  {
    id: "nancy",
    name: "Nancy",
    role: "Product and sales presenter",
    description:
      "Nancy talks you through products and answers your questions in a natural, live voice call. You can interrupt her at any time.",
    languages: ["English"],
    portraitUrl: "/local-media/nancy-portrait.png",
    portraitPosition: "50% 26%",
    face: { x: 0.5, y: 0.27, zoom: 2.6 },
  },
];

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
