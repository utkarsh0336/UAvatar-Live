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
}

export const AVATARS: AvatarProfile[] = [
  {
    id: "nancy",
    name: "Nancy",
    role: "Product and sales presenter",
    description:
      "Nancy talks you through products and answers your questions in a natural, face-to-face conversation. You can interrupt her at any time.",
    languages: ["English"],
    portraitUrl: "/local-media/nancy-portrait.png",
    portraitPosition: "50% 26%",
  },
];

export function findAvatar(id: string): AvatarProfile | undefined {
  return AVATARS.find((a) => a.id === id);
}
