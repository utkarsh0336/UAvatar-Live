import { Offered } from "../../kit/offers";
import type { Page } from "../../kit/pages";

/** The Knowledge base and UAvatar in this module: the same pages for every role that has them (modules/library/offers.tsx, modules/studio/offers.tsx). */
export const shared: Page[] = [
  { path: "/te/books", title: "te.books", roles: ["teacher"], view: ({ me }) => <Offered name="library.Books" me={me} mod="te" /> },
  { path: "/te/books/:id", title: "te.books", roles: ["teacher"], view: ({ me, params }) => <Offered name="library.Books" me={me} mod="te" id={params.id} /> },
  { path: "/te/avatar", title: "te.avatar.title", roles: ["teacher"], view: ({ me }) => <Offered name="studio.Avatars" me={me} mod="te" /> },
  { path: "/te/avatar/:id", title: "te.avatar.title", roles: ["teacher"], view: ({ me, params }) => <Offered name="studio.Avatars" me={me} mod="te" id={params.id} /> },
];
