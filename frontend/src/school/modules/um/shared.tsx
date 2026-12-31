import { Offered } from "../../kit/offers";
import type { Page } from "../../kit/pages";

/** The Knowledge base and UAvatar in this module: the same pages for every role that has them (modules/library/offers.tsx, modules/studio/offers.tsx). */
export const shared: Page[] = [
  { path: "/um/books", title: "um.books", roles: ["platform_admin"], view: ({ me }) => <Offered name="library.Books" me={me} mod="um" /> },
  { path: "/um/books/:id", title: "um.books", roles: ["platform_admin"], view: ({ me, params }) => <Offered name="library.Books" me={me} mod="um" id={params.id} /> },
  { path: "/um/avatar", title: "um.avatar.title", roles: ["platform_admin"], view: ({ me }) => <Offered name="studio.Avatars" me={me} mod="um" /> },
  { path: "/um/avatar/:id", title: "um.avatar.title", roles: ["platform_admin"], view: ({ me, params }) => <Offered name="studio.Avatars" me={me} mod="um" id={params.id} /> },
];
